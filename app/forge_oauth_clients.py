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
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urlencode

from app import forge_oauth_route as _R
from app import forge_signature_hub as _S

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
}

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
        self._demandes: Dict[str, Dict[str, Any]] = {}
        self._codes: Dict[str, Dict[str, Any]] = {}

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

    # ── inscription (RFC 7591) ───────────────────────────────────────────────────────────────────────────────
    def inscrire(self, meta: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        client, err = _R.valider_inscription(meta)
        if err:
            return None, err
        with self._verrou:
            self._clients[client["client_id"]] = client
            self._ecrire_clients()
        return client, None

    def client(self, client_id: str) -> Optional[Dict[str, Any]]:
        return self._clients.get(client_id)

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
            if not demandees <= set(rec["scope"].split()):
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

    def revoquer_client(self, client_id: str) -> Dict[str, Any]:
        """3/11 (owner « fais revoquer_client ») : coupe un CLIENT entier -- toutes ses familles de jetons revoquees
        (tout jeton d'acces existant refuse a l'appel suivant, renouvellements morts), inscription retiree, codes et
        demandes en attente purges. Politique du serveur d'autorisation (RFC 7009 §2.2 ; retrait d'inscription admis
        par RFC 7591/7592). Declenche par une DECISION owner au tray (forge_ordres_bureau), jamais par une route.
        NR : tests/nr/test_oauth_revoquer_client_nr.py
        """
        with self._verrou:
            if client_id not in self._clients:
                return {"ok": False, "raison": "client inconnu : %s" % str(client_id)[:40]}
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
            del self._clients[client_id]
            # pre-inscrit : retire de la memoire ; au redemarrage la DECLARATION revient, mais ses familles restent
            # revoquees (persistees) et toute nouvelle autorisation repasse par le consentement owner au tray.
            self._ecrire_clients()
            self._persister()
        return {"ok": True, "client_id": client_id, "familles_revoquees": len(familles),
                "renouvellements_retires": len(retires), "inscription_retiree": True}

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
