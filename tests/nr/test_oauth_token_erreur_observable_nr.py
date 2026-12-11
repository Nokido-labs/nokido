"""NR 24/11 : une exception dans POST /oauth/token rend une erreur JSON (`server_error`) et laisse une trace DURABLE
(type + trames fichier:ligne:fonction), JAMAIS le message (il peut contenir un jeton).

Mesure 24/11 : /oauth/token rendait 500 « Internal Server Error » en texte brut, depuis le bac ET depuis run_job
(job_d9dba9a8db2c), alors que traiter() rejoue en local rendait 200 (job_b95f98bc6bd1) ; aucune trace dans 101 journaux
recents (job_d6c171e3576b). Tout echange RFC 8693 retombait en silence sur le coffre.
"""
import asyncio
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
from app import forge_oauth_route as OR  # noqa: E402


class _Req:
    client = None
    url = "http://127.0.0.1:8766/oauth/token"

    class headers:  # noqa: N801
        @staticmethod
        def get(k, d=""):
            return {"content-type": "application/x-www-form-urlencoded", "dpop": "x"}.get(k, d)

    async def body(self):
        return b"subject_token=SECRET-NE-DOIT-PAS-FUIR"


def test_exception_rend_json_et_trace_sans_message(monkeypatch, tmp_path):
    j = tmp_path / "err.jsonl"
    monkeypatch.setattr(OR, "_JOURNAL_ERREURS_TOKEN", j)

    def boom(*a, **k):
        raise ValueError("SECRET-NE-DOIT-PAS-FUIR")
    monkeypatch.setattr(OR, "traiter", boom)
    rep = asyncio.run(OR.oauth_token(_Req()))
    assert rep.status_code == 500
    assert json.loads(rep.body)["error"] == "server_error"
    texte = j.read_text(encoding="utf-8")
    L = json.loads(texte.splitlines()[0])
    assert L["type"] == "ValueError" and any("boom" in t for t in L["trames"])
    assert "SECRET-NE-DOIT-PAS-FUIR" not in texte


def test_succes_inchange(monkeypatch, tmp_path):
    monkeypatch.setattr(OR, "_JOURNAL_ERREURS_TOKEN", tmp_path / "err.jsonl")
    monkeypatch.setattr(OR, "traiter", lambda *a, **k: (200, {"access_token": "t"}, {}))
    rep = asyncio.run(OR.oauth_token(_Req()))
    assert rep.status_code == 200 and not (tmp_path / "err.jsonl").exists()
