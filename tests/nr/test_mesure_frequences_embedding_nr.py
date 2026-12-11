"""Tests NR hermétiques pour tools/bancs/mesure_frequences_embedding.py."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from tools.bancs.mesure_frequences_embedding import main, mesurer_frequences


def test_mesure_frequences_sur_journaux_factices(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    (logs_dir / "hub.log").write_text(
        "\n".join(
            [
                "2026-11-20 10:05:00 INFO intent_router._embed cache_hit=1 backend=CPU",
                "2026-11-20 10:15:00 INFO intent_router._embed cache_miss=1 backend=Ollama",
                "2026-11-20 11:00:00 INFO forge_intent_risk.evaluate_intent backend=CPU",
                "2026-11-21 01:00:00 INFO embed_via_probe backend=DirectML",
                "2026-11-01 09:00:00 INFO intent_router._embed cache_hit=1 backend=CPU",  # hors fenêtre 7j
            ]
        ),
        encoding="utf-8",
    )

    ref = datetime(2026, 11, 21, 2, 0, 0)
    res = mesurer_frequences(logs_dir, jours=7, maintenant=ref)

    assert res["total_appels"] == 4
    assert res["par_appelant"]["intent_router"] == 2
    assert res["par_appelant"]["forge_intent_risk"] == 1
    assert res["par_appelant"]["npu_embedder"] == 1
    assert res["par_heure"] == {
        "2026-11-20 10": 2,
        "2026-11-20 11": 1,
        "2026-11-21 01": 1,
    }
    assert res["cache"]["hit"] == 1
    assert res["cache"]["miss"] == 1
    assert res["cache"]["taux_hit"] == 0.5
    assert res["backends"] == {"CPU": 2, "Ollama": 1, "DirectML": 1}
    assert res["temps_cpu_jour_ms"] > 0


def test_mesure_frequences_illisible_si_journaux_vides_ou_sans_compteurs(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs_vides"
    logs_dir.mkdir()
    (logs_dir / "app.log").write_text(
        "2026-11-20 12:00:00 INFO intent_router._embed ok\n",
        encoding="utf-8",
    )

    ref = datetime(2026, 11, 21, 2, 0, 0)
    res = mesurer_frequences(logs_dir, jours=7, maintenant=ref)

    assert res["total_appels"] == 1
    assert res["cache"]["hit"] == "ILLISIBLE"
    assert res["cache"]["miss"] == "ILLISIBLE"
    assert res["cache"]["taux_hit"] == "ILLISIBLE"
    assert res["backends"] == "ILLISIBLE"


def test_cli_bilan_et_sortie_json(tmp_path: Path, capsys) -> None:
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    out_json = tmp_path / "out" / "freq.json"

    rc = main(["--logs-dir", str(logs_dir), "--jours", "7", "--out", str(out_json)])
    captured = capsys.readouterr()

    assert rc == 0
    assert out_json.exists()
    assert "BILAN total_appels=0" in captured.out
    assert "taux_hit=ILLISIBLE" in captured.out
