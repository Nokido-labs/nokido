"""NR 13/12 (owner « les llm du hub doivent facilement s'identifier pour au moins se differencier facilement, la chaine
de parent doit etre plus predictive ») : pid 21660 = agy.exe, enfant de l'executeur AGY, n'etait identifie qu'en
remontant les parents, sans agent ni tache. Le pouls de l'executeur porte deja agent, taches_en_cours et enfants."""
import time

from tools import forge_process_inventory as I


def _cas(taches, nom="agy.exe"):
    t = time.time()
    vivants = {21660: {"nom": nom, "ppid": 7860, "cree": t - 60}, 7860: {"nom": "python.exe", "ppid": 1, "cree": t - 200}}
    batt = {7860: {"identite": "task_executor_antigravity", "agent": "ANTIGRAVITY", "taches_en_cours": taches,
                   "enfants": [21660], "ts": t - 5}}
    return I.identifier_processus(vivants, {}, {}, batt, maintenant=t)


def test_cli_agent_identifie_par_agent_et_tache():
    ids, non = _cas(["job_f191917d"])
    assert ids[21660]["identite"] == "ANTIGRAVITY tache job_f191917d (via task_executor_antigravity)"
    assert ids[21660]["preuve"] == "battement_enfant" and 21660 not in [n["pid"] for n in non]


def test_plusieurs_taches_nommees_sans_attribution_au_hasard():
    ids, _ = _cas(["job_a", "job_b"])
    assert ids[21660]["identite"].startswith("ANTIGRAVITY, une des 2 taches job_a,job_b")


def test_les_cli_d_agents_sont_des_runtimes_examines():
    for nom in ("agy.exe", "copilot.exe", "codex.exe", "claude.exe"):
        assert nom in I.RUNTIMES
    ids, _ = _cas(["job_x"], nom="copilot.exe")
    assert ids[21660]["identite"].startswith("ANTIGRAVITY tache job_x")
