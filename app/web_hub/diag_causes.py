# -*- coding: utf-8 -*-
"""diag_causes.py — POURQUOI un daemon annonce DEAD dans /dashboard/diag.

Le mot DEAD ne dit rien sur la cause. Quatre realites distinctes se cachaient
derriere lui, et la constitution semantique les separe :
  CHOIX_OWNER          arret decide (services.toml `disabled = true`)
  CRASH               sortie anormale lue au superviseur (:8765)
  DEPENDANCE_BLOQUEE  port requis muet, sans intention fraiche (`*.wanted`)
  SOMMEIL_VOLONTAIRE  etat `sleeping` explicite du superviseur

Un cas non prouve est INCONNU, affiche « — » + raison : jamais un faux 0,
jamais une cause devinee. La priorite est FIXE pour qu'aucune cause ne soit
confondue : un service desactive par l'owner reste un choix owner meme si ses
deps sont tombees ; un crash constate au journal n'est pas un sommeil ; un
`stopped` sans preuve de crash n'est PAS un sommeil volontaire.

Toute cause porte sa source reelle `fichier:ligne`. Les lectures sont best-effort
et NOMMENT leur echec : un registre illisible rend INCONNU, pas False.
"""
from __future__ import annotations

import functools
import re
import socket
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICES_TOML = ROOT / "proxy_deno" / "core" / "services.toml"

# Le superviseur est lu au meme endroit que deja dans le corps : on ne change
# pas de source, on rend seulement sa cause visible dans le diagnostic.
SOURCE_SUPERVISEUR = ":8765/supervisor/status via app/forge_health_diagnostic.py:610"
SOURCE_INTENTION = "proxy_deno/core/supervisor_intention.ts:11"

LIBELLES = {
    "CHOIX_OWNER": "Choix owner",
    "CRASH": "Crash",
    "DEPENDANCE_BLOQUEE": "Dépendance bloquée",
    "SOMMEIL_VOLONTAIRE": "Sommeil volontaire",
    "INCONNU": "—",
}


def _cle(texte: str) -> str:
    """Cle d'appariement stable : meme radical pour `NokidoGraph` et `graph`."""
    return re.sub(r"[^a-z0-9]", "", str(texte or "").lower())


def classer_cause(nom: str, faits: dict) -> dict:
    """Pur. Rend {code, libelle, detail, source} pour UN daemon.

    `faits` est un snapshot de mesures ; cette fonction ne lit ni disque ni
    reseau, ce qui la rend testable et rend le refus de confusion explicite.
    """
    # Deux appels valides : (nom, registre {cle: fait}) et (nom, fait unique).
    # Sans repli sur `faits` lui-meme, un fait unique serait lu comme un registre
    # vide et tout deviendrait INCONNU — exactement la confusion que ce NR garde.
    f = faits.get(nom) or faits.get(_cle(nom)) or faits or {}
    service = f.get("service") or nom

    # 1. DECISION explicitement enregistree : ecrase toute autre interpretation.
    if f.get("disabled") is True:
        return {
            "code": "CHOIX_OWNER",
            "libelle": LIBELLES["CHOIX_OWNER"],
            "detail": f.get("detail_disabled") or f"{service}: disabled=true",
            "source": f.get("source_disabled") or f.get("source_service")
                      or "proxy_deno/core/services.toml",
        }

    # 2. PREUVE de sortie anormale : un crash n'est jamais un repos.
    if f.get("crash"):
        return {
            "code": "CRASH",
            "libelle": LIBELLES["CRASH"],
            "detail": str(f["crash"]),
            "source": f.get("source_crash") or f.get("source_statut") or SOURCE_SUPERVISEUR,
        }

    # 3. DEPENDANCE manquante : BLOQUE_PAR_DEPENDANCE != DEAD.
    if f.get("dep_bloquee"):
        return {
            "code": "DEPENDANCE_BLOQUEE",
            "libelle": LIBELLES["DEPENDANCE_BLOQUEE"],
            "detail": str(f["dep_bloquee"]),
            "source": f.get("source_dep") or f.get("source_service")
                      or "proxy_deno/core/services.toml",
        }

    # 4. SOMMEIL explicite seulement. `stopped` seul ne prouve RIEN.
    if str(f.get("statut") or "").lower() == "sleeping":
        return {
            "code": "SOMMEIL_VOLONTAIRE",
            "libelle": LIBELLES["SOMMEIL_VOLONTAIRE"],
            "detail": f"{service}: statut=sleeping au superviseur",
            "source": f.get("source_statut") or SOURCE_SUPERVISEUR,
        }

    statut = str(f.get("statut") or "illisible")
    disabled = "illisible" if f.get("disabled") is None else str(f.get("disabled")).lower()
    return {
        "code": "INCONNU",
        "libelle": LIBELLES["INCONNU"],
        "detail": (f"cause non mesurée : disabled={disabled}, statut_superviseur={statut} ; "
                   "ni crash ni dépendance bloquée constatés — ni repos volontaire prouvé"),
        "source": f.get("source_statut") or "— (aucune source lisible)",
    }


