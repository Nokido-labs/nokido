"""NR 2026-11-15 -- un doublon d'ecoute TUE par le corps n'est pas une alarme ; sa RECIDIVE en est une, nommee.

Mesure (alerte 699, 15/11 ~10 h 05, owner : « tu n'as TOUJOURS pas resolu ce probleme ») :
`_algedonic_signals` emettait `port_reconcile` en `high` des qu'un doublon etait termine -- meme quand le kill
avait REUSSI -- sans port ni service ; `forge_coagulation._triage` n'avait aucune regle pour ce sujet et
l'escaladait « haute severite non classee ». Une alerte sans decision possible est un defaut du corps.
Contrat : soin reussi = `medium` (trace, n'escalade pas) et acquitte ; kill rate ou recidive d'un meme service
= `high`, service nomme, decision possible ; l'identite du doublon (ppid, nom) est prise AVANT le kill et
consignee au registre, sinon la recidive n'est pas mesurable et son createur reste ILLISIBLE.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _homeo():
    return importlib.import_module("forge_homeostasis_orchestrator")


def _pr():
    return importlib.import_module("forge_port_reconcile")


def _coag():
    return importlib.import_module("forge_coagulation")


def _out(result):
    return {"phases": {"reconcile": {"ok": True, "result": result}}}


Z_OK = {"port": 8780, "service": "NokidoWebHub", "zombie_pid": 6016, "legit_pid": 100, "ppid": 4, "nom": "python.exe"}


def test_un_doublon_termine_avec_succes_n_est_pas_une_alarme():
    sigs = [s for s in _homeo()._algedonic_signals(_out({"zombies": [Z_OK], "reconciled": [6016]}))
            if "port_reconcile" in s["kind"]]
    assert sigs and all(s["severity"] not in ("high", "critical") for s in sigs), sigs
    assert "NokidoWebHub" in sigs[0]["detail"] and "8780" in sigs[0]["detail"], sigs


def test_un_kill_rate_escalade_en_nommant_le_service():
    z = dict(Z_OK, err="AccessDenied")
    sigs = _homeo()._algedonic_signals(_out({"zombies": [z], "reconciled": []}))
    hauts = [s for s in sigs if s["severity"] == "high"]
    assert hauts and "NokidoWebHub" in hauts[0]["detail"], sigs


def test_la_recidive_d_un_service_escalade_avec_une_decision():
    sigs = _homeo()._algedonic_signals(_out({"zombies": [Z_OK], "reconciled": [6016],
                                             "recidives": {"NokidoWebHub": 4}}))
    rec = [s for s in sigs if s["kind"] == "port_reconcile_recidive"]
    assert rec and rec[0]["severity"] == "high" and "NokidoWebHub" in rec[0]["detail"], sigs


def test_la_coagulation_classe_les_trois_cas_sans_non_classee():
    c = _coag()
    voie, raison = c._triage({"kind": "algedonic:port_reconcile", "severity": "high",
                              "payload": "doublon NokidoWebHub:8780 service down"})
    assert voie == "ack" and "non class" not in raison, (voie, raison)
    voie, raison = c._triage({"kind": "algedonic:port_reconcile_recidive", "severity": "high", "payload": "x"})
    assert voie == "escalate" and "non class" not in raison, (voie, raison)
    voie, raison = c._triage({"kind": "algedonic:port_reconcile_echec", "severity": "high", "payload": "x"})
    assert voie == "escalate" and "non class" not in raison, (voie, raison)


def test_le_registre_rend_la_recidive_mesurable(tmp_path):
    pr = _pr()
    reg = tmp_path / "registre.jsonl"
    for i in range(3):
        pr.consigner([dict(Z_OK, zombie_pid=6000 + i)], chemin=reg, maintenant=1000.0 + i)
    pr.consigner([dict(Z_OK, service="NokidoAutre")], chemin=reg, maintenant=1003.0)
    pr.consigner([dict(Z_OK, zombie_pid=1)], chemin=reg, maintenant=1000.0 - 90000)   # hors fenetre
    lignes = [json.loads(l) for l in reg.read_text(encoding="utf-8").splitlines()]
    assert lignes[0]["ppid"] == 4 and lignes[0]["nom"] == "python.exe", lignes[0]
    rec = pr.recidives(chemin=reg, maintenant=1010.0, fenetre_s=86400, seuil=3)
    assert rec == {"NokidoWebHub": 3}, rec


def test_registre_illisible_ne_fabrique_pas_de_recidive(tmp_path):
    assert _pr().recidives(chemin=tmp_path / "absent.jsonl", maintenant=1.0) == {}
