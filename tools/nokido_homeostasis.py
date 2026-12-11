import json
import logging
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

sys.path.append(str(Path(__file__).parent.parent))
from nokido_agent.app.forge_renal_clearance import RenalClearance
from nokido_agent.app.forge_symbiotic_core import SymbioticCore

_log = logging.getLogger("nokido.homeostasis")

# Chantier RAM C (2026-11-26) : dechargement des modeles Ollama apres 30 min d'inactivite.
INACTIVITE_S = 30 * 60
OLLAMA_HOST_DEFAUT = "http://127.0.0.1:11434"


def _racine_donnees() -> Path:
    try:
        from app.forge_db_path import racine_donnees
    except ImportError:
        from nokido_agent.app.forge_db_path import racine_donnees
    return racine_donnees()


def _ollama_base(base: str | None = None) -> str:
    brut = (base or os.environ.get("OLLAMA_HOST") or OLLAMA_HOST_DEFAUT).strip()
    if not brut:
        brut = OLLAMA_HOST_DEFAUT
    if not brut.startswith(("http://", "https://")):
        brut = f"http://{brut}"
    return brut.rstrip("/")


def drapeau_intention() -> Path:
    """Chemin canonique du drapeau d'intention Ollama (`sandbox/ollama.wanted`).

    01/12 : etait `llama.wanted`, que tous les autres organes lisent comme llama-server :8091 (keeper, ondemand,
    DEP_INTENT) -- l'intention Ollama rallumait le voisin et laissait Ollama sans epargne en quarantaine GPU.
    NR tests/nr/test_intention_ollama_atteint_ollama_nr.py."""
    return _racine_donnees() / "sandbox" / "ollama.wanted"


def secondes_depuis_dernier_appel(
    flag: Path | str | None = None,
    *,
    now: float | None = None,
) -> float | None:
    """Age en secondes du drapeau `.wanted` (mtime).

    Retourne ``None`` si le drapeau est absent ou illisible (INCONNU != actif, INCONNU != expire).
    """
    chemin = Path(flag) if flag is not None else drapeau_intention()
    try:
        mtime = chemin.stat().st_mtime
    except OSError:
        return None
    horloge = time.time() if now is None else float(now)
    return max(0.0, horloge - mtime)


def modele_demande(flag: Path | str | None = None) -> str | None:
    """Extrait le nom du modele depuis un drapeau `caller:reason:model` (declare_ollama_intent)."""
    chemin = Path(flag) if flag is not None else drapeau_intention()
    try:
        premiere_ligne = chemin.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
    except (OSError, IndexError):
        return None
    parties = premiere_ligne.split(":", 2)
    if len(parties) < 3:
        return None
    nom = parties[2].strip()
    return nom or None


def modeles_charges(
    base: str | None = None,
    timeout: float = 3.0,
) -> list[dict[str, Any]] | None:
    """Interroge ``GET /api/ps`` sur Ollama et retourne les modeles actuellement charges.

    Retourne ``list[dict]`` (eventuellement vide) si ``/api/ps`` repond HTTP 200 avec JSON valide,
    ou ``None`` si Ollama est injoignable ou en erreur (INCONNU != vide).
    """
    url = f"{_ollama_base(base)}/api/ps"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 0) or 0)
            if not (200 <= status < 300):
                _log.warning("ollama /api/ps HTTP %d (%s)", status, url)
                return None
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        _log.debug("ollama /api/ps indisponible (%s): %s", url, type(exc).__name__)
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        _log.warning("ollama /api/ps reponse inattendue (%s)", url)
        return None
    return [m for m in payload["models"] if isinstance(m, dict)]


def decharger_modele(
    nom: str,
    base: str | None = None,
    timeout: float = 10.0,
) -> bool:
    """Decharge un modele Ollama via ``POST /api/generate`` avec ``keep_alive=0``."""
    if not nom or not isinstance(nom, str):
        return False
    url = f"{_ollama_base(base)}/api/generate"
    body = json.dumps({"model": nom, "keep_alive": 0}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 0) or 0)
            ok = 200 <= status < 300
            if not ok:
                _log.warning("decharger_modele(%s) HTTP %d", nom, status)
            return ok
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _log.warning("decharger_modele(%s) echoue (%s): %s", nom, type(exc).__name__, exc)
        return False


def recharger_modele(
    nom: str,
    *,
    keep_alive: str = "30m",
    base: str | None = None,
    timeout: float = 30.0,
) -> bool:
    """Recharge un modele Ollama a la demande via ``POST /api/generate`` (sans ``keep_alive=0``)."""
    if not nom or not isinstance(nom, str):
        return False
    url = f"{_ollama_base(base)}/api/generate"
    body = json.dumps({"model": nom, "keep_alive": keep_alive}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 0) or 0)
            ok = 200 <= status < 300
            if not ok:
                _log.warning("recharger_modele(%s) HTTP %d", nom, status)
            return ok
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        _log.warning("recharger_modele(%s) echoue (%s): %s", nom, type(exc).__name__, exc)
        return False


