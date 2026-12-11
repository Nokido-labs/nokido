"""NR 10/12 : `ci_local --preflight` (deliberation pair_381f483e566826e8, retenue par l'owner) dit ce qu'une
certification exigerait SANS lancer de test ni construire d'env, avec les memes juges que la reprise.
Et la reprise juge desormais l'env QUI SERVIRA (_ENV_LOCK s'il a abouti), plus l'interpreteur de l'orchestrateur.
Hermetique : git, lock, chercher_reprise et env-lock sont des FAUX ; tout subprocess fait echouer le test."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import ci_local as C  # noqa: E402
import forge_ci_lock as L  # noqa: E402
import forge_ci_proof as P  # noqa: E402

SHA, ARBRE = "a" * 40, "b" * 40
ECART = {"ecarts": {"rich": {"lock": "15.0.0", "installe": "14.3.3"}}, "manquants": [], "attendus": 1,
         "hors_lock": [], "illisibles": []}


@pytest.fixture(autouse=True)
def _faux(monkeypatch):
    def git(args):
        if args[:1] == ["rev-parse"]:
            return (0, ARBRE if args[1].endswith("^{tree}") else SHA, "")
        raise AssertionError("git inattendu : %s" % args)
    monkeypatch.setattr(C, "_git_reference", git)
    monkeypatch.setattr(C, "_ENV_LOCK", None)
    # role pose depuis C2 (CI-LOCK-ROLE-001) : sans lui le faux lock est refuse avant tout verdict d'env.
    monkeypatch.setattr(L, "lire_lock", lambda p: ({"paquets": {"rich": "15.0.0"}, "role": L.ROLE_SUITE}, None))
    monkeypatch.setattr(L, "fermeture", lambda *a, **k: {"paquets": {"rich": "14.3.3"}})
    monkeypatch.setattr(L, "reconcilier", lambda lock, inst: ("DIVERGENT", ECART))
    monkeypatch.setattr(P, "chercher_reprise", lambda sha, racines, attendu: (None, None, ["lock DIVERGENT"]))

    def interdit(*a, **k):
        raise AssertionError("le preflight ne lance RIEN (subprocess/env)")
    monkeypatch.setattr(subprocess, "run", interdit)
    monkeypatch.setattr(subprocess, "Popen", interdit)
    monkeypatch.setattr(C, "_poser_env_lock", interdit)
    monkeypatch.delenv("NOKIDO_PREUVES_PARTAGEES", raising=False)


def test_sans_racines_env_divergent_non_certifiable_et_ecart_nomme(capsys):
    r = C._preflight_certification("HEAD")
    assert r["verdict"] == "REJEU_NON_CERTIFIABLE"
    assert any("NOKIDO_PREUVES_PARTAGEES" in m for m in r["motifs"])
    out = capsys.readouterr().out
    assert "ECART rich lock=15.0.0 installe=14.3.3" in out
    assert "--env-lock" in out


def test_preuve_reprenable_reprise_possible(monkeypatch, tmp_path):
    vus = {}

    def chercher(sha, racines, attendu):
        vus.update(sha=sha, racines=racines, attendu=attendu)
        return (tmp_path / "ci_proof.json", {"execution_id": "x1"}, [])
    monkeypatch.setattr(P, "chercher_reprise", chercher)
    monkeypatch.setenv("NOKIDO_PREUVES_PARTAGEES", str(tmp_path))
    r = C._preflight_certification("HEAD")
    assert r["verdict"] == "REPRISE_POSSIBLE" and r["execution_id"] == "x1"
    assert vus["sha"] == SHA and vus["attendu"]["tree"] == ARBRE and vus["racines"] == [str(tmp_path)]


def test_env_lock_pose_juge_l_env_qui_servira(monkeypatch, tmp_path):
    monkeypatch.setattr(C, "_ENV_LOCK", {"etat": "REUTILISE", "match": "CONFORME", "details": {}})
    monkeypatch.setenv("NOKIDO_PREUVES_PARTAGEES", str(tmp_path))
    sha, attendu, _d = C._attendu_reprise("HEAD")
    assert attendu["match"] == "CONFORME", "la reprise doit juger l'env lock, pas l'interpreteur de l'orchestrateur"
    r = C._preflight_certification("HEAD")
    assert r["verdict"] == "REJEU_CERTIFIABLE" and r["motifs"] == ["lock DIVERGENT"]


def test_env_lock_echoue_retombe_sur_l_interpreteur(monkeypatch):
    monkeypatch.setattr(C, "_ENV_LOCK", {"etat": "ECHEC", "match": "CONFORME", "details": {}})
    assert C._attendu_reprise("HEAD")[1]["match"] == "DIVERGENT"


def test_env_lock_demande_non_construit_conformite_inconnue(capsys):
    r = C._preflight_certification("HEAD", env_lock=True)
    assert r["verdict"] == "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME"
    assert "INCONNUE" in capsys.readouterr().out


def test_sha_illisible(monkeypatch):
    monkeypatch.setattr(C, "_git_reference", lambda args: (128, "", "bad revision"))
    r = C._preflight_certification("zzz")
    assert r["verdict"] == "ILLISIBLE" and "illisible" in r["motifs"][0]
