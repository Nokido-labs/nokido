"""NR 13/12 -- action hub `signer_preuve_ci` (PRV-001 etape 4). Ecart TDD : code ecrit avant ce test ; il fixe le
contrat. Le plan de controle signe avec l'identite HUB ; l'appelant ne fournit NI journal NI racine (un faux journal
ferait signer un faux TERMINAL) ; ring > 1 refuse ; seul un `ci_proof.json` existant est accepte ; une panne est DITE.
"""
import asyncio
import json
import sys
import types

from nokido_agent.app import forge_signature_hub as sh
from nokido_agent.app.forge_mcp_registry import ToolRegistry

vus = {}


def _appel(args, ring=0):
    return json.loads(asyncio.run(ToolRegistry.handle_hub(ToolRegistry.__new__(ToolRegistry),
                                                          dict(args, action="signer_preuve_ci"), "OWNER", ring)))


def _faux(monkeypatch, effet=None):
    mod = types.ModuleType("forge_ci_reference")

    def signer_run(preuve, run_id, signataire, **kw):
        vus.update(preuve=preuve, run_id=run_id, signataire=signataire, kw=kw)
        if effet:
            raise effet
        return {"ok": True, "jws": str(preuve.with_suffix(".jws"))}
    mod.signer_run = signer_run
    monkeypatch.setitem(sys.modules, "forge_ci_reference", mod)
    monkeypatch.setattr(sh, "obtenir_signataire", lambda **kw: ("SIG", kw))
    vus.clear()


def test_signe_avec_l_identite_hub_et_le_journal_canonique(tmp_path, monkeypatch):
    _faux(monkeypatch)
    p = tmp_path / "ci_proof.json"
    p.write_text("{}", encoding="utf-8")
    r = _appel({"preuve": str(p), "run_id": "r1", "journal": str(tmp_path / "faux.jsonl")})
    assert r["ok"], r
    assert vus["signataire"] == ("SIG", {"identite": "HUB"}) and vus["run_id"] == "r1"
    assert vus["kw"] == {}, "journal/racine fournis par l'appelant : %s" % vus["kw"]


def test_ring_au_dela_de_1_refuse(tmp_path, monkeypatch):
    _faux(monkeypatch)
    p = tmp_path / "ci_proof.json"
    p.write_text("{}", encoding="utf-8")
    r = _appel({"preuve": str(p), "run_id": "r1"}, ring=2)
    assert not r["ok"] and "ring" in r["motif"] and not vus


def test_autre_fichier_que_ci_proof_refuse(tmp_path, monkeypatch):
    _faux(monkeypatch)
    p = tmp_path / "autre.json"
    p.write_text("{}", encoding="utf-8")
    assert not _appel({"preuve": str(p), "run_id": "r1"})["ok"] and not vus


def test_action_et_parametres_dans_le_schema_servi():
    outils = ToolRegistry._raw_tool_catalog(ToolRegistry.__new__(ToolRegistry))
    hub = next(o for o in outils if o.get("name") == "hub")
    props = hub["inputSchema"]["properties"]
    assert "signer_preuve_ci" in props["action"]["enum"], "action inappelable par un client MCP"
    assert {"preuve", "run_id"} <= set(props), sorted(props)


def test_panne_dite_jamais_avalee(tmp_path, monkeypatch):
    _faux(monkeypatch, effet=RuntimeError("tpm absent"))
    p = tmp_path / "ci_proof.json"
    p.write_text("{}", encoding="utf-8")
    r = _appel({"preuve": str(p), "run_id": "r1"})
    assert not r["ok"] and "tpm absent" in r["motif"], r