def formater_cause(cause: dict) -> str:
    """Cellule lisible : libelle + raison + source ; INCONNU commence par « — »."""
    prefix = cause.get("libelle") or LIBELLES["INCONNU"]
    if cause.get("code") == "INCONNU":
        txt = f"{prefix} {cause.get('detail') or 'cause non mesurée'}"
    else:
        txt = f"{prefix} — {cause.get('detail') or 'raison non transmise'}"
    source = cause.get("source")
    if source:
        txt += f" [{source}]"
    return txt


# --------------------------------------------------------------------- statut par CAUSE (owner 08/12)
STATUTS = ("VIVANT", "DÉSACTIVÉ", "ENDORMI", "ORPHELIN", "MORT", "BLOQUÉ", "PÉRIMÉ")
ROUGES = frozenset({"MORT", "BLOQUÉ", "PÉRIMÉ"})
_STATUT_DE_CAUSE = {"CHOIX_OWNER": "DÉSACTIVÉ", "SOMMEIL_VOLONTAIRE": "ENDORMI",
                    "CRASH": "MORT", "DEPENDANCE_BLOQUEE": "BLOQUÉ", "INCONNU": "PÉRIMÉ"}
FRAIS_S = 300
SANS_CADENCE_S = 3600  # cadence introuvable : palier « OK » historique, au-dela la cause est exigee


def _seuil_cadence(info: dict, fait: dict) -> float | None:
    """Age maximal attendu d'apres la cadence DECLAREE (registre, sinon pouls). None = introuvable."""
    if fait.get("heartbeat_max_s"):
        return float(fait["heartbeat_max_s"])
    cycle = fait.get("cycle_s")
    if not cycle:
        m = re.search(r'"(?:periode_s|interval_s)":\s*([\d.]+)', info.get("content_preview") or "")
        cycle = float(m.group(1)) if m else None
    if not cycle:
        return None
    from app.forge_temps_mort import seuil_mort

    return seuil_mort(cycle)


def classer_statut(nom: str, info: dict, faits: dict) -> dict:
    """Pur. {statut, rouge, escalade, cause} d'UN pouls. `faits` est le REGISTRE {cle: fait}."""
    fait = faits.get(nom) or faits.get(_cle(nom))
    f = dict(fait or {})
    age = float(info.get("age_s") or 0)
    preview = info.get("content_preview") or ""
    seuil = _seuil_cadence(info, f)
    limite = max(FRAIS_S, seuil) if seuil else SANS_CADENCE_S
    statut_sup = str(f.get("statut") or "").lower()

    def rendre(statut: str, cause: dict) -> dict:
        return {"statut": statut, "rouge": statut in ROUGES, "escalade": statut in ROUGES, "cause": cause}

    def dire(detail: str, source: str) -> dict:
        return {"code": "INCONNU", "libelle": LIBELLES["INCONNU"], "detail": detail, "source": source}

    if info.get("age_s") is None:  # illisible n'est pas « age 0 », donc pas vivant
        return rendre("PÉRIMÉ", dire(f"pouls illisible : {info.get('error') or 'âge absent'}",
                                     f"sandbox/{nom}.heartbeat"))

    # Un code de sortie ancien n'accuse pas un organe qui bat encore (sauf arret constate / quarantaine).
    arrete = statut_sup in ("stopped", "crashed", "quarantine") or str(f.get("crash")).startswith("quarantine")
    if age < limite and not (f.get("crash") and arrete):
        rythme = f"cadence déclarée {seuil:.0f}s" if seuil else "cadence INCONNUE"
        return rendre("VIVANT", dire(f"(vivant : pouls de {age:.0f}s, {rythme})", f"sandbox/{nom}.heartbeat"))
    # Un sommeil explicite n'est ni un crash (code de sortie de l'arret) ni un blocage.
    if statut_sup == "sleeping" and not str(f.get("crash")).startswith(("crash", "quarantine")):
        f.pop("crash", None)
        f.pop("dep_bloquee", None)
    cause = classer_cause(nom, f)
    if cause["code"] != "INCONNU":
        return rendre(_STATUT_DE_CAUSE[cause["code"]], cause)
    if re.search(r'"fini":\s*true', preview):
        return rendre("ENDORMI", dire("tâche terminée (fini=true au dernier pouls)", f"sandbox/{nom}.heartbeat"))
    if fait is None and faits:
        auteur = ", ".join(f"{cle}={val}" for cle, val in
                           re.findall(r'"(pid|agent|script)":\s*"?([^",}]+)', preview)) or "auteur non écrit"
        return rendre("ORPHELIN", dire(
            f"pouls sans service déclaré ; dernier écrivain : {auteur} ; "
            f"script émetteur : {info.get('emetteur') or 'non retrouvé'}", f"sandbox/{nom}.heartbeat"))
    if seuil:
        cause["detail"] = f"en retard : {age:.0f}s pour {limite:.0f}s attendus ; {cause['detail']}"
    else:
        cause["detail"] = f"{cause['detail']} ; cadence INCONNUE"
    return rendre("PÉRIMÉ", cause)


