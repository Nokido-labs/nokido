"""NR choix owner 07/12 « Hub + defi par LLM » (decision_moltbook_publication_hub_defi_llm_2026-12-07), 2e moitie :
`run action=moltbook operation=publier brouillon=<id> sha=<sha12> network=true` (ring <= 1). Preuve owner = ELICITATION
qui montre le TEXTE EXACT et l'empreinte ; seul ACCEPTE lance `forge_moltbook.py --publier <id> <sha12> --defi-auto`
sous session owner (gabarit _handle_gordon). Brouillon absent, deja publie ou d'empreinte differente : refus AVANT de
solliciter l'owner (jamais un accord sur un texte qui ne partira pas)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from nokido_agent.app import forge_mcp_elicitation as eli
from nokido_agent.app import forge_mcp_registry as reg_mod
from nokido_agent.app import forge_python_bin as py_mod
from nokido_agent.app import forge_sandbox_exec as sbx_mod

ID = "mb_20261207122852_b55c45"
SHA = "b55c45a783a1" + "0" * 52
TEXTE = "@diviner Missing vs suppressed is the distinction our list lacks."


def _registre(tmp_path, monkeypatch, statut="PREPARE", sha=SHA):
    monkeypatch.setattr(reg_mod, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr("nokido_agent.app.forge_corrigibility.corrigibility_gate", lambda *_a, **_k: (True, ""))
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(tmp_path / "motivation.jsonl"))
    obj = reg_mod.ToolRegistry.__new__(reg_mod.ToolRegistry)
    obj.root = tmp_path
    obj.db_path = tmp_path / "tools.db"
    obj._unicode_meta_clean = set()
    d = tmp_path / "sandbox" / "moltbook" / "brouillons"
    d.mkdir(parents=True)
    (d / ("%s.json" % ID)).write_text(json.dumps({
        "type": "commentaire", "post_id": "2bd863b1", "submolt": None, "titre": None, "contenu": TEXTE,
        "statut": statut, "sha256": sha, "id": ID}), encoding="utf-8")
    return obj


def _elicitation(monkeypatch, etat):
    vu = []

    async def _faux(action, detail="", delai=0):
        vu.append((action, detail))
        return None if etat is None else {"etat": etat}
    monkeypatch.setattr(eli, "confirmer_owner", _faux)
    return vu


def _owner(monkeypatch, sortie='{"ok": true, "statut": "PUBLIE"}'):
    appels = []

    def _faux(argv, timeout=300.0, cwd=None, capture_output=False):
        appels.append({"argv": list(argv), "timeout": timeout, "capture_output": capture_output})
        return {"ok": True, "rc": 0, "timed_out": False, "stdout": sortie + "\n", "stderr": ""}
    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", _faux)
    return appels


def _appel(r, ring=1, **extra):
    args = {"action": "moltbook", "operation": "publier", "brouillon": ID, "sha": SHA[:12], "network": True}
    args.update(extra)
    return json.loads(asyncio.run(r.dispatch("run", args, agent="CLAUDE", ring=ring)))


# INDISPONIBLE (pont sans Mcp-Session-Id) -> repli tray : test_moltbook_publier_tray_nr (choix owner 07/12)
@pytest.mark.parametrize("etat", [eli.REFUSE, eli.ANNULE, eli.EXPIRE, None])
def test_sans_accepte_rien_ne_part(tmp_path, monkeypatch, etat):
    r = _registre(tmp_path, monkeypatch)
    _elicitation(monkeypatch, etat)
    appels = _owner(monkeypatch)
    res = _appel(r)
    assert not appels and res.get("verdict") == "REFUS_ELICITATION", res


def test_accepte_montre_le_texte_exact_et_lance_la_cli_avec_defi_auto(tmp_path, monkeypatch):
    r = _registre(tmp_path, monkeypatch)
    vu = _elicitation(monkeypatch, eli.ACCEPTE)
    appels = _owner(monkeypatch)
    res = _appel(r)
    assert len(vu) == 1 and TEXTE in vu[0][1] and SHA[:12] in vu[0][1]
    script = str((Path(reg_mod.__file__).resolve().parent.parent / "tools" / "forge_moltbook.py").resolve())
    assert len(appels) == 1 and appels[0]["capture_output"] is True
    assert appels[0]["argv"] == [str(py_mod.LAFORGE_PYTHON), script, "--publier", ID, SHA[:12], "--defi-auto"]
    assert res == {"ok": True, "statut": "PUBLIE"}


@pytest.mark.parametrize("statut, sha", [("PUBLIE", SHA), ("PREPARE", "f" * 64)])
def test_brouillon_deja_publie_ou_empreinte_differente_refuse_sans_solliciter(tmp_path, monkeypatch, statut, sha):
    r = _registre(tmp_path, monkeypatch, statut=statut, sha=sha)
    vu = _elicitation(monkeypatch, eli.ACCEPTE)
    appels = _owner(monkeypatch)
    res = _appel(r)
    assert not vu and not appels and not res.get("ok", False), res


def test_brouillon_absent_refuse_sans_solliciter(tmp_path, monkeypatch):
    r = _registre(tmp_path, monkeypatch)
    vu = _elicitation(monkeypatch, eli.ACCEPTE)
    appels = _owner(monkeypatch)
    res = _appel(r, brouillon="mb_20261207000000_aaaaaa")
    assert not vu and not appels and not res.get("ok", False), res


@pytest.mark.parametrize("ring, extra", [
    (2, {}), (1, {"brouillon": "../../x"}), (1, {"sha": "zz"}), (1, {"network": False})])
def test_validation_refuse_sans_solliciter(tmp_path, monkeypatch, ring, extra):
    r = _registre(tmp_path, monkeypatch)
    vu = _elicitation(monkeypatch, eli.ACCEPTE)
    appels = _owner(monkeypatch)
    res = _appel(r, ring=ring, **extra)
    assert not vu and not appels and not res.get("ok", False), res
