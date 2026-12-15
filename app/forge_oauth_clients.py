"""forge_oauth_clients.py - autorite des CLIENTS OAuth du hub (E3 du plan docs/PLAN_OAUTH_MCP_HUB_20261102.md).

Owner 2-3/11 : « le OAuth doit venir de Nokido, les clients sont interchangeables » ; « reste conforme RFC » ;
« pousser la chaine d'authentification jusqu'au TPM ».

POURQUOI UN MODULE A PART. `forge_oauth_route` porte les validateurs PURS (inscription, autorisation, PKCE) et les
metadonnees ; ici vit l'ETAT : clients inscrits, demandes en attente de consentement, codes a usage unique,
renouvellements tournants, revocations. Une seule autorite (le hub) : aucun autre emetteur n'est cree.

CE QUE L'ETAT CONTIENT -- ET CE QU'IL NE CONTIENT PAS. Les codes et les renouvellements sont gardes par EMPREINTE
(SHA-256) : le disque ne porte jamais de quoi les rejouer. Les jetons d'acces ne sont pas stockes : ils sont SIGNES
(JWS ES256, `forge_signature_hub`, cle TPM de l'identite declaree HUB) et se verifient par la cle publique.

Normes appliquees (NR tests/nr/test_oauth_e3_autorite_nr.py) :
  RFC 6749 §4.1.2/§4.1.3/§5.2 (code unique et court, rejeu = revocation, erreurs) ; RFC 7636 (PKCE) ;
  RFC 8707 (resource) ; RFC 9207 (`iss` dans la reponse d'autorisation) ; OAuth 2.1 §4.3.1 (renouvellement tournant,
  famille revoquee si un ancien resurgit) ; RFC 7009 (revocation, 200 meme inconnu) ; RFC 9068 (jeton d'acces JWT).
Le consentement (E4) passe par `accorder` / `refuser` ; ce module ne decide jamais seul d'accorder.
"""
from __future__ import annotations

__FORGE_COLOR__ = "membrane/autorisation-clients-oauth : etat de l'autorite OAuth du hub (codes, renouvellements)"

import contextvars
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode

from app import forge_oauth_route as _R
from app import forge_signature_hub as _S


def _outils_oauth_var():
    for nom in ("app.forge_oauth_clients", "nokido_agent.app.forge_oauth_clients"):
        mod = sys.modules.get(nom)
        if mod is not None and isinstance(getattr(mod, "OUTILS_OAUTH_REQUETE", None), contextvars.ContextVar):
            return mod.OUTILS_OAUTH_REQUETE
    return contextvars.ContextVar("nokido_outils_oauth_requete", default=None)


OUTILS_OAUTH_REQUETE = _outils_oauth_var()
_OUTIL_NOM_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")

DUREE_DEMANDE_S = 600          # attente du consentement owner
DUREE_CODE_S = 300             # RFC 6749 §4.1.2 : courte
DUREE_ACCES_S = 3600
DUREE_RENOUVELLEMENT_S = 30 * 86400
# 21/11 (consigne S3, RFC 9700 §4.14.2) : duree ABSOLUE d'une famille de renouvellement, comptee depuis le consentement
# (naissance de la famille). Au-dela, le renouvellement est refuse (invalid_grant) et la famille close : le client
# repasse par /oauth/authorize (fenetre Oui/Non au tray). Surchargeable par NOKIDO_OAUTH_FAMILLE_MAX_S.
DUREE_FAMILLE_DEFAUT_S = 7 * 86400
# Owner 7/11 : aucune tolerance au rejeu, la fenetre de 30 s du 6/11 etait une faille. Un renouvellement deja tourne
# qui resurgit revoque la famille (OAuth 2.1). Le parallelisme passe par un profil et un client par slot.

# 20/11 (owner : relier Mammouth Code au hub en ring 1, par OAuth) : clients PUBLICS PRE-INSCRITS (enregistrement hors
# bande, RFC 6749 §2 ; RFC 7591 §1). Pourquoi : un client a inscription dynamique change d'identifiant a chaque
# re-authentification, donc le ring inscrit au registre pour CET identifiant ne tient pas (cf. Claude Code, 3/11). Un
# client qui sait porter un `client_id` fixe (OpenCode et ses forks : `mcp.<nom>.oauth.clientId`) garde ainsi UNE
# identite stable, OAUTH_<client_id>, dont le ring vient du REGISTRE (config/agent_identities.json), comme les autres.
# Declare DANS LE CODE (jamais dans un fichier ecrivable par un agent), valide par le MEME validateur que
# l'inscription dynamique (bouclage local RFC 8252 seulement, client public, flots bornes) : fail-closed au chargement.
# Rien n'est relache : PKCE S256, `resource` et consentement owner au tray restent exiges a CHAQUE autorisation.
# Mammouth Code (fork d'OpenCode) : redirection fixe OAUTH_CALLBACK_PORT=19876, OAUTH_CALLBACK_PATH=/mcp/oauth/callback
# (depot ingere mammouth_ai_code, packages/opencode/src/mcp/oauth-provider.ts). NR tests/nr/test_mammouth_oauth_ring1_nr.py
CLIENTS_PREINSCRITS: Dict[str, Dict[str, Any]] = {
    "nkc_mammouth_code": {
        "client_name": "Mammouth Code",
        "redirect_uris": ["http://127.0.0.1:19876/mcp/oauth/callback"],
    },
    # 21/11 (owner OK, lot P job_075f9630, « OAuth par slot ») : slot HEADLESS 1 de Mammouth, identite PROPRE
    # OAUTH_nkc_mammouth_headless_1 -- jamais le client interactif de l'owner (meme magasin de jetons = meme identite,
    # mesure job_f46790be4fef). Profil du slot : tools/forge_task_executor.py (preparer_profil_mammouth). Ring : celui du
    # REGISTRE pour cet identifiant (absent = defaut). NR tests/nr/test_mammouth_oauth_ring1_nr.py
    "nkc_mammouth_headless_1": {
        "client_name": "Mammouth headless (slot 1)",
        "redirect_uris": ["http://127.0.0.1:19876/mcp/oauth/callback"],
    },
    # 21/11 (owner : « OAUTH_NKC_MAMMOUTH_HEADLESS_1 porte bien son nom, pourquoi pas les autres ? » ; choix
    # « pre-inscrire nommes ») : slots HEADLESS 1 de Codex et d'AGY CLI, jusqu'ici en DCR (identifiant aleatoire,
    # change a chaque re-inscription). Profils : tools/forge_task_executor.py (_config_profil_codex : `oauth.client_id`
    # + callback fixe ; _config_profil_agy : `oauth.clientId`, client public sans secret). Codex : bouclage local, port
    # libre a la verification (RFC 8252 §7.3), chemin /callback garde tel quel car le hub annonce
    # authorization_response_iss_parameter_supported (RFC 9207). AGY CLI : redirection HTTPS officielle, celle qu'il a
    # inscrite en DCR (sandbox/oauth_clients/clients.json, 21/11). NR tests/nr/test_slots_headless_preinscrits_nr.py
    "nkc_codex_headless_1": {
        "client_name": "Codex headless (slot 1)",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["http://127.0.0.1:19881/callback"],
    },
    "nkc_agy_headless_1": {
        "client_name": "Antigravity CLI headless (slot 1)",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["https://antigravity.google/oauth-callback"],
    },
    # 27/11 (choix owner « 2e executeur ANTIGRAVITY_GCP », profil dedie + 1 consentement) : slot headless `gcp`
    # (Vertex AI par ADC, credits GCP), distinct du slot 1 et de l'interactif agy-gcp (nkc_agy_gcp) -- un profil et
    # un client par slot (owner 7/11). NR tests/nr/test_executeur_antigravity_gcp_nr.py.
    "nkc_agy_headless_gcp": {
        "client_name": "Antigravity CLI headless Vertex (slot gcp)",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["https://antigravity.google/oauth-callback"],
    },
    # 27/11 (owner : « creer un profil distinct via son alias pour le raccorder au mcp proprement ») : agy-gcp
    # (Vertex AI ADC, credits GCP) partageait le client DCR d'agy (abonnement) -> provenance et quota confondus.
    # Client PUBLIC propre, profil owner dedie (~/.nokido_profils/agy_gcp). NR test_agy_gcp_client_propre_nr.
    "nkc_agy_gcp": {
        "client_name": "Antigravity CLI Vertex (agy-gcp, credits GCP)",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["https://antigravity.google/oauth-callback"],
    },
    # 21/11 (consigne D, decision owner : une identite OAuth PAR SURFACE App vs IDE) : deux clients PUBLICS
    # pre-inscrits distincts pour Antigravity App et Antigravity IDE (meme redirect_uri HTTPS officielle
    # antigravity.google/oauth-callback, admise a l'identique dans REDIRECTIONS_HTTPS_ADMISES).
    "nkc_agy_app": {
        "client_name": "Antigravity App",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["https://antigravity.google/oauth-callback"],
    },
    "nkc_agy_ide": {
        "client_name": "Antigravity IDE",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["https://antigravity.google/oauth-callback"],
    },
    # 09/12 (owner : « tu peux pas l'enregistrer comme LMStudio ? ») : LM Studio (client MCP) rejoue ce client_id, issu
    # d'une inscription dynamique que le hub ne connait plus -> /oauth/authorize 400 invalid_request. Pre-inscrit sous
    # l'identifiant qu'il garde en cache (aucune reconfiguration cote LM Studio) ; client PUBLIC, PKCE S256 ; bouclage
    # local, port libre (RFC 8252 §7.3). Ring : celui du REGISTRE (absent = defaut). NR test_lmstudio_oauth_preinscrit_nr.
    "nkc_DeLuKKmiJwqLrEI6t-HmeQMC": {
        "client_name": "LM Studio",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["http://127.0.0.1:33389/mcp-oauth-callback"],
    },
    # 13/12 (decision owner, IDN-AGY-001) : client PUBLIC pre-inscrit pour l'AGY CLI interactif (sans segment compte
    # pour l'instant). Gabarit nkc_<agent>_<canal>_<flux>_<identite>. NR tests/nr/test_gabarit_client_oauth_nr.py
    "nkc_agy_cli_oauth_interactif": {
        "client_name": "Antigravity CLI interactif",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": ["https://antigravity.google/oauth-callback"],
    },
}

