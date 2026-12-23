"""NR -- le tag ne part qu'apres un brouillon COMPLET, et un brouillon se retrouve par son tag.

Mesure du 15/12 (v0.23.0) : le tag a ete pousse (dist-pousser) AVANT le brouillon ; il a declenche « Release to
PyPI », dont la garde a refuse faute de pack dans un brouillon (run 49558455195). Puis `ajouter_pieces` a rendu
« release du tag introuvable » : il lisait /releases/tags/<tag>, qui rend 404 pour un BROUILLON. Analyse AGY
(docs/ci/ORDRE_CHAINE_RELEASE_v0231.md, option A) verifiee dans le code.
Contrat : pousser_dist refuse sans brouillon complet du tag ; creer_brouillon reprend un brouillon existant au lieu
d'en creer un second ; ajouter_pieces trouve un brouillon.
"""
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def rc():
    spec = importlib.util.spec_from_file_location("frc_brouillon_nr", RACINE / "tools" / "forge_release_chaine.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class _FausseApi:
    def __init__(self, releases):
        self.releases = releases
        self.appels = []

    def __call__(self, methode, url, jeton, corps=None, **_k):
        self.appels.append((methode, url))
        if methode == "GET" and "/releases?" in url:
            return 200, (self.releases if "page=1" in url else [])
        if methode == "POST" and url.endswith("/releases"):
            return 201, {"id": 99, "assets": []}
        if methode == "POST" and "/assets?" in url:
            return 201, {}
        raise AssertionError("appel inattendu %s %s" % (methode, url))


def _lot(tmp_path, *noms):
    d = tmp_path / "v0.23.1"
    d.mkdir()
    for n in noms:
        (d / n).write_bytes(b"x")
    return tmp_path


def _brouillon(*assets, draft=True):
    return {"id": 7, "tag_name": "v0.23.1", "draft": draft, "assets": [{"name": a, "state": "uploaded"} for a in assets]}


def test_refus_sans_brouillon(rc, tmp_path):
    lot = _lot(tmp_path, "a.npz")
    assert "AVANT le tag" in rc._refus_brouillon("v0.23.1", "J", lot, api=_FausseApi([]))


def test_refus_brouillon_incomplet(rc, tmp_path):
    lot = _lot(tmp_path, "a.npz", "b.tar.gz")
    assert "b.tar.gz" in rc._refus_brouillon("v0.23.1", "J", lot, api=_FausseApi([_brouillon("a.npz")]))


def test_refus_release_deja_publiee(rc, tmp_path):
    lot = _lot(tmp_path, "a.npz")
    assert "publiee" in rc._refus_brouillon("v0.23.1", "J", lot, api=_FausseApi([_brouillon("a.npz", draft=False)]))


def test_brouillon_complet_accepte(rc, tmp_path):
    lot = _lot(tmp_path, "a.npz", "b.tar.gz")
    assert rc._refus_brouillon("v0.23.1", "J", lot, api=_FausseApi([_brouillon("a.npz", "b.tar.gz")])) == ""


class _FauxGit:
    def __init__(self):
        self.appels = []

    def __call__(self, argv, env=None):
        self.appels.append(argv)
        if "--verify" in argv or "HEAD" in argv or any(a.endswith("^{commit}") for a in argv):
            return 0, "aaa"
        return 0, "ok"


def test_pousser_dist_sans_brouillon_ne_pousse_rien(rc, tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda version, tete, lot: "")
    git = _FauxGit()
    r = rc.pousser_dist("v0.23.1", lancer=git, jeton="J", lot=_lot(tmp_path, "a.npz"), api=_FausseApi([]))
    assert r["ok"] is False and "AVANT le tag" in r["error"]
    assert not any("push" in a for a in git.appels)


def test_pousser_dist_avec_brouillon_complet_pousse(rc, tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda version, tete, lot: "")
    publies = []
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **kw: publies.append(a) or {"verdict": True, "oid_final": "f" * 40, "verified": True},
        lambda *a, **kw: {}))
    # Mode DIRECT declare ici : la politique vivante (active depuis le 22/12) ne decide pas de ce NR.
    monkeypatch.setattr(rc, "_release_par_pr", lambda: (
        lambda: {"actif": False, "controles_requis": [], "merge_method": "merge"}, None,
        lambda *a, **k: None, lambda *a, **k: None))
    git = _FauxGit()
    r = rc.pousser_dist("v0.23.1", lancer=git, jeton="J", lot=_lot(tmp_path, "a.npz"),
                        api=_FausseApi([_brouillon("a.npz")]))
    # REL-SIGN-001 : publie par nokido-agent[bot], plus jamais par git push jeton owner
    assert r["ok"] is True and len(publies) == 1 and not any("push" in a for a in git.appels)


def test_ajouter_pieces_trouve_un_brouillon(rc, tmp_path):
    api = _FausseApi([_brouillon("a.npz")])
    r = rc.ajouter_pieces("v0.23.1", jeton="J", api=api, lot=_lot(tmp_path, "a.npz", "b.tar.gz"))
    assert r["ok"] is True and r["partis"] == 1 and r["sautes"] == 1


def test_ajouter_pieces_sans_release_refuse(rc, tmp_path):
    r = rc.ajouter_pieces("v0.23.1", jeton="J", api=_FausseApi([]), lot=_lot(tmp_path, "a.npz"))
    assert r["ok"] is False and "introuvable" in r["error"]


def test_piece_en_echec_nommee_dans_error(rc, tmp_path):
    """22/12 (ordre-cd6311c2ab2d) : le journal des ordres garde `error`, pas `echecs` ; un pack non envoye n'y laissait
    que « ok: false ». La piece ET le motif sont dits, les autres pieces partent quand meme."""
    import urllib.error
    pieces = []
    for nom in ("a.tar", "b.tar"):
        (tmp_path / nom).write_bytes(b"x")
        pieces.append(tmp_path / nom)

    def api(methode, url, jeton, **kw):
        if "a.tar" in url:
            raise urllib.error.HTTPError(url, 502, "Bad Gateway", {}, None)
        return 201, {}

    r = rc._televerser({"id": 1, "assets": []}, pieces, "j", api)
    assert r["ok"] is False and r["partis"] == 1
    assert "a.tar" in r["error"] and "HTTPError 502" in r["error"] and "b.tar" not in r["error"]
    rendu = rc.decideur_release("release-brouillon@v9.9.9", True, {"release-brouillon": lambda v: r})
    assert rendu["ok"] is False and "a.tar" in rendu["error"]
    assert "error" not in rc._televerser({"id": 1, "assets": []}, pieces[1:], "j", api)


def test_creer_brouillon_reprend_le_brouillon_existant(rc, tmp_path):
    api = _FausseApi([_brouillon("a.npz")])
    r = rc.creer_brouillon("v0.23.1", jeton="J", api=api, lot=_lot(tmp_path, "a.npz", "b.tar.gz"))
    assert r["ok"] is True and r["release"] == 7 and r["partis"] == 1
    assert not any(m == "POST" and u.endswith("/releases") for m, u in api.appels)
