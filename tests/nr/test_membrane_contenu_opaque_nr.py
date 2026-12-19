# -*- coding: utf-8 -*-
"""NR MEM-COVERAGE-001 (17/12) : un contenu non analysable (PDF, image, binaire, gros blob base64) part au cloud SANS
que la DLP puisse le lire -- la redaction ne voit que du bruit. Le scan est alors INCOMPLET : envoi cloud refuse,
motif nomme. Local : la donnee ne sort pas, pas de refus pour opacite."""
import pytest

from nokido_agent.app import forge_semantic_firewall as SF


@pytest.fixture(name="fw")
def _fw(monkeypatch):
    monkeypatch.setattr("nokido_agent.app.forge_opsec.is_network_kill", lambda: False)
    return SF.SemanticFirewall()


PDF = "%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj << /Type /Catalog >> endobj\nstream\n\x00\x01\x02 endstream"
DATA_URI = "voici la capture : data:image/png;base64," + "iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB" * 4
BINAIRE = "rapport " + "\ufffd" * 40 + " fin"
BLOB = "piece jointe : " + "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo0NTY3ODkw" * 20


@pytest.mark.parametrize("texte", [PDF, DATA_URI, BINAIRE, BLOB], ids=["pdf", "data_uri", "binaire", "blob_b64"])
def test_contenu_opaque_refuse_au_cloud(fw, texte):
    r = fw.pre_flight(texte, provider="openrouter")
    assert r.ok is False
    assert "scan incomplet" in r.reason.lower()


def test_contenu_opaque_dans_le_contexte_refuse(fw):
    r = fw.pre_flight("Resume ce document.", context=PDF, provider="openrouter")
    assert r.ok is False and "scan incomplet" in r.reason.lower()


def test_texte_ordinaire_passe(fw):
    r = fw.pre_flight("Explique la photosynthese en trois phrases simples.", provider="openrouter")
    assert r.ok is True, r.reason


def test_local_n_est_pas_refuse_pour_opacite(fw):
    r = fw.pre_flight(PDF, provider="local")
    assert "scan incomplet" not in (r.reason or "").lower()


def test_detecteur_pur():
    assert SF.contenu_opaque("bonjour, voici un texte normal.") is None
    assert SF.contenu_opaque(PDF)
    assert SF.contenu_opaque("sha256 " + "a" * 64) is None  # une empreinte n'est pas un blob
