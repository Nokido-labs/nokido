"""NR 04/12 (décision owner « moelle des veilles », P0 geste 4) : le modèle ne recevait que des références
`fichier:ligne` (_contexte_du_vivant), jamais le code. Le dossier anatomique joint le CORPS réel des définitions
citées (ast : de lineno à end_lineno), lignes numérotées, borné et la borne DIT ce qu'elle n'a pas montré."""
import inspect

from nokido_agent.app import forge_watch_agent as W

CODE = "import os\n\n\ndef selection_tournoi(pop, k=4):\n    '''garde les k meilleurs'''\n    return sorted(pop)[:k]\n"


def test_le_dossier_joint_le_corps_numerote(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "forge_x.py").write_text(CODE, encoding="utf-8")
    d = W._dossier_code(["`app/forge_x.py:4` selection_tournoi (Cognition)"], racine=tmp_path, budget=4000)
    assert "app/forge_x.py:4-6" in d, d
    assert "4 | def selection_tournoi(pop, k=4):" in d and "6 |     return sorted(pop)[:k]" in d, d


def test_la_borne_dit_ce_qu_elle_tait(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "forge_x.py").write_text(CODE, encoding="utf-8")
    d = W._dossier_code(["`app/forge_x.py:4` selection_tournoi (Cognition)"] * 3, racine=tmp_path, budget=150)
    assert "NON montr" in d, d


def test_reference_illisible_dite(tmp_path):
    d = W._dossier_code(["`app/absent.py:9` f (X)"], racine=tmp_path, budget=4000)
    assert "ILLISIBLE" in d, d


def test_la_voie_d_analyse_joint_le_dossier():
    assert "_dossier_code(" in inspect.getsource(W.candidat_depuis_brouillon)
