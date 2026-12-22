"""REL-ORDER-001 (docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md, R5.4 bis) -- owner 15/12 : « suite pure avant la
release pypi, testpypi sert a ca ».

Le tag `v*` du depot public DECLENCHE la publication (release.yml : TestPyPI -> preuves 3 OS -> PyPI). v0.23.0 et
v0.23.1 sont parties alors que la Suite pure etait `failure` : `pousser_dist` publiait `main` ET le tag d'un coup.
Desormais : `dist-pousser@vX` publie `main` seul ; `dist-taguer@vX` pose le tag sur la tete de `main` distante
SEULEMENT si le dernier run de `suite-pure.yml` sur CE SHA est `completed` + `success`, lu par l'API (pas suppose).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
import forge_release_chaine as rc  # noqa: E402

OID = "b" * 40


def _faux_api(runs, tete=OID, message="v0.23.2 -- Nokido distribution snapshot"):
    vus = []

    def api(methode, url, jeton, corps=None, **kw):
        vus.append((methode, url))
        if "/git/ref/heads/main" in url:
            return 200, {"object": {"sha": tete}}
        if "/commits/" in url:
            return 200, {"commit": {"message": message}}
        if "/actions/workflows/suite-pure.yml/runs" in url:
            assert "head_sha=%s" % tete in url, "la Suite pure doit etre lue sur le SHA EXACT de main"
            return 200, {"workflow_runs": runs}
        raise AssertionError("appel inattendu %s %s" % (methode, url))
    return api, vus


@pytest.fixture
def poses(monkeypatch):
    tags = []
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **kw: {"verdict": True, "oid_final": OID},
        lambda depot, ref_, sha, role, **kw: tags.append((depot, ref_, sha, role)) or {"ok": True}))
    return tags


def _run(conclusion="success", status="completed", sha=OID):
    return {"status": status, "conclusion": conclusion, "head_sha": sha, "html_url": "https://x/run/1"}


def test_cible_dist_taguer_dans_la_liste_fermee():
    assert rc.analyser_cible("dist-taguer@v0.23.2") == ("dist-taguer", "v0.23.2")
    assert "dist-taguer" in rc.EXECUTEURS


def test_suite_pure_verte_sur_le_sha_exact_pose_le_tag(poses):
    api, _ = _faux_api([_run()])
    out = rc.taguer_dist("v0.23.2", jeton="j", api=api)
    assert out["ok"] is True, out
    assert poses == [(rc.DEPOT_PUBLIC, "refs/tags/v0.23.2", OID, "publieur")]


@pytest.mark.parametrize("runs", [
    [],                                              # aucun run sur ce SHA : rien n'est prouve
    [_run(conclusion="failure")],                    # rouge
    [_run(conclusion=None, status="in_progress")],   # pas fini : REQUESTED != ACHIEVED
    [_run(conclusion="cancelled")],
    [_run(conclusion="failure"), _run()],            # le DERNIER run fait foi, pas un vert ancien
], ids=["absent", "rouge", "en_cours", "annule", "dernier_rouge"])
def test_sans_suite_pure_verte_aucun_tag(poses, runs):
    api, _ = _faux_api(runs)
    out = rc.taguer_dist("v0.23.2", jeton="j", api=api)
    assert out["ok"] is False and "REL-ORDER-001" in out["error"]
    assert poses == []


def test_main_distant_d_une_autre_version_aucun_tag(poses):
    api, _ = _faux_api([_run()], message="v0.23.1 -- Nokido distribution snapshot")
    out = rc.taguer_dist("v0.23.2", jeton="j", api=api)
    assert out["ok"] is False and "REL-ORDER-001" in out["error"] and poses == []


def test_pousser_dist_ne_pose_plus_le_tag(poses, monkeypatch):
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda version, tete, lot: None)
    monkeypatch.setattr(rc, "_refus_brouillon", lambda version, jeton, lot, api: None)
    # 20/12 (job_8c4d00dda1cc) : depuis REL-SIGN-001 / REL-PR, pousser_dist appelle le bot publieur EN PROCESSUS ; sans
    # doublure le test lisait la VRAIE cle de l'App (absente -> ok False, rouge depuis). L'ordre (aucun tag pose ici)
    # reste le seul objet de ce NR : publication directe doublee, commit verifie.
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **k: {"verdict": True, "oid_final": OID, "verified": True}, lambda *a, **k: None))
    monkeypatch.setattr(rc, "_release_par_pr", lambda: (
        lambda: {"actif": False}, lambda *a, **k: {}, lambda *a, **k: None, lambda *a, **k: None))

    def lancer(argv, env=None):
        if "--verify" in argv:
            return 0, ""
        if "log" in argv:
            return 0, "v0.23.2 -- Nokido distribution snapshot"
        return 0, "a" * 40
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert out["ok"] is True and out["oid"] == OID
    assert poses == [], "pousser_dist ne doit plus poser le tag : il attend la Suite pure (dist-taguer)"
    assert "dist-taguer@v0.23.2" in out.get("suite", "")
