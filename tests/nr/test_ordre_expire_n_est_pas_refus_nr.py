"""NR 14/12 (choix owner « maintenant ») : ordre-68dec972432c, fenêtre du tray EXPIRÉE sans réponse (dépôt 23:05:29,
décision 23:07:29 = échéance) a été consigné « refuse par l'owner » : une décision attribuée à l'owner qui n'en a pris
aucune. Contrat :
- le tray répond `decision-expiree` quand sa fenêtre expire (`_reponse_decision`, `_boite_oui_non` marque l'ordre) ;
- le hub l'accepte : le décideur reçoit NON (rien n'est accordé), mais le journal porte `expire: true` et le
  demandeur lit EXPIRÉ, jamais « refusé par l'owner » ;
- un vrai Non reste un refus.
Chemin réel du bureau (deposer -> prendre -> demander_ordre -> decider) ; journal, file, notifications ISOLÉS.
"""
from __future__ import annotations

import ast
import asyncio
import importlib
import json
import types
from pathlib import Path

import pytest

ob = importlib.import_module("nokido_agent.app.forge_ordres_bureau")
_SRC_TRAY = (Path(__file__).resolve().parents[2] / "tools" / "nokido_tray.py").read_text(encoding="utf-8")


@pytest.fixture
def bureau(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, "JOURNAL", tmp_path / "ordres_bureau.jsonl")
    monkeypatch.setattr(ob, "_ORDRES", [])
    monkeypatch.setattr(ob, "_EMPREINTES_ORDRES", {})
    monkeypatch.setattr(ob, "_A_DECIDER", {})
    notes = []
    monkeypatch.setattr(ob, "_notifier_demandeur", lambda dest, msg: notes.append((dest, msg)) or True)
    vus = []
    decideurs = dict(ob._DECIDEURS)
    decideurs["go-accord"] = lambda cible, oui, ordre_id="": vus.append(oui) or (
        "GO accorde" if oui else "GO refuse par l'owner : rien ecrit")
    monkeypatch.setattr(ob, "_DECIDEURS", decideurs)

    def jouer(reponse):
        o = ob.deposer("go-accord", "AGENT_NR", "nr", a_valider=True, cible="item-nr")
        pris = ob.prendre("TRAY")
        assert o["id"] in json.dumps(pris, default=str)
        rendu = asyncio.run(ob.demander_ordre("TRAY", reponse, cible=o["id"]))
        lignes = [json.loads(x) for x in ob.JOURNAL.read_text(encoding="utf-8").splitlines() if x.strip()]
        decide = [x for x in lignes if x.get("evenement") == "decide" and x.get("id") == o["id"]]
        return rendu, decide, vus, notes
    return jouer


def test_expiration_n_est_pas_un_refus_de_l_owner(bureau):
    rendu, decide, vus, notes = bureau("decision-expiree")
    assert vus == [False], "le decideur doit recevoir NON : rien n'est accorde"
    assert decide and decide[0].get("expire") is True and decide[0].get("oui") is False, decide
    texte = json.dumps(decide[0]["resultat"], ensure_ascii=False)
    assert "EXPIR" in texte and "refuse par l'owner" not in texte, texte
    assert notes and "EXPIR" in notes[0][1] and "refuse par l'owner" not in notes[0][1], notes
    # ordre-c16607e90270 (14/12) : l'expiration arrivait en ERR_INTERNAL ; ce n'est pas une panne, c'est un delai
    assert json.loads(notes[0][1])["intent"] == "ERR_TIMEOUT", notes


def test_un_vrai_non_reste_un_refus(bureau):
    rendu, decide, vus, notes = bureau("decision-non")
    assert vus == [False]
    assert decide and not decide[0].get("expire"), decide
    assert "refuse par l'owner" in json.dumps(decide[0]["resultat"], ensure_ascii=False)


# ── côté tray : la réponse renvoyée au hub (fonction extraite par AST, convention des NR du tray) ──────────────
def _fonction_du_tray(nom: str):
    noeud = next(n for n in ast.parse(_SRC_TRAY).body if isinstance(n, ast.FunctionDef) and n.name == nom)
    module = compile(ast.Module(body=[noeud], type_ignores=[]), "nokido_tray.py", "exec")
    code = next(c for c in module.co_consts if isinstance(c, types.CodeType) and c.co_name == nom)
    defauts = tuple(ast.literal_eval(d) for d in noeud.args.defaults) or None
    return types.FunctionType(code, {"__builtins__": __builtins__}, nom, defauts)


def test_tray_repond_decision_expiree():
    rep = _fonction_du_tray("_reponse_decision")
    assert rep(False, False, {"_expire": True}) == "decision-expiree"
    assert rep(False, False, {}) == "decision-non"
    assert rep(True, False, {}) == "decision-oui"
    assert rep(True, True, {}) == "decision-oui-ring1"
