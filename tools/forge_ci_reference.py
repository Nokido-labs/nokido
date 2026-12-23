"""tools/forge_ci_reference.py - CI de REFERENCE d'un sha, en UN etage par defaut.

POURQUOI (owner 2026-10-15 : « les accelerations CI oui bien sur »). Jusqu'ici chaque CI de
reference etait un script recopie par sha (32 copies `C:/tmp/corrections/ci_reference_<sha>.py`
le 15/10) qui jouait DEUX etages : `ci_local --reference SHA --no-tests --no-mutation` (les
gates), puis `--turbo` complet -- qui REJOUAIT toutes les gates, ui-acceptance compris
(5,5 min). Mesure du 15/10 : ~27 min, dont ~8 min de gates en double.
`ci_local` n'arrete rien sur une gate rouge (gates, mutation, pytest et UI s'enchainent, le
resume final juge) : l'etage 1 n'evitait que le cout des tests quand une gate est rouge. Un
seul etage rend le meme verdict ~8 min plus tot quand tout est vert ; `--deux-etages` garde
l'ancienne forme pour un lot a risque.

⚠️ AUCUNE CI de reference sans GO explicite de l'owner (regle du 14/10) : cet outil ne se
lance jamais de lui-meme.

Usage :
    run_job script=tools/forge_ci_reference.py script_args="--sha <SHA>"
    run_job script=tools/forge_ci_reference.py script_args="--sha <SHA> --deux-etages"
Journaux entiers : <dossier>/ci_<etage>_<sha>.txt ; lignes de verdict sur stdout.
"""
# nokido-compte: hors_ligne  -- cree un worktree git ; online = REFUS `.git/worktrees: Permission denied` (15/10)
from __future__ import annotations

__FORGE_COLOR__ = "qualite/ci-de-reference : certifie un sha en un etage"

import argparse
import contextlib
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOSSIER_DEFAUT = r"C:/tmp/corrections"
CLES = ("[preuve]", "[etage0]", "Tous les gates","FAIL (", "SUITE_", " failed", "CONFORME", "CAPTURED", "[turbo]",
        "[repris")


def plan(sha: str, deux_etages: bool = False) -> list:
    """[(etage, arguments de ci_local, delai_s)] -- la forme est testee sans rien lancer."""
    complete = ("complete", ["--reference", sha, "--turbo"], 7200)
    if not deux_etages:
        return [complete]
    return [("gates", ["--reference", sha, "--no-tests", "--no-mutation"], 3000), complete]


WORKFLOW = ROOT / ".github" / "workflows" / "ci-selfhosted.yml"
VERDICTS_CERTIFIABLES = ("REPRISE_POSSIBLE", "REJEU_CERTIFIABLE", "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME")
VERDICTS_REFUSES = ("REJEU_NON_CERTIFIABLE", "ILLISIBLE")


def racine_preuves_workflow(workflow: Path = WORKFLOW) -> str:
    """Racine des preuves partagees LUE dans le workflow (jamais inventee). Levee ValueError si absente ou ambigue."""
    import re
    try:
        texte = workflow.read_text(encoding="utf-8")
    except OSError as e:
        raise ValueError("workflow illisible (%s)" % type(e).__name__) from e
    valeurs = set(re.findall(r"NOKIDO_PREUVES_PARTAGEES:\s*'([^']+)'", texte))
    if len(valeurs) != 1:
        raise ValueError("NOKIDO_PREUVES_PARTAGEES du workflow absente ou ambigue : %s" % sorted(valeurs))
    return valeurs.pop()


def _env_voie(racine: str) -> dict:
    """Environnement de la voie officielle : racine du workflow ; le turbo xdist reste interdit."""
    env = dict(os.environ, NOKIDO_PREUVES_PARTAGEES=racine)
    env.pop("NOKIDO_CI_TURBO_XDIST", None)
    return env


def lire_verdict_preflight(lignes: list, rc: int) -> tuple:
    """(verdict, motif) lu sur la DERNIERE ligne machine `PREFLIGHT_VERDICT=` ; ILLISIBLE si absente, inconnue
    ou contredite par le rc (0 certifiable, 2 non certifiable, 3 illisible)."""
    verdict = None
    for ligne in lignes:
        if ligne.startswith("PREFLIGHT_VERDICT="):
            verdict = ligne.split("=", 1)[1].strip()
    if verdict is None:
        return "ILLISIBLE", "ligne PREFLIGHT_VERDICT= absente (rc=%s)" % rc
    attendu = 0 if verdict in VERDICTS_CERTIFIABLES else 2 if verdict == "REJEU_NON_CERTIFIABLE" else 3 \
        if verdict == "ILLISIBLE" else None
    if attendu is None:
        return "ILLISIBLE", "verdict inconnu %r" % verdict
    if attendu != rc:
        return "ILLISIBLE", "rc=%s contredit le verdict %s (attendu %s)" % (rc, verdict, attendu)
    return verdict, ""


LOCK_JUGE = "requirements.nokido_py314.lock"


