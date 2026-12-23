"""NR : la regle d'intention sur creation s'execute au stade prepare-commit-msg, pas _precommit."""

from types import SimpleNamespace

import tools.forge_git_gate as gate


def _fake_git_added(added_paths):
    stdout = "\n".join(added_paths) + ("\n" if added_paths else "")

    def _fake_git(args, check=False):
        if args[:2] == ["diff", "--cached"] and "--diff-filter=A" in args:
            return SimpleNamespace(returncode=0, stdout=stdout, stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    return _fake_git


def test_prepare_msg_avec_intent_et_creation_aucun_avertissement(tmp_path, monkeypatch, capsys):
    msg_file = tmp_path / "COMMIT_EDITMSG"
    msg_file.write_text("feat(gate): ajout module\n\nIntent: test unitaire\n", encoding="utf-8")

    monkeypatch.delenv("NOKIDO_INTENTION_CREATION_ARME", raising=False)
    monkeypatch.setattr(gate, "_git", _fake_git_added(["app/nouveau_module_inexistant.py"]))
    monkeypatch.setattr(gate, "_dans_owners_toml", lambda _p: False)

    rc = gate._prepare_msg(str(msg_file))
    out = capsys.readouterr().out

    assert rc == 0
    assert "[intention] creation sans Intent:" not in out


def test_prepare_msg_sans_intent_hors_owners_refuse_par_defaut(tmp_path, monkeypatch, capsys):
    """B90-7 arme 16/12 (job_551b7b858bb1 : 0 faux positif sur 400 commits) : refus par le point d'entree reel."""
    msg_file = tmp_path / "COMMIT_EDITMSG"
    msg_file.write_text("feat(gate): ajout module sans trailer\n", encoding="utf-8")

    monkeypatch.delenv("NOKIDO_INTENTION_CREATION_ARME", raising=False)
    monkeypatch.setattr(gate, "_git", _fake_git_added(["app/nouveau_module_inexistant.py"]))
    monkeypatch.setattr(gate, "_dans_owners_toml", lambda _p: False)

    rc = gate._prepare_msg(str(msg_file))
    out = capsys.readouterr().out

    assert rc == 1
    assert "[intention] creation sans Intent: ni OWNERS.toml : app/nouveau_module_inexistant.py" in out


def test_prepare_msg_opt_out_explicite_observe_rc0(tmp_path, monkeypatch, capsys):
    msg_file = tmp_path / "COMMIT_EDITMSG"
    msg_file.write_text("feat(gate): ajout module sans trailer\n", encoding="utf-8")

    monkeypatch.setenv("NOKIDO_INTENTION_CREATION_ARME", "0")
    monkeypatch.setattr(gate, "_git", _fake_git_added(["app/nouveau_module_inexistant.py"]))
    monkeypatch.setattr(gate, "_dans_owners_toml", lambda _p: False)

    assert gate._prepare_msg(str(msg_file)) == 0
    assert "[intention] creation sans Intent:" in capsys.readouterr().out


def test_prepare_msg_sans_intent_hors_owners_arme_rc_non_nul(tmp_path, monkeypatch, capsys):
    msg_file = tmp_path / "COMMIT_EDITMSG"
    msg_file.write_text("feat(gate): ajout module sans trailer\n", encoding="utf-8")

    monkeypatch.setenv("NOKIDO_INTENTION_CREATION_ARME", "1")
    monkeypatch.setattr(gate, "_git", _fake_git_added(["app/nouveau_module_inexistant.py"]))
    monkeypatch.setattr(gate, "_dans_owners_toml", lambda _p: False)

    rc = gate._prepare_msg(str(msg_file))
    out = capsys.readouterr().out

    assert rc != 0
    assert "[intention] creation sans Intent: ni OWNERS.toml : app/nouveau_module_inexistant.py" in out


def test_precommit_n_appelle_plus_intention_creation_warn(monkeypatch):
    appele = []

    def _espion(*_a, **_kw):
        appele.append(True)
        return 1

    monkeypatch.setattr(gate, "_staged_files", lambda: ["app/nouveau_module_inexistant.py"])
    monkeypatch.setattr(gate, "_scan_secrets", lambda: 0)
    monkeypatch.setattr(gate, "_desync_warn_and_claim", lambda _f: None)
    monkeypatch.setattr(gate, "_quality_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_firehose_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_jetons_caviardage_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_critical_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_syntax_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_alignment_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_recidive_warn", lambda _f: None)
    monkeypatch.setattr(gate, "_transitoires_gate", lambda _f: 0)
    monkeypatch.setattr(gate, "_ts_parse_gate", lambda _f: 0)
    monkeypatch.setattr(gate, "_ps1_parse_gate", lambda _f: 0)
    monkeypatch.setattr(gate, "_bloquant_ou_derogation", lambda _n, rc, _f: rc)
    monkeypatch.setattr(gate, "_intention_creation_warn", _espion)

    rc = gate._precommit()

    assert rc == 0
    assert appele == []
