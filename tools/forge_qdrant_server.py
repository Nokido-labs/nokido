"""forge_qdrant_server.py — Lanceur du serveur Qdrant natif (:6333 REST / :6334 gRPC).

Promu depuis C:\\tmp (chantier RAG 2026-07-06 — savoir souverain, pas C:\\tmp). Le binaire
qdrant.exe + config vivent dans LAFORGE_QDRANT_BIN (defaut C:\\tmp\\qdrant_bin — A RELOCALISER
hors tmp, ex C:\\nokido\\bin ; cf memory chantier_qdrant_rag_2026-07-06). Storage sur %NOKIDO_DATA%
(%NOKIDO_DATA%\\qdrant_server, defini dans config.yaml). Collection nokido_sovereign_rag ~544k pts INT8,
HNSW Rust. Declare comme service NokidoQdrantServer (services.toml) pour survivre au reboot ;
le sidecar :8098 (NokidoQdrantSidecar) en depend.
"""

__FORGE_COLOR__ = "memoire/rag : lanceur du serveur Qdrant natif (:6333)"  # organe declare le 2026-09-06 (audit de raccordement)
import os
import subprocess
import sys
from pathlib import Path

# Le dossier vient de ${QDRANT_BIN} (services.toml, 2026-10-09) : sur une machine neuve, nokido-doctor --ecrire-vars
# le pose sur runtime/qdrant (build epinglee dans distribution/packs/local-llm.toml). Le defaut reste celui du poste
# de reference. Binaire sans `.exe` hors Windows, et journal dans logs/ quand C:\tmp n'a pas de sens.
BIN_DIR = Path(os.environ.get("LAFORGE_QDRANT_BIN", r"C:\tmp\qdrant_bin"))
EXE = BIN_DIR / ("qdrant.exe" if os.name == "nt" else "qdrant")
CONFIG = BIN_DIR / "config.yaml"
_LOG_DEFAUT = (r"C:\tmp\qdrant_server.log" if os.name == "nt"
               else str(Path(__file__).resolve().parents[1] / "logs" / "qdrant_server.log"))
LOG = Path(os.environ.get("LAFORGE_QDRANT_LOG", _LOG_DEFAUT))


def env_sans_config() -> dict:
    """Machine neuve, sans config.yaml : Qdrant ecouterait sur TOUTES les interfaces et enverrait sa telemetrie. On
    impose par variables (la source la plus prioritaire de Qdrant) les choix du config.yaml du poste de reference --
    loopback, telemetrie coupee -- et un stockage dans sandbox/ (donnees et etat : sandbox/, jamais le dossier du
    binaire). Avec un config.yaml, rien n'est impose : le fichier decide, comme chez l'owner."""
    racine = Path(__file__).resolve().parents[1]
    return {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__TELEMETRY_DISABLED": "true",
            "QDRANT__STORAGE__STORAGE_PATH": str(racine / "sandbox" / "qdrant_storage")}


def _lier_au_lanceur(pid: int):
    """Job Object KILL_ON_JOB_CLOSE : l'enfant meurt avec ce lanceur. 6/11 : le superviseur tuait le lanceur, qdrant.exe
    restait orphelin et tenait le port (pid 20368). Le handle rendu doit rester vivant ; None si impossible, sans bloquer."""
    try:
        import win32api
        import win32con
        import win32job

        job = win32job.CreateJobObject(None, "")
        info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
        droits = win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE
        win32job.AssignProcessToJobObject(job, win32api.OpenProcess(droits, False, int(pid)))
        return job
    except Exception as e:  # noqa: BLE001 - dit : Qdrant demarre quand meme, sans lien au lanceur
        sys.stderr.write("[qdrant] enfant NON lie au lanceur, orphelin possible : %s: %s\n" % (type(e).__name__, e))
        return None


def _rag_store():
    app = str(Path(__file__).resolve().parents[1] / "app")
    if app not in sys.path:
        sys.path.insert(0, app)
    import forge_rag_store

    return forge_rag_store


def env_cles() -> dict:
    """EXG-C17 : cles du coffre -> variables du serveur. Cle absente : variable absente (base ouverte, dite au log)."""
    rs = _rag_store()
    env = {}
    ecriture, lecture = rs.cle_qdrant(ecriture=True), rs.cle_qdrant(ecriture=False)
    if ecriture:
        env["QDRANT__SERVICE__API_KEY"] = ecriture
    if lecture:
        env["QDRANT__SERVICE__READ_ONLY_API_KEY"] = lecture
    return env


def generer_cles(remplacer: bool = False) -> int:
    """EXG-C17 (b), geste owner : genere les DEUX cles (aleatoires, 32 octets) au coffre. N'affiche JAMAIS une valeur.
    Refuse d'ecraser une cle existante sans --remplacer (rotation : puis relancer NokidoQdrantServer)."""
    import secrets as _sec

    rs = _rag_store()
    try:
        from forge_secrets import set_secret
    except ImportError:
        from nokido_agent.app.forge_secrets import set_secret
    for nom in (rs.CLE_QDRANT_ECRITURE, rs.CLE_QDRANT_LECTURE):
        existe = bool(rs.cle_qdrant(ecriture=nom == rs.CLE_QDRANT_ECRITURE))
        if existe and not remplacer:
            print(f"[qdrant] {nom} existe deja : conservee (--remplacer pour une rotation)")
            continue
        ok = set_secret(nom, _sec.token_urlsafe(32))
        print(f"[qdrant] {nom} : {'posee au coffre' if ok else 'ECHEC de l ecriture au coffre'}")
        if not ok:
            return 1
    print("[qdrant] valeurs jamais affichees ; effet au prochain demarrage de NokidoQdrantServer")
    return 0


def main() -> int:
    if "--generer-cles" in sys.argv:
        return generer_cles(remplacer="--remplacer" in sys.argv)
    if not EXE.exists():
        sys.stderr.write(f"[qdrant] binaire absent: {EXE} (set LAFORGE_QDRANT_BIN)\n")
        return 2
    # Mesure 3 de l'organisme (VM Windows neuve) : C:\tmp n'existe pas, open() tuait le lanceur.
    LOG.parent.mkdir(parents=True, exist_ok=True)
    args = [str(EXE)]
    env = dict(os.environ)
    sans_config = not CONFIG.exists()
    if not sans_config:
        args += ["--config-path", str(CONFIG)]
    else:
        env.update(env_sans_config())
    cles = env_cles()  # EXG-C17 : priment sur config.yaml (variables = source la plus prioritaire de Qdrant)
    env.update(cles)
    with open(LOG, "a", buffering=1, encoding="utf-8") as log:
        if sans_config:
            log.write("[qdrant] sans config.yaml : loopback, telemetrie coupee, stockage %s\n"
                      % env["QDRANT__STORAGE__STORAGE_PATH"])
        log.write("[qdrant] cles EXG-C17 : ecriture %s, lecture seule %s\n"  # presence seulement, jamais la valeur
                  % ("posee" if "QDRANT__SERVICE__API_KEY" in cles else "ABSENTE (base ouverte)",
                     "posee" if "QDRANT__SERVICE__READ_ONLY_API_KEY" in cles else "absente"))
        proc = subprocess.Popen(args, stdout=log, stderr=log, cwd=str(BIN_DIR), env=env)
        job = _lier_au_lanceur(proc.pid)  # noqa: F841 - le handle doit vivre autant que le lanceur
        proc.wait()
        log.write(f"\n=== {EXE.name} exited rc={proc.returncode} ===\n")
        return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