def pannes(heartbeats: dict, faits: dict) -> list[dict]:
    """Les seuls pouls INEXPLIQUES : {organe, statut, preuve}."""
    out = []
    for nom, info in sorted(heartbeats.items()):
        if "age_s" not in info:
            continue
        s = classer_statut(nom, info, faits)
        if s["escalade"]:
            out.append({"organe": nom, "statut": s["statut"], "preuve": formater_cause(s["cause"])})
    return out


@functools.lru_cache(maxsize=128)
def emetteur(nom: str) -> str:
    """Script(s) de app/ et tools/ qui nomment ce pouls ; '' si aucun. Reserve aux orphelins."""
    motifs = [rf"""["'/]{re.escape(nom)}\.heartbeat\b""", rf"""beat_daemon\(\s*["']{re.escape(nom)}["']"""]
    morceaux = nom.split("_")
    for i in range(len(morceaux) - 1, 1, -1):  # nom compose : `task_executor_{agent}`
        motifs.append(rf"""["']{re.escape('_'.join(morceaux[:i]))}_\{{""")
    motif = re.compile("|".join(motifs))
    trouves = []
    for dossier in ("app", "tools"):
        for p in sorted((ROOT / dossier).glob("*.py")):
            try:
                m = motif.search(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if m:
                trouves.append(f"{dossier}/{p.name}")
    return ", ".join(trouves[:3])


def _trouver(bloc: list[tuple[int, str]], motif: str):
    for numero, ligne in bloc:
        m = re.search(motif, ligne)
        if m:
            return m, numero, ligne
    return None, None, None


def _lire_services() -> dict:
    """{cle: fait} depuis services.toml, avec les numeros de ligne.

    On lit le TEXTE, pas seulement `tomllib` : la RAISON du `disabled = true`
    vit dans les commentaires owner qui le precedent (`services.toml:883-885`).
    """
    try:
        texte = SERVICES_TOML.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}

    blocs: list[list[tuple[int, str]]] = []
    courant: list[tuple[int, str]] | None = None
    for numero, ligne in enumerate(texte.splitlines(), 1):
        if ligne.strip() == "[[service]]":
            if courant:
                blocs.append(courant)
            courant = []
        if courant is not None:
            courant.append((numero, ligne))
    if courant:
        blocs.append(courant)

    faits: dict = {}
    for bloc in blocs:
        m_nom, l_nom, _ = _trouver(bloc, r'^\s*name\s*=\s*"([^"]+)"')
        m_hb, _, _ = _trouver(bloc, r'^\s*heartbeat\s*=\s*"([^"]+)"')
        m_off, l_off, _ = _trouver(bloc, r'^\s*disabled\s*=\s*(true|false)\b')
        m_deps, l_deps, _ = _trouver(bloc, r'^\s*deps\s*=\s*\[([^\]]*)\]')
        if not m_nom:
            continue
        service = m_nom.group(1)
        ligne_service = l_nom or 0
        detail = ""
        if m_off and l_off:
            for numero, ligne in bloc:
                if numero >= l_off:
                    break
                if "#" in ligne and re.search(r"owner|sauvegarde|repos|d[eé]cision|on-demand", ligne, re.I):
                    detail = ligne.split("#", 1)[1].strip()[:180]
            source_off = f"proxy_deno/core/services.toml:{l_off}"
        else:
            source_off = f"proxy_deno/core/services.toml:{ligne_service}"
        deps = []
        if m_deps:
            deps = [int(x) for x in re.findall(r"\d{3,5}", m_deps.group(1))]
        fait = {
            "service": service,
            "disabled": (m_off.group(1).lower() == "true") if m_off else None,
            "detail_disabled": detail,
            "source_disabled": source_off,
            "source_service": f"proxy_deno/core/services.toml:{ligne_service}",
            "deps": deps,
            "source_dep": (f"proxy_deno/core/services.toml:{l_deps}" if l_deps
                           else f"proxy_deno/core/services.toml:{ligne_service}"),
            "ligne": ligne_service,
        }
        for champ, motif in (("cycle_s", r'^\s*cycle_s\s*=\s*([\d_]+)'),
                             ("heartbeat_max_s", r'^\s*heartbeat_max_s\s*=\s*([\d_]+)'),
                             ("cycle_s", r'^\s*args\s*=.*"--(?:interval|watch)(?:=|",\s*")(\d+)"')):
            m_val, _, _ = _trouver(bloc, motif)
            if m_val and champ not in fait:
                fait[champ] = int(m_val.group(1))
        cles = {_cle(service)}
        if m_hb:
            cles.add(_cle(Path(m_hb.group(1)).stem))
        # Troisieme cle d'appariement, deja payee dans forge_health_diagnostic :
        # le module lance (`forge_graph_explorer.py`) porte souvent le nom que
        # le heartbeat dimensionless ne porte pas.
        m_args, _, _ = _trouver(bloc, r'^\s*args\s*=\s*\[([^\]]*)\]')
        if m_args:
            for module in re.findall(r'"([^"]+\.py)"', m_args.group(1)):
                cles.add(_cle(Path(module).stem))
        for cle in cles:
            if cle and cle not in faits:
                faits[cle] = fait
    return faits


