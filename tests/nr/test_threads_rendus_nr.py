# -*- coding: utf-8 -*-
"""NR -- les fichiers chauds RENDENT leurs threads (garde bloquant, par fichier).

La mesure du pre-vol du 14/11 (journal `sandbox/threads_fuyants.jsonl`, garde
NON bloquant `tests/nr/_garde_threads.py`) a montre des modules de tests qui
laissent derriere eux un thread vivant : EcrivainDiffere (blackboard),
`ui_gen` (borne generate_ui), IdleWatchdog / PayloadCacheRefresh / QueueListener
(spawn_swarm), le pool semantique `rag-sem`, le fil `opencode-prompt`. Un fil
qui survit a son fichier pollue tous les suivants du MEME process (mesure deja
payee : lecture de HUB_JWT_SECRET par forge_jwt_router depuis le thread d'un
test anterieur, famille B du pre-vol job_78ff0afe59db). La mesure existe ; ce
NR transforme la mesure en contrat.

CONTRAT. Chaque fichier chaud est rejoue SEUL dans un pytest sous-processus :
les fils releves ne peuvent venir que de CE fichier, jamais d'un voisin. Un
garde minimal embarque dans CE fichier (charge comme plugin via
`-p test_threads_rendus_nr`, arme par `NR_GARDE_THREADS=1`) parcourt en fin de
session `threading.enumerate()` et ecrit la liste des fils vivants NON daemon
hors MainThread dans `NR_GARDE_THREADS_SORTIE`. Le NR echoue s'il en reste, en
NOMMANT le fil et en collant la sortie du sous-processus.

* fils daemon ignores : leur contrat est de ne jamais bloquer l'arret du
  processus ; ce sont les fils non daemon qui appellent le join a l'exit.
* fils `pytest_timeout` ignores : minuteur du test en cours, outil de la suite
  (bruit deja mesure au pre-vol job_78cd46c44b2d, threads_fuyants.jsonl).
* `timeout=` sur CHAQUE subprocess.run : un fichier qui ne rend pas la main au
  process est lui-meme une fuite.
* basetemp COURT (`tempfile.mkdtemp`, jamais sous tmp_path) : chemins Windows
  courts, et zero pollution du depot par le cache pytest.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import pytest

ICI = Path(__file__).resolve().parent

GUARD_ENV = "NR_GARDE_THREADS"
SORTIE_ENV = "NR_GARDE_THREADS_SORTIE"
# Le garde ne doit jamais empecher un module de tourner : un fils qui refuserait
# de mourir dans les bornes est une fuite aussi (le test la dira).
_TIMEOUT_PAR_FICHIER_S = float(os.environ.get("NR_THREADS_TIMEOUT_S", "120"))

FICHIERS_CHAUDS = (
    "test_blackboard_roadmap_clos_observation_nr.py",
    "test_ui_generate_borne_charge_nr.py",
    "test_spawn_swarm_confinement_tache_nr.py",
    "test_rag_timeout_reel_nr.py",
    "test_quota_debit_vs_epuisement_nr.py",
)


# --------------------------------------------------------------- garde (plugin)

def pytest_sessionfinish(session, exitstatus):
    """Plugin minimal de fin de session : nommer ce qui n'est pas rendu.

    Arme SEULEMENT dans le sous-processus (NR_GARDE_THREADS=1) ; dans le process
    qui fait tourner CE NR, la variable est absente et le hook ne fait rien."""
    if os.environ.get(GUARD_ENV) != "1":
        return
    fuyants = []
    for t in threading.enumerate():
        if t is threading.main_thread() or t.daemon or not t.is_alive():
            continue
        if t.name.startswith("pytest_timeout"):
            continue
        cible = getattr(t, "_target", None)
        fuyants.append({"nom": t.name,
                        "cible": "%s.%s" % (getattr(cible, "__module__", "?"),
                                            getattr(cible, "__qualname__", repr(cible)))
                                   if cible is not None else type(t).__qualname__})
    chemin = os.environ.get(SORTIE_ENV, "")
    if chemin:
        try:
            Path(chemin).write_text(json.dumps({"fuyants": fuyants}, ensure_ascii=False),
                                    encoding="utf-8")
        except Exception:  # noqa: BLE001 - muet : le NR verifie la presence du fichier
            pass
    if fuyants:
        print("\nNR_GARDE_THREADS fils non daemon encore vivants : %s" % fuyants)


# ------------------------------------------------------------------- le NR

def _rejouer_seul(nom_fichier: str, tmpdir: Path) -> dict:
    """Rejoue UN fichier de test dans un sous-processus et rend son verdict de fils."""
    cible = str(ICI / nom_fichier)
    verdict = tmpdir / ("%s.verdict.json" % Path(nom_fichier).stem)
    env = os.environ.copy()
    env[GUARD_ENV] = "1"
    env[SORTIE_ENV] = str(verdict)
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (str(ICI), env.get("PYTHONPATH", "")) if p)

    cmd = [sys.executable, "-m", "pytest", cible, "-q",
           "-p", "no:cacheprovider", "-o", "addopts=",
           "-p", "test_threads_rendus_nr",
           "--basetemp=" + str(tempfile.mkdtemp(prefix="nr_threads_basetemp_"))]
    detail = ""
    try:
        p = subprocess.run(cmd, timeout=_TIMEOUT_PAR_FICHIER_S, cwd=tempfile.mkdtemp(),
                           env=env, capture_output=True, text=True, errors="replace")
    except subprocess.TimeoutExpired:
        return {"fuyants": [], "ecrit": False,
                "detail": "ne rend pas la main au process en %g s" % _TIMEOUT_PAR_FICHIER_S}
    if p.returncode != 0:
        detail = "pytest rc=%d\n%s" % (p.returncode, (p.stdout or "")[-1500:] + (p.stderr or "")[-800:])
    if not verdict.exists():
        return {"fuyants": [], "ecrit": False,
                "detail": detail or "garde muet : verdict absent"}
    try:
        return {"fuyants": json.loads(verdict.read_text(encoding="utf-8"))["fuyants"],
                "ecrit": True, "detail": detail}
    except Exception as e:  # noqa: BLE001
        return {"fuyants": [], "ecrit": False,
                "detail": detail or "verdict illisible (%s)" % e}


@pytest.mark.timeout(600)
def test_les_fichiers_chauds_rendent_leurs_threads():
    with tempfile.TemporaryDirectory(prefix="nr_threads_verdicts_") as tmp:
        tmpdir = Path(tmp)
        coupables = []
        for nom in FICHIERS_CHAUDS:
            v = _rejouer_seul(nom, tmpdir)
            if not v["ecrit"]:
                coupable = "%s : mesure impossible -- %s" % (nom, v["detail"])
            elif v["fuyants"]:
                coupable = "%s : fils NON rendus -> %s" % (
                    nom, [f["nom"] + " (" + f["cible"] + ")" for f in v["fuyants"]])
            else:
                coupable = None
            if coupable:
                coupables.append(coupable)
                print("[FUIT THREADS] %s" % coupable)
            elif v["detail"]:
                # pytest rouge mais fils propres : la mesure tient, le NR ne juge
                # que les threads ; le rouge est redevable au fichier lui-meme.
                print("[threads rendus] %s (pytest rouge, hors contrat fils : %s)"
                      % (nom, v["detail"][:200].replace("\n", " | ")))
            else:
                print("[threads rendus] %s" % nom)
        assert not coupables, (
            "des fils survivent a leur fichier de test (contrat : chaque module rend "
            "ses threads non daemon, mesure pre-vol 14/11) :\n" + "\n".join(coupables)
        )
