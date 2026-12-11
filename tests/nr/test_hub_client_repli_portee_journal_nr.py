"""NR 24/11 : un repli de portee (echange RFC 8693 refuse -> coffre) laisse une trace DURABLE, sans valeur de jeton.

Mesure 24/11 (hub pid 22360) : `portee hub:whoami NON accordee par echange` n'existait que dans le log du job, perdu a
sa fin. Or la politique de l'echange (forge_oauth_route.POLITIQUE_DEFAUT) s'ecrit sur l'appelant MESURE (owner 30/10,
option B) : sans trace durable, impossible de savoir quelles portees accorder avant de refuser le coffre au bac.
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
from app import forge_hub_client as HC  # noqa: E402


def test_repli_ecrit_une_ligne_sans_valeur(monkeypatch, tmp_path):
    j = tmp_path / "replis.jsonl"
    monkeypatch.setattr(HC, "_JOURNAL_REPLIS_PORTEE", j)
    monkeypatch.setenv("NOKIDO_JOB_ID", "sbx_temoin")
    HC._journaliser_repli_portee("OWNER_TUI", "hub:whoami")
    lignes = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lignes) == 1
    L = lignes[0]
    assert L["agent"] == "OWNER_TUI" and L["portee"] == "hub:whoami" and L["job_id"] == "sbx_temoin"
    assert {"ts", "pid", "script", "compte"} <= set(L)
    assert not ({"valeur", "value", "token", "jeton"} & set(L))


def test_journal_impossible_ne_casse_rien(monkeypatch, tmp_path):
    (tmp_path / "pas_un_dossier").write_text("x", encoding="utf-8")
    monkeypatch.setattr(HC, "_JOURNAL_REPLIS_PORTEE", tmp_path / "pas_un_dossier" / "r.jsonl")
    HC._journaliser_repli_portee("JOB", "task:status")