def _statuts_superviseur() -> dict:
    """{cle service: {statut, crash}} depuis :8765. Illisible = {} (jamais False)."""
    import json
    import urllib.request

    out: dict = {}
    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/supervisor/status", timeout=2) as rep:
            brut = json.loads(rep.read().decode("utf-8", errors="replace"))
        for nom, etat in (brut.get("services") or {}).items():
            if not isinstance(etat, dict):
                continue
            crash = None
            for cle in ("crash", "last_exit_code", "lastExitCode", "quarantine"):
                val = etat.get(cle)
                if val and (cle in ("crash", "quarantine") or val != 0):
                    crash = f"{cle}={val}"
                    break
            out[_cle(nom)] = {
                "statut": str(etat.get("status") or "").lower() or None,
                "crash": crash,
            }
    except Exception:  # noqa: BLE001 — illisible n'autorise aucune affirmation
        return {}
    return out


def _port_ouvert(port: int, delai: float = 0.4) -> bool:
    s = socket.socket()
    s.settimeout(delai)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False
    finally:
        s.close()


def _intention_fraiche(port: int) -> bool:
    """Un drapeau `*.wanted` récent autorise une dep éteinte SANS blocage."""
    from app.web_hub.service_intention import _DEP_INTENT_FLAGS

    drapeau = _DEP_INTENT_FLAGS.get(port)
    if not drapeau:
        return False
    try:
        try:  # 10/12 : cliquet racine des donnees -- donnees via racine_donnees()
            from nokido_agent.app.forge_db_path import racine_donnees
        except ImportError:
            from app.forge_db_path import racine_donnees
        p = racine_donnees() / "sandbox" / drapeau
        return p.exists() and (p.stat().st_mtime > 0) and (
            time.time() - p.stat().st_mtime <= 900)
    except OSError:
        return False


def collecter_faits() -> dict:
    """Snapshot REGL des faits, croisant registre, superviseur et drapeaux.

    Appel best-effort : un sous-lecteur en echec laisse le champ absent, et le
    classificateur rend alors INCONNU avec la raison.
    """
    services = _lire_services()
    statuts = _statuts_superviseur()
    faits: dict = {}
    # Un port = UNE sonde par passage : services et alias partagent leurs deps, et un port muet coute tout le delai
    # (Suite pure publique du 23/12 : page /diag au-dela du delai du test, pile arretee dans _port_ouvert).
    sondes: dict[int, bool] = {}
    for cle, fait in services.items():
        f = dict(fait)
        etat = statuts.get(_cle(fait["service"])) or {}
        f["statut"] = etat.get("statut")
        f["source_statut"] = SOURCE_SUPERVISEUR
        if etat.get("crash"):
            f["crash"] = etat["crash"]
            f["source_crash"] = SOURCE_SUPERVISEUR
        for port in fait.get("deps", []):
            if port not in sondes:
                sondes[port] = _port_ouvert(port)
            if not sondes[port] and not _intention_fraiche(port):
                f["dep_bloquee"] = (f"port {port} sans réponse et sans drapeau d'intention frais")
                f["source_dep"] = (f"{fait['source_dep']} + {SOURCE_INTENTION}")
                break
        faits[cle] = f
    return faits
