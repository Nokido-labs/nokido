"""NR « digestion nocturne par l'organe » (decision owner 2026-12-03).

Mesure qui l'impose : 51 veilles ingere_non_digere ; la digestion n'avancait QUE par des lots
manuels (forge_veille_redigerer --candidats --deterministe puis --promouvoir). La nuit, le
worker de veille (organe) joue lui-meme un lot DETERMINISTE (sans LLM), sous admission
CPU/RAM fail-closed, au plus une fois par periode.
"""
from __future__ import annotations

import inspect
import time

from nokido_agent.tools import forge_watch_agent_worker as wk


def _espions():
    appels = []
    return appels, (lambda limite: appels.append(("candidats", limite)) or {"OK": 1}), \
        (lambda limite: appels.append(("promotion", limite)) or {"PROMU": 1})


def test_le_jour_rien_ne_se_joue(tmp_path):
    appels, cand, prom = _espions()
    r = wk._tick_digestion_nocturne(nuit_fn=lambda now=None: False, admission_fn=lambda: {"admit": True},
                                    candidats_fn=cand, promouvoir_fn=prom, marque=tmp_path / "m")
    assert r["etat"] == "JOUR" and appels == []


def test_phase_illisible_rien_ne_se_joue(tmp_path):
    appels, cand, prom = _espions()
    r = wk._tick_digestion_nocturne(nuit_fn=lambda now=None: None, admission_fn=lambda: {"admit": True},
                                    candidats_fn=cand, promouvoir_fn=prom, marque=tmp_path / "m")
    assert r["etat"] == "PHASE_ILLISIBLE" and appels == []


def test_la_nuit_sans_admission_differe(tmp_path):
    appels, cand, prom = _espions()
    r = wk._tick_digestion_nocturne(nuit_fn=lambda now=None: True,
                                    admission_fn=lambda: {"admit": False, "motif": "CPU 95%"},
                                    candidats_fn=cand, promouvoir_fn=prom, marque=tmp_path / "m")
    assert r["etat"] == "DIFFERE" and "CPU" in r["motif"] and appels == []
    assert not (tmp_path / "m").exists()  # un lot differe ne consomme pas la periode


def test_la_nuit_admis_candidats_puis_promotion(tmp_path):
    appels, cand, prom = _espions()
    r = wk._tick_digestion_nocturne(nuit_fn=lambda now=None: True, admission_fn=lambda: {"admit": True},
                                    candidats_fn=cand, promouvoir_fn=prom, marque=tmp_path / "m")
    assert r["etat"] == "FAIT"
    assert appels == [("candidats", wk.DIGESTION_NUIT_LIMITE), ("promotion", wk.DIGESTION_NUIT_LIMITE)]
    assert (tmp_path / "m").exists()


def test_periode_refractaire(tmp_path):
    m = tmp_path / "m"
    m.write_text(str(time.time()), encoding="utf-8")
    appels, cand, prom = _espions()
    r = wk._tick_digestion_nocturne(nuit_fn=lambda now=None: True, admission_fn=lambda: {"admit": True},
                                    candidats_fn=cand, promouvoir_fn=prom, marque=m)
    assert r["etat"] == "REFRACTAIRE" and appels == []


def test_candidats_en_erreur_n_empechent_pas_la_promotion(tmp_path):
    appels = []

    def cand(limite):
        raise RuntimeError("embedder muet")

    r = wk._tick_digestion_nocturne(nuit_fn=lambda now=None: True, admission_fn=lambda: {"admit": True},
                                    candidats_fn=cand,
                                    promouvoir_fn=lambda limite: appels.append(limite) or {},
                                    marque=tmp_path / "m")
    assert "ERREUR" in str(r["candidats"]) and appels == [wk.DIGESTION_NUIT_LIMITE]


def test_phase_nuit_lit_le_circadien():
    from datetime import datetime
    assert wk._phase_nuit(datetime(2026, 12, 3, 3, 0)) is True
    assert wk._phase_nuit(datetime(2026, 12, 3, 14, 0)) is False


def test_la_boucle_du_worker_appelle_le_tick():
    # 03/12 : appel par `_lancer_digestion` (tache de fond, la veille diurne n'attend plus la digestion)
    assert "_lancer_digestion(" in inspect.getsource(wk._loop)
    # 04/12 : la tache de fond passe par _tick_de_fond (digestion nocturne PUIS lot de rattrapage demande)
    assert "_tick_de_fond" in inspect.getsource(wk._lancer_digestion)
    assert "_tick_digestion_nocturne(" in inspect.getsource(wk._tick_de_fond)


def test_la_promotion_est_celle_du_cli():
    """Une seule logique de promotion : le CLI et le worker passent par promouvoir_derniers."""
    from nokido_agent.tools import forge_veille_redigerer as rd
    assert "promouvoir_derniers(" in inspect.getsource(rd.main)
