# -*- coding: utf-8 -*-
"""NR 05/12 soir (critique ChatGPT, 2 P0 confirmes dans le code ; owner « suspendre, corriger, canari ») :

P0-a  un candidat __deterministe valait CANDIDAT_DEJA_FAIT : une escalade grand modele echouee (worker tue a 22:25,
      quota, fournisseur muet) n'etait PLUS JAMAIS retentee -- wj_20d06359ce, triage escalade_llm 86/100, sans analyse.
      Le deterministe est un resultat INTERMEDIAIRE : seule une analyse (__organe) ou un tri terminal (A_ECARTER) clot.
P0-b  `_tick_rattrapage` declarait TERMINE (et supprimait la demande) sur un lot sans progres, sans relire la file :
      des veilles en echec ou en attente d'analyse disparaissaient de la demande. TERMINE exige une file VIDE ;
      sinon BLOQUE, demande gardee, restants nommes.
P1    l'intention veille.wanted est renouvelee a chaque veille du lot, brouillons et escalade compris."""
import importlib.util
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

_spec = importlib.util.spec_from_file_location("ww_cycle", ROOT / "tools" / "forge_watch_agent_worker.py")
WW = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(WW)


def _racine(tmp_path, triage="escalade_llm", organe=False):
    br_dir = tmp_path / "docs" / "veilles" / "brouillons"
    ca = tmp_path / "docs" / "veilles" / "candidats"
    br_dir.mkdir(parents=True)
    ca.mkdir(parents=True)
    br = br_dir / "brouillon_wj_ab12_theme_2026-12-05.md"
    br.write_text("# Brouillon\nchunks_lus=4\n", encoding="utf-8")
    t = time.time() - 50
    os.utime(br, (t, t))
    (ca / f"{br.stem}__deterministe.md").write_text(
        "---\nmodele: deterministe_v1\n---\n## EVIDENCE\n- score deterministe 86/100, triage %s (source: x)\n" % triage,
        encoding="utf-8")
    if organe:
        (ca / f"{br.stem}__organe.md").write_text("---\nmodele: grand\n---\n", encoding="utf-8")
    return br


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_ab12', 'theme', 'ingere_non_digere', '2026-12-05', 4)")
    return c


def test_etat_analyse_distingue_les_trois_cas(tmp_path):
    br = _racine(tmp_path)
    ca = tmp_path / "docs" / "veilles" / "candidats"
    assert W._etat_analyse(ca, br) == "ANALYSE_ATTENDUE"
    (ca / f"{br.stem}__organe.md").write_text("x", encoding="utf-8")
    assert W._etat_analyse(ca, br) == "ANALYSE_FAITE"
    br2 = _racine(tmp_path / "b", triage="hors_sujet")
    assert W._etat_analyse(tmp_path / "b" / "docs" / "veilles" / "candidats", br2) == "ECARTE_PAR_TRI"


def test_escalade_echouee_est_retentee_sans_refaire_le_tri(tmp_path):
    _racine(tmp_path)
    appels = {"tri": 0, "escalade": 0}

    def _tri(*a, **k):
        appels["tri"] += 1
        return {"statut": "CANDIDAT"}

    def _esc(br, **k):
        appels["escalade"] += 1
        return {"statut": "CANDIDAT", "candidat": "x__organe.md"}
    r = W.vague_candidats(_conn(), racine=tmp_path, candidat_fn=_tri, escalade_fn=_esc)
    assert appels == {"tri": 0, "escalade": 1}, (appels, r)
    assert r["resultats"][0]["escalade"]["statut"] == "CANDIDAT" and r["resultats"][0].get("reprise") is True


