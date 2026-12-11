"""NR 07/12 (owner « go », point 2) : la reponse de diviner (0d479ebd) restait SANS_REPONSE apres la publication de
notre reponse dans son fil -- la publication n'etait reliee a rien. Une publication PUBLIE qui porte un parent_id
marque la reponse captee correspondante REPONDUE, avec l'identifiant de notre brouillon."""
import json

from nokido_agent.tools import forge_moltbook as M

_PARENT = "0d479ebd-2268-4f55-8373-1848ced78e46"
_POST = "2bd863b1-ac46-453f-bd0c-db6645b61ec7"
_ID = "mb_20261207155602_85e9a1"


def _monter(tmp_path, monkeypatch, statut_reponse="SANS_REPONSE"):
    monkeypatch.setattr(M, "BROUILLONS", tmp_path / "brouillons")
    monkeypatch.setattr(M, "REPONSES", tmp_path / "reponses")
    monkeypatch.setattr(M, "JOURNAL", tmp_path / "journal.jsonl")
    M.BROUILLONS.mkdir()
    M.REPONSES.mkdir()
    d = {"id": _ID, "type": "commentaire", "post_id": _POST, "parent_id": _PARENT, "titre": None,
         "contenu": "texte", "submolt": None, "statut": "PREPARE"}
    d["sha256"] = M._empreinte(d)
    (M.BROUILLONS / ("%s.json" % _ID)).write_text(json.dumps(d), encoding="utf-8")
    (M.REPONSES / ("%s.json" % _PARENT)).write_text(json.dumps({"id": _PARENT, "statut": statut_reponse}),
                                                    encoding="utf-8")
    return d["sha256"][:12]


def _publier(sha, code=201):
    return M.publier(_ID, sha, _poster=lambda u, c, h, t: (code, '{"success": true, "comment": {"id": "x"}}'),
                     _secret=lambda n: "cle-factice", _est_owner=lambda: True)


def test_publication_marque_la_reponse_repondue(tmp_path, monkeypatch):
    r = _publier(_monter(tmp_path, monkeypatch))
    assert r["statut"] == "PUBLIE", r
    rep = json.loads((M.REPONSES / ("%s.json" % _PARENT)).read_text(encoding="utf-8"))
    assert rep["statut"] == "REPONDUE" and rep.get("notre_reponse") == _ID, rep


def test_echec_de_publication_ne_marque_rien(tmp_path, monkeypatch):
    r = _publier(_monter(tmp_path, monkeypatch), code=500)
    assert r["statut"] == "REFUSE_PAR_MOLTBOOK", r
    rep = json.loads((M.REPONSES / ("%s.json" % _PARENT)).read_text(encoding="utf-8"))
    assert rep["statut"] == "SANS_REPONSE", rep


def test_reponse_absente_ne_bloque_pas_la_publication(tmp_path, monkeypatch):
    sha = _monter(tmp_path, monkeypatch)
    (M.REPONSES / ("%s.json" % _PARENT)).unlink()
    assert _publier(sha)["statut"] == "PUBLIE"