def _env_isole_pret(sha: str, racine=None, lire_au_sha=None, relever=None) -> tuple:
    """(ok, motif) : l'env isole du lock AU SHA existe et reconcilie. Lecture seule, ne construit rien.

    22/12 : deux CI de 1 h a 1 h 30 vertes mais non signables (job_565e3d862ae7, job_308a0bb8cc0d). Lock neuf, job sans
    reseau : construction en ECHEC, suite jouee quand meme, `dependency_match` ILLISIBLE dans la preuve."""
    import tempfile
    from forge_ci_lock import cle_env, lire_lock, reconcilier, releve_env
    remede = "construire l'env isole dans un job online (forge_ci_lock.assurer_env), puis relancer"
    if lire_au_sha is None:
        def lire_au_sha(s):
            r = subprocess.run(["git", "-c", "safe.directory=*", "show", "%s:%s" % (s, LOCK_JUGE)], cwd=ROOT,
                               capture_output=True, timeout=60)
            return r.stdout if r.returncode == 0 else None
    try:
        octets = lire_au_sha(sha)
        if not octets:
            return False, "%s illisible au sha" % LOCK_JUGE
        with tempfile.TemporaryDirectory(prefix="lock_sha_") as d:
            f = Path(d) / LOCK_JUGE
            f.write_bytes(octets)
            lock, motif = lire_lock(f)
        if lock is None:
            return False, "lock illisible (%s)" % motif
        cle = cle_env(lock, "%d.%d.%d" % sys.version_info[:3])
        base = Path(racine) if racine else Path(ROOT) / "sandbox" / "env_lock"
        exe = base / cle / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        if not exe.exists():
            return False, "env isole %s ABSENT -- %s" % (cle, remede)
        match, _det = reconcilier(lock, (relever or releve_env)(exe, subprocess.run))
    except Exception as e:  # noqa: BLE001 - non mesure = refus, jamais un feu vert
        return False, "env isole NON MESURE (%s)" % type(e).__name__
    if match != "CONFORME":
        return False, "env isole %s %s -- %s" % (cle, match, remede)
    return True, "env isole %s CONFORME" % cle


def preflight(sha: str, env: dict, dossier: Path, executer=subprocess.run) -> tuple:
    """Premier etage : `ci_local --preflight --reference SHA --env-lock` (lecture seule, borne courte)."""
    try:
        r = executer([sys.executable, "tools/ci_local.py", "--preflight", "--reference", sha, "--env-lock"],
                     cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=600, env=env)
    except Exception as e:  # noqa: BLE001
        return "ILLISIBLE", "preflight non execute (%s)" % type(e).__name__
    sortie = (r.stdout or "") + "\n" + (r.stderr or "")
    try:
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / ("ci_preflight_%s.txt" % sha)).write_text(sortie, encoding="utf-8")
    except OSError:
        pass  # muet-ok : le journal est un confort, le verdict est lu en memoire
    return lire_verdict_preflight(sortie.splitlines(), r.returncode)


_EXTRAIT_DE_SOURCE = re.compile(r"^\s*\d+\s*\|")


def ligne_cle(ligne: str) -> bool:
    """Ligne de VERDICT a relayer : `[preuve]` ou un mot de CLES -- jamais un extrait de source cite par un outil
    (`353 |     failed = [...]`, mesure CI 732b25de9 du 12/12 : des dizaines de lignes de code relayees comme verdicts)."""
    if _EXTRAIT_DE_SOURCE.match(ligne):
        return False
    return "[preuve]" in ligne or (any(k in ligne for k in CLES) and "ci_proof.json" not in ligne)


def executer_flux(cmd: list, cwd, env: dict, delai: float, fichier: Path, battement_s: float = 60.0,
                  ecrire=print, horloge=None):
    """Lance `cmd` et relaie sa sortie AU FIL DE L'EAU (EXG-14, Lot 0a).

    Chaque ligne va aussitot dans `fichier` (flush) ; les lignes de verdict (CLES, `[preuve]`) sont affichees
    tout de suite ; sans ligne cle pendant `battement_s`, un battement `[progression]` dit que le processus vit,
    combien de lignes il a produites et sa derniere ligne. Depassement de `delai` : le processus est tue (son
    Job Object emporte ses enfants) et `subprocess.TimeoutExpired` est levee, comme `subprocess.run`.
    Rend un objet a `returncode` / `stdout` / `stderr`, meme forme que `subprocess.run`."""
    import queue
    import threading
    import time
    import types
    horloge = horloge or time.monotonic
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", bufsize=1)
    q: "queue.Queue" = queue.Queue()

    def _lire():
        for ligne in p.stdout:
            q.put(ligne.rstrip("\r\n"))
        q.put(None)

    threading.Thread(target=_lire, daemon=True).start()
    lignes: list = []
    debut = horloge()
    dernier_signe = debut
    with open(fichier, "w", encoding="utf-8") as fh:
        while True:
            try:
                ligne = q.get(timeout=min(5.0, battement_s))
            except queue.Empty:
                ligne = False
            maintenant = horloge()
            if ligne is None:
                break
            if ligne is not False:
                lignes.append(ligne)
                fh.write(ligne + "\n")
                fh.flush()
                if ligne_cle(ligne):
                    ecrire("[ci] " + ligne[:260], flush=True)
                    dernier_signe = maintenant
            if maintenant - dernier_signe >= battement_s:
                ecrire("[progression] ci_local pid=%s vivant, %d ligne(s), %d s ; derniere : %s"
                       % (p.pid, len(lignes), int(maintenant - debut), (lignes[-1] if lignes else "-")[:160]),
                       flush=True)
                dernier_signe = maintenant
            if maintenant - debut > delai:
                p.kill()
                ecrire("[progression] DELAI %d s depasse : ci_local tue (pid=%s)" % (delai, p.pid), flush=True)
                raise subprocess.TimeoutExpired(cmd, delai, output="\n".join(lignes))
    rc = p.wait()
    return types.SimpleNamespace(returncode=rc, stdout="\n".join(lignes), stderr="")


