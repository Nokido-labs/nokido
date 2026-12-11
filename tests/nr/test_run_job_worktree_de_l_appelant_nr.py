"""NR -- `run_job` lance un script du worktree de l'agent APPELANT, et de lui seul (decision owner du 2026-11-19).

Mesure 19/11 (job_be901266) : Codex a rendu ERR_INTERNAL sans rien produire, 88 369 jetons depenses -- « les instructions
du worktree interdisent toute commande shell, tandis que le run_job du hub ne peut lancer que des scripts sous C:/tmp ou a
la racine Nokido, pas dans ce worktree ». Aucune tache « code + test rouge d'abord » ne lui etait donc possible.
L'owner a choisi, au choix multiple : « Etendre run_job a son worktree » (plutot qu'autoriser un shell dans le worktree) :
les tests passent par le hub, journalises et soumis aux gardes.

Borne tenue ici : un agent n'ouvre que SON worktree. CONTROL != OWNERSHIP -- pouvoir lancer un job n'autorise pas a
executer le code d'un autre agent ; sans identite d'appelant, aucun worktree n'est ouvert.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from nokido_agent.app import forge_job_runner as J  # noqa: E402


def _arbre(tmp_path):
    racine = tmp_path / "Script python IA" / "Nokido"
    racine.mkdir(parents=True)
    wt = tmp_path / "Script python IA" / "nokido_worktrees"
    for rel in ("taches/codex_ab12cd34ef56/tests/t.py", "codex/outil.py", "taches/vibe_99/x.py",
                "taches/antigravity_77/y.py"):
        p = wt / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("print('ok')\n", encoding="utf-8")
    (racine / "tools").mkdir()
    (racine / "tools" / "z.py").write_text("print('ok')\n", encoding="utf-8")
    return racine, wt


def test_les_racines_historiques_restent_ouvertes(tmp_path):
    racine, _ = _arbre(tmp_path)
    assert J.refus_script((racine / "tools" / "z.py").resolve(), racine, None) is None
    assert J.refus_script(Path("C:/tmp/laforge_jobs/a.py").resolve(), racine, None) is None


def test_un_agent_lance_un_script_de_son_worktree_de_tache(tmp_path):
    racine, wt = _arbre(tmp_path)
    cible = (wt / "taches" / "codex_ab12cd34ef56" / "tests" / "t.py").resolve()
    for agent in ("CODEX", "codex", "agt_codex"):
        assert J.refus_script(cible, racine, {"LAFORGE_AGENT": agent}) is None, agent


def test_un_agent_lance_un_script_de_son_worktree_dedie(tmp_path):
    racine, wt = _arbre(tmp_path)
    assert J.refus_script((wt / "codex" / "outil.py").resolve(), racine, {"LAFORGE_AGENT": "CODEX"}) is None


def test_un_agent_ne_lance_pas_le_script_d_un_autre(tmp_path):
    racine, wt = _arbre(tmp_path)
    motif = J.refus_script((wt / "taches" / "vibe_99" / "x.py").resolve(), racine, {"LAFORGE_AGENT": "CODEX"})
    assert motif and "worktree" in motif


def test_sans_identite_aucun_worktree_n_est_ouvert(tmp_path):
    racine, wt = _arbre(tmp_path)
    cible = (wt / "taches" / "codex_ab12cd34ef56" / "tests" / "t.py").resolve()
    assert J.refus_script(cible, racine, None)
    assert J.refus_script(cible, racine, {"LAFORGE_AGENT": ""})


def test_une_remontee_de_chemin_ne_franchit_pas_la_borne(tmp_path):
    racine, wt = _arbre(tmp_path)
    ruse = (wt / "taches" / "codex_ab12cd34ef56" / ".." / "vibe_99" / "x.py").resolve()
    assert J.refus_script(ruse, racine, {"LAFORGE_AGENT": "CODEX"})


def test_un_prefixe_de_nom_n_est_pas_une_identite(tmp_path):
    """« CODE » ne doit pas ouvrir le worktree de « codex_... »."""
    racine, wt = _arbre(tmp_path)
    cible = (wt / "taches" / "codex_ab12cd34ef56" / "tests" / "t.py").resolve()
    assert J.refus_script(cible, racine, {"LAFORGE_AGENT": "CODE"})


def test_ailleurs_reste_refuse(tmp_path):
    racine, _ = _arbre(tmp_path)
    motif = J.refus_script((tmp_path / "ailleurs.py").resolve(), racine, {"LAFORGE_AGENT": "CODEX"})
    assert motif and "C:/tmp" in motif
