"""NR action hub `kaggle_writeups` (owner 02/12, choix « outil du hub ») : le bac des run_job n'a pas de sortie vers
kaggle.com (WinError 10013) ; la lecture des write-ups passe par le processus du hub. Pont simule, aucun reseau."""
import asyncio
import json

try:
    from nokido_agent.app import forge_kaggle_bridge as K
    from nokido_agent.app import forge_mcp_registry as R
except ImportError:  # pragma: no cover
    from app import forge_kaggle_bridge as K
    from app import forge_mcp_registry as R

CLS = next(v for v in vars(R).values() if isinstance(v, type) and "handle_hub" in vars(v))


def _hub(args):
    return json.loads(asyncio.run(CLS.handle_hub(object.__new__(CLS), args, "agt_test", 1)))


def test_liste_par_le_hub(monkeypatch):
    vu = {}

    def _liste(self, comp, track_ids=None, page_size=50, max_pages=20):
        vu.update(comp=comp, page_size=page_size, max_pages=max_pages)
        return {"writeups": [{"id": 1}], "pages": 1, "complet": True, "erreur": None}
    monkeypatch.setattr(K.KaggleBridge, "list_hackathon_write_ups", _liste)
    r = _hub({"action": "kaggle_writeups", "competition": "kaggle-measuring-agi", "page_size": 10})
    assert r["writeups"] == [{"id": 1}] and r["complet"] is True
    assert vu == {"comp": "kaggle-measuring-agi", "page_size": 10, "max_pages": 20}


def test_lecture_d_un_write_up_par_le_hub(monkeypatch):
    monkeypatch.setattr(K.KaggleBridge, "get_hackathon_write_up",
                        lambda self, wid, comp=None: {"id": wid, "comp": comp, "body": "x"})
    r = _hub({"action": "kaggle_writeups", "writeup_id": 5, "competition": "c"})
    assert r["body"] == "x" and r["comp"] == "c"


def test_export_csv_par_le_hub(monkeypatch):
    monkeypatch.setattr(K.KaggleBridge, "download_hackathon_write_ups",
                        lambda self, comp: {"csv": "id\n1\n", "erreur": None, "comp": comp})
    r = _hub({"action": "kaggle_writeups", "competition": "c", "format": "csv"})
    assert r["csv"] == "id\n1\n" and r["comp"] == "c"


def test_kaggle_mcp_generique_par_le_hub(monkeypatch):
    vu = {}

    def _lecture(self, outil, champs):
        vu.update(outil=outil, champs=champs)
        return {"ok": True, "fichier": "f", "taille": 3, "apercu": "{}", "erreur": None}
    monkeypatch.setattr(K.KaggleBridge, "appel_lecture", _lecture)
    r = _hub({"action": "kaggle_mcp", "outil": "get_competition", "champs": '{"competition_name": "c"}'})
    assert r["ok"] is True and vu == {"outil": "get_competition", "champs": {"competition_name": "c"}}
    r = _hub({"action": "kaggle_mcp", "outil": "list_hackathon_tracks", "champs": {"competition_id": 3}})
    assert vu["champs"] == {"competition_id": 3}


def test_kaggle_mcp_champs_illisibles():
    r = _hub({"action": "kaggle_mcp", "outil": "get_competition", "champs": "{pas du json"})
    assert r["ok"] is False and "champs" in r["error"]


def test_competition_requise():
    r = _hub({"action": "kaggle_writeups"})
    assert r["ok"] is False and "competition" in r["error"]