def decharger_si_inactif(
    lister: Callable[[], list[dict[str, Any]] | None] | None = None,
    decharger: Callable[[str], bool] | None = None,
    *,
    flag: Path | str | None = None,
    inactivite_s: float = INACTIVITE_S,
    now: float | None = None,
    base: str | None = None,
) -> dict[str, Any]:
    """Decharge les modeles Ollama charges si le dernier appel depasse ``inactivite_s`` (30 min).

    Etats retournes (``etat``) :
      - ``RIEN_A_DECHARGER`` : ``/api/ps`` joignable et aucun modele charge ;
      - ``INCONNU``          : ``/api/ps`` injoignable, drapeau ``.wanted`` absent/illisible,
                               ou aucun dechargement confirme (UNKNOWN != ACTIF, UNKNOWN != DECHARGE) ;
      - ``ACTIF``            : drapeau ``.wanted`` present et age < ``inactivite_s`` ;
      - ``DECHARGE``         : inactif >= ``inactivite_s`` et au moins un modele decharge.
    """
    fn_lister = lister if lister is not None else (lambda: modeles_charges(base=base))
    fn_decharger = decharger if decharger is not None else (lambda nom: decharger_modele(nom, base=base))

    charges = fn_lister()
    if charges is None:
        return {
            "etat": "INCONNU",
            "raison": "api_ps_indisponible",
            "age_s": None,
            "decharges": [],
            "echoues": [],
        }
    if not charges:
        return {
            "etat": "RIEN_A_DECHARGER",
            "age_s": secondes_depuis_dernier_appel(flag, now=now),
            "decharges": [],
            "echoues": [],
        }

    age = secondes_depuis_dernier_appel(flag, now=now)
    if age is None:
        return {
            "etat": "INCONNU",
            "raison": "flag_absent",
            "age_s": None,
            "decharges": [],
            "echoues": [],
        }
    if age < float(inactivite_s):
        return {
            "etat": "ACTIF",
            "age_s": age,
            "decharges": [],
            "echoues": [],
        }

    decharges: list[str] = []
    echoues: list[str] = []
    for m in charges:
        nom = m.get("name") or m.get("model") if isinstance(m, dict) else None
        if not nom or not isinstance(nom, str):
            continue
        if fn_decharger(nom):
            decharges.append(nom)
        else:
            echoues.append(nom)

    if decharges:
        return {
            "etat": "DECHARGE",
            "age_s": age,
            "decharges": decharges,
            "echoues": echoues,
        }
    return {
        "etat": "INCONNU",
        "raison": "dechargement_non_confirme",
        "age_s": age,
        "decharges": [],
        "echoues": echoues,
    }


def reveiller_si_demande(
    lister: Callable[[], list[dict[str, Any]] | None] | None = None,
    charger: Callable[[str], bool] | None = None,
    *,
    flag: Path | str | None = None,
    inactivite_s: float = INACTIVITE_S,
    now: float | None = None,
    base: str | None = None,
) -> dict[str, Any]:
    """Recharge le modele nomme dans `.wanted` s'il est frais (< 30 min) et absent de `/api/ps`."""
    age = secondes_depuis_dernier_appel(flag, now=now)
    if age is None:
        return {"etat": "INCONNU", "raison": "flag_absent", "modele": None, "age_s": None}
    if age >= float(inactivite_s):
        return {"etat": "INACTIF", "modele": None, "age_s": age}

    nom = modele_demande(flag)
    if not nom:
        return {"etat": "INCONNU", "raison": "modele_non_specifie", "modele": None, "age_s": age}

    fn_lister = lister if lister is not None else (lambda: modeles_charges(base=base))
    fn_charger = charger if charger is not None else (lambda m: recharger_modele(m, base=base))

    charges = fn_lister()
    if charges is None:
        return {"etat": "INCONNU", "raison": "api_ps_indisponible", "modele": nom, "age_s": age}

    for m in charges:
        if isinstance(m, dict) and (m.get("name") == nom or m.get("model") == nom):
            return {"etat": "DEJA_CHARGE", "modele": nom, "age_s": age}

    if fn_charger(nom):
        return {"etat": "RECHARGE", "modele": nom, "age_s": age}
    return {"etat": "INCONNU", "raison": "rechargement_echoue", "modele": nom, "age_s": age}


def main():
    print("🧬 Nokido Homeostasis Daemon starting...")
    core = SymbioticCore()
    renal = RenalClearance()

    last_clearance = 0

    while True:
        try:
            # 1. Nettoyage des processus morts
            core.cleanup_orphans()

            # 2. Cycle de Clairance Rénale (toutes les 12 heures)
            now = time.time()
            if now - last_clearance > 12 * 3600:
                print("🧬 Cycle de Clairance Rénale en cours...")
                renal.purge_obsolete_bak()
                renal.deduplicate_rag()
                last_clearance = now

            # 2bis. Gestion de l'inactivite Ollama (idle-timeout 30 min, chantier RAM C)
            bilan_ollama = decharger_si_inactif()
            if bilan_ollama["etat"] == "DECHARGE":
                print(
                    f"🧬 Ollama inactif ({bilan_ollama['age_s']:.0f}s >= {INACTIVITE_S}s) — "
                    f"decharge: {', '.join(bilan_ollama['decharges'])}",
                    flush=True,
                )

            # 3. Vérification des ressources critiques
            status = core.rm.check_resources()
            if not status["ollama"]:
                # On ne relance pas auto si pas besoin (JIT), mais on log
                pass

            time.sleep(60)  # Vérification chaque minute
        except KeyboardInterrupt:
            print("Stopping Homeostasis...")
            break
        except Exception as e:
            print(f"Error in Homeostasis loop: {e}")
            time.sleep(10)


if __name__ == "__main__":
    main()
