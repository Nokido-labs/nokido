"""NR z.ai :5557 (16/12) : brain_worker ZMQ ne se reactive JAMAIS sans authentification.

Aujourd'hui `disabled = true` (embedder souverain :8099). Une reactivation sans CURVE exposerait un REQ/REP sans
identite. Deux chemins : la politique Python (`forge_startup._brain_worker_autorise`) et le superviseur Deno, qui lit
le meme services.toml ; le second est couvert ici par la configuration elle-meme.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

from nokido_agent.app import forge_startup as fs

RACINE = Path(__file__).resolve().parents[2]
SERVICES = RACINE / "proxy_deno" / "core" / "services.toml"


def _toml(tmp_path: Path, corps: str) -> Path:
    p = tmp_path / "services.toml"
    p.write_text(corps, encoding="utf-8")
    return p


def test_reactivation_sans_auth_refusee(tmp_path):
    ok, motif = fs._brain_worker_autorise(_toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = false\n'))
    assert ok is False and "authentification" in motif


def test_auth_declaree_sans_cle_au_coffre_refusee(tmp_path, monkeypatch):
    monkeypatch.setattr(fs, "_cle_curve_brain_worker", lambda: None)
    ok, motif = fs._brain_worker_autorise(
        _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = false\nzmq_auth = "curve"\n'))
    assert ok is False and "cle" in motif


def test_auth_declaree_et_cle_presente_autorisee(tmp_path, monkeypatch):
    monkeypatch.setattr(fs, "_cle_curve_brain_worker", lambda: "presente")
    ok, _ = fs._brain_worker_autorise(
        _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = false\nzmq_auth = "curve"\n'))
    assert ok is True


def test_disabled_reste_refuse(tmp_path):
    ok, _ = fs._brain_worker_autorise(_toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\ndisabled = true\n'))
    assert ok is False


def test_configuration_vivante_jamais_active_sans_curve():
    """Chemin Deno : le superviseur lit services.toml ; actif sans zmq_auth = 'curve' = refuse au commit."""
    with open(SERVICES, "rb") as fh:
        donnees = tomllib.load(fh)
    for svc in donnees.get("service", []) or []:
        if isinstance(svc, dict) and svc.get("name") == "NokidoBrainWorker" and not svc.get("disabled"):
            assert svc.get("zmq_auth") == "curve", "NokidoBrainWorker actif sans authentification ZMQ"
