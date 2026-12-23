"""NR (16/12, A30-1) -- `tools/forge_hub_token_rotation.py --execute` affichait
`ROTATED vault FORGE_MCP_TOKEN : 78b3b27ea8d9 -> 56f25822a9ea` alors que l'ecriture avait ete REFUSEE (coffre reserve
sous SYSTEM) : l'inventaire suivant montrait toujours 78b3b27ea8d9 au coffre, accepte par le hub. `execute` ignorait
le retour de `set_secret`. Une ecriture refusee doit dire ECHEC, ne rien remplacer dans les configs et finir non nul."""
from __future__ import annotations

import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _charger():
    spec = importlib.util.spec_from_file_location("rotation_nr", RACINE / "tools" / "forge_hub_token_rotation.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_ecriture_refusee_dit_echec(monkeypatch, capsys):
    m = _charger()
    import nokido_agent.app.forge_secrets as fs

    ancien = "a" * 64
    monkeypatch.setattr(m, "_vault_tokens", lambda: ("trouve", {"FORGE_MCP_TOKEN": ancien}))
    monkeypatch.setattr(fs, "set_secret", lambda k, v: False)
    monkeypatch.setattr(m, "CONFIG_FILES", [])
    rc = m.execute(["FORGE_MCP_TOKEN"])
    out = capsys.readouterr().out
    assert "ROTATED" not in out, out
    assert "ECHEC" in out and "FORGE_MCP_TOKEN" in out, out
    assert rc != 0
    assert ancien not in out


def test_ecriture_acceptee_dit_rotated(monkeypatch, capsys):
    m = _charger()
    import nokido_agent.app.forge_secrets as fs

    monkeypatch.setattr(m, "_vault_tokens", lambda: ("trouve", {"FORGE_TOKEN_X": "b" * 64}))
    monkeypatch.setattr(fs, "set_secret", lambda k, v: True)
    monkeypatch.setattr(m, "CONFIG_FILES", [])
    monkeypatch.setattr(m, "_propager_env", lambda nouvelles, *a, **k: [])
    rc = m.execute(["FORGE_TOKEN_X"])
    out = capsys.readouterr().out
    assert "ROTATED vault FORGE_TOKEN_X" in out and rc == 0, out
