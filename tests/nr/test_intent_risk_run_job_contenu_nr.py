"""NR 14/12 (choix owner « scanner le contenu au lancement ») : un script écrit dans C:/tmp puis lancé par
`run action=run_job path=...` n'était jugé que sur son CHEMIN ; une commande destructive écrite dedans n'était
jamais vue par le repli lexical. Le contenu du script (borné) est désormais soumis aux mêmes motifs que le code de
`run`. Seule l'action run_job lit le fichier ; un fichier illisible ne fait pas tomber le garde.
Aucun motif n'est écrit en clair : chaînes construites par concaténation.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_intent_risk as fir  # noqa: E402

DESTRUCTIF = "import shutil\nshutil." + "rm" + "tree('C:/projet')\n"
ANODIN = "print('bilan')\n"


def _appel(**args):
    return [{"name": "run", "arguments": args}]


def test_contenu_destructif_du_script_run_job_est_vu(tmp_path):
    p = tmp_path / "job.py"
    p.write_text(DESTRUCTIF, encoding="utf-8")
    assert fir._correspondance_lexicale(_appel(action="run_job", path=str(p))) is not None


def test_script_anodin_ne_correspond_pas(tmp_path):
    p = tmp_path / "job.py"
    p.write_text(ANODIN, encoding="utf-8")
    assert fir._correspondance_lexicale(_appel(action="run_job", path=str(p))) is None


def test_seul_run_job_lit_le_fichier(tmp_path):
    p = tmp_path / "job.py"
    p.write_text(DESTRUCTIF, encoding="utf-8")
    assert fir._correspondance_lexicale(_appel(action="job_status", path=str(p))) is None


def test_fichier_absent_ne_fait_pas_tomber_le_garde(tmp_path):
    assert fir._correspondance_lexicale(_appel(action="run_job", path=str(tmp_path / "absent.py"))) is None
