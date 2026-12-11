# -*- coding: utf-8 -*-
"""NR 06/12 (5e critique ChatGPT, ordre 1 « critere de lacune TRANSMIS ») : la veille de la soif porte le critere de
sa lacune jusqu'a l'ingestion (create_job(critere=) -> contexte critere_lacune -> garde 7 de _step_ingest, alpha
0c36c66da). Avant : _creer_veille_soif appelait create_job sans critere ; la veille torpeur (textes integraux
EuropePMC, chaine courte) a ingere pleine conscience et thyroide (canari job_d8cc59caad11). Meme critere amont et
aval : celui que lit l'instrument de la lacune (lac["critere"]["termes"])."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_epistemic_daemon as d  # noqa: E402
import nokido_agent.app.forge_watch_agent as W  # noqa: E402

LAC = {"cle": "k_torpeur", "instrument": "physiologie_fts", "question": "torpeur",
       "critere": {"termes": ["torpor", "metabolic"]}, "remesures_sans_effet": 99}


def _capter(monkeypatch):
    appels = []
    monkeypatch.setattr(W, "create_job", lambda **kw: appels.append(kw) or "wj_nr")
    return appels


def test_critere_tire_de_la_lacune():
    assert d._critere_soif(LAC, "k_torpeur") == {"termes": ["torpor", "metabolic"], "source": "lacune:k_torpeur"}
    assert d._critere_soif({"critere": {"termes": "torpor AND metabolic"}}, "k")["termes"] == ["torpor", "metabolic"]
    assert d._critere_soif({"question": "x"}, "k") is None


def test_la_veille_par_urls_porte_le_critere(monkeypatch):
    appels = _capter(monkeypatch)
    d._creer_veille_soif("torpeur", urls=["https://europepmc.org/a"], critere=d._critere_soif(LAC, "k_torpeur"))
    assert appels[0]["critere"]["termes"] == ["torpor", "metabolic"]
    assert appels[0]["urls"] == ["https://europepmc.org/a"]


def test_la_voie_des_pistes_transmet_le_critere(monkeypatch):
    appels = _capter(monkeypatch)
    vu = {}

    def faux_pistes(cle, creer=None, maintenant=None):
        vu["jid"] = creer("torpeur", urls=["https://europepmc.org/b"])
        return {"ok": True}

    monkeypatch.setattr(d.ev, "lancer_pistes", faux_pistes)
    d._traiter_lacune_stagnante("k_torpeur", LAC, 0.0, [])
    assert vu["jid"] == "wj_nr"
    assert appels[0]["critere"] == {"termes": ["torpor", "metabolic"], "source": "lacune:k_torpeur"}


def test_veille_par_organe_porte_le_critere(monkeypatch):
    appels = _capter(monkeypatch)
    monkeypatch.setattr(d.ev, "debuter_enquete", lambda *a, **k: None)
    r = d._veille_par_organe("torpeur", "k_torpeur", critere=d._critere_soif(LAC, "k_torpeur"))
    assert r["ok"] and appels[0]["critere"]["source"] == "lacune:k_torpeur"