def jouer(etage: str, args: list, delai: int, sha: str, dossier: Path, executer=subprocess.run,
          env_extra: dict = None, sortie: list = None) -> int:
    # La CI de reference juge HEAD (baseline) : ses echecs nourrissent le self-patcher en REL, ecrits HORS du worktree
    # de preuve, dans le bac a sable du depot principal (owner 26/10 ; un candidat juge ne pose jamais ce role).
    env = dict(env_extra if env_extra is not None else os.environ,
               LAFORGE_PREUVE_ROLE="baseline", LAFORGE_REL_OUTBOX=str(ROOT / "sandbox"))
    dossier.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "tools/ci_local.py", *args]
    if executer is subprocess.run:
        # EXG-14 (SPEC CI rev5) : `capture_output` gardait TOUTE la sortie jusqu'a la fin -- 60 min de journal
        # muet sur la CI 898fa4736 (12/12). La sortie est desormais relayee au fil de l'eau.
        r = executer_flux(cmd, ROOT, dict(env, PYTHONUNBUFFERED="1"), delai,
                          dossier / ("ci_%s_%s.flux.txt" % (etage, sha)))
    else:
        r = executer(cmd, cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=delai, env=env)
    lignes = ((r.stdout or "") + "\n" + (r.stderr or "")).splitlines()
    if sortie is not None:
        sortie.extend(lignes)
    (dossier / ("ci_%s_%s.txt" % (etage, sha))).write_text("\n".join(lignes), encoding="utf-8")
    cles = [l for l in lignes if "[preuve]" in l or (any(k in l for k in CLES) and "ci_proof.json" not in l)]
    print("===== %s rc=%s (%d lignes)" % (etage, r.returncode, len(lignes)), flush=True)
    print("\n".join(x[:260] for x in cles[-40:]) or "(aucune ligne de verdict)", flush=True)
    return r.returncode


# Temoin « CI de reference EN COURS » (15/10) : la regle owner « aucune charge de ma part pendant une CI » (payee
# 2x le 29/09) n'etait qu'ecrite -- le 15/10, trois sessions pytest de l'agent ont tourne pendant la suite pure, et un
# worker xdist s'est ecrase (cause non etablie, chevauchement etabli). Le gate de capacites lit ce temoin et refuse
# la charge tant que le processus qui l'a pose VIT (pid + heure de creation : un pid reutilise ne compte pas).
TEMOIN_CI = ROOT / "sandbox" / "ci_reference_en_cours.json"


def poser_temoin(sha: str, chemin: Path = TEMOIN_CI) -> bool:
    import json
    import os
    import time
    try:
        import psutil
        cree = psutil.Process(os.getpid()).create_time()
    except Exception:  # noqa: BLE001  # muet-ok : sans heure de creation, le gate retombe sur l'age du temoin
        cree = None
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps({"pid": os.getpid(), "cree": cree, "sha": sha, "debut": time.time()}),
                          encoding="utf-8")
        return True
    except OSError as exc:
        print("[temoin] NON pose (%s) : le gate ne saura pas qu'une CI tourne" % type(exc).__name__, flush=True)
        return False


def retirer_temoin(chemin: Path = TEMOIN_CI) -> None:
    try:
        chemin.unlink(missing_ok=True)
    except OSError as exc:
        print("[temoin] NON retire (%s) : le gate le jugera perime par le pid" % type(exc).__name__, flush=True)


# Lot 0a (SPEC CI rev5, EXG-17/EXG-18) -- sur 33 CI de reference des 08-12/12 : 16 sans AUCUNE preuve (cause
# ILLISIBLE), 2 doublons sur le meme sha. Le temoin n'etait qu'un `write_text` : rien ne refusait un 2e lancement.
JOURNAL_RUNS = ROOT / "sandbox" / "ci_reference_runs.jsonl"


