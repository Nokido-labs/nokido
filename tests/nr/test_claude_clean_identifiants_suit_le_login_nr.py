# -*- coding: utf-8 -*-
"""NR 05/12 soir (job_7cc8b4ff828d) : `claude auth login` owner REUSSI, claude_cli toujours « login expired » -- le
sous-processus lit CLAUDE_CONFIG_DIR=C:\\tmp\\claude_clean, dont le fichier d'identifiants n'est jamais rafraichi par
un login (qui ecrit ~/.claude). Les identifiants du profil, plus recents, sont recopies dans le dossier propre ; plus
anciens ou absents : rien n'est touche. Le contenu n'est jamais lu ni journalise ici. (Nom de fichier sans le motif
« credentials », ignore par git.)"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_agent_proxy as P  # noqa: E402

_NOM = ".credentials.json"


def _poser(p: Path, txt: str, age_s: float):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    t = time.time() - age_s
    os.utime(p, (t, t))


def test_login_plus_recent_recopie(tmp_path):
    home, clean = tmp_path / "home", tmp_path / "clean"
    _poser(home / ".claude" / _NOM, "NEUF", 10)
    _poser(clean / _NOM, "VIEUX", 3600)
    assert P._synchroniser_identifiants_claude(str(clean), str(home)) == "RECOPIE"
    assert (clean / _NOM).read_text(encoding="utf-8") == "NEUF"


def test_dossier_propre_plus_recent_intact(tmp_path):
    home, clean = tmp_path / "home", tmp_path / "clean"
    _poser(home / ".claude" / _NOM, "VIEUX", 3600)
    _poser(clean / _NOM, "NEUF", 10)
    assert P._synchroniser_identifiants_claude(str(clean), str(home)) == "A_JOUR"
    assert (clean / _NOM).read_text(encoding="utf-8") == "NEUF"


def test_profil_sans_identifiants_rien_touche(tmp_path):
    clean = tmp_path / "clean"
    _poser(clean / _NOM, "SEUL", 10)
    assert P._synchroniser_identifiants_claude(str(clean), str(tmp_path / "home")) == "SOURCE_ABSENTE"
    assert (clean / _NOM).read_text(encoding="utf-8") == "SEUL"
