"""NR 09/12 : le coffre Obsidian ecrivait source_sha UNKNOWN sur TOUTES ses notes (6770) quand le generateur
tournait sous un compte qui ne possede pas le depot (git « dubious ownership », rc 128, stdout vide) : le
`git log` de _shas_git n'avait ni safe.directory ni controle du code retour -> {} muet.

Garanties : (1) la commande git porte `-c safe.directory=<racine>` ; (2) un git en echec est DIT (journal),
jamais converti en silence ; (3) chemin nominal : le dernier commit par fichier est bien rendu."""
import logging
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "tools", RACINE / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_coffre_obsidian as fco  # noqa: E402


class _Res:
    def __init__(self, rc, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _faux_git(appels):
    """Simule git : refuse le depot (rc 128) sans safe.directory, comme sous le compte du bac."""
    def run(cmd, **kw):
        appels.append(list(cmd))
        if not any(str(a).startswith("safe.directory=") for a in cmd):
            return _Res(128, "", "fatal: detected dubious ownership in repository")
        return _Res(0, "@@aaa111\ntools/x.py\n\n@@bbb222\ntools/x.py\ntools/y.py\n")
    return run


def test_shas_git_passe_safe_directory_et_rend_les_shas(monkeypatch):
    appels = []
    monkeypatch.setattr(subprocess, "run", _faux_git(appels))
    monkeypatch.setattr(fco, "_SHA_GIT", None)
    shas = fco._shas_git()
    assert shas == {"tools/x.py": "aaa111", "tools/y.py": "bbb222"}
    assert any(a == "-c" for a in appels[0])


def test_git_en_echec_est_dit_pas_tu(monkeypatch, caplog):
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _Res(128, "", "fatal: not a git repository"))
    monkeypatch.setattr(fco, "_SHA_GIT", None)
    with caplog.at_level(logging.WARNING):
        assert fco._shas_git() == {}
    assert any("source_sha" in r.getMessage() for r in caplog.records)
