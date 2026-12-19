# -*- coding: utf-8 -*-
"""NR P0 (analyse ZMQ de l'owner, 15/12) : le lancement de la TUI (forge_startup.main) relancait brain_worker.py
(:5557) des que le ping echouait, sans lire `disabled = true` de proxy_deno/core/services.toml (NokidoBrainWorker,
parque depuis le 24/07, embedder souverain :8099). La politique de services.toml fait foi : desactive = jamais lance.
Absence de la cle ou toml illisible : ILLISIBLE, et le doute ne lance rien (fail-closed)."""
from pathlib import Path

from nokido_agent.app import forge_startup


def _toml(tmp_path: Path, corps: str) -> Path:
    p = tmp_path / "services.toml"
    p.write_text(corps, encoding="utf-8")
    return p


def test_desactive_dans_services_toml_interdit_le_lancement(tmp_path):
    p = _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\nport = 5557\ndisabled = true\n')
    autorise, motif = forge_startup._brain_worker_autorise(p)
    assert autorise is False
    assert "disabled" in motif


def test_actif_dans_services_toml_autorise(tmp_path, monkeypatch):
    # 16/12 (z.ai :5557) : actif ne suffit plus, il faut CURVE declare et la cle au coffre
    # (tests/nr/test_brain_worker_5557_auth_nr.py couvre les refus).
    monkeypatch.setattr(forge_startup, "_cle_curve_brain_worker", lambda: "presente")
    p = _toml(tmp_path, '[[service]]\nname = "NokidoBrainWorker"\nport = 5557\nzmq_auth = "curve"\n')
    autorise, _ = forge_startup._brain_worker_autorise(p)
    assert autorise is True


def test_toml_absent_ou_illisible_ne_lance_rien(tmp_path):
    autorise, motif = forge_startup._brain_worker_autorise(tmp_path / "absent.toml")
    assert autorise is False and "ILLISIBLE" in motif
    p = _toml(tmp_path, "[[service]\nname = ")
    autorise, motif = forge_startup._brain_worker_autorise(p)
    assert autorise is False and "ILLISIBLE" in motif


def test_service_non_declare_ne_lance_rien(tmp_path):
    p = _toml(tmp_path, '[[service]]\nname = "Autre"\n')
    autorise, motif = forge_startup._brain_worker_autorise(p)
    assert autorise is False and "non declare" in motif


def test_vrai_services_toml_garde_brain_worker_desactive():
    vrai = Path(forge_startup.__file__).resolve().parents[1] / "proxy_deno" / "core" / "services.toml"
    autorise, _ = forge_startup._brain_worker_autorise(vrai)
    assert autorise is False


def test_main_consulte_la_politique_avant_popen():
    src = Path(forge_startup.__file__).read_text(encoding="utf-8")
    i_popen = src.index('_brain_script = Path(__file__).parent / "brain_worker.py"')
    i_garde = src.rfind("_brain_worker_autorise(", 0, i_popen)
    assert i_garde != -1, "le lancement de brain_worker doit etre precede du controle de politique"
