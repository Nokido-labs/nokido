"""REL-SIGN-001 (docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md, R5.4 bis) -- owner 15/12 « bot seul, sans repli ».

`forge_release_chaine.pousser_dist` publie `main` et le tag du dist par nokido-agent[bot] (commit cree par l'API de
l'App = signe par GitHub, tag LEGER), jamais par `git push` jeton owner (v0.21 -> v0.23.1 : `user` `unsigned`).
Bot en echec ou arbre non identique = refus DIT, aucun repli.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
import forge_release_chaine as rc  # noqa: E402


def _lanceur():
    vus = []

    def lancer(argv, env=None):
        vus.append(list(argv))
        if "push" in argv:
            return 0, "pousse"
        if "--verify" in argv:
            return 0, ""
        if "log" in argv:
            return 0, "v0.23.2 -- Nokido distribution snapshot"
        return 0, "a" * 40  # rev-parse <tag>^{commit} et HEAD : le tag est sur la tete
    return lancer, vus


@pytest.fixture
def chaine(monkeypatch):
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda version, tete, lot: None)
    monkeypatch.setattr(rc, "_refus_brouillon", lambda version, jeton, lot, api: None)
    appels = {"arbre": [], "ref": []}

    def arbre(depot, branche, depot_git, sha_local, message, role, **kw):
        appels["arbre"].append(dict(depot=depot, branche=branche, sha=sha_local, message=message, role=role))
        return {"verdict": True, "oid_final": "b" * 40, "lots": 1, "verified": True}

    def ref(depot, ref_, sha, role, **kw):
        appels["ref"].append(dict(depot=depot, ref=ref_, sha=sha, role=role))
        return {"ok": True}
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (arbre, ref))

    def pr_interdite(*a, **k):
        raise AssertionError("mode direct : la voie PR ne doit pas etre appelee")
    # Mode DIRECT declare ici : la politique vivante (active depuis le 22/12) ne decide pas de ce NR.
    monkeypatch.setattr(rc, "_release_par_pr", lambda: (
        lambda: {"actif": False, "controles_requis": [], "merge_method": "merge"}, pr_interdite,
        lambda *a, **k: None, lambda *a, **k: None))
    return appels


def test_rel_sign_001_verified_absent_refuse_en_processus(monkeypatch):
    """pousser_dist tourne DANS le hub (publier_arbre_signe en processus) : la liste blanche de
    bot_publier_arbre_via_hub ne le couvre pas ; `verified is False` y laissait passer un verified ABSENT."""
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda version, tete, lot: None)
    monkeypatch.setattr(rc, "_refus_brouillon", lambda version, jeton, lot, api: None)
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (lambda *a, **k: {"verdict": True, "oid_final": "b" * 40},
                                                      lambda *a, **k: {"ok": True}))
    lancer, _ = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert out["ok"] is False and "REL-SIGN-001" in out["error"]


def _pr_actif(monkeypatch, reponse):
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda version, tete, lot: None)
    monkeypatch.setattr(rc, "_refus_brouillon", lambda version, jeton, lot, api: None)
    vus = {"arbre": [], "pr": [], "journal": []}
    monkeypatch.setattr(rc, "_bot_publieur", lambda: ((lambda *a, **k: vus["arbre"].append(a) or {}),
                                                      lambda *a, **k: {"ok": True}))

    def pr(*a, **k):
        vus["pr"].append((a, k))
        return dict(reponse)

    politique = {"actif": True, "controles_requis": ["ci"], "merge_method": "merge"}
    vus["refus"] = None

    def refuser(depot, sha, mode, journal):
        vus.setdefault("verifie", []).append((depot, sha, mode))
        if vus["refus"]:
            raise RuntimeError(vus["refus"])

    vus["politique"] = politique
    monkeypatch.setattr(rc, "_release_par_pr", lambda: (lambda: dict(politique), pr,
                                                         lambda *a, **k: vus["journal"].append(a), refuser))
    return vus


@pytest.mark.parametrize("actif", [True, False])
def test_rel_pr_004_pendante_relue_bloque_pousser_dist(monkeypatch, actif):
    vus = _pr_actif(monkeypatch, _ATTENTE)
    vus["politique"]["actif"] = actif
    vus["refus"] = "REL-PR-004 : release PENDANTE aaaaaaaaaaaa non conclue"
    lancer, _ = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert out["ok"] is False and "REL-PR-004" in out["error"]
    assert vus["pr"] == [] and vus["arbre"] == []
    assert vus["verifie"][0][2] == ("pr" if actif else "direct")


_ATTENTE = {"merged": False, "verdict": "EN_ATTENTE_CONTROLES", "pr_number": 7, "pr_url": "u",
            "branche_pr": "bot/pr-main-aaaaaaaa", "oid_final": "c" * 40, "merge_method": "merge"}


def test_rel_pr_active_pendante_sans_publication_directe(monkeypatch):
    vus = _pr_actif(monkeypatch, _ATTENTE)
    lancer, _ = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert vus["arbre"] == [] and len(vus["pr"]) == 1 and len(vus["journal"]) == 1
    a, k = vus["pr"][0]
    assert a[1] == "main" and k["via_pr"] is True and k["controles_requis"] == ["ci"] and k["merge_method"] == "merge"
    assert out["ok"] is False and out["etat"] == "PENDANTE" and out["pr_number"] == 7


def test_rel_pr_active_fusion_oid_du_commit_de_fusion(monkeypatch):
    vus = _pr_actif(monkeypatch, dict(_ATTENTE, merged=True, verdict="FUSIONNE", sha_merge="d" * 40))
    lancer, _ = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert vus["arbre"] == [] and out["ok"] is True and out["oid"] == "d" * 40 and out["etat"] == "PUBLIE"


def test_rel_sign_001_le_dist_part_par_le_bot_jamais_par_git_push(chaine):
    lancer, vus = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert out["ok"] is True and out["signe_par"] == "nokido-agent[bot]" and out["oid"] == "b" * 40
    assert not any("push" in a for a in vus), "aucun git push jeton owner (REL-SIGN-001)"
    assert chaine["arbre"] == [dict(depot=rc.DEPOT_PUBLIC, branche="main", sha="a" * 40,
                                    message="v0.23.2 -- Nokido distribution snapshot", role="publieur")]
    # REL-ORDER-001 (15/12) : le tag n'est PLUS pose ici -- il attend la Suite pure verte (`dist-taguer`), puis le bot
    # le pose sur le commit SIGNE (tests/nr/test_tag_refuse_sans_suite_pure_verte_nr.py)
    assert chaine["ref"] == [] and "dist-taguer@v0.23.2" in out["suite"]


def test_rel_sign_001_bot_en_echec_refus_dit_sans_repli_owner(chaine, monkeypatch):
    def arbre_ko(*a, **kw):
        raise RuntimeError("cle privee illisible")
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (arbre_ko, lambda *a, **kw: {"ok": True}))
    lancer, vus = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert out["ok"] is False and "REL-SIGN-001" in out["error"] and "cle privee illisible" in out["error"]
    assert not any("push" in a for a in vus)


def test_rel_sign_001_arbre_non_identique_aucun_tag(chaine, monkeypatch):
    poses = []
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **kw: {"verdict": False, "oid_final": "c" * 40}, lambda *a, **kw: poses.append(a)))
    lancer, vus = _lanceur()
    out = rc.pousser_dist("v0.23.2", lancer=lancer, jeton="j", clone=Path("C:/faux_dist"), lot=Path("C:/faux_lot"))
    assert out["ok"] is False and "REL-SIGN-001" in out["error"] and poses == []
    assert not any("push" in a for a in vus)
