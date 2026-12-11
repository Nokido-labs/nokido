"""NR - la CI de reference joue la garde-pure du push AVANT tout etage (rejeu 7 : 45 min perdues, 56 NR hors PURE_TESTS)."""
from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_ci_reference as C  # noqa: E402


def _ex(appels):
    def ex(cmd, **_k):
        appels.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    return ex


def _lance(tmp_path, garde):
    appels = []
    rc = C.main(["--sha", "abc", "--dossier", str(tmp_path)], executer=_ex(appels),
                audit=lambda s: (True, "frais"), garde_pure=garde)
    return rc, appels


def test_rouge_refuse_avant_tout_etage_et_nomme_les_fichiers(tmp_path, capsys):
    rc, appels = _lance(tmp_path, lambda s: {"etat": "RED", "ajoutes": ["tests/nr/test_a.py", "tests/nr/test_b.py"],
                                              "manquants": ["tests/nr/test_a.py"], "motif": "x"})
    out = capsys.readouterr().out
    assert rc == 7 and appels == []
    assert "tests/nr/test_a.py" in out.split("PURE_TESTS :")[1]
    assert "test_b.py" not in out.split("PURE_TESTS :")[1]


def test_illisible_refuse_jamais_feu_vert(tmp_path, capsys):
    rc, appels = _lance(tmp_path, lambda s: {"etat": "ILLISIBLE", "motif": "origin/alpha introuvable"})
    assert rc == 6 and appels == [] and "ILLISIBLE" in capsys.readouterr().out


def test_etat_inconnu_ou_vide_est_illisible(tmp_path):
    assert _lance(tmp_path, lambda s: {})[0] == 6
    assert _lance(tmp_path, lambda s: None)[0] == 6


def test_vert_laisse_continuer(tmp_path, capsys):
    rc, appels = _lance(tmp_path, lambda s: {"etat": "OK", "ajoutes": ["tests/nr/test_a.py"], "manquants": []})
    assert "garde-pure : OK" in capsys.readouterr().out
    assert rc not in (6, 7) and appels  # le changelog part


def _lance_changelog(tmp_path, rc_changelog, dit):
    appels = []

    def ex(cmd, **_k):
        appels.append(" ".join(cmd))
        return types.SimpleNamespace(returncode=rc_changelog if "forge_changelog.py" in appels[-1] else 0,
                                     stdout=dit, stderr="")
    rc = C.main(["--sha", "abc", "--dossier", str(tmp_path)], executer=ex)
    return rc, [a for a in appels if "forge_changelog.py" not in a]


def test_changelog_incomplet_refuse_avant_tout_etage_et_nomme(tmp_path, capsys):
    rc, etages = _lance_changelog(tmp_path, 1, "x" * 300 + "\n  sans section : abc1234 fix: oublie")
    out = capsys.readouterr().out
    assert rc == 8 and etages == []
    assert "INCOMPLET" in out and "abc1234 fix: oublie" in out


def test_changelog_non_mesure_refuse(tmp_path, capsys):
    rc, etages = _lance_changelog(tmp_path, 2, "git illisible")
    assert rc == 8 and etages == [] and "NON MESURE" in capsys.readouterr().out


def test_changelog_couvert_laisse_partir_l_etage(tmp_path):
    rc, etages = _lance_changelog(tmp_path, 0, "Tous les gates bloquants passent")
    assert rc != 8 and any("ci_local.py" in a for a in etages)


def test_exception_de_la_garde_reelle_est_illisible(monkeypatch):
    import forge_push_sovereign as P

    def boom(br, sha):
        raise OSError("git absent")

    monkeypatch.setattr(P, "verifier_pure_tests_ajoutes", boom)
    v = C._garde_pure("abc")
    assert v["etat"] == "ILLISIBLE" and "OSError" in v["motif"]


def test_la_garde_reelle_est_celle_du_push(monkeypatch):
    import forge_push_sovereign as P
    vus = []
    monkeypatch.setattr(P, "verifier_pure_tests_ajoutes", lambda br, sha: vus.append((br, sha)) or {"etat": "OK"})
    assert C._garde_pure("deadbeef") == {"etat": "OK"} and vus == [("alpha", "deadbeef")]
