# -*- coding: utf-8 -*-
"""NR : _piliers_on_demand arbitre par la demande reelle en Go (dispo >= besoin + reserve)."""
from __future__ import annotations

from types import SimpleNamespace

import psutil

from nokido_agent.app import forge_resource_manager as frm
from nokido_agent.tools import forge_ensure_service, forge_llama_keeper as keeper


def _setup_fakes(monkeypatch, *, wanted: bool, avail_sequence_gb: list[float], on_liberer=None):
    """Installe des faux isoles pour _piliers_on_demand (aucun service reel touche)."""
    monkeypatch.setattr(keeper, "_PILIERS", [("NokidoLlamaEmbed", 8099, "embed.wanted")])
    monkeypatch.setattr(keeper, "_DRAPEAU_PAR_SERVICE", {"NokidoLlamaEmbed": "embed.wanted"})
    monkeypatch.setattr(keeper, "_supervisor_claimed", lambda: {9999} if not wanted else set())
    monkeypatch.setattr(keeper, "_observer_signal", lambda _d: None)
    monkeypatch.setattr(keeper, "_transduire_signal", lambda _d: None)
    monkeypatch.setattr(keeper, "_intention_voulue", lambda _d: wanted)
    monkeypatch.setattr(keeper, "_pilier_accorde", lambda _d: True)
    monkeypatch.setattr(keeper, "_conns_port", lambda _p: 0)
    monkeypatch.setattr(keeper, "_activite_recente", lambda _p: False)
    monkeypatch.setattr(keeper, "_pilier_inutile", lambda *_a, **_kw: False)
    monkeypatch.setattr(keeper, "_CONTENTION_DITE", {})
    monkeypatch.setattr(keeper, "MONITOR_ONLY", False)

    calls_ensure: list[tuple[str, str]] = []
    monkeypatch.setattr(
        forge_ensure_service,
        "ensure",
        lambda nom, etat: (calls_ensure.append((nom, etat)) or {"success": True}),
    )

    idx = {"i": 0}

    def _fake_vm():
        i = min(idx["i"], len(avail_sequence_gb) - 1)
        idx["i"] += 1
        return SimpleNamespace(available=int(avail_sequence_gb[i] * (1024 ** 3)), percent=78.0)

    monkeypatch.setattr(psutil, "virtual_memory", _fake_vm)

    calls_liberer: list[tuple[float, bool]] = []

    def _fake_liberer(needed_ram_gb, prouve=False):
        calls_liberer.append((needed_ram_gb, prouve))
        if on_liberer is not None:
            return on_liberer(needed_ram_gb, prouve)
        return {"ok": True}

    monkeypatch.setattr(frm, "liberer_ram_pour_hub", _fake_liberer)
    return calls_ensure, calls_liberer


def test_dispo_insuffisante_puis_liberation_comble_demarre_pilier(monkeypatch):
    reserve = frm._ADMISSION_RESERVE_GB
    besoin = 2.5  # besoin MESURE de :8099 borne (19/11)
    dispo_initiale = 3.0  # < 2.5 + 4.0 = 6.5 Go
    dispo_apres = besoin + reserve + 0.5
    calls_ensure, calls_liberer = _setup_fakes(
        monkeypatch,
        wanted=True,
        avail_sequence_gb=[dispo_initiale, dispo_apres],
    )

    res = keeper._piliers_on_demand(ram=78.0)

    assert len(calls_liberer) == 1
    needed_demande, prouve_arg = calls_liberer[0]
    assert prouve_arg is True
    assert abs(needed_demande - (besoin + reserve - dispo_initiale)) < 1e-6
    assert calls_ensure == [("NokidoLlamaEmbed", "running")]
    assert any("NokidoLlamaEmbed->running ok=True" in item for item in res)


def test_liberation_insuffisante_refuse_demarrage_avec_motif_chiffre(monkeypatch):
    reserve = frm._ADMISSION_RESERVE_GB
    besoin = 2.5  # besoin MESURE de :8099 borne (19/11)
    dispo_initiale = 2.5
    dispo_apres = 4.5  # toujours < 2.5 + 4.0 = 6.5 Go
    calls_ensure, calls_liberer = _setup_fakes(
        monkeypatch,
        wanted=True,
        avail_sequence_gb=[dispo_initiale, dispo_apres],
    )

    res = keeper._piliers_on_demand(ram=78.0)

    assert len(calls_liberer) == 1
    assert calls_ensure == []
    assert len(res) == 1
    msg = res[0]
    assert "NON DEMARRE" in msg
    assert f"dispo {dispo_apres:.2f} Go" in msg
    assert f"besoin {besoin:.2f} Go" in msg
    assert f"reserve {reserve:.2f} Go" in msg


def test_exception_liberer_ram_journalisee_pas_muette(monkeypatch, capsys):
    def _boom(_needed, _prouve):
        raise RuntimeError("hub indisponible")

    calls_ensure, calls_liberer = _setup_fakes(
        monkeypatch,
        wanted=True,
        avail_sequence_gb=[2.0, 2.0],
        on_liberer=_boom,
    )

    res = keeper._piliers_on_demand(ram=78.0)
    captured = capsys.readouterr().out

    assert len(calls_liberer) == 1
    assert calls_ensure == []
    assert "liberer_ram_pour_hub" in captured
    assert "RuntimeError" in captured
    assert any("NON DEMARRE" in item for item in res)


def test_pilier_non_reclame_aucune_liberation(monkeypatch):
    calls_ensure, calls_liberer = _setup_fakes(
        monkeypatch,
        wanted=False,
        avail_sequence_gb=[2.0],
    )

    res = keeper._piliers_on_demand(ram=78.0)

    assert calls_liberer == []
    assert calls_ensure == []
    assert res == []
