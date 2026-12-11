# -*- coding: utf-8 -*-
"""NR 05/12 soir (owner « intention par drapeau de service ») : le delestage RAM du superviseur a endormi le worker de
veille en plein lot de rattrapage (laforge-master.log 22:25:43). Le worker TIENT sandbox/veille.wanted (lu par
supervisor_intention.ts SERVICE_INTENT, TTL 900 s) tant que le rattrapage est demande et a chaque element d'un lot,
et le REND quand le rattrapage est TERMINE."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_spec = importlib.util.spec_from_file_location("ww_intention", ROOT / "tools" / "forge_watch_agent_worker.py")
WW = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(WW)


def _adm():
    return {"admit": True}


def test_lot_tient_l_intention_a_chaque_element(tmp_path):
    flag = tmp_path / "veille_rattrapage.wanted"
    flag.write_text(json.dumps({"depuis": "2026-03-01"}), encoding="utf-8")
    intention = tmp_path / "veille.wanted"
    vus = []

    def _etape(depuis, limite):
        vus.append(intention.exists())
        intention.unlink()
        WW._tenir_intention()  # un element du lot rafraichit le drapeau
        vus.append(intention.exists())
        return {"faits": 1}

    r = WW._tick_rattrapage(flag=flag, marque=tmp_path / "m.last", admission_fn=_adm,
                            etapes={"candidats": _etape})
    assert r["etat"] == "EN_COURS" and vus == [True, True], (r, vus)
    assert intention.exists()


def test_rattrapage_termine_rend_l_intention(tmp_path):
    flag = tmp_path / "veille_rattrapage.wanted"
    flag.write_text(json.dumps({"depuis": "2026-03-01"}), encoding="utf-8")
    intention = tmp_path / "veille.wanted"
    r = WW._tick_rattrapage(flag=flag, marque=tmp_path / "m.last", admission_fn=_adm,
                            etapes={"candidats": lambda d, l: {"faits": 0}}, restants_fn=lambda d: [])
    assert r["etat"] == "TERMINE" and not flag.exists() and not intention.exists(), r


def test_sans_demande_aucune_intention(tmp_path):
    r = WW._tick_rattrapage(flag=tmp_path / "veille_rattrapage.wanted", marque=tmp_path / "m.last",
                            admission_fn=_adm, etapes={})
    assert r["etat"] == "AUCUNE_DEMANDE" and not (tmp_path / "veille.wanted").exists()