def _horodatage() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ram_libre_mb():
    try:
        import psutil
        return int(psutil.virtual_memory().available // (1024 * 1024))
    except Exception:  # noqa: BLE001  # muet-ok : None = NON_MESURE dans la trace, jamais une valeur inventee
        return None


def _pid_vivant(pid, cree):
    """True / False / None (ILLISIBLE). Un pid reutilise (heure de creation differente) ne compte pas."""
    try:
        import psutil
    except ImportError:
        return None
    try:
        p = psutil.Process(int(pid))
        if cree is not None and abs(p.create_time() - float(cree)) > 1.0:
            return False
        return True
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True   # le processus EXISTE : on ne le declare pas mort faute de pouvoir le lire
    except (TypeError, ValueError):
        return None


def instantane_arbre(racine: Path = ROOT, executer=subprocess.run) -> dict:
    """T0/T_fin (SPEC rev5 Lot 0a point 2) : HEAD, empreinte de `git status --porcelain` et des lockfiles de la
    racine. Un champ illisible vaut None (NON_MESURE), jamais une empreinte inventee."""
    import hashlib

    # 13/12 (job_4377457813d5) : la CI tourne sous LaForgeSbxOffline, le depot appartient a l'owner -> git refusait
    # (« dubious ownership », rc 128) et head/statut valaient NON_MESURE sur TOUTES les CI de reference. L'exception
    # vise CETTE racine seule (forme de forge_git_egress), jamais le joker `*`.
    _exception = "safe.directory=%s" % Path(racine).as_posix()

    def _git(*a):
        try:
            r = executer(["git", "-c", _exception, *a], cwd=str(racine), capture_output=True, text=True,
                         errors="replace", timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout if r.returncode == 0 else None

    head = _git("rev-parse", "HEAD")
    statut = _git("status", "--porcelain", "--untracked-files=no")
    locks = {}
    for f in sorted(Path(racine).glob("requirements*.lock")):
        try:
            locks[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()[:16]
        except OSError:
            locks[f.name] = None
    return {"head": head.strip() if head else None,
            "statut": hashlib.sha256(statut.encode("utf-8")).hexdigest()[:16] if statut is not None else None,
            "locks": locks}


def comparer_instantanes(t0: dict, t_fin: dict) -> str:
    """'INCHANGE', 'MUTATION: <champs>' ou 'NON_MESURE: <champs>' (un None n'est jamais lu comme inchange)."""
    illisibles = [k for k in ("head", "statut") if t0.get(k) is None or t_fin.get(k) is None]
    illisibles += ["lock %s" % n for n in set(t0.get("locks", {})) | set(t_fin.get("locks", {}))
                   if t0.get("locks", {}).get(n) is None or t_fin.get("locks", {}).get(n) is None]
    if illisibles:
        return "NON_MESURE: " + ", ".join(sorted(illisibles))
    changes = [k for k in ("head", "statut", "locks") if t0.get(k) != t_fin.get(k)]
    return "MUTATION: " + ", ".join(changes) if changes else "INCHANGE"


def tracer_run(evt: dict, journal: Path = JOURNAL_RUNS) -> bool:
    """EXG-18 : une ligne JSON par evenement de run (STARTING, TERMINAL, ORPHELIN, TEMOIN_ORPHELIN), flushee."""
    import json
    try:
        journal.parent.mkdir(parents=True, exist_ok=True)
        with open(journal, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(evt, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return True
    except OSError as e:
        print("[trace] NON ecrite (%s) : ce run ne laissera pas de trace lisible" % type(e).__name__, flush=True)
        return False


def runs_orphelins(journal: Path = JOURNAL_RUNS) -> list:
    """Runs STARTING sans TERMINAL ni ORPHELIN : leur coordinateur est mort sans pouvoir ecrire sa fin.

    A n'appeler que verrou TENU : un run vivant concurrent est alors impossible, un STARTING ouvert est orphelin."""
    import json
    try:
        lignes = journal.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    except OSError:
        return [{"run_id": "JOURNAL_ILLISIBLE", "sha": None}]
    debuts, clos, illisibles = {}, set(), 0
    for l in lignes:
        try:
            e = json.loads(l)
        except ValueError:
            illisibles += 1  # une ligne tronquee (ecriture coupee) : comptee et dite, jamais avalee
            continue
        if e.get("stage") == "STARTING":
            debuts[e.get("run_id")] = e
        elif e.get("stage") in ("TERMINAL", "ORPHELIN"):
            clos.add(e.get("run_id"))
    if illisibles:
        print("[trace] %d ligne(s) ILLISIBLE(S) dans %s : un run a pu y laisser un STARTING invisible"
              % (illisibles, journal), flush=True)
    return [e for r, e in debuts.items() if r not in clos]


def acquerir_verrou(sha: str, chemin: Path = TEMOIN_CI, journal: Path = JOURNAL_RUNS, log_path="", run_id="",
                    vivant=None) -> tuple:
    """EXG-17 : verrou EXCLUSIF atomique (O_CREAT|O_EXCL) sur le temoin. Rend (acquis, motif).

    Pid du temoin vivant -> refus. Mort -> l'orphelin est ARCHIVE dans le journal des runs puis retire (jamais
    ecrase en silence). Temoin ou vie du pid ILLISIBLE -> refus (UNKNOWN n'est pas NON). Les cles lues par le gate
    de capacites (pid, cree, sha, debut) sont conservees."""
    import json
    import socket
    import time
    vivant = vivant or _pid_vivant
    try:
        import psutil
        cree = psutil.Process(os.getpid()).create_time()
    except Exception:  # noqa: BLE001  # muet-ok : sans heure de creation, le gate retombe sur l'age du temoin
        cree = None
    donnees = {"pid": os.getpid(), "cree": cree, "sha": sha, "debut": time.time(), "started_at": _horodatage(),
               "log_path": str(log_path), "run_id": run_id, "host": socket.gethostname()}
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return False, "dossier du temoin NON creable (%s)" % type(e).__name__
    for _essai in range(2):
        try:
            fd = os.open(str(chemin), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                ancien = json.loads(chemin.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                return False, ("temoin %s ILLISIBLE (%s) : refus -- a diagnostiquer, jamais ecrase en silence"
                               % (chemin, type(e).__name__))
            v = vivant(ancien.get("pid"), ancien.get("cree"))
            if v is None:
                return False, "vie du pid %s du temoin ILLISIBLE : refus" % ancien.get("pid")
            if v:
                return False, ("CI de reference DEJA en cours : pid=%s sha=%s debut=%s journal=%s"
                               % (ancien.get("pid"), ancien.get("sha"), ancien.get("started_at") or ancien.get("debut"),
                                  ancien.get("log_path") or "?"))
            tracer_run({"stage": "TEMOIN_ORPHELIN", "decouvert_le": _horodatage(), "par": run_id,
                        "temoin": ancien}, journal)
            print("[verrou] temoin ORPHELIN (pid %s mort, sha %s) archive puis retire"
                  % (ancien.get("pid"), ancien.get("sha")), flush=True)
            try:
                chemin.unlink()
            except OSError as e:
                return False, "temoin orphelin NON retirable (%s) : refus" % type(e).__name__
            continue
        except OSError as e:
            return False, "temoin NON posable (%s) : refus" % type(e).__name__
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(donnees))
        return True, "verrou pose (pid %s)" % os.getpid()
    return False, "verrou non acquis apres retrait de l'orphelin (course avec un autre lancement)"


def avec_verrou_et_traces(sha: str, dossier: Path, derouler, chemin: Path = TEMOIN_CI,
                          journal: Path = JOURNAL_RUNS, vivant=None,
                          instantane=lambda _x: instantane_arbre()) -> int:
    """EXG-17/18 : verrou exclusif, orphelins nommes, STARTING avant tout worktree, TERMINAL a toute sortie
    observable. Limite physique : si CE processus est tue brutalement, sa fin ne s'ecrit pas -- le lancement
    suivant trouve un STARTING ouvert et le classe ORPHELIN / ILLISIBLE, jamais vert."""
    import time
    run_id = "%s-%d-%d" % (sha[:12], int(time.time()), os.getpid())
    base = {"run_id": run_id, "sha": sha, "pid": os.getpid()}
    ok, motif = acquerir_verrou(sha, chemin, journal, log_path=dossier, run_id=run_id, vivant=vivant)
    if not ok:
        tracer_run(dict(base, stage="STARTING", started_at=_horodatage()), journal)
        tracer_run(dict(base, stage="TERMINAL", ended_at=_horodatage(), terminal_state="REFUS_VERROU", rc=9,
                        cause=motif), journal)
        print("REFUS : %s -- CI de reference NON lancee" % motif, flush=True)
        return 9
    try:
        for o in runs_orphelins(journal):
            tracer_run({"stage": "ORPHELIN", "run_id": o.get("run_id"), "sha": o.get("sha"), "classe": "ILLISIBLE",
                        "decouvert_par": run_id, "decouvert_le": _horodatage()}, journal)
            print("[trace] run %s (sha %s) : STARTING sans TERMINAL -> ILLISIBLE (coordinateur mort sans fin ecrite)"
                  % (o.get("run_id"), str(o.get("sha"))[:12]), flush=True)
        t0 = instantane(None) if instantane else None
        tracer_run(dict(base, stage="STARTING", started_at=_horodatage(), ram_libre_mb=_ram_libre_mb(),
                        dossier=str(dossier), t0=t0), journal)
        etat, rc = "INTERROMPU", None
        try:
            rc = derouler()
            etat = "TERMINE"
            return rc
        except BaseException as e:
            etat = "INTERROMPU:%s" % type(e).__name__
            raise
        finally:
            # TERMINE + rc : le verdict reste dans ci_proof.json, jamais deduit d'ici (rc = signal).
            t_fin = instantane(None) if instantane else None
            arbre = comparer_instantanes(t0, t_fin) if (t0 is not None and t_fin is not None) else "NON_MESURE"
            if arbre != "INCHANGE":
                print("[preuve] arbre/lockfiles pendant le run : %s" % arbre, flush=True)
            tracer_run(dict(base, stage="TERMINAL", ended_at=_horodatage(), terminal_state=etat, rc=rc,
                            t_fin=t_fin, arbre=arbre), journal)
    finally:
        retirer_temoin(chemin)


def generer_link_intoto(step_name: str, command, materials: dict, products: dict, signataire, *,
                        executant_id: str | None = None, signataire_id: str = "hub-control-plane",
                        byproducts: dict | None = None, environment: dict | None = None) -> tuple:
    """INTOTO-SEP-001 (in-toto §1.5.3) : genere et signe un link in-toto depuis le plan de controle,
    JAMAIS par l'executant de l'etape."""
    if not step_name or not str(step_name).strip():
        return None, "INTOTO-SEP-001 : nom d'etape requis"
    if executant_id is not None and str(executant_id).strip().lower() == str(signataire_id or "").strip().lower():
        return None, ("INTOTO-SEP-001 : l'executant (%s) ne peut pas generer ni signer son propre link in-toto"
                      % executant_id)
    try:
        from nokido_agent.app import forge_signature_hub as sh
    except ImportError:
        from app import forge_signature_hub as sh
    link = {
        "_type": "link",
        "name": str(step_name),
        "command": [str(c) for c in (command or ())],
        "materials": dict(materials or {}),
        "products": dict(products or {}),
        "byproducts": dict(byproducts or {}),
        "environment": dict(environment or {}),
    }
    env = sh.emettre_dsse(link, signataire, payload_type=sh.DSSE_PAYLOAD_TYPE_INTOTO)
    return env, None


def signer_run(preuve, run_id: str, signataire, journal: Path = JOURNAL_RUNS, racine: Path = ROOT,
               executer=subprocess.run, racine_preuves=None) -> dict:
    """PRV-001 etape 4 (spec §3 bis) : appele par le PLAN DE CONTROLE (action hub `signer_preuve_ci`, identite HUB),
    jamais par le compte de la CI. Ne croit pas la CI sur parole (INTOTO-SEP-001) : TERMINAL du run relu, arbre
    T0/T_fin INCHANGE, sha du run = target_sha, arbre git RECALCULE ici = observed_tree ; puis `forge_ci_proof.signer`
    (certifie + lien aux octets). Ecrit `<preuve>.jws`, `<preuve>.dsse.json` et `<preuve>.link.dsse.json` a cote.
    NR : tests/nr/test_ci_reference_signer_run_nr.py"""
    import hashlib
    import json
    try:
        import forge_ci_proof as cp
    except ImportError:
        from nokido_agent.tools import forge_ci_proof as cp
    preuve = Path(preuve)

    def refus(motif):
        return {"ok": False, "motif": motif, "run_id": run_id}

    # S3/F2 (FERMETURE_167 lot 1, 15/12) : l'autorite de signature HUB est bornee aux preuves du workflow CANONIQUE.
    # Une preuve hors de `racine_preuves_workflow()` n'est jamais signee, meme si sha et arbre concordent ; racine
    # illisible = refus (jamais de repli). NR tests/nr/test_signer_preuve_hors_racine_refusee_nr.py
    try:
        borne = Path(racine_preuves if racine_preuves is not None else racine_preuves_workflow()).resolve()
    except (ValueError, OSError) as e:
        return refus("racine des preuves du workflow ILLISIBLE (%s) : rien n'est signe" % e)
    if not preuve.resolve().is_relative_to(borne):
        return refus("preuve hors de la racine du workflow canonique (%s) : rien n'est signe" % borne.as_posix())

    try:
        evts = [json.loads(ligne) for ligne in Path(journal).read_text(encoding="utf-8", errors="replace").splitlines()
                if ligne.strip()]
    except (OSError, ValueError) as e:
        return refus("journal des runs illisible (%s) : rien n'est signe" % type(e).__name__)
    terminaux = [e for e in evts if isinstance(e, dict) and e.get("run_id") == run_id and e.get("stage") == "TERMINAL"]
    if not terminaux:
        return refus("run %s sans TERMINAL : fin non ecrite, rien n'est signe" % run_id)
    t = terminaux[-1]
    if t.get("arbre") != "INCHANGE":
        return refus("arbre %s pendant le run : rien n'est signe" % t.get("arbre"))
    try:
        octets = preuve.read_bytes()   # UNE lecture : ces octets sont verifies ET signes (TOCTOU, job_47ed27c40b0b)
        m = json.loads(octets)
    except (OSError, ValueError) as e:
        return refus("preuve illisible (%s) : rien n'est signe" % type(e).__name__)
    if not isinstance(m, dict):   # revue Copilot web 13/12 (S6) : liste/chaine/nombre/null levaient AttributeError
        return refus("preuve %s n'est pas un objet JSON : rien n'est signe" % type(m).__name__)
    sha = str(m.get("target_sha") or "")
    if not sha or str(t.get("sha") or "") != sha:
        return refus("sha du run %s different de target_sha %s : rien n'est signe" % (str(t.get("sha"))[:12], sha[:12]))
    exception = "safe.directory=%s" % Path(racine).resolve().as_posix()
    try:
        r = executer(["git", "-c", exception, "rev-parse", "%s^{tree}" % sha], cwd=str(racine), capture_output=True,
                     text=True, errors="replace", timeout=60)
        arbre_git = r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        arbre_git = None
    if not arbre_git or arbre_git != m.get("observed_tree"):
        return refus("observed_tree %s != arbre git %s recalcule par le plan de controle : rien n'est signe"
                     % (str(m.get("observed_tree"))[:12], str(arbre_git)[:12]))
    jeton, motif = cp.signer(preuve, signataire, arbre=t["arbre"], octets=octets)
    if not jeton:
        return refus(motif)
    env_dsse, motif_dsse = cp.signer_dsse(preuve, signataire, arbre=t["arbre"], octets=octets)
    if not env_dsse:
        return refus(motif_dsse)
    link_dsse, motif_link = generer_link_intoto(
        "ci-reference",
        ["forge_ci_reference", "--sha", sha],
        materials={"source": {"gitCommit": sha, "gitTree": arbre_git}},
        products={preuve.name: {"sha256": hashlib.sha256(octets).hexdigest()}},
        signataire=signataire,
        executant_id="ci-runner",
        signataire_id="hub-control-plane",
        byproducts={"run_id": run_id, "arbre": t["arbre"]},
    )
    if not link_dsse:
        return refus(motif_link)
    jws = preuve.with_suffix(".jws")
    jws.write_text(jeton + "\n", encoding="utf-8")
    dsse_path = preuve.with_suffix(".dsse.json")
    dsse_path.write_text(json.dumps(env_dsse, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    link_path = preuve.with_suffix(".link.dsse.json")
    link_path.write_text(json.dumps(link_dsse, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "jws": str(jws), "dsse": str(dsse_path), "link_dsse": str(link_path),
            "kid": signataire.kid, "sha": sha, "run_id": run_id}


IDENTITE = "CI_REFERENCE"


def _bail(sha: str):
    """Bail de priorite au hub sous l'identite PROPRE de la CI (decision owner 16/10, forme a).

    Mesure 16/10 : bail ARME depuis le 14/10, jamais pris -- la CI, son client prevu, ne le demandait pas.
    Arme, il exige ring <= 3 : CI_REFERENCE est ring 2, jeton FORGE_TOKEN_CI_REFERENCE au coffre. Ne leve
    jamais : une regulation injoignable se DIT et la CI continue sans priorite."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from nokido_agent.app.forge_resource_manager import bail_priorite
    except Exception as e:  # noqa: BLE001
        return contextlib.nullcontext({"ok": False, "error": "REGULATION_INDISPONIBLE(%s)" % type(e).__name__})
    return bail_priorite("CI de reference %s" % sha, classe="court", ttl_s=3600.0, agent=IDENTITE)


def _dire_bail(res) -> str:
    res = res or {}
    b = res.get("bail") or {}
    if b.get("id"):
        # Le bail porte `mode` (ARME | OBSERVATION) ; absent = INCONNU, jamais range d'un cote par defaut.
        return "PRIS %s (%s)" % (b["id"], b.get("mode") or "mode INCONNU")
    return "NON PRIS (%s) -- la CI continue sans priorite" % (res.get("error") or res.get("detail") or "?")


def _audit_manifestes(sha: str) -> tuple:
    """Pre-controle : reutilise la lecture de fraicheur de dist_promotion (aucun second lecteur)."""
    try:
        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        import dist_promotion
        return dist_promotion.audit_manifestes_frais(sha)
    except Exception as e:  # noqa: BLE001
        return False, "lecture de l'audit des manifestes IMPOSSIBLE (%s) -- refus" % type(e).__name__


def _garde_pure(sha: str) -> dict:
    """Garde du push (import, jamais recopiee). Toute exception = ILLISIBLE, jamais un feu vert."""
    try:
        if str(ROOT / "tools") not in sys.path:
            sys.path.insert(0, str(ROOT / "tools"))
        import forge_push_sovereign
        return forge_push_sovereign.verifier_pure_tests_ajoutes("alpha", sha)
    except Exception as e:  # noqa: BLE001
        return {"etat": "ILLISIBLE", "ajoutes": [], "manquants": [],
                "motif": "lecture de la garde-pure IMPOSSIBLE (%s: %s)" % (type(e).__name__, str(e)[:100])}


def _pip_audit_au_sha(sha: str) -> tuple:
    """Pre-controle : le gate pip-audit de ci_local verra-t-il une mesure FRAICHE dans le worktree AU SHA ?

    CI 15c9fbbca (21/12 0 h 52) : rc=1 apres ~100 min, gate critique pip-audit NON MESURE -- le rapport frais
    n'etait pas versionne au sha. On juge la VUE DU SHA, pas l'arbre courant : `rapport_courant()` y prefere un
    rapport de travail non versionne de meme date (faux refus mesure 21/12, job_e92a1a25e1d3). Memes motifs que
    `forge_deps_reconcilier.rapport_courant`, meme horloge que `ci_local._age_mesure` (date du NOM, qui survit au
    checkout), meme seuil `ci_local._AUDIT_FRAICHEUR_J`. Un rapport sans date dans le nom est ignore (son mtime
    de worktree serait « maintenant ») : au pire un refus prudent, jamais un faux OK. Lecture impossible = refus.
    """
    import re as _re  # noqa: PLC0415
    import time  # noqa: PLC0415

    try:
        for d in (ROOT, ROOT / "tools"):
            if str(d) not in sys.path:
                sys.path.insert(0, str(d))
        import ci_local
        from nokido_agent.tools.forge_deps_reconcilier import date_du_nom
        limite = ci_local._AUDIT_FRAICHEUR_J
    except Exception as e:  # noqa: BLE001
        return False, "lecteurs pip-audit ILLISIBLES (%s) -- refus" % type(e).__name__
    try:
        r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "ls-tree", "-r", "--name-only", sha,
                            "--", "sandbox/"], capture_output=True, text=True, errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, "arbre du sha ILLISIBLE (%s) -- refus" % type(e).__name__
    if r.returncode != 0:
        return False, "sha %s ILLISIBLE pour git : %s -- refus" % (sha[:12], (r.stderr or "").strip()[:120])
    motif = _re.compile(r"^sandbox/(pip_audit[^/]*\.json|pip_audit_history/pip_audit_[^/]*\.json)$")
    datees = sorted(((date_du_nom(n), n) for n in (r.stdout or "").splitlines() if motif.match(n.strip())),
                    key=lambda x: x[0] or 0, reverse=True)
    datees = [x for x in datees if x[0] is not None]
    if not datees:
        return False, ("aucun rapport pip-audit DATE versionne au sha %s : le worktree de la reference n'en verra "
                       "aucun -- committer la mesure sous sandbox/pip_audit_history" % sha[:12])
    depuis, nom = datees[0]
    age_j = (time.time() - depuis) / 86400.0
    if age_j > limite:
        return False, "rapport %s au sha vieux de %.1f j (> %d j) : perime -- remesurer puis committer" % (
            nom, age_j, limite)
    return True, "rapport %s versionne au sha, %.1f j (< %d j, date du nom)" % (nom, age_j, limite)


def main(argv=None, executer=subprocess.run, bail=None, audit=None, preflight_actif=None, garde_pure=None,
         pip_audit=None, env_isole=None) -> int:
    ap = argparse.ArgumentParser(description="CI de reference d'un sha (un etage par defaut)")
    ap.add_argument("--sha", required=True, help="sha a certifier (celui qu'on poussera)")
    ap.add_argument("--deux-etages", action="store_true",
                    help="gates seules d'abord ; la suite complete seulement si elles sont vertes")
    ap.add_argument("--dossier", default=DOSSIER_DEFAUT, help="ou ecrire les journaux entiers")
    ap.add_argument("--pre-vol", action="store_true",
                    help="joue les gardes (audit, garde-pure, CHANGELOG, voie, preflight) SANS lancer la suite, sans "
                         "bail ni verrou : memes refus et memes codes qu'au lancement, avant le GO (13/12, F1)")
    a = ap.parse_args(argv)
    sha = (a.sha or "").strip()
    if not sha:
        print("REFUS : --sha vide -- une reference certifie un sha NOMME, jamais l'arbre courant", flush=True)
        return 2
    if executer is subprocess.run and not a.pre_vol:
        # Lot 0a : verrou + traces autour de TOUT le deroule (pre-controles compris) ; un executeur simule n'en pose pas.
        # Un pre-vol n'est pas un run : ni verrou ni trace (NR tests/nr/test_ci_reference_pre_vol_nr.py).
        return avec_verrou_et_traces(sha, Path(a.dossier),
                                     lambda: _derouler(a, sha, executer, bail, audit, preflight_actif, garde_pure,
                                                       pip_audit, env_isole))
    return _derouler(a, sha, executer, bail, audit, preflight_actif, garde_pure, pip_audit, env_isole)


def _derouler(a, sha: str, executer, bail, audit, preflight_actif, garde_pure, pip_audit=None, env_isole=None) -> int:
    dossier = Path(a.dossier)
    # Un test qui simule l'executeur ne lit pas l'audit reel du depot (comme le temoin et le bail).
    if audit is None and executer is subprocess.run:
        audit = _audit_manifestes
    if audit is not None:
        ok_audit, motif = audit(sha)
        if not ok_audit:
            print("REFUS : audit pip-audit des manifestes livres absent/perime -- CI de reference NON lancee "
                  "(la porte du tag la refuserait apres ~3 h) : %s" % motif, flush=True)
            return 3
        print("audit manifestes : %s" % motif, flush=True)
    # 21/12 : la mesure pip-audit que la reference lira AU SHA (meme patron d'injection que `audit`).
    if pip_audit is None and executer is subprocess.run:
        pip_audit = _pip_audit_au_sha
    if pip_audit is not None:
        try:
            ok_pip, motif_pip = pip_audit(sha)
        except Exception as e:  # noqa: BLE001
            ok_pip, motif_pip = False, "lecture IMPOSSIBLE (%s)" % type(e).__name__
        if not ok_pip:
            print("REFUS : mesure pip-audit non lisible AU SHA -- CI de reference NON lancee (le gate critique "
                  "rendrait GATE_NON_MESURE apres la suite) : %s" % motif_pip, flush=True)
            return 10
        print("pip-audit au sha : %s" % motif_pip, flush=True)
    # Garde-pure du push, jouee AVANT toute certification (rejeu 7 : 0b0398f09 certifie 45 min puis refuse au push,
    # 56 NR absents de PURE_TESTS). Meme patron d'injection que `audit` : un executeur simule ne lit pas le depot reel.
    if garde_pure is None and executer is subprocess.run:
        garde_pure = _garde_pure
    if garde_pure is not None:
        v_pure = garde_pure(sha)
        etat = (v_pure or {}).get("etat")
        if etat == "ILLISIBLE" or etat not in ("OK", "RED"):
            print("REFUS : garde-pure ILLISIBLE -- CI de reference NON lancee, le push ne pourrait pas la juger : %s"
                  % ((v_pure or {}).get("motif") or "etat %r" % etat), flush=True)
            return 6
        if etat == "RED":
            print("REFUS : garde-pure RED -- le push refuserait ce sha (rc=7), CI de reference NON lancee. "
                  "NR absents de PURE_TESTS : %s" % ", ".join(v_pure.get("manquants") or []), flush=True)
            return 7
        print("garde-pure : OK (%d NR ajoutes)" % len(v_pure.get("ajoutes") or []), flush=True)
    ch = executer([sys.executable, "tools/forge_changelog.py", "--check", "--jusqua", sha], cwd=ROOT,
                  capture_output=True, text=True, errors="replace", timeout=120)
    dit = ((ch.stdout or ch.stderr) or "").strip()
    if ch.returncode != 0:
        # 11/12 : le rc etait affiche sans refuser ; le push exige pourtant un CHANGELOG a jour. Non mesure = refus.
        print("REFUS : CHANGELOG %s -- CI de reference NON lancee (rc=%s).\n%s" % (
            "INCOMPLET" if ch.returncode == 1 else "NON MESURE", ch.returncode, dit), flush=True)
        return 8
    print("changelog --check rc=0 : %s" % dit[:200], flush=True)
    reelle = executer is subprocess.run   # un test qui simule l'executeur ne pose pas de temoin dans le depot
    try:
        env_voie = _env_voie(racine_preuves_workflow())
    except ValueError as e:
        print("REFUS : %s -- CI de reference NON lancee" % e, flush=True)
        return 4
    # Un executeur simule n'a pas de ci_local : le preflight n'y est joue que sur demande explicite.
    verdict = None
    if preflight_actif if preflight_actif is not None else reelle:
        verdict, motif = preflight(sha, env_voie, dossier, executer)
        print("preflight : %s %s" % (verdict, motif), flush=True)
        if verdict not in VERDICTS_CERTIFIABLES:
            print("REFUS : preflight %s -- CI de reference NON lancee, aucun etage joue. %s" % (verdict, motif),
                  flush=True)
            return 5
        if env_isole is None and reelle:
            env_isole = _env_isole_pret
        if env_isole is not None and verdict == "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME":
            ok_env, motif_env = env_isole(sha)
            if not ok_env:
                print("REFUS : %s -- CI de reference NON lancee (la preuve ne serait pas signable)" % motif_env,
                      flush=True)
                return 11
            print("env isole : %s" % motif_env, flush=True)
    if getattr(a, "pre_vol", False):
        print("PRE-VOL OK : toutes les gardes passent pour %s -- aucun etage lance ; la CI peut demarrer sur GO"
              % sha[:12], flush=True)
        return 0
    etapes = plan(sha, a.deux_etages)
    # --env-lock AVANT --reference : la forme `... --reference SHA --turbo` de l'etage complet est inchangee.
    etapes = [(e, (["--env-lock"] + ar) if e == "complete" else ar, d) for e, ar, d in etapes]
    if verdict == "REPRISE_POSSIBLE":
        # Forme que la garde de ci_local exige : gates seuls (--no-tests, sans --only/--fast) + --reprendre-preuve.
        etapes.insert(0, ("reprise", ["--env-lock", "--reference", sha, "--no-tests", "--reprendre-preuve"], 3000))
        etapes = [x for x in etapes if x[0] != "gates"]
    print("forme : %s" % (" puis ".join(e for e, _a, _d in etapes)), flush=True)
    rc = 0
    if bail is None:
        # Seule une execution REELLE demande le bail : un test qui simule l'executeur n'endort jamais
        # un service du poste.
        bail = _bail if reelle else (lambda _sha: contextlib.nullcontext({"ok": False, "error": "SIMULE"}))
    try:
        with bail(sha) as pris:
            print("bail de priorite : %s" % _dire_bail(pris), flush=True)
            for etage, args, delai in etapes:
                sortie: list = []
                rc = jouer(etage, args, delai, sha, dossier, executer, env_extra=env_voie, sortie=sortie)
                if etage == "reprise":
                    # Preuve reprise = « CERTIFIES » ET `[preuve-reprise] sha=<12>` du sha DEMANDE (jamais un autre).
                    nomme = any("[preuve-reprise] sha=" in l and l.split("sha=", 1)[1].split()[0] == sha[:12]
                                for l in sortie)
                    if rc == 0 and nomme and any("[reprise] gates CERTIFIES" in l for l in sortie):
                        if reelle:
                            _vitalite_ci_reference(0)
                        return 0
                    if rc != 0:
                        print("GATES ROUGES (reprise) : suite complete NON lancee", flush=True)
                        if reelle:
                            _vitalite_ci_reference(rc)
                        return rc
                    # Reprise refusee a l'execution : un vert sans « CERTIFIES » n'est pas une certification.
                    print("reprise NON certifiee a l'execution : rejeu complet", flush=True)
                    continue
                if rc != 0 and etage != "complete":
                    print("GATES ROUGES : suite complete NON lancee", flush=True)
                    if reelle:
                        _vitalite_ci_reference(rc)
                    return rc
            if reelle:
                _vitalite_ci_reference(rc)
            return rc
    finally:
        pass  # le temoin-verrou est pose et retire par avec_verrou_et_traces (Lot 0a)


def _vitalite_ci_reference(rc: int) -> None:
    """Vitalite du pipeline officiel `ci_reference` (config/pipelines_officiels.json, owner 23/11). Jamais bloquant."""
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        except ImportError:
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from app.forge_pipelines_gate import enregistrer_invocation_si_reel as _enreg_pipe
        _enreg_pipe("ci_reference", rc == 0, erreur="" if rc == 0 else f"rc={rc}")
    except Exception:  # noqa: BLE001 - muet-ok : la vitalite ne change jamais le verdict de la CI
        pass


if __name__ == "__main__":
    for _flux in (sys.stdout, sys.stderr):
        if hasattr(_flux, "reconfigure"):
            _flux.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
