"""NR 06/12 (5e critique ChatGPT, item 5 : « SHA du worker » -- le canari doit prouver QUEL code a traite la veille).

Seuls cinq keepers fusionnaient forge_code_identity.fields() dans leur pouls ; le WatchAgent et les autres daemons ne
disaient pas quel code ils executaient : « j'ai committe le correctif » et « l'organe l'execute » restaient
indiscernables (constitution REQUESTED != ACHIEVED). Correctif au chemin UNIQUE des pouls (beat_daemon) : identite du
script principal (code_sha, code_stale) + commit HEAD lu sans subprocess (depot ou sous-module).
"""
from __future__ import annotations

import hashlib
import json
import sys

from nokido_agent.app import forge_heartbeat as H


def _calme(monkeypatch, tmp_path):
    import nokido_agent.app.forge_signal_coupling as sc
    monkeypatch.setattr(sc, "emit_signal", lambda *a, **k: None)
    monkeypatch.setattr(H, "_ROOT", tmp_path)
    monkeypatch.setattr(H, "_GIT_HEAD_DEMARRAGE", [])


def _depot(tmp_path, sous_module=False):
    g = tmp_path / ("vrai_git" if sous_module else ".git")
    (g / "refs" / "heads").mkdir(parents=True)
    (g / "HEAD").write_text("ref: refs/heads/alpha\n", encoding="utf-8")
    (g / "refs" / "heads" / "alpha").write_text("e50e847f4abc0123456789abcdef0123456789ab\n", encoding="utf-8")
    if sous_module:
        (tmp_path / ".git").write_text("gitdir: vrai_git\n", encoding="utf-8")


def test_le_pouls_dit_le_code_et_le_commit(monkeypatch, tmp_path):
    _calme(monkeypatch, tmp_path)
    _depot(tmp_path)
    main = tmp_path / "daemon_nr.py"
    main.write_text("print('worker')\n", encoding="utf-8")
    monkeypatch.setattr(sys.modules["__main__"], "__file__", str(main), raising=False)
    assert H.beat_daemon("nr_identite")
    d = json.loads((tmp_path / "sandbox" / "nr_identite.heartbeat").read_text(encoding="utf-8"))
    assert d["code_sha"] == hashlib.sha256(main.read_bytes()).hexdigest()[:12], d
    assert d["code_stale"] is False, d
    assert d["git_head_demarrage"] == "e50e847f4abc", d


def test_sous_module_et_keeper_qui_porte_deja_le_sien(monkeypatch, tmp_path):
    _calme(monkeypatch, tmp_path)
    _depot(tmp_path, sous_module=True)
    assert H.beat_daemon("nr_keeper", code_sha="deja_pose")
    d = json.loads((tmp_path / "sandbox" / "nr_keeper.heartbeat").read_text(encoding="utf-8"))
    assert d["code_sha"] == "deja_pose", d
    assert d["git_head_demarrage"] == "e50e847f4abc", d


def test_depot_illisible_dit_none_jamais_vide(monkeypatch, tmp_path):
    _calme(monkeypatch, tmp_path)
    assert H.beat_daemon("nr_sans_git")
    d = json.loads((tmp_path / "sandbox" / "nr_sans_git.heartbeat").read_text(encoding="utf-8"))
    assert "git_head_demarrage" in d and d["git_head_demarrage"] is None, d