def test_escalade_en_echec_marque_incomplet_puis_recul(tmp_path):
    _racine(tmp_path)
    esc = lambda br, **k: {"statut": "INCOMPLET", "raison": "quota"}  # noqa: E731
    W.vague_candidats(_conn(), racine=tmp_path, candidat_fn=lambda *a, **k: {}, escalade_fn=esc)
    r = W.vague_candidats(_conn(), racine=tmp_path, candidat_fn=lambda *a, **k: {}, escalade_fn=esc)
    assert [e["motif"] for e in r["ecartes"]] == ["INCOMPLET_RECENT"], r


def test_analyse_faite_ou_tri_terminal_ne_sont_pas_refaits(tmp_path):
    _racine(tmp_path, organe=True)
    r = W.vague_candidats(_conn(), racine=tmp_path, candidat_fn=lambda *a, **k: 1 / 0, escalade_fn=lambda *a, **k: 1 / 0)
    assert [e["motif"] for e in r["ecartes"]] == ["CANDIDAT_DEJA_FAIT"], r


def _demande(tmp_path):
    f = tmp_path / "veille_rattrapage.wanted"
    f.write_text(json.dumps({"depuis": "2026-03-01"}), encoding="utf-8")
    return f


def test_lot_sans_progres_avec_restants_est_bloque_pas_termine(tmp_path):
    f = _demande(tmp_path)
    r = WW._tick_rattrapage(flag=f, marque=tmp_path / "m.last", admission_fn=lambda: {"admit": True},
                            etapes={"candidats": lambda d, l: {"faits": 0}},
                            restants_fn=lambda d: [("wj_ab12", "ANALYSE_ATTENDUE")])
    assert r["etat"] == "BLOQUE" and f.exists() and r["restants"] == 1, r


def test_file_illisible_ne_termine_jamais(tmp_path):
    f = _demande(tmp_path)
    r = WW._tick_rattrapage(flag=f, marque=tmp_path / "m.last", admission_fn=lambda: {"admit": True},
                            etapes={"candidats": lambda d, l: {"faits": 0}}, restants_fn=lambda d: None)
    assert r["etat"] == "BLOQUE" and f.exists(), r


def test_termine_seulement_file_vide(tmp_path):
    f = _demande(tmp_path)
    r = WW._tick_rattrapage(flag=f, marque=tmp_path / "m.last", admission_fn=lambda: {"admit": True},
                            etapes={"candidats": lambda d, l: {"faits": 0}}, restants_fn=lambda d: [])
    assert r["etat"] == "TERMINE" and not f.exists(), r


def test_restants_comptent_l_analyse_attendue_pas_le_tri_terminal(tmp_path, monkeypatch):
    _racine(tmp_path)
    _racine(tmp_path / "b", triage="hors_sujet")
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(W, "_get_conn", _conn)
    monkeypatch.setattr(W, "veilles_rattrapables", lambda c, d, racine=None: [("wj_ab12", "theme")])
    assert WW._restants_rattrapage("2026-03-01") == [("wj_ab12", "ANALYSE_ATTENDUE")]


def test_la_demande_borne_le_lot_canari(tmp_path):
    """Canari (owner « suspendre, corriger, canari ») : la demande durable peut borner le lot (`limite`)."""
    f = tmp_path / "veille_rattrapage.wanted"
    f.write_text(json.dumps({"depuis": "2026-03-01", "limite": 3}), encoding="utf-8")
    vus = []
    WW._tick_rattrapage(flag=f, marque=tmp_path / "m.last", admission_fn=lambda: {"admit": True},
                        etapes={"candidats": lambda d, l: vus.append(l) or {"faits": 1}})
    assert vus == [3], vus


def test_intention_renouvelee_a_chaque_veille(monkeypatch, tmp_path):
    vus = []
    monkeypatch.setattr(WW, "_tenir_intention", lambda: vus.append(1))
    monkeypatch.setattr(W, "redigerer_ingeres",
                        lambda **k: [k["apres_chacun"]() for _ in range(3)] and {"regeneres": [], "echecs": []})
    WW._etape_brouillons("2026-03-01", 3)
    assert len(vus) >= 3, vus