# dérogation datée 2026-12-13, alias plus tard
DEROGATION_GABARIT_NKC = frozenset({
    "nkc_mammouth_code",
    "nkc_mammouth_headless_1",
    "nkc_codex_headless_1",
    "nkc_agy_headless_1",
    "nkc_agy_headless_gcp",
    "nkc_agy_gcp",
    "nkc_agy_app",
    "nkc_agy_ide",
    "nkc_DeLuKKmiJwqLrEI6t-HmeQMC",
})

_GABARIT_NKC_RE = re.compile(r"^nkc_[a-z0-9]+_[a-z0-9]+_oauth_[a-z0-9]+(_[a-z0-9]+)?\Z")


def client_id_conforme(client_id: str) -> bool:
    """Verifie qu'un client_id OAuth pre-inscrit respecte le gabarit IDN-NOM-001/002."""
    if not isinstance(client_id, str):
        return False
    if "@" in client_id or "S-1-" in client_id:
        return False
    return bool(_GABARIT_NKC_RE.match(client_id))

CONFIG_SURFACES = Path(__file__).resolve().parent.parent / "config" / "oauth_surfaces.json"


def _lire_surfaces_attendues(config_surfaces=None) -> Dict[str, Any]:
    """Lit `surface_attendue` depuis `config/oauth_surfaces.json` (absent -> {}).
    Un fichier present mais illisible echoue explicitement (fail-closed)."""
    if isinstance(config_surfaces, dict):
        data = config_surfaces
    else:
        chemin = Path(config_surfaces) if config_surfaces is not None else CONFIG_SURFACES
        try:
            data = json.loads(chemin.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            raise RuntimeError("config oauth_surfaces illisible (%s)" % type(exc).__name__) from exc
    if not isinstance(data, dict):
        raise RuntimeError("config oauth_surfaces invalide : objet JSON attendu")
    brut = data.get("clients") if isinstance(data.get("clients"), dict) else data
    table: Dict[str, Any] = {}
    for cle, val in brut.items():
        if str(cle).startswith("_"):
            continue
        sa = val.get("surface_attendue") if isinstance(val, dict) else val
        if isinstance(sa, str):
            sa = sa.strip()
            if sa:
                table[str(cle).lower()] = sa
        elif isinstance(sa, list):
            noms = [str(x).strip() for x in sa if isinstance(x, str) and str(x).strip()]
            if noms:
                table[str(cle).lower()] = noms
    return table


def _client_preinscrit_de(identite: str) -> Optional[str]:
    s = str(identite or "")
    if not s.upper().startswith("OAUTH_"):
        return None
    cible = s[6:].lower()
    for cid in CLIENTS_PREINSCRITS:
        if cid.lower() == cible:
            return cid
    return None


def _surface_attendue_pour(identite: str, cid_preinscrit: Optional[str],
                           table_surfaces: Dict[str, Any]) -> Any:
    cle_id = str(identite or "").lower()
    if cle_id in table_surfaces:
        return table_surfaces[cle_id]
    if cid_preinscrit and cid_preinscrit.lower() in table_surfaces:
        return table_surfaces[cid_preinscrit.lower()]
    if cle_id.startswith("oauth_"):
        sans_pref = cle_id[6:]
        if sans_pref in table_surfaces:
            return table_surfaces[sans_pref]
    if cid_preinscrit and cid_preinscrit in CLIENTS_PREINSCRITS:
        sa = CLIENTS_PREINSCRITS[cid_preinscrit].get("surface_attendue")
        if isinstance(sa, str) and sa.strip():
            return sa.strip()
        if isinstance(sa, list):
            noms = [str(x).strip() for x in sa if isinstance(x, str) and str(x).strip()]
            if noms:
                return noms
    return None


def _surface_correspond(nom: str, attendue: Any) -> bool:
    if isinstance(attendue, str):
        return bool(attendue) and nom == attendue
    if isinstance(attendue, (list, tuple, set)):
        return any(isinstance(x, str) and bool(x) and nom == x for x in attendue)
    return False


def valider_perimetre(perimetre: Optional[Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Valide un perimetre `{ring, outils, write_paths, expire_le}` d'un client OAuth (IDN-PAGE-004)."""
    if not isinstance(perimetre, dict):
        return None, "invalid_perimetre:objet attendu"
    ring_brut = perimetre.get("ring", 3)
    if isinstance(ring_brut, bool):
        return None, "invalid_perimetre:ring invalide"
    try:
        ring = int(ring_brut)
    except (TypeError, ValueError):
        return None, "invalid_perimetre:ring invalide"
    if ring < 1 or ring > 3:
        return None, "invalid_perimetre:ring hors borne [1..3]"

    outils_brut = perimetre.get("outils")
    outils_norm: Optional[List[str]] = None
    if outils_brut is not None:
        if not isinstance(outils_brut, (list, tuple)):
            return None, "invalid_perimetre:outils doit etre une liste"
        vus = set()
        outils_norm = []
        for o in outils_brut:
            if not isinstance(o, str) or not _OUTIL_NOM_RE.fullmatch(o.strip()):
                return None, "invalid_perimetre:nom d'outil invalide"
            on = o.strip()
            if on not in vus:
                vus.add(on)
                outils_norm.append(on)
        outils_norm.sort()

    wp_brut = perimetre.get("write_paths", [])
    if wp_brut is None:
        wp_brut = []
    if not isinstance(wp_brut, (list, tuple)):
        return None, "invalid_perimetre:write_paths doit etre une liste"
    wp_norm: List[str] = []
    for p in wp_brut:
        if not isinstance(p, str):
            return None, "invalid_perimetre:write_paths doit contenir des chaines"
        ps = p.strip().replace("\\", "/")
        if not ps or ".." in ps.split("/") or any(ord(c) < 32 for c in ps):
            return None, "invalid_perimetre:chemin d'ecriture interdit"
        if ps not in wp_norm:
            wp_norm.append(ps)
    wp_norm.sort()

    exp_brut = perimetre.get("expire_le")
    expire_le: Optional[float] = None
    if exp_brut not in (None, ""):
        if isinstance(exp_brut, bool):
            return None, "invalid_perimetre:expire_le invalide"
        try:
            expire_le = float(exp_brut)
        except (TypeError, ValueError):
            return None, "invalid_perimetre:expire_le invalide"
        if expire_le <= 0:
            return None, "invalid_perimetre:expire_le doit etre positif"

    return {
        "ring": ring,
        "outils": outils_norm,
        "write_paths": wp_norm,
        "expire_le": expire_le,
    }, None


def perimetre_vers_scope(perimetre: Dict[str, Any]) -> str:
    """Traduit un perimetre valide en chaine `scope` RFC 6749 (IDN-PAGE-004)."""
    portees = [_R.PORTEE_HUB, "ring:%d" % int(perimetre["ring"])]
    outils = perimetre.get("outils")
    if outils is not None:
        portees.append("mcp:tools_scoped")
        portees.extend("tool:%s" % o for o in sorted(set(outils)))
    wp = perimetre.get("write_paths") or []
    if wp:
        portees.append("mcp:write")
        portees.extend("write:%s" % p.replace(" ", "%20") for p in sorted(set(wp)))
    return " ".join(portees)


def clients_preinscrits(config_surfaces=None) -> Dict[str, Dict[str, Any]]:
    """{client_id: client} des clients pre-inscrits, valides comme une inscription dynamique ; bouclage local
    RFC 8252 ou HTTPS figurant a l'identique dans REDIRECTIONS_HTTPS_ADMISES. Declaration invalide -> ValueError."""
    sortie: Dict[str, Dict[str, Any]] = {}
    surfaces = _lire_surfaces_attendues(config_surfaces)
    for cid, meta in CLIENTS_PREINSCRITS.items():
        uris = meta.get("redirect_uris")
        if not isinstance(uris, list) or not uris or not all(
            _R._bouclage(u) is not None or (isinstance(u, str) and u in _R.REDIRECTIONS_HTTPS_ADMISES)
            for u in uris
        ):
            raise ValueError("client pre-inscrit %s invalide : invalid_request" % cid)
        client, err = _R.valider_inscription(dict(meta))
        if err:
            code = "invalid_request" if err == "invalid_redirect_uri" else err
            raise ValueError("client pre-inscrit %s invalide : %s" % (cid, code))
        client.update(client_id=cid, client_id_issued_at=0, preinscrit=True)
        sa = _surface_attendue_pour("OAUTH_" + cid, cid, surfaces)
        if sa is not None:
            client["surface_attendue"] = sa
        sortie[cid] = client
    return sortie


def _precharger() -> None:
    """Import couteux (cryptographie de la signature) : a faire HORS de la boucle du hub (3521 ms mesures le 21/11)."""
    from app import forge_signature_hub  # noqa: F401


async def precharger_hors_boucle() -> None:
    """A attendre AVANT de construire l'autorite dans une coroutine : l'import part sur un fil, la boucle respire."""
    import asyncio
    await asyncio.to_thread(_precharger)


def dossier_defaut() -> Path:
    """`racine_donnees()/sandbox/oauth_clients` (jamais derive de __file__ : paquet installe = donnees utilisateur)."""
    try:
        from nokido_agent.app.forge_db_path import racine_donnees
    except ImportError:
        from app.forge_db_path import racine_donnees
    return racine_donnees() / "sandbox" / "oauth_clients"


def _h(secret: str) -> str:
    return hashlib.sha256((secret or "").encode("utf-8")).hexdigest()


def _famille_max_s() -> float:
    """NOKIDO_OAUTH_FAMILLE_MAX_S (secondes). Absente, illisible ou non positive -> defaut de 7 jours."""
    brut = os.environ.get("NOKIDO_OAUTH_FAMILLE_MAX_S", "").strip()
    try:
        valeur = float(brut) if brut else float(DUREE_FAMILLE_DEFAUT_S)
    except ValueError:
        return float(DUREE_FAMILLE_DEFAUT_S)
    return valeur if valeur > 0 else float(DUREE_FAMILLE_DEFAUT_S)


def _emettre_alerte(sujet: str, gravite: str, detail: str, emetteur: str) -> str:
    """Canal existant : forge_critical_events.alerter_owner, lu par `hub action=alertes`."""
    try:
        from nokido_agent.app import forge_critical_events as ce
    except ImportError:
        from app import forge_critical_events as ce
    return ce.alerter_owner(sujet, gravite, detail, emetteur)


_VERROU_SURFACES = threading.Lock()


def lier_identite_surface(identite: str, nom_client: Optional[str], dossier=None,
                          alerter: Optional[Callable[[str, str, str, str], str]] = None,
                          config_surfaces=None) -> Tuple[bool, str]:
    """S1 + pre-liaison (21/11) : verifie `surface_attendue` (config/oauth_surfaces.json) si posee ; sinon lie
    l'identite OAuth au `clientInfo.name` vu au 1er `initialize` (avec alerte owner « confirmer » si client pre-inscrit).
    Un nom DIFFERENT = refus + alerte owner. SIGNAL de defense en profondeur, JAMAIS un controle d'authentification :
    `clientInfo.name` est declare par le client (falsifiable) ; le controle conforme est DPoP (RFC 9449, lot S2) et la
    rotation avec detection de reutilisation (RFC 9700 §4.14.2). Aucun droit n'est eleve sur sa foi. Hors `OAUTH_` :
    jamais refuse. Ni jeton ni empreinte dans l'alerte, le message ou le fichier (sandbox/oauth_clients)."""
    import logging

    if not str(identite or "").startswith("OAUTH_"):
        return True, "non_applicable"
    cid_pre = _client_preinscrit_de(identite)
    try:
        table_surfaces = _lire_surfaces_attendues(config_surfaces)
    except RuntimeError as e_cfg:
        logging.getLogger("Nokido.OAuthHttp").warning(
            "[oauth-s1] identite=%s refusee : %s", identite, e_cfg)
        return False, "configuration des surfaces OAuth illisible"
    attendue = _surface_attendue_pour(identite, cid_pre, table_surfaces)
    if attendue is not None:
        nom_att = nom_client.strip()[:120] if isinstance(nom_client, str) else ""
        if nom_att and _surface_correspond(nom_att, attendue):
            return True, "surface_attendue"
        logging.getLogger("Nokido.OAuthHttp").warning(
            "[oauth-s1] identite=%s refusee sur surface=%r (attendue=%r)",
            identite, nom_att or "?", attendue)
        try:
            (alerter or _emettre_alerte)(
                "oauth:identite_deux_surfaces:" + identite, "high",
                "identite %s attendue sur surface %r, presentee par %r : acces refuse" % (
                    identite, attendue, nom_att or "?"),
                "forge_oauth_clients",
            )
        except Exception as e_al:  # noqa: BLE001 - l'alerte echoue : le refus tient quand meme
            logging.getLogger(__name__).warning(
                "[oauth] alerte surface inattendue non emise pour %s (%s) : refus maintenu",
                identite, type(e_al).__name__,
            )
        return False, "surface inattendue pour %s (%s) : re-consentement requis" % (identite, nom_att or "?")

    if not isinstance(nom_client, str) or not nom_client.strip():
        return True, "non_applicable"
    nom = nom_client.strip()[:120]
    d = Path(dossier) if dossier is not None else dossier_defaut()
    d.mkdir(parents=True, exist_ok=True)
    p = d / "identites_surfaces.json"
    with _VERROU_SURFACES:
        try:
            liens = json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            liens = {}
        except (OSError, ValueError):
            liens = {}  # illisible : on relie de nouveau (signal, pas controle d'acces) ; l'ecriture atomique le repare
        lie = liens.get(identite)
        if lie is None:
            liens[identite] = {"_client_info": nom}
            tmp = p.with_name("%s.%d.%d.tmp" % (p.name, os.getpid(), threading.get_ident()))
            tmp.write_text(json.dumps(liens, ensure_ascii=False, sort_keys=True), encoding="utf-8")
            os.replace(tmp, p)
            logging.getLogger("Nokido.OAuthHttp").warning(
                "[oauth-s1] identite=%s liee a surface=%r", identite, nom)
            if cid_pre is not None:
                try:
                    (alerter or _emettre_alerte)(
                        "oauth:liaison_initiale:" + identite, "warn",
                        "liaison initiale de %s à %s : confirmer" % (identite, nom),
                        "forge_oauth_clients",
                    )
                except Exception as e_al_init:  # noqa: BLE001 - liaison maintenue, trace journalisee
                    logging.getLogger(__name__).warning(
                        "[oauth] alerte liaison initiale non emise pour %s (%s)",
                        identite, type(e_al_init).__name__,
                    )
            return True, "lie"
    if lie.get("_client_info") == nom:
        return True, "meme_surface"
    logging.getLogger("Nokido.OAuthHttp").warning(
        "[oauth-s1] identite=%s refusee sur surface=%r (deja liee a %r)",
        identite, nom, lie.get("_client_info"))
    # alerteur resolu A L'APPEL (21/11, S1-bis) : un defaut `= _emettre_alerte` figeait la fonction a la definition --
    # remplacer `_emettre_alerte` au module (NR, rechargement a chaud) n'avait alors aucun effet.
    try:
        (alerter or _emettre_alerte)("oauth:identite_deux_surfaces:" + identite, "high",
                "identite %s deja liee a %r, presentee par %r : jeton copie ? re-consentement requis" % (
                    identite, lie.get("_client_info"), nom), "forge_oauth_clients")
    except Exception as e_al:  # noqa: BLE001 - l'alerte echoue : le refus tient quand meme, mais se journalise
        logging.getLogger(__name__).warning("[oauth] alerte deux surfaces non emise pour %s (%s) : refus maintenu",
                                            identite, type(e_al).__name__)
    return False, "identité déjà liée à %s : jeton copié ? re-consentement requis" % lie.get("_client_info")


class AutoriteClientsHub:
    def __init__(self, dossier, signataire, ressource: str, emetteur: str,
                 horloge: Callable[[], float] = time.time, ressources_annexes: Optional[Dict[str, Any]] = None,
                 use_dpop_nonce: bool = False):
        self._d = Path(dossier)
        self._d.mkdir(parents=True, exist_ok=True)
        self._sig = signataire
        self._res = ressource
        # Lot P1 (3/11) : ressources servies par d'AUTRES serveurs (pont des pairs) -> {url: portees}. Le hub ne
        # verifie jamais leurs jetons pour lui-meme (verifier_acces sans `ressource` = audience du hub seule).
        self._ressources = {ressource: {_R.PORTEE_HUB}}
        self._ressources.update({str(r): set(p) for r, p in (ressources_annexes or {}).items()})
        self._iss = emetteur.rstrip("/")
        self._t = horloge
        self._verrou = threading.Lock()
        self.use_dpop_nonce = bool(use_dpop_nonce)
        self._nonce_secret = secrets.token_bytes(32)
        # pre-inscrits : la DECLARATION gagne toujours -- une entree disque au meme identifiant ne peut ni elargir ses
        # redirections ni la remplacer. Jamais recopies sur disque (voir _ecrire_clients).
        self._preinscrits = clients_preinscrits()
        self._clients: Dict[str, Dict[str, Any]] = {
            k: v for k, v in self._lire("clients.json", {}).items() if k not in self._preinscrits}
        self._clients.update(self._preinscrits)
        self._clients_mtime_ns: Optional[int] = self._mtime_clients()
        self._renouv: Dict[str, Dict[str, Any]] = self._lire("renouvellements.json", {})
        self._renouv_utilises: Dict[str, str] = self._lire("renouvellements_utilises.json", {})
        self._familles_revoquees = set(self._lire("familles_revoquees.json", []))
        # famille -> instant de naissance (consentement). Absente = famille heritee, datee a sa premiere vue.
        self._familles_nees: Dict[str, float] = {k: float(v) for k, v in self._lire("familles_nees.json", {}).items()}
        self._famille_max_s = _famille_max_s()
        self._jti_revoques: Dict[str, float] = self._lire("jti_revoques.json", {})
        self._emissions: Dict[str, float] = {
            str(k): float(v) for k, v in self._lire("emissions_clients.json", {}).items()
        }
        self._revocations_clients: Dict[str, Dict[str, Any]] = self._lire("revocations_clients.json", {})
        for cid, rev in self._revocations_clients.items():
            if cid in self._clients and isinstance(rev, dict):
                self._clients[cid] = dict(self._clients[cid], **rev)
        self._demandes: Dict[str, Dict[str, Any]] = {}
        self._codes: Dict[str, Dict[str, Any]] = {}
        # RFC 7592 : empreinte sha256 du registration_access_token par client DCR, jamais le RAT en clair (lot C).
        self._rats: Dict[str, str] = dict(self._lire("rats_rfc7592.json", {}) or {})

    def _mtime_clients(self) -> Optional[int]:
        try:
            return (self._d / "clients.json").stat().st_mtime_ns
        except OSError:
            return None

    def _synchroniser_exiger_dpop(self) -> None:
        """Relit `exiger_dpop` depuis clients.json si l'owner a modifie le fichier sur disque."""
        mtime = self._mtime_clients()
        if mtime is None or mtime == self._clients_mtime_ns:
            return
        try:
            disque = json.loads((self._d / "clients.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(disque, dict):
            for cid, meta in disque.items():
                if not isinstance(meta, dict):
                    continue
                if cid in self._clients:
                    if "exiger_dpop" in meta:
                        self._clients[cid]["exiger_dpop"] = bool(meta["exiger_dpop"])
                elif cid not in self._preinscrits:
                    self._clients[cid] = dict(meta)
        self._clients_mtime_ns = mtime

    def _client_exige_dpop(self, client_id: str) -> bool:
        with self._verrou:
            self._synchroniser_exiger_dpop()
            return bool((self._clients.get(client_id) or {}).get("exiger_dpop"))

    def generer_nonce(self) -> str:
        """Nonce DPoP serveur sans etat (RFC 9449 §8), signe HMAC et borne dans le temps."""
        ts = int(self._t())
        alea = secrets.token_urlsafe(8)
        msg = "%d.%s" % (ts, alea)
        mac = hmac.new(self._nonce_secret, msg.encode("ascii"), hashlib.sha256).digest()[:16]
        return "%s.%s" % (msg, _R.forge_dpop.b64u(mac))

    def verifier_nonce(self, nonce: Optional[str]) -> bool:
        if not isinstance(nonce, str) or nonce.count(".") != 2:
            return False
        ts_s, alea, mac_s = nonce.split(".")
        try:
            ts = int(ts_s)
        except ValueError:
            return False
        if abs(self._t() - ts) > _R.forge_dpop._FENETRE_IAT_S:
            return False
        msg = "%s.%s" % (ts_s, alea)
        attendu = _R.forge_dpop.b64u(
            hmac.new(self._nonce_secret, msg.encode("ascii"), hashlib.sha256).digest()[:16]
        )
        return hmac.compare_digest(mac_s, attendu)

    # ── persistance (ecriture atomique) ──────────────────────────────────────────────────────────────────────
    def _lire(self, nom: str, defaut):
        p = self._d / nom
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return defaut
        except (OSError, ValueError) as exc:
            # ILLISIBLE n'est pas VIDE : on refuse de repartir d'un etat vide qui rouvrirait des acces revoques
            raise RuntimeError("etat OAuth illisible (%s : %s)" % (nom, type(exc).__name__)) from exc

    def _ecrire(self, nom: str, valeur) -> None:
        p = self._d / nom
        tmp = p.with_name("%s.%d.tmp" % (nom, os.getpid()))
        tmp.write_text(json.dumps(valeur, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)

    def _ecrire_clients(self) -> None:
        """Seuls les clients INSCRITS vont sur disque : une declaration du code n'est jamais recopiee (elle redeviendrait
        une donnee modifiable)."""
        self._ecrire("clients.json", {k: v for k, v in self._clients.items() if k not in self._preinscrits})
        self._clients_mtime_ns = self._mtime_clients()

    def _persister(self) -> None:
        self._ecrire("renouvellements.json", self._renouv)
        self._ecrire("renouvellements_utilises.json", self._renouv_utilises)
        self._ecrire("familles_revoquees.json", sorted(self._familles_revoquees))
        self._ecrire("familles_nees.json", self._familles_nees)
        self._ecrire("jti_revoques.json", self._jti_revoques)
        self._ecrire("emissions_clients.json", self._emissions)
        self._ecrire("revocations_clients.json", self._revocations_clients)

    def _auditer(self, qui: str, quoi: str, client_id: str, avant: Any, apres: Any,
                 accord_tray: str = "direct") -> None:
        """Une ligne JSON par ecriture d'administration, sans aucune valeur secrete (IDN-PAGE-008)."""
        entree = {
            "ts": int(self._t()),
            "qui": str(qui or "owner")[:80],
            "quoi": str(quoi)[:60],
            "client_id": str(client_id)[:120],
            "avant": avant,
            "apres": apres,
            "accord_tray": str(accord_tray or "direct")[:120],
        }
        p = self._d / "oauth_clients_audit.log"
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entree, ensure_ascii=False, sort_keys=True) + "\n")

    def _resumer_pour_audit(self, client_id: str) -> Optional[Dict[str, Any]]:
        rec = self._clients.get(client_id)
        if not isinstance(rec, dict):
            return None
        return {
            "statut": rec.get("statut") or ("actif" if rec.get("client_id_issued_at") is not None else "INCONNU"),
            "origine": self._origine_de(client_id, rec),
            "scope": rec.get("scope"),
            "expire_le": rec.get("expire_le"),
            "ring": (rec.get("perimetre") or {}).get("ring") if isinstance(rec.get("perimetre"), dict) else None,
        }

    def _origine_de(self, client_id: str, rec: Dict[str, Any]) -> str:
        if client_id in self._preinscrits or rec.get("preinscrit"):
            return "code"
        orig = rec.get("origine")
        if orig in ("code", "dcr", "owner_page"):
            return orig
        return "dcr"

    def _revoquer_jetons_client(self, client_id: str) -> Tuple[int, int]:
        """Coupe toutes les familles, codes, renouvellements et demandes en attente d'un client."""
        familles = {r["famille"] for r in self._renouv.values() if r.get("client_id") == client_id}
        familles |= {r["famille"] for r in self._codes.values()
                     if r.get("client_id") == client_id and r.get("famille")}
        retires = [h for h, r in self._renouv.items() if r.get("client_id") == client_id]
        for h in retires:
            del self._renouv[h]
        self._familles_revoquees |= familles
        for h in [h for h, r in self._codes.items() if r.get("client_id") == client_id]:
            del self._codes[h]
        for i in [i for i, d in self._demandes.items() if d.get("client_id") == client_id]:
            del self._demandes[i]
        return len(familles), len(retires)

    def _controler_etat_client(self, client_id: str) -> str:
        """Controle paresseux d'etat et d'expiration (IDN-PAGE-007, sans tache planifiee).
        Appeler sous self._verrou ou en lecture coherente."""
        rec = self._clients.get(client_id)
        if not isinstance(rec, dict):
            return "INCONNU"
        if rec.get("statut") == "revoque" or client_id in self._revocations_clients:
            return "revoque"
        exp = rec.get("expire_le")
        if exp is not None:
            try:
                if self._t() >= float(exp):
                    if rec.get("statut") != "expire":
                        avant = self._resumer_pour_audit(client_id)
                        rec["statut"] = "expire"
                        rec["expire_a"] = int(self._t())
                        self._revoquer_jetons_client(client_id)
                        self._ecrire_clients()
                        self._persister()
                        self._auditer("systeme:expiration", "expirer_client", client_id,
                                      avant, self._resumer_pour_audit(client_id), accord_tray="horloge")
                    return "expire"
            except (TypeError, ValueError):
                return "INCONNU"
        st = rec.get("statut")
        if st in ("actif", "revoque", "expire"):
            return st
        if client_id in self._preinscrits or rec.get("client_id_issued_at") is not None:
            return "actif"
        return "INCONNU"

    # ── inscription (RFC 7591) ───────────────────────────────────────────────────────────────────────────────
    def inscrire(self, meta: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        client, err = _R.valider_inscription(meta)
        if err:
            return None, err
        client.setdefault("origine", "dcr")
        client.setdefault("statut", "actif")
        with self._verrou:
            self._clients[client["client_id"]] = client
            self._ecrire_clients()
            rat = self._emettre_rat(client["client_id"])
        # RFC 7591 §3.2.1 / RFC 7592 §3 : le RAT n'est rendu qu'ici et a chaque rotation, jamais stocke en clair.
        return dict(client, registration_access_token=rat,
                    registration_client_uri=self._uri_inscription(client["client_id"])), None

    def inscrire_owner_page(
        self,
        meta: Dict[str, Any],
        perimetre: Optional[Dict[str, Any]] = None,
        auteur: str = "owner",
        accord_tray: str = "direct",
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Inscription locale d'origine `owner_page` : gabarit IDN-NOM-001/002 + RFC 7591 + perimetre (IDN-PAGE-003/004)."""
        if not isinstance(meta, dict):
            return None, "invalid_client_metadata"
        cid = meta.get("client_id")
        if not client_id_conforme(cid):
            return None, "invalid_client_id"
        if cid in self._preinscrits:
            return None, "client_id_reserve"
        valide, err = _R.valider_inscription(meta)
        if err or valide is None:
            return None, err
        per_norm, err_p = valider_perimetre(perimetre if perimetre is not None else {})
        if err_p or per_norm is None:
            return None, err_p
        res_cible = meta.get("resource")
        if res_cible is not None and res_cible not in self._ressources:
            return None, "invalid_target"
        scope_per = perimetre_vers_scope(per_norm)
        scope_dem = meta.get("scope")
        if scope_dem is not None:
            if not isinstance(scope_dem, str) or not scope_dem.strip():
                return None, "invalid_scope"
            if not set(scope_dem.split()) <= set(scope_per.split()):
                return None, "invalid_scope"
            scope_final = " ".join(sorted(set(scope_dem.split())))
        else:
            scope_final = scope_per
        maintenant = int(self._t())
        valide.update({
            "client_id": cid,
            "client_id_issued_at": maintenant,
            "origine": "owner_page",
            "statut": "actif",
            "perimetre": per_norm,
            "scope": scope_final,
            "expire_le": per_norm.get("expire_le"),
            "cree_par": str(auteur or "owner"),
            "accord_tray": str(accord_tray or "direct"),
        })
        if res_cible is not None:
            valide["resource"] = res_cible
        with self._verrou:
            if cid in self._clients:
                return None, "client_id_deja_inscrit"
            self._clients[cid] = valide
            self._ecrire_clients()
            self._auditer(auteur, "inscrire_owner_page", cid, None,
                          self._resumer_pour_audit(cid), accord_tray=accord_tray)
        return dict(valide), None

    def modifier_perimetre(
        self,
        client_id: str,
        perimetre: Dict[str, Any],
        auteur: str = "owner",
        accord_tray: str = "direct",
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Met a jour le perimetre {ring, outils, write_paths, expire_le} d'un client inscrit (RFC 7592 / IDN-PAGE-004)."""
        if client_id in self._preinscrits:
            return None, "client_preinscrit_immuable"
        per_norm, err_p = valider_perimetre(perimetre)
        if err_p or per_norm is None:
            return None, err_p
        with self._verrou:
            if client_id not in self._clients:
                return None, "client_inconnu"
            etat = self._controler_etat_client(client_id)
            if etat in ("revoque", "expire"):
                return None, "client_%s" % etat
            avant = self._resumer_pour_audit(client_id)
            rec = dict(self._clients[client_id])
            rec["perimetre"] = per_norm
            rec["scope"] = perimetre_vers_scope(per_norm)
            rec["expire_le"] = per_norm.get("expire_le")
            rec["modifie_le"] = int(self._t())
            rec["modifie_par"] = str(auteur or "owner")
            rec["accord_tray"] = str(accord_tray or "direct")
            self._clients[client_id] = rec
            self._ecrire_clients()
            self._controler_etat_client(client_id)
            self._invalider_rat(client_id)  # IDN-RAT-005 : une modification owner invalide le RAT
            self._auditer(auteur, "modifier_perimetre", client_id, avant,
                          self._resumer_pour_audit(client_id), accord_tray=accord_tray)
        return dict(self._clients[client_id]), None

    def client(self, client_id: str, inclure_revoques: bool = False) -> Optional[Dict[str, Any]]:
        rec = self._clients.get(client_id)
        if rec is None:
            return None
        if not inclure_revoques and (rec.get("statut") == "revoque" or client_id in self._revocations_clients):
            return None
        return rec

    def outils_autorises(self, client_id: str) -> Optional[frozenset]:
        """Retourne l'ensemble des outils autorises pour ce client, ou None s'il n'a pas de restriction d'outils."""
        rec = self._clients.get(client_id)
        if not isinstance(rec, dict):
            return None
        per = rec.get("perimetre")
        if isinstance(per, dict) and per.get("outils") is not None:
            return frozenset(per["outils"])
        return None

    def scopes_supportes(self) -> List[str]:
        """Union des portees supportees par les clients actifs (RFC 8414 / RFC 9728)."""
        portees = {_R.PORTEE_HUB}
        for cid, rec in self._clients.items():
            if not isinstance(rec, dict) or rec.get("statut") == "revoque" or cid in self._revocations_clients:
                continue
            sc = str(rec.get("scope") or "").strip()
            if sc:
                portees.update(sc.split())
        return sorted(portees)

    def lister_clients(self) -> List[Dict[str, Any]]:
        """Liste publique des clients (origine code|dcr|owner_page, etat actif|revoque|expire|INCONNU,
        derniere emission de jeton ou INCONNU) -- JAMAIS aucun secret ni empreinte (IDN-PAGE-006)."""
        sortie: List[Dict[str, Any]] = []
        with self._verrou:
            cids = sorted(self._clients.keys())
            for cid in cids:
                etat = self._controler_etat_client(cid)
                rec = self._clients[cid]
                if not isinstance(rec, dict):
                    continue
                origine = self._origine_de(cid, rec)
                rev = self._revocations_clients.get(cid) if cid in self._revocations_clients else rec
                derniere = self._emissions[cid] if cid in self._emissions else "INCONNU"
                per = rec.get("perimetre") if isinstance(rec.get("perimetre"), dict) else None
                sortie.append({
                    "client_id": cid,
                    "client_name": str(rec.get("client_name") or ""),
                    "origine": origine,
                    "etat": etat,
                    "derniere_emission": derniere,
                    "redirect_uris": list(rec.get("redirect_uris") or []),
                    "grant_types": list(rec.get("grant_types") or []),
                    "response_types": list(rec.get("response_types") or []),
                    "token_endpoint_auth_method": str(rec.get("token_endpoint_auth_method") or "none"),
                    "scope": str(rec.get("scope") or _R.PORTEE_HUB),
                    "client_id_issued_at": rec.get("client_id_issued_at"),
                    "perimetre": dict(per) if per is not None else None,
                    "expire_le": rec.get("expire_le"),
                    "revoque_le": (rev or {}).get("revoque_le"),
                    "revoque_par": (rev or {}).get("revoque_par"),
                })
        return sortie

    # ── autorisation + consentement ──────────────────────────────────────────────────────────────────────────
    def _redirection(self, uri: str, params: Dict[str, Any]) -> str:
        q = {k: v for k, v in params.items() if v is not None}
        q["iss"] = self._iss                                   # RFC 9207 §2
        return uri + ("&" if "?" in uri else "?") + urlencode(q)

    def _journaliser_autorisation(self, params: Dict[str, Any], err: Optional[str]) -> None:
        """Une ligne par demande (observation seule). Jamais code_challenge, state (longueur seulement), code, jeton."""
        import logging

        def _c(k: str, n: int = 200) -> str:
            v = params.get(k)
            return str(v)[:n].replace("\n", " ").replace("\r", " ") if v is not None else "-"

        cid = _c("client_id", 200)
        cli = self._clients.get(cid) if isinstance(params.get("client_id"), str) else None
        nom = str((cli or {}).get("client_name") or cid[:12])[:60]
        msg = "[oauth-authorize] client=%s redirect=%s resource=%s scope=%s state_len=%d resultat=%s" % (
            nom, _c("redirect_uri"), _c("resource"), _c("scope"), len(str(params.get("state") or "")),
            ("refus:%s" % err) if err else "DEMANDE_OUVERTE")
        logging.getLogger("Nokido.OAuthHttp").log(logging.WARNING if err else logging.INFO, "%s", msg)

    @staticmethod
    def _valider_pkce_requete(params: Dict[str, Any]) -> Optional[str]:
        """RFC 8252 §8.1 + RFC 7636 §4.2-4.3 + RFC 9700 §2.1 : PKCE S256 obligatoire pour les clients publics."""
        challenge = params.get("code_challenge")
        method = params.get("code_challenge_method")
        if not isinstance(challenge, str) or method != "S256":
            return "invalid_request"
        if not re.fullmatch(r"[A-Za-z0-9\-._~]{43,128}", challenge):
            return "invalid_request"
        return None

    def demander_autorisation(self, params: Dict[str, Any]):
        """-> (id_demande, None, True, None) ou (None, code, peut_rediriger, url_d_erreur_ou_None)."""
        cid = params.get("client_id") or ""
        if cid in self._clients:
            with self._verrou:
                etat = self._controler_etat_client(cid)
            if etat in ("revoque", "expire"):
                self._journaliser_autorisation(params, "unauthorized_client")
                return None, "unauthorized_client", False, None
        demande, err, peut = _R.valider_autorisation(params, self._clients, self._ressources)
        if not err:
            err_pkce = self._valider_pkce_requete(params)
            if err_pkce:
                demande, err, peut = None, err_pkce, True
        self._journaliser_autorisation(params, err)
        if err:
            url = self._redirection(params["redirect_uri"], {"error": err, "state": params.get("state")}) \
                if peut else None
            return None, err, peut, url
        demande["code_challenge_method"] = "S256"
        ident = secrets.token_urlsafe(16)
        demande.update(etat="en_attente_consentement", cree=self._t())
        with self._verrou:
            self._demandes[ident] = demande
        return ident, None, True, None

    def demande(self, ident: str) -> Optional[Dict[str, Any]]:
        return self._demandes.get(ident)

    def _prendre_demande(self, ident: str) -> Dict[str, Any]:
        with self._verrou:
            d = self._demandes.pop(ident, None)
        if d is None or self._t() - d["cree"] > DUREE_DEMANDE_S:
            raise ValueError("demande d'autorisation inconnue ou expiree")
        return d

    def accorder(self, ident: str, identite: str, ring: int) -> str:
        """Consentement owner ACCORDE : code a usage unique (300 s) lie au client, a la redirection, au PKCE."""
        d = self._prendre_demande(ident)
        code = secrets.token_urlsafe(32)
        with self._verrou:
            self._codes[_h(code)] = dict(d, identite=identite, ring=int(ring), exp=self._t() + DUREE_CODE_S,
                                         utilise=False, famille=None)
        return self._redirection(d["redirect_uri"], {"code": code, "state": d.get("state")})

    def refuser(self, ident: str) -> str:
        d = self._prendre_demande(ident)
        return self._redirection(d["redirect_uri"], {"error": "access_denied", "state": d.get("state")})

    # ── point de jeton (RFC 6749 §3.2) ───────────────────────────────────────────────────────────────────────
    @staticmethod
    def _err(code: str, desc: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
        corps = {"error": code}
        if desc:
            corps["error_description"] = desc
        return 400, corps

    def jeton(self, form: Dict[str, Any], dpop_preuve: Optional[str] = None,
              methode: Optional[str] = None, url: Optional[str] = None) -> Tuple[int, Dict[str, Any]]:
        statut, corps, _entetes = self.jeton_reponse(form, dpop_preuve=dpop_preuve, methode=methode, url=url)
        return statut, corps

    def jeton_reponse(self, form: Dict[str, Any], dpop_preuve: Optional[str] = None,
                      methode: Optional[str] = None, url: Optional[str] = None) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        flot = form.get("grant_type")
        if flot == "authorization_code":
            return self._par_code(form, dpop_preuve=dpop_preuve, methode=methode, url=url)
        if flot == "refresh_token":
            return self._par_renouvellement(form, dpop_preuve=dpop_preuve, methode=methode, url=url)
        st, corps = self._err("unsupported_grant_type")
        return st, corps, {}

    def _verifier_dpop_jeton(
        self, dpop_preuve: str, methode: Optional[str], url: Optional[str],
        jkt_attendu: Optional[str] = None,
    ) -> Tuple[Optional[str], Optional[Tuple[int, Dict[str, Any], Dict[str, str]]]]:
        etat, raison, jwk_pub = _R.verifier_preuve_dpop(
            dpop_preuve,
            methode or "POST",
            url or (self._iss + "/oauth/token"),
            jeton_acces=None,
            jkt_attendu=jkt_attendu,
            nonce_valide=(self.verifier_nonce if self.use_dpop_nonce else None),
            now=self._t(),
        )
        if etat == "LIEE":
            return _R.forge_dpop.thumbprint(jwk_pub), None
        if raison == "use_dpop_nonce":
            return None, (400, {"error": "use_dpop_nonce", "error_description": "nonce DPoP requis ou expire"},
                          {"DPoP-Nonce": self.generer_nonce()})
        if jkt_attendu is not None and "cnf.jkt" in raison:
            return None, (400, {"error": "invalid_grant",
                                "error_description": "cle DPoP ne correspond pas au refresh_token"}, {})
        return None, (400, {"error": "invalid_dpop_proof", "error_description": raison}, {})

    def _par_code(self, f: Dict[str, Any], dpop_preuve: Optional[str] = None,
                  methode: Optional[str] = None, url: Optional[str] = None) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        if not all(f.get(k) for k in ("code", "redirect_uri", "client_id", "code_verifier")):
            st, corps = self._err("invalid_request", "code, redirect_uri, client_id et code_verifier sont requis")
            return st, corps, {}
        with self._verrou:
            self._synchroniser_exiger_dpop()
            rec = self._codes.get(_h(f["code"]))
            if rec is None:
                st, corps = self._err("invalid_grant")
                return st, corps, {}
            if rec["utilise"]:
                # RFC 6749 §4.1.2 : un code rejoue revoque les jetons emis a partir de lui
                if rec.get("famille"):
                    self._familles_revoquees.add(rec["famille"])
                    self._persister()
                st, corps = self._err("invalid_grant", "code deja utilise")
                return st, corps, {}
            if self._t() > rec["exp"]:
                st, corps = self._err("invalid_grant", "code expire")
                return st, corps, {}
            if f["client_id"] != rec["client_id"] or f["redirect_uri"] != rec["redirect_uri"]:
                st, corps = self._err("invalid_grant")
                return st, corps, {}
            if not rec.get("code_challenge") or rec.get("code_challenge_method", "S256") != "S256":
                st, corps = self._err("invalid_request", "PKCE S256 requis pour les clients publics")
                return st, corps, {}
            if not _R.verifier_pkce(f["code_verifier"], rec["code_challenge"]):
                st, corps = self._err("invalid_grant", "verifier PKCE invalide")
                return st, corps, {}
            if f.get("resource", rec["resource"]) != rec["resource"]:
                st, corps = self._err("invalid_target")
                return st, corps, {}
            etat_cli = self._controler_etat_client(rec["client_id"])
            if etat_cli in ("revoque", "expire"):
                st, corps = self._err("invalid_grant", "client %s" % etat_cli)
                return st, corps, {}
            if f.get("scope"):
                demandees = set(str(f["scope"]).split())
                if not demandees or not demandees <= set(rec["scope"].split()):
                    st, corps = self._err("invalid_scope")
                    return st, corps, {}
                rec = dict(rec, scope=" ".join(sorted(demandees)))
            exige = bool((self._clients.get(rec["client_id"]) or {}).get("exiger_dpop"))
            jkt: Optional[str] = None
            if dpop_preuve is not None:
                jkt, err_dpop = self._verifier_dpop_jeton(dpop_preuve, methode, url)
                if err_dpop is not None:
                    return err_dpop
            elif exige:
                return 400, {"error": "invalid_dpop_proof",
                             "error_description": "preuve DPoP exigee pour ce client"}, {}
            rec["utilise"] = True
            rec["famille"] = secrets.token_urlsafe(9)
            self._familles_nees[rec["famille"]] = self._t()                # naissance = consentement (S3)
            corps = self._emettre(rec, rec["famille"], jkt=jkt)
            entetes = {"DPoP-Nonce": self.generer_nonce()} if (jkt and self.use_dpop_nonce) else {}
            return 200, corps, entetes

    def _emettre(self, rec: Dict[str, Any], famille: str, jkt: Optional[str] = None) -> Dict[str, Any]:
        """Jeton d'acces JWS ES256 (RFC 9068) + renouvellement tournant (empreinte seule sur disque)."""
        maintenant = int(self._t())
        charge: Dict[str, Any] = {
            "iss": self._iss, "sub": rec["identite"], "aud": rec["resource"], "client_id": rec["client_id"],
            "scope": rec["scope"], "ring": rec["ring"], "iat": maintenant, "exp": maintenant + DUREE_ACCES_S,
            "jti": secrets.token_urlsafe(12), "fam": famille,
        }
        if jkt:
            charge["cnf"] = {"jkt": jkt}
        acces = _S.emettre_jws(charge, self._sig)
        suite = secrets.token_urlsafe(32)
        renouv_rec: Dict[str, Any] = {
            "client_id": rec["client_id"], "identite": rec["identite"], "ring": rec["ring"],
            "scope": rec["scope"], "resource": rec["resource"], "famille": famille,
            "exp": maintenant + DUREE_RENOUVELLEMENT_S,
        }
        # RFC 9449 §5 : pour un client public, le refresh token est lie a la meme cle DPoP
        if jkt and (self._clients.get(rec["client_id"]) or {}).get("token_endpoint_auth_method", "none") == "none":
            renouv_rec["dpop_jkt"] = jkt
        self._renouv[_h(suite)] = renouv_rec
        self._emissions[rec["client_id"]] = maintenant
        self._persister()
        return {"access_token": acces, "token_type": "DPoP" if jkt else "Bearer", "expires_in": DUREE_ACCES_S,
                "refresh_token": suite, "scope": rec["scope"]}

    def _signaler_revocation(self, client_id: str) -> None:
        """Alerte a la chute d'une famille : le nom du client, jamais un jeton ni une empreinte. 6/11 : AGY a tourne
        3 h 35 sans le hub sans que rien ne le dise. Une panne de l'alerte ne casse jamais l'OAuth. Seul le vrai magasin
        alerte : le 6/11 a 15:19, les NR ont envoye a l'owner une revocation du client de fixture « VS Code »."""
        if Path(self._d).resolve() != Path(dossier_defaut()).resolve():
            return
        nom = str((self._clients.get(client_id) or {}).get("client_name") or "client inconnu")[:80]
        try:
            _emettre_alerte("oauth:famille_revoquee:" + nom, "high",
                            "famille OAuth revoquee (renouvellement rejoue) pour le client %s : "
                            "il perd le hub jusqu'a sa reautorisation" % nom, "forge_oauth_clients")
        except Exception as exc:  # noqa: BLE001 - muet-ok : dit sur stderr, l'OAuth doit repondre
            print("[oauth] alerte de revocation non emise : %s" % type(exc).__name__, file=sys.stderr)

    def _par_renouvellement(self, f: Dict[str, Any], dpop_preuve: Optional[str] = None,
                            methode: Optional[str] = None, url: Optional[str] = None) -> Tuple[int, Dict[str, Any], Dict[str, str]]:
        if not f.get("refresh_token") or not f.get("client_id"):
            st, corps = self._err("invalid_request", "refresh_token et client_id sont requis")
            return st, corps, {}
        h = _h(f["refresh_token"])
        with self._verrou:
            self._synchroniser_exiger_dpop()
            rec = self._renouv.get(h)
            if rec is None:
                famille = self._renouv_utilises.get(h)
                if famille:
                    # OAuth 2.1 §4.3.1 : un renouvellement deja tourne qui resurgit = fuite ; toute la famille tombe
                    self._familles_revoquees.add(famille)
                    self._persister()
                    self._signaler_revocation(f["client_id"])
                st, corps = self._err("invalid_grant")
                return st, corps, {}
            if rec["famille"] in self._familles_revoquees or self._t() > rec["exp"] \
                    or f["client_id"] != rec["client_id"]:
                st, corps = self._err("invalid_grant")
                return st, corps, {}
            etat_cli = self._controler_etat_client(rec["client_id"])
            if etat_cli in ("revoque", "expire"):
                st, corps = self._err("invalid_grant", "client %s" % etat_cli)
                return st, corps, {}
            # 21/11 (RFC 9700 §4.14.2) : duree ABSOLUE de la famille depuis son consentement. Famille heritee sans
            # date : datee a sa premiere vue (jamais illimitee, jamais revoquee en masse ici).
            # S2 x S3 : verifiee AVANT la preuve DPoP du refresh lie -- une famille expiree tombe meme avec une
            # preuve valide ; une famille valide exige ensuite la preuve de la cle liee (les deux refus = invalid_grant).
            nee = self._familles_nees.get(rec["famille"])
            if nee is None:
                nee = self._familles_nees[rec["famille"]] = self._t()
                self._persister()
            age = self._t() - nee
            if age > self._famille_max_s:
                self._familles_revoquees.add(rec["famille"])
                self._persister()
                logging.getLogger("Nokido.OAuthHttp").warning(
                    "[oauth-famille] expiree (duree absolue depassee) client=%s identite=%s age_s=%d : "
                    "re-autorisation requise", f["client_id"][:60], str(rec.get("identite"))[:80], int(age))
                st, corps = self._err("invalid_grant", "consentement expire : re-autorisation requise")
                return st, corps, {}
            demandees = set((f.get("scope") or rec["scope"]).split())
            cli_courant = self._clients.get(rec["client_id"]) or {}
            scope_cli = str(cli_courant.get("scope") or "").strip()
            if not demandees <= set(rec["scope"].split()) or (scope_cli and not demandees <= set(scope_cli.split())):
                st, corps = self._err("invalid_scope")
                return st, corps, {}
            bound_jkt = rec.get("dpop_jkt")
            exige = bool((self._clients.get(rec["client_id"]) or {}).get("exiger_dpop"))
            jkt: Optional[str] = None
            if bound_jkt:
                if dpop_preuve is None:
                    st, corps = self._err("invalid_grant", "preuve DPoP requise pour ce refresh_token lie")
                    return st, corps, {}
                jkt, err_dpop = self._verifier_dpop_jeton(dpop_preuve, methode, url, jkt_attendu=bound_jkt)
                if err_dpop is not None:
                    return err_dpop
            elif dpop_preuve is not None:
                jkt, err_dpop = self._verifier_dpop_jeton(dpop_preuve, methode, url)
                if err_dpop is not None:
                    return err_dpop
            elif exige:
                return 400, {"error": "invalid_dpop_proof",
                             "error_description": "preuve DPoP exigee pour ce client"}, {}
            del self._renouv[h]
            self._renouv_utilises[h] = rec["famille"]
            corps = self._emettre(dict(rec, scope=" ".join(sorted(demandees))), rec["famille"], jkt=jkt)
            entetes = {"DPoP-Nonce": self.generer_nonce()} if (jkt and self.use_dpop_nonce) else {}
            return 200, corps, entetes

    # ── revocation (RFC 7009) et verification (E5) ───────────────────────────────────────────────────────────
    def revoquer(self, f: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        jeton = f.get("token")
        if not jeton:
            return self._err("invalid_request", "token requis")
        with self._verrou:
            rec = self._renouv.get(_h(jeton))
            if rec is not None:
                if rec["client_id"] == f.get("client_id"):
                    # RFC 7009 §2.1 : revoquer le renouvellement invalide aussi les acces du meme octroi
                    self._familles_revoquees.add(rec["famille"])
                    self._renouv.pop(_h(jeton), None)
                    self._persister()
                return 200, {}
            charge, _motif = _S.verifier_jws(jeton, self._cles())
            if charge and charge.get("client_id") == f.get("client_id") and charge.get("jti"):
                self._jti_revoques[charge["jti"]] = charge.get("exp", 0)
                self._persister()
        return 200, {}                                   # §2.2 : jeton inconnu ou invalide -> 200 aussi

    def revoquer_client(
        self,
        client_id: str,
        auteur: str = "owner",
        motif: str = "",
        accord_tray: str = "direct",
    ) -> Dict[str, Any]:
        """3/11 (owner « fais revoquer_client ») + IDN-PAGE-005 (13/12) : coupe un CLIENT entier -- toutes ses
        familles de jetons revoquees, renouvellements et codes purges. L'inscription est CONSERVEE avec
        `statut="revoque"`, date et auteur (jamais supprimee du registre ; `client(cid)` sans `inclure_revoques`
        rend None pour compatibilite RFC/NR). NR : tests/nr/test_oauth_revoquer_client_nr.py,
        tests/nr/test_page_clients_oauth_nr.py.
        """
        with self._verrou:
            if client_id not in self._clients:
                return {"ok": False, "raison": "client inconnu : %s" % str(client_id)[:40]}
            avant = self._resumer_pour_audit(client_id)
            nb_fam, nb_ren = self._revoquer_jetons_client(client_id)
            rev_meta = {
                "statut": "revoque",
                "revoque_le": int(self._t()),
                "revoque_par": str(auteur or "owner")[:80],
                "motif_revocation": str(motif or "")[:200],
                "accord_tray": str(accord_tray or "direct")[:120],
            }
            self._clients[client_id] = dict(self._clients[client_id], **rev_meta)
            if client_id in self._preinscrits:
                self._revocations_clients[client_id] = rev_meta
            self._ecrire_clients()
            self._persister()
            self._invalider_rat(client_id)  # IDN-RAT-005 : une revocation invalide le RAT
            self._auditer(auteur, "revoquer_client", client_id, avant,
                          self._resumer_pour_audit(client_id), accord_tray=accord_tray)
        return {"ok": True, "client_id": client_id, "familles_revoquees": nb_fam,
                "renouvellements_retires": nb_ren, "inscription_retiree": True, "conserve": True}

    def revoquer_lot(
        self,
        client_ids: Iterable[str],
        auteur: str = "owner",
        motif: str = "",
        accord_tray: str = "direct",
    ) -> Dict[str, Any]:
        """Revocation CONSERVEE par lot de N clients (IDN-PAGE-005 : N revoques, 0 supprime)."""
        cibles = [str(c) for c in (client_ids or []) if isinstance(c, str) and c.strip()]
        revoques: List[str] = []
        deja: List[str] = []
        inconnus: List[str] = []
        fam_total = 0
        ren_total = 0
        with self._verrou:
            avant_lot: Dict[str, Any] = {}
            apres_lot: Dict[str, Any] = {}
            maintenant = int(self._t())
            for cid in dict.fromkeys(cibles):
                if cid not in self._clients:
                    inconnus.append(cid)
                    continue
                if self._clients[cid].get("statut") == "revoque" or cid in self._revocations_clients:
                    deja.append(cid)
                    continue
                avant_lot[cid] = self._resumer_pour_audit(cid)
                nb_fam, nb_ren = self._revoquer_jetons_client(cid)
                fam_total += nb_fam
                ren_total += nb_ren
                rev_meta = {
                    "statut": "revoque",
                    "revoque_le": maintenant,
                    "revoque_par": str(auteur or "owner")[:80],
                    "motif_revocation": str(motif or "")[:200],
                    "accord_tray": str(accord_tray or "direct")[:120],
                }
                self._clients[cid] = dict(self._clients[cid], **rev_meta)
                if cid in self._preinscrits:
                    self._revocations_clients[cid] = rev_meta
                revoques.append(cid)
                apres_lot[cid] = self._resumer_pour_audit(cid)
            if revoques:
                self._ecrire_clients()
                self._persister()
                self._auditer(auteur, "revoquer_lot", ",".join(revoques)[:120],
                              {"nombre": len(revoques), "etats": avant_lot},
                              {"nombre": len(revoques), "etats": apres_lot},
                              accord_tray=accord_tray)
        return {
            "ok": True,
            "revoques": revoques,
            "deja_revoques": deja,
            "inconnus": inconnus,
            "total_revoques": len(revoques),
            "familles_revoquees": fam_total,
            "renouvellements_retires": ren_total,
            "supprimes": 0,
        }

    # ── RFC 7592 : gestion d'une inscription DCR par son registration_access_token (IDN-RAT-001..005) ──────────
    # Le RAT n'existe qu'en empreinte sha256 (`rats_rfc7592.json`), jamais en clair ni journalise ; il TOURNE a
    # chaque usage reussi. Clients preinscrits (code) et inscrits par la page owner : hors RFC 7592 (401).
    _RFC7592_INTERDITS = frozenset({"ring", "outils", "write_paths", "expire_le", "perimetre"})
    _RFC7592_MODIFIABLES = frozenset({"client_name", "redirect_uris", "client_uri", "logo_uri", "contacts",
                                      "tos_uri", "policy_uri", "software_id", "software_version"})

    def _uri_inscription(self, client_id: str) -> str:
        return "%s/oauth/register/%s" % (self._iss, client_id)

    def _emettre_rat(self, client_id: str) -> str:
        """Nouveau RAT de `client_id` ; le precedent cesse de valoir (IDN-RAT-003). Appeler sous self._verrou."""
        rat = secrets.token_urlsafe(32)
        self._rats[client_id] = hashlib.sha256(rat.encode("utf-8")).hexdigest()
        self._ecrire("rats_rfc7592.json", self._rats)
        return rat

    def _invalider_rat(self, client_id: str) -> None:
        """IDN-RAT-005 : revocation ou modification owner -> le RAT ne vaut plus. Appeler sous self._verrou."""
        if self._rats.pop(client_id, None) is not None:
            self._ecrire("rats_rfc7592.json", self._rats)

    def _rat_valide(self, client_id: str, rat: str) -> bool:
        attendu = self._rats.get(client_id)
        if not attendu or not rat:
            return False
        return hmac.compare_digest(hashlib.sha256(str(rat).encode("utf-8")).hexdigest(), str(attendu))

    def _vue_rfc7592(self, client_id: str, rat: str) -> Dict[str, Any]:
        rec = self._clients.get(client_id) or {}
        vue = {k: v for k, v in rec.items() if not str(k).startswith("_")}
        vue.update(registration_access_token=rat, registration_client_uri=self._uri_inscription(client_id))
        return vue

    def appliquer_meta_rfc7592(self, client_id: str, changes: Dict[str, Any], auteur: str = "rfc7592",
                               accord_tray: str = "rat") -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Applique des metadonnees RFC 7591 DEJA filtrees (IDN-RAT-001) a un client DCR actif ; utilise par le PUT
        loopback et par le decideur tray du PUT hors loopback (IDN-RAT-002)."""
        if any(k not in self._RFC7592_MODIFIABLES for k in changes):
            return None, "invalid_client_metadata"
        with self._verrou:
            rec = self._clients.get(client_id)
            if not isinstance(rec, dict) or client_id in self._preinscrits or self._origine_de(client_id, rec) != "dcr":
                return None, "client_inconnu"
            if self._controler_etat_client(client_id) in ("revoque", "expire", "INCONNU"):
                return None, "client_inactif"
            avant = self._resumer_pour_audit(client_id)
            self._clients[client_id] = dict(rec, **changes, modifie_le=int(self._t()))
            self._ecrire_clients()
            self._auditer(auteur, "modifier_rfc7592", client_id, avant, self._resumer_pour_audit(client_id),
                          accord_tray=accord_tray)
            return dict(self._clients[client_id]), None

    def gerer_inscription(self, methode: str, client_id: str, rat: str,
                          meta: Optional[Dict[str, Any]] = None) -> Tuple[int, Dict[str, Any]]:
        """RFC 7592 GET/PUT/DELETE sur <registration_client_uri> -> (statut HTTP, corps JSON).

        RAT absent, faux, tourne, client non DCR, revoque ou expire -> 401 invalid_token (RFC 7592 §2, RFC 6750).
        PUT : client_id identique, aucun champ de perimetre (IDN-RAT-001), seules les metadonnees RFC 7591
        modifiables ; redirect_uris non toutes loopback RFC 8252 -> 202 {"a_valider": True, "changes": ...} : RIEN
        n'est applique ici, l'appelant HTTP depose l'ordre au tray (IDN-RAT-002). DELETE -> 204, revocation CONSERVEE
        (IDN-RAT-004). Tout usage reussi tourne le RAT (IDN-RAT-003)."""
        m = str(methode or "").upper()
        refus = (401, {"error": "invalid_token"})
        meta = meta if isinstance(meta, dict) else {}
        with self._verrou:
            rec = self._clients.get(client_id)
            if not isinstance(rec, dict) or client_id in self._preinscrits \
                    or self._origine_de(client_id, rec) != "dcr" or not self._rat_valide(client_id, rat):
                return refus
            if self._controler_etat_client(client_id) in ("revoque", "expire", "INCONNU"):
                self._invalider_rat(client_id)
                return refus
            if m == "GET":
                return 200, self._vue_rfc7592(client_id, self._emettre_rat(client_id))
            if m == "PUT":
                if str(meta.get("client_id") or client_id) != client_id:
                    return 400, {"error": "invalid_client_metadata", "error_description": "client_id different"}
                interdits = sorted(k for k in meta if k in self._RFC7592_INTERDITS)
                if interdits:
                    return 400, {"error": "invalid_client_metadata",
                                 "error_description": "hors RFC 7591 : %s" % ", ".join(interdits)}
                changes = {k: v for k, v in meta.items()
                           if k not in ("client_id", "registration_access_token", "registration_client_uri")
                           and rec.get(k) != v}
                hors = sorted(k for k in changes if k not in self._RFC7592_MODIFIABLES)
                if hors:
                    return 400, {"error": "invalid_client_metadata",
                                 "error_description": "non modifiable : %s" % ", ".join(hors)}
                uris = changes.get("redirect_uris")
                if uris is not None and (not isinstance(uris, list) or not uris
                                         or not all(_R._redirection_admise(u) for u in uris)):
                    return 400, {"error": "invalid_redirect_uri"}
                nouveau = self._emettre_rat(client_id)
                if uris is not None and not all(_R._bouclage(u) is not None for u in uris):
                    return 202, {"a_valider": True, "changes": changes, "registration_access_token": nouveau,
                                 "registration_client_uri": self._uri_inscription(client_id)}
            elif m != "DELETE":
                return 405, {"error": "invalid_request"}
        if m == "PUT":
            if changes:
                _, err = self.appliquer_meta_rfc7592(client_id, changes)
                if err:
                    return 400, {"error": "invalid_client_metadata", "error_description": err}
            with self._verrou:
                return 200, self._vue_rfc7592(client_id, nouveau)
        r = self.revoquer_client(client_id, auteur="rfc7592", motif="DELETE RFC 7592", accord_tray="rat")
        return (204, {}) if r.get("ok") else refus

    def _cles(self) -> Dict[str, Dict[str, Any]]:
        return {self._sig.kid: self._sig.jwk_publique()}

    def verifier_acces(
        self,
        jeton: str,
        ressource: Optional[str] = None,
        dpop_preuve: Optional[str] = None,
        methode: Optional[str] = None,
        uri: Optional[str] = None,
        schema: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """`ressource` absente = le hub lui-meme. Un serveur annexe (pont) passe SA ressource, qui doit etre declaree."""
        attendue = self._res if ressource is None else ressource
        if attendue not in self._ressources:
            return None, "ressource non declaree (RFC 8707)"
        charge, motif = _S.verifier_jws(jeton, self._cles())
        if motif:
            return None, motif
        if charge.get("iss") != self._iss:
            return None, "emetteur non reconnu"
        if charge.get("aud") != attendue:
            return None, "audience hors ressource (RFC 8707)"
        if self._t() >= charge.get("exp", 0):
            return None, "jeton expire"
        if charge.get("jti") in self._jti_revoques:
            return None, "jeton revoque"
        cid_jeton = str(charge.get("client_id") or "")
        # 13/12 (revue Copilot CLI, constat fail-open) : un client ABSENT du registre ou d'etat INCONNU passait sans
        # aucun controle (le test etait `if cid_jeton in self._clients`), puis obtenait tous les outils de son ring
        # (outils_autorises -> None). INCONNU n'est pas actif : refus. Mesure avant fermeture : 246 clients au
        # registre, 0 INCONNU (job_6ea4292d6a02). NR tests/nr/test_oauth_client_inconnu_refuse_nr.py.
        with self._verrou:
            etat_cli = self._controler_etat_client(cid_jeton) if cid_jeton in self._clients else "INCONNU"
        if etat_cli == "revoque":
            return None, "client revoque"
        if etat_cli == "expire":
            return None, "client expire"
        if etat_cli != "actif":
            return None, "client inconnu"
        cli_rec = self._clients.get(cid_jeton) or {}
        scope_cli = str(cli_rec.get("scope") or "").strip()
        if scope_cli:
            scope_tok = set(str(charge.get("scope") or "").split())
            if not scope_tok or not scope_tok <= set(scope_cli.split()):
                return None, "scope hors perimetre"
        if charge.get("fam") in self._familles_revoquees:
            return None, "octroi revoque"
        if _R.forge_dpop.est_lie(charge):
            if schema is not None and schema.strip().lower() != "dpop":
                return None, "invalid_dpop_proof:jeton lie presente en %s (DPoP exige)" % schema
            if dpop_preuve is None or not methode or not uri:
                return None, "invalid_dpop_proof:preuve DPoP absente"
            etat, raison, _jwk = _R.verifier_preuve_dpop(
                dpop_preuve, methode, uri, jeton_acces=jeton,
                jkt_attendu=charge["cnf"]["jkt"],
                nonce_valide=(self.verifier_nonce if self.use_dpop_nonce else None),
                now=self._t(),
            )
            if etat != "LIEE":
                if raison == "use_dpop_nonce":
                    return None, "use_dpop_nonce:nonce DPoP absent ou expire"
                return None, "invalid_dpop_proof:%s" % raison
            return charge, None
        cid = str(charge.get("client_id") or "")
        if self._client_exige_dpop(cid):
            return None, "invalid_dpop_proof:DPoP exige pour ce client"
        if schema is not None and schema.strip().lower() == "dpop":
            return None, "invalid_dpop_proof:jeton non lie presente avec schema DPoP"
        cli = self._clients.get(cid) or {}
        nom = str(cli.get("client_name") or cid or "inconnu")[:60].replace("\n", " ").replace("\r", " ")
        logging.getLogger("Nokido.OAuthHttp").warning("[dpop] jeton non lie client=%s", nom)
        return charge, None

    def jwks(self) -> Dict[str, Any]:
        """RFC 7517 : jeu de cles publiques (kid = empreinte RFC 7638), sans aucune partie privee."""
        return {"keys": [dict(self._sig.jwk_publique(), kid=self._sig.kid, alg=_S.ALG, use="sig")]}
