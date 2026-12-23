"""NR audit Cloudflare 18/12, F-d142643f0f (controle Mammouth check-002, confirme sur alpha) : le flux SSE swarm
chargeait tout sandbox/reflexion.jsonl a chaque connexion, sans plafond de connexions. Desormais : lecture bornee a la
fin du journal, et au plus LAFORGE_SWARM_SSE_MAX flux simultanes."""
import pytest

from app.web_hub import wired_routes as W


def test_rejeu_lit_la_fin_sans_charger_tout(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "_SWARM_SSE_LECTURE_MAX", 64)
    log = tmp_path / "reflexion.jsonl"
    log.write_text("".join(f'{{"n": {i}}}\n' for i in range(500)), encoding="utf-8")
    lignes, pos = W._lire_queue_bornee(log)
    assert pos == log.stat().st_size
    assert lignes and lignes[-1] == '{"n": 499}'
    assert all(ln.startswith('{"n": ') and ln.endswith("}") for ln in lignes), "ligne coupee rejouee"
    assert len("".join(lignes)) <= 64


def test_petit_journal_rejoue_en_entier(tmp_path):
    log = tmp_path / "reflexion.jsonl"
    log.write_text('{"a": 1}\n{"b": 2}\n', encoding="utf-8")
    lignes, pos = W._lire_queue_bornee(log)
    assert lignes == ['{"a": 1}', '{"b": 2}'] and pos == log.stat().st_size


def test_plafond_de_flux_simultanes(monkeypatch):
    monkeypatch.setenv("LAFORGE_SWARM_SSE_MAX", "2")
    monkeypatch.setattr(W, "_SWARM_SSE_ACTIFS", 0)
    assert W._acquerir_slot_swarm_sse() and W._acquerir_slot_swarm_sse()
    assert W._acquerir_slot_swarm_sse() is False, "3e flux accepte malgre le plafond 2"
    W._liberer_slot_swarm_sse()
    assert W._acquerir_slot_swarm_sse() is True, "slot libere non reutilisable"
    W._liberer_slot_swarm_sse()
    W._liberer_slot_swarm_sse()
    assert W._SWARM_SSE_ACTIFS == 0
