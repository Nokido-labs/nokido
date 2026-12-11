"""NR choix owner 07/12 « Ligne maintenant, tray apres » : quand l'elicitation est INDISPONIBLE (pont nokido-oauth sans
Mcp-Session-Id, mesure 07/12), `run action=moltbook operation=publier` depose une DECISION `moltbook-publier` au tray
(patron pair-ordre) : la fenetre montre le TEXTE EXACT ; seul le Oui de l'owner lance la CLI --defi-auto sous session
owner, avec les parametres SCELLES au depot (empreinte). Non, alteration ou empreinte absente : rien ne part."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from nokido_agent.app import forge_mcp_elicitation as eli
from nokido_agent.app import forge_mcp_registry as reg_mod
from nokido_agent.app import forge_ordres_bureau as ob
from nokido_agent.app import forge_python_bin as py_mod
from nokido_agent.app import forge_sandbox_exec as sbx_mod

RACINE = Path(__file__).resolve().parents[2]
ID = "mb_20261207122852_b55c45"
SHA = "b55c45a783a1" + "0" * 52
TEXTE = "@diviner Missing vs suppressed is the distinction our list lacks."


@pytest.fixture(autouse=True)
def _reset():
    def _vider():
        with ob._VERROU:
            ob._ORDRES.clear()
            ob._A_DECIDER.clear()
            ob._DECIDEURS.clear()
            ob._EMPREINTES_ORDRES.clear()
    _vider()
    ob.enregistrer_decideur("moltbook-publier", ob.decideur_moltbook_publier)
    yield
    _vider()


@pytest.fixture
def owner(monkeypatch):
    appels = []

    def _faux(argv, timeout=300.0, cwd=None, capture_output=False):
        appels.append(list(argv))
        return {"ok": True, "rc": 0, "timed_out": False, "stderr": "",
                "stdout": json.dumps({"ok": True, "operation": "publier_commentaire", "statut": "PUBLIE"}) + "\n"}
    monkeypatch.setattr(sbx_mod, "run_argv_as_owner", _faux)
    return appels


def _registre(tmp_path, monkeypatch):
    monkeypatch.setattr(reg_mod, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr("nokido_agent.app.forge_corrigibility.corrigibility_gate", lambda *_a, **_k: (True, ""))
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(tmp_path / "motivation.jsonl"))
    obj = reg_mod.ToolRegistry.__new__(reg_mod.ToolRegistry)
    obj.root, obj.db_path, obj._unicode_meta_clean = tmp_path, tmp_path / "tools.db", set()
    d = tmp_path / "sandbox" / "moltbook" / "brouillons"
    d.mkdir(parents=True)
    (d / ("%s.json" % ID)).write_text(json.dumps({
        "type": "commentaire", "post_id": "2bd863b1", "contenu": TEXTE, "statut": "PREPARE", "sha256": SHA,
        "id": ID}), encoding="utf-8")

    async def _indispo(action, detail="", delai=0):
        return {"etat": eli.INDISPONIBLE, "raison": "requete sans Mcp-Session-Id"}
    monkeypatch.setattr(eli, "confirmer_owner", _indispo)
    return obj


def _publier_par_hub(r):
    args = {"action": "moltbook", "operation": "publier", "brouillon": ID, "sha": SHA[:12], "network": True}
    return json.loads(asyncio.run(r.dispatch("run", args, agent="CLAUDE", ring=1)))


def _script():
    return str((Path(reg_mod.__file__).resolve().parent.parent / "tools" / "forge_moltbook.py").resolve())


def test_indisponible_depose_au_tray_avec_le_texte_exact_sans_rien_lancer(tmp_path, monkeypatch, owner):
    res = _publier_par_hub(_registre(tmp_path, monkeypatch))
    assert res.get("verdict") == "EN_ATTENTE_TRAY" and res.get("ordre"), res
    assert not owner
    o = [x for x in ob._ORDRES if x["action"] == "moltbook-publier"]
    assert len(o) == 1 and o[0].get("a_valider") is True
    p = o[0]["parametres"]
    assert p["brouillon"] == ID and p["sha12"] == SHA[:12] and p["texte"] == TEXTE


def test_oui_au_tray_lance_la_cli_une_fois(tmp_path, monkeypatch, owner):
    ordre = _publier_par_hub(_registre(tmp_path, monkeypatch))["ordre"]
    assert ob.prendre("TRAY").get("etat") == ob.ORDRE
    dec = ob.decider("TRAY", ordre, True)
    assert dec.get("etat") == "DECIDE" and dec["retour"].get("ok") is True, dec
    assert owner == [[str(py_mod.LAFORGE_PYTHON), _script(), "--publier", ID, SHA[:12], "--defi-auto"]]
    assert ob.decider("TRAY", ordre, True).get("etat") == ob.REFUSE and len(owner) == 1


def test_non_au_tray_rien_ne_part(tmp_path, monkeypatch, owner):
    ordre = _publier_par_hub(_registre(tmp_path, monkeypatch))["ordre"]
    ob.prendre("TRAY")
    ob.decider("TRAY", ordre, False)
    assert not owner


def test_parametres_alteres_ou_empreinte_absente_refuses(owner):
    o = ob.deposer_moltbook_publier(ID, SHA[:12], "CLAUDE", cible="commentaire sous 2bd863b1", texte=TEXTE)
    alteres = dict(o["parametres"], sha12="ffffffffffff")
    r = ob.decideur_moltbook_publier(o.get("cible", ""), True, parametres=alteres, ordre_id=o["id"])
    assert isinstance(r, dict) and r.get("ok") is False and not owner
    r2 = ob.decideur_moltbook_publier("", True, parametres=o["parametres"], ordre_id="ordre-inconnu")
    assert isinstance(r2, dict) and r2.get("ok") is False and not owner


def test_cablage_module_et_tray():
    assert "moltbook-publier" in ob.DECISIONS
    src = (RACINE / "app" / "forge_ordres_bureau.py").read_text(encoding="utf-8")
    assert '\nenregistrer_decideur("moltbook-publier", decideur_moltbook_publier)' in src
    tray = (RACINE / "tools" / "nokido_tray.py").read_text(encoding="utf-8")
    debut = tray.index("DECISIONS_TRAY = (")
    assert '"moltbook-publier"' in tray[debut:tray.index(")", debut)]
    assert 'elif action == "moltbook-publier":' in tray, "la fenetre doit montrer le texte exact qui sera publie"
