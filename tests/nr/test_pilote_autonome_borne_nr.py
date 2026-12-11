"""NR 30/11 (decision owner) : pilote autonome borne canalise dans forge_cowork.

Exigences couvertes (donnees SYNTHETIQUES, aucun reseau, aucune tache reelle) :
- Chaque inhibiteur lexicographique avant le score :
  (1) refutee dans son perimetre exact (hors perimetre exact = eligible) ;
  (2) deja faite (pas de repetition) ;
  (3) dependance non satisfaite -> BLOQUE_PAR_DEPENDANCE ;
  (4) INCONNU jamais lu comme negatif ni converti silencieusement en 0 ;
  (5) SOIN dans l'etat -> seules les candidates qui le soignent sont eligibles.
- Score = gain * valeur_epistemique * deblocage - cout ; champs manquants = INCONNU,
  classee apres les connues (meme si une connue a un score negatif), jamais a 0 silencieux.
- Determinisme strict (meme entree = meme choix, pas de mutation des entrees).
- pilote_tick :
  - admission RAM refusee -> rien lance + journal ("différé : RAM") ;
  - une experience lourde en vol au plus pour le projet -> rien de lourd ;
  - plafond journalier N atteint -> rien lance + journal ;
  - fichier d'arret present -> rien lance + journal ;
  - decision ecrite au journal AVANT la soumission (approve + _submit_execution_task).
- Garde anti-fuite : aucun chemin prive ni vocabulaire interdit dans le coeur public forge_cowork.
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import sys
import types
import urllib.request
from pathlib import Path

import pytest

from nokido_agent.app import forge_cowork as fc

RACINE = Path(__file__).resolve().parents[2]
MARQUEUR_PILOTE = "# ── Pilote autonome borne (coeur agnostique)"


def _cand(
    cid: str,
    *,
    gain=10.0,
    valeur_epistemique=0.8,
    deblocage=1.0,
    cout=2.0,
    lourdeur: str = "legere",
    depend_de=None,
    perimetre: str | None = "perim_default",
    hypothese: str | None = None,
    **extra,
) -> dict:
    d = {
        "id": cid,
        "hypothese": hypothese or f"hypothese_{cid}",
        "couche": extra.pop("couche", "C1"),
        "methode": extra.pop("methode", "methode_synthetique"),
        "fiche_source": extra.pop("fiche_source", f"fiche_{cid}.md"),
        "gain": gain,
        "valeur_epistemique": valeur_epistemique,
        "deblocage": deblocage,
        "cout": cout,
        "lourdeur": lourdeur,
        "depend_de": list(depend_de) if depend_de is not None else [],
        "perimetre": perimetre,
        "consigne_modele": extra.pop("consigne_modele", f"Executer experience {cid}"),
    }
    d.update(extra)
    return d


@pytest.fixture
def cowork_isole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isole totalement DB, artefacts, tasks.db, memoire, reseau et hub pour des tests purs."""
    monkeypatch.setenv("LAFORGE_COWORK_MEMORY", "0")
    monkeypatch.setattr(fc, "DB", str(tmp_path / "cowork.db"))
    monkeypatch.setattr(fc, "ART_DIR", tmp_path / "cowork_art")
    monkeypatch.setattr(fc, "TASKS_DB", tmp_path / "tasks.db")
    monkeypatch.setattr(fc, "_cowork_memory", lambda pid: None)

    def _reseau_interdit(*a, **k):
        raise AssertionError("acces reseau interdit dans le NR du pilote autonome borne")

    def _hub_interdit(*a, **k):
        raise AssertionError("appel hub reel interdit dans le NR du pilote autonome borne")

    def _llm_interdit(*a, **k):
        raise AssertionError("appel LLM interdit dans le NR du pilote autonome borne")

    monkeypatch.setattr(socket, "socket", _reseau_interdit)
    monkeypatch.setattr(urllib.request, "urlopen", _reseau_interdit)
    monkeypatch.setattr(http.client.HTTPConnection, "request", _reseau_interdit)
    monkeypatch.setattr(http.client.HTTPSConnection, "request", _reseau_interdit)
    monkeypatch.setattr(fc, "_call_hub_task", _hub_interdit)
    monkeypatch.setattr(fc, "_draft_local", _llm_interdit)
    monkeypatch.setattr(fc, "propose_next", _llm_interdit)
    monkeypatch.setattr(fc, "_ground", _llm_interdit)
    return tmp_path


# ── Tests du selecteur deterministe (selectionner_experience) ────────────────


def test_inhibiteur_refutee_perimetre_exact_uniquement():
    etat = {"transition": "OUVERT", "couche": "C1"}
    candidates = [
        _cand("e_ref_exact", hypothese="H1", perimetre="domaine_A", gain=100.0),
        _cand("e_autre_perim", hypothese="H1", perimetre="domaine_B", gain=5.0),
        _cand("e_ref_flag", hypothese="H2", perimetre="domaine_C", gain=90.0, refute=True),
        _cand("e_inconnu_verdict", hypothese="H3", perimetre="domaine_D", gain=3.0),
    ]
    historique = {
        "refutees": [
            {"id": "e_ref_exact", "hypothese": "H1", "perimetre": "domaine_A", "preuve": "job_ref_1"},
            {"id": "e_inconnu_verdict", "hypothese": "H3", "perimetre": "domaine_D", "statut": "INCONNU"},
        ]
    }

    res = fc.selectionner_experience(etat, candidates, historique, {})
    inhib = {x["id"]: x["motif"] for x in res["inhibees"]}

    assert inhib["e_ref_exact"] == "REFUTE"
    assert inhib["e_ref_flag"] == "REFUTE"
    assert "e_autre_perim" not in inhib
    assert "e_inconnu_verdict" not in inhib
    assert res["choix"] is not None
    assert res["choix"]["id"] == "e_autre_perim"


def test_inhibiteur_deja_faite_sans_repetition():
    etat = {"transition": "OUVERT", "couche": "C1"}
    candidates = [
        _cand("e_hist_set", gain=50.0),
        _cand("e_marqueur_fait", gain=40.0, marqueurs={"fait": True}),
        _cand("e_nouvelle", gain=10.0),
    ]

    res_set = fc.selectionner_experience(etat, candidates, {"e_hist_set"}, {})
    inhib = {x["id"]: x["motif"] for x in res_set["inhibees"]}
    assert inhib["e_hist_set"] == "DEJA_FAITE"
    assert inhib["e_marqueur_fait"] == "DEJA_FAITE"
    assert res_set["choix"]["id"] == "e_nouvelle"

    # Un statut INCONNU dans l'historique n'est ni REFUTE ni DEJA_FAITE
    res_inc = fc.selectionner_experience(
        etat,
        [_cand("e_inc", gain=20.0), _cand("e_done", gain=50.0)],
        {"e_inc": {"statut": "INCONNU"}, "e_done": {"statut": "FAIT"}},
        {},
    )
    inhib_inc = {x["id"]: x["motif"] for x in res_inc["inhibees"]}
    assert inhib_inc["e_done"] == "DEJA_FAITE"
    assert "e_inc" not in inhib_inc
    assert res_inc["choix"]["id"] == "e_inc"


def test_inhibiteur_dependance_non_satisfaite():
    etat = {"transition": "OUVERT", "couche": "C1"}
    candidates = [
        _cand("e_dep_manquante", gain=100.0, depend_de=["pre_1"]),
        _cand("e_dep_inconnue", gain=90.0, dependances=["pre_inc"]),
        _cand("e_dep_ok", gain=10.0, depend_de=["pre_ok"]),
    ]
    historique = {
        "pre_ok": {"statut": "FAIT"},
        "pre_inc": {"statut": "INCONNU"},
    }

    res = fc.selectionner_experience(etat, candidates, historique, {})
    inhib = {x["id"]: x["motif"] for x in res["inhibees"]}

    assert inhib["e_dep_manquante"] == "BLOQUE_PAR_DEPENDANCE"
    assert inhib["e_dep_inconnue"] == "BLOQUE_PAR_DEPENDANCE"
    assert "e_dep_ok" not in inhib
    assert res["choix"]["id"] == "e_dep_ok"


def test_soin_ne_laisse_passer_que_ses_remedes():
    etat_soin = {
        "transition": "SOIN",
        "couche": "C1",
        "soif_bloquee": True,
        "route_soin": True,
        "classe_soin": "ORACLE_DRIFT",
        "soins": [{"classe": "ORACLE_DRIFT", "champ": "oracle", "motif": "divergence mesuree"}],
    }
    candidates = [
        _cand("e_normale_forte", gain=200.0, valeur_epistemique=1.0, deblocage=1.0, cout=1.0),
        _cand("e_autre_soin", gain=80.0, soins=["ILLISIBLE_ENV"]),
        _cand("e_remede_oracle", gain=1.0, valeur_epistemique=1.0, deblocage=1.0, cout=3.0, soins=["ORACLE_DRIFT"]),
    ]

    res = fc.selectionner_experience(etat_soin, candidates, set(), {})
    inhib = {x["id"]: x["motif"] for x in res["inhibees"]}

    assert inhib["e_normale_forte"] == "SOIN_PRIORITAIRE"
    assert inhib["e_autre_soin"] == "SOIN_PRIORITAIRE"
    assert res["choix"] is not None
    assert res["choix"]["id"] == "e_remede_oracle"
    assert [c["id"] for c in res["classement"]] == ["e_remede_oracle"]

    # Sans remede adapte au SOIN -> rien n'est choisi
    res_vide = fc.selectionner_experience(etat_soin, candidates[:2], set(), {})
    assert res_vide["choix"] is None
    assert res_vide["classement"] == []


def test_inconnu_jamais_a_zero_et_classee_apres_les_connues():
    etat = {"transition": "OUVERT", "couche": "C1"}
    # Score connu NEGATIF (formule additive owner 01/12) : (0 + 10*0) * 1 - 5 = -5.0
    c_connue_neg = _cand("e_connue_neg", gain=0.0, valeur_epistemique=0.0, deblocage=1.0, cout=5.0)
    # Champ manquant / INCONNU / NaN : ne doit JAMAIS devenir 0 (sinon 0 > -5.0!)
    c_inconnue_none = _cand("e_inc_none", gain=100.0, valeur_epistemique=None, deblocage=1.0, cout=1.0)
    c_inconnue_str = _cand("e_inc_str", gain="INCONNU", valeur_epistemique=0.9, deblocage=2.0, cout=1.0)
    c_inconnue_nan = _cand("e_inc_nan", gain=20.0, valeur_epistemique=0.5, deblocage=float("nan"), cout=1.0)
    # Cles completement omises du dictionnaire d'entree
    c_cles_omises = {"id": "e_cles_omises", "gain": 50.0}

    res = fc.selectionner_experience(
        etat,
        [c_inconnue_none, c_inconnue_str, c_inconnue_nan, c_cles_omises, c_connue_neg],
        set(),
        {},
    )

    assert res["choix"]["id"] == "e_connue_neg"
    assert res["choix"]["score"] == pytest.approx(-5.0)
    assert res["choix"]["score_connu"] is True

    by_id = {c["id"]: c for c in res["classement"]}
    assert by_id["e_inc_none"]["score"] == fc.INCONNU
    assert by_id["e_inc_none"]["score"] != 0
    assert by_id["e_inc_none"]["valeur_epistemique"] == fc.INCONNU
    assert by_id["e_inc_none"]["score_connu"] is False
    assert "valeur_epistemique" in by_id["e_inc_none"]["champs_inconnus"]

    assert by_id["e_inc_str"]["score"] == fc.INCONNU
    assert by_id["e_inc_str"]["score"] != 0
    assert by_id["e_inc_str"]["gain"] == fc.INCONNU
    assert "gain" in by_id["e_inc_str"]["champs_inconnus"]

    assert by_id["e_inc_nan"]["score"] == fc.INCONNU
    assert by_id["e_inc_nan"]["deblocage"] == fc.INCONNU
    assert "deblocage" in by_id["e_inc_nan"]["champs_inconnus"]

    # Tout champ manquant est explicitement remplace par la sentinelle INCONNU dans l'entree classee
    omise = by_id["e_cles_omises"]
    assert omise["score"] == fc.INCONNU
    assert omise["gain"] == 50.0
    assert omise["valeur_epistemique"] == fc.INCONNU
    assert omise["deblocage"] == fc.INCONNU
    assert omise["cout"] == fc.INCONNU
    assert set(omise["champs_inconnus"]) == {"valeur_epistemique", "deblocage", "cout"}
    # L'entree d'origine n'est pas mutee
    assert "cout" not in c_cles_omises

    # Ordre : connues avant inconnues
    assert res["classement"][0]["id"] == "e_connue_neg"
    assert {c["id"] for c in res["classement"][1:]} == {
        "e_inc_none",
        "e_inc_str",
        "e_inc_nan",
        "e_cles_omises",
    }

    # Si seules des candidates INCONNUES existent, INCONNU n'est pas lu comme negatif -> toujours eligible
    res_seules = fc.selectionner_experience(etat, [c_cles_omises], set(), {})
    assert res_seules["choix"] is not None
    assert res_seules["choix"]["id"] == "e_cles_omises"
    assert res_seules["choix"]["score"] == fc.INCONNU
    assert res_seules["choix"]["cout"] == fc.INCONNU

    # Le formatage journal ne doit jamais afficher None pour un champ manquant
    md = fc._formater_entree_journal(
        horodatage="2026-11-30 22:00:00Z",
        decision="lancer",
        raison="test",
        choix={"id": "e_fmt", "gain": 10.0, "valeur_epistemique": None, "score": None},
    )
    assert "valeur_epistemique=INCONNU" in md
    assert "deblocage=INCONNU" in md
    assert "cout=INCONNU" in md
    assert "score=INCONNU" in md
    assert "=None" not in md


def test_score_exact_et_determinisme_sans_mutation():
    etat = {"transition": "OUVERT", "couche": "C1"}
    # Formule ADDITIVE (owner 01/12) : S = (gain + 10 * valeur_epistemique) * deblocage - cout
    c1 = _cand("exp_b", gain=10.0, valeur_epistemique=0.5, deblocage=2.0, cout=3.0)  # (10+5)*2 - 3 = 27
    c2 = _cand("exp_a", gain=7.0, valeur_epistemique=1.0, deblocage=1.0, cout=0.0)   # (7+10)*1 - 0 = 17
    c3 = _cand("exp_c", gain=4.0, valeur_epistemique=0.5, deblocage=1.0, cout=1.0)   # (4+5)*1 - 1 = 8
    hist = {"dep_0"}
    budget = {"plafond_jour": 5}

    snap_etat = json.dumps(etat, sort_keys=True)
    snap_cands = json.dumps([c1, c2, c3], sort_keys=True)
    snap_budget = json.dumps(budget, sort_keys=True)

    r1 = fc.selectionner_experience(etat, [c1, c2, c3], hist, budget)
    r2 = fc.selectionner_experience(etat, [c1, c2, c3], hist, budget)
    r3 = fc.selectionner_experience(etat, [c3, c2, c1], hist, budget)

    assert r1 == r2
    assert r1["choix"]["id"] == "exp_b"
    assert r3["choix"]["id"] == "exp_b"
    assert [x["id"] for x in r1["classement"]] == ["exp_b", "exp_a", "exp_c"]
    assert [x["id"] for x in r3["classement"]] == ["exp_b", "exp_a", "exp_c"]
    assert r1["choix"]["score"] == pytest.approx(27.0)

    # Aucune mutation des entrees
    assert json.dumps(etat, sort_keys=True) == snap_etat
    assert json.dumps([c1, c2, c3], sort_keys=True) == snap_cands
    assert json.dumps(budget, sort_keys=True) == snap_budget
    assert hist == {"dep_0"}


def test_absence_appels_llm_dans_selection_et_pilote_tick(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    """Garantit par mocks pieges qu'aucune fonction LLM interne ou externe n'est invoquee."""
    appels_llm: list[str] = []

    def _piege(nom: str):
        def _fn(*a, **k):
            appels_llm.append(nom)
            raise AssertionError(f"appel LLM interdit dans le pilote autonome borne : {nom}")

        return _fn

    fake_openai = types.ModuleType("openai")
    fake_openai.ChatCompletion = types.SimpleNamespace(create=_piege("openai.ChatCompletion.create"))
    fake_openai.Completion = types.SimpleNamespace(create=_piege("openai.Completion.create"))
    fake_openai.OpenAI = _piege("openai.OpenAI")
    monkeypatch.setitem(sys.modules, "openai", fake_openai)

    fake_ollama = types.ModuleType("ollama")
    fake_ollama.chat = _piege("ollama.chat")
    fake_ollama.generate = _piege("ollama.generate")
    monkeypatch.setitem(sys.modules, "ollama", fake_ollama)

    monkeypatch.setattr(fc, "_draft_local", _piege("forge_cowork._draft_local"))
    monkeypatch.setattr(fc, "propose_next", _piege("forge_cowork.propose_next"))
    monkeypatch.setattr(fc, "_ground", _piege("forge_cowork._ground"))
    monkeypatch.setattr(urllib.request, "urlopen", _piege("urllib.request.urlopen"))

    etat = {"transition": "OUVERT", "couche": "C1"}
    cands = [
        _cand("e_llm_1", gain=15.0, valeur_epistemique=0.8, deblocage=1.5, cout=2.0),
        _cand("e_llm_2", gain=8.0, valeur_epistemique=0.5, deblocage=1.0, cout=1.0),
    ]
    r1 = fc.selectionner_experience(etat, cands, set(), {"plafond_jour": 3})
    r2 = fc.selectionner_experience(etat, cands, set(), {"plafond_jour": 3})
    assert r1 == r2
    assert r1["choix"]["id"] == "e_llm_1"
    assert appels_llm == []

    pid = fc.create_project("Mission sans LLM", [])
    journal = cowork_isole / "JOURNAL_SANS_LLM.md"
    monkeypatch.setattr(fc, "_verifier_admission_ressources", lambda **k: {"ok": True, "ram_pct": 30.0})
    monkeypatch.setattr(
        fc,
        "_submit_execution_task",
        lambda proj, task, dep=None: ({"ok": True, "task_id": f"exec_{task['id']}"}, None),
    )

    tick_res = fc.pilote_tick(
        pid,
        source_etat=lambda: etat,
        source_candidates=lambda: cands,
        journal=journal,
        budget={"plafond_jour": 3, "max_lourdes_en_vol": 1},
        lancer=True,
    )
    assert tick_res["ok"] is True
    assert tick_res["lance"] is True
    assert tick_res["choix"]["id"] == "e_llm_1"
    assert appels_llm == []


# ── Tests du tick pilote (pilote_tick) ───────────────────────────────────────


def test_pilote_tick_budget_ram_refuse_rien_lance_et_journalise(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    pid = fc.create_project("Mission synthese RAM", [])
    journal = cowork_isole / "JOURNAL_PILOTE.md"
    appels_submit = []
    appels_approve = []

    monkeypatch.setattr(fc, "_submit_execution_task", lambda *a, **k: (appels_submit.append((a, k)) or ({"ok": True, "task_id": "t_ram"}, None)))
    orig_approve = fc.approve
    monkeypatch.setattr(fc, "approve", lambda *a, **k: (appels_approve.append((a, k)) or orig_approve(*a, **k)))
    monkeypatch.setattr(fc, "_verifier_admission_ressources", lambda **k: {"ok": False, "reason": "RAM 96% > 85%"})

    res = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [_cand("e_ram_1", lourdeur="lourde")],
        journal=journal,
        budget={"plafond_jour": 5, "max_lourdes_en_vol": 1},
        lancer=True,
    )

    assert res["lance"] is False
    assert res["decision"] == "differe_ram"
    assert appels_submit == []
    assert appels_approve == []
    assert journal.is_file()
    txt = journal.read_text(encoding="utf-8")
    assert "différé : RAM" in txt
    assert "e_ram_1" in txt


def test_pilote_tick_une_lourde_en_vol_bloque_toute_autre_lourde(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    # Projet avec deja UNE tache lourde en vol
    pid = fc.create_project(
        "Mission lourde en vol",
        [
            {
                "id": "e_lourde_active",
                "description": "experience lourde en cours",
                "type": "code",
                "reversible": False,
                "approved": True,
                "lourdeur": "lourde",
                "lourde": True,
                "execution_task_id": "task_en_vol_1",
                "en_vol": True,
            }
        ],
    )
    journal = cowork_isole / "JOURNAL_LOURDE.md"
    soumissions = []

    monkeypatch.setattr(fc, "_verifier_admission_ressources", lambda **k: {"ok": True, "ram_pct": 40.0})
    monkeypatch.setattr(fc, "_submit_execution_task", lambda proj, task, dep=None: (soumissions.append(task["id"]) or ({"ok": True, "task_id": f"exec_{task['id']}"}, None)))

    # Cas 1 : seules des candidates lourdes -> rien de lance
    res1 = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [_cand("e_lourde_2", gain=100.0, lourdeur="lourde")],
        journal=journal,
        budget={"plafond_jour": 5, "max_lourdes_en_vol": 1},
        lancer=True,
    )
    assert res1["lance"] is False
    assert soumissions == []
    inhib = {x["id"]: x["motif"] for x in res1["selection"]["inhibees"]}
    assert inhib["e_lourde_2"] == "LOURDE_EN_VOL"
    assert journal.is_file() and "LOURDE_EN_VOL" in journal.read_text(encoding="utf-8")

    # Cas 2 : une lourde (score 100) + une legere (score 5) -> la lourde est inhibee, la legere passe
    res2 = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [
            _cand("e_lourde_3", gain=100.0, lourdeur="lourde"),
            _cand("e_legere_1", gain=10.0, valeur_epistemique=0.6, deblocage=1.0, cout=1.0, lourdeur="legere"),
        ],
        journal=journal,
        budget={"plafond_jour": 5, "max_lourdes_en_vol": 1},
        lancer=True,
    )
    assert res2["lance"] is True
    assert res2["choix"]["id"] == "e_legere_1"
    assert soumissions == ["e_legere_1"]


def test_pilote_tick_plafond_journalier_epuise(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    pid = fc.create_project("Mission plafond", [])
    journal = cowork_isole / "JOURNAL_PLAFOND.md"
    soumissions = []

    monkeypatch.setattr(fc, "_verifier_admission_ressources", lambda **k: {"ok": True})
    monkeypatch.setattr(fc, "_submit_execution_task", lambda proj, task, dep=None: (soumissions.append(task["id"]) or ({"ok": True, "task_id": f"exec_{task['id']}"}, None)))

    cands = [_cand("e_p1", gain=30.0), _cand("e_p2", gain=20.0), _cand("e_p3", gain=10.0)]
    ts_fixe = 1_796_000_000.0

    r1 = fc.pilote_tick(pid, source_etat=lambda: {"transition": "OUVERT"}, source_candidates=lambda: cands,
                        journal=journal, budget={"plafond_jour": 2}, lancer=True, maintenant=ts_fixe)
    r2 = fc.pilote_tick(pid, source_etat=lambda: {"transition": "OUVERT"}, source_candidates=lambda: cands,
                        journal=journal, budget={"plafond_jour": 2}, lancer=True, maintenant=ts_fixe + 60.0)
    r3 = fc.pilote_tick(pid, source_etat=lambda: {"transition": "OUVERT"}, source_candidates=lambda: cands,
                        journal=journal, budget={"plafond_jour": 2}, lancer=True, maintenant=ts_fixe + 120.0)

    assert r1["lance"] is True and r1["choix"]["id"] == "e_p1"
    assert r2["lance"] is True and r2["choix"]["id"] == "e_p2"
    assert r3["lance"] is False and r3["decision"] == "budget_epuise"
    assert soumissions == ["e_p1", "e_p2"]
    assert "budget" in journal.read_text(encoding="utf-8").lower()


def test_pilote_tick_fichier_arret_bloque_tout(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    pid = fc.create_project("Mission stop", [])
    journal = cowork_isole / "JOURNAL_STOP.md"
    stop_file = cowork_isole / "PILOTE_STOP"
    stop_file.write_text("arret demande par l'owner\n", encoding="utf-8")

    appels = []
    monkeypatch.setattr(fc, "_verifier_admission_ressources", lambda **k: (appels.append("ram") or {"ok": True}))
    monkeypatch.setattr(fc, "_submit_execution_task", lambda *a, **k: (appels.append("submit") or ({"ok": True, "task_id": "t_ko"}, None)))

    res = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [_cand("e_stop_1")],
        journal=journal,
        budget={"plafond_jour": 5, "fichier_arret": str(stop_file)},
        lancer=True,
    )

    assert res["lance"] is False
    assert res["decision"] == "arret"
    assert appels == []
    assert journal.is_file()
    txt = journal.read_text(encoding="utf-8")
    assert "PILOTE_STOP" in txt or "arret" in txt.lower()


def test_pilote_tick_ecrit_journal_avant_soumission_et_approuve(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    pid = fc.create_project("Mission ordre strict", [])
    journal = cowork_isole / "JOURNAL_ORDRE.md"
    chronologie: list[str] = []

    monkeypatch.setattr(fc, "_verifier_admission_ressources", lambda **k: {"ok": True, "ram_pct": 35.0})

    orig_approve = fc.approve

    def spy_approve(p, tid, *, ring=fc.TRUSTED_RING):
        # Au moment de approve, le journal doit DEJA contenir la decision
        assert journal.is_file(), "le journal doit exister avant approve"
        assert tid in journal.read_text(encoding="utf-8"), "la candidate doit etre journalisee avant approve"
        chronologie.append(f"approve:{tid}")
        return orig_approve(p, tid, ring=ring)

    def spy_submit(proj, task, depend_de=None):
        # Au moment de la soumission, le journal doit DEJA etre ecrit sur disque
        assert journal.is_file(), "le journal doit exister avant _submit_execution_task"
        contenu = journal.read_text(encoding="utf-8")
        assert task["id"] in contenu, "la decision doit etre ecrite au journal AVANT la soumission"
        assert "| Candidate |" in contenu and "| Décision |" in contenu
        assert task.get("approved") is True, "la tache doit etre approuvee avant soumission"
        chronologie.append(f"submit:{task['id']}")
        return {"ok": True, "task_id": "task_fake_42", "job_id": "job_fake_42"}, None

    monkeypatch.setattr(fc, "approve", spy_approve)
    monkeypatch.setattr(fc, "_submit_execution_task", spy_submit)

    res = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [_cand("e_ordre_1", gain=12.0, valeur_epistemique=0.5, deblocage=2.0, cout=1.0)],
        journal=journal,
        budget={"plafond_jour": 3, "max_lourdes_en_vol": 1},
        lancer=True,
    )

    assert res["ok"] is True
    assert res["lance"] is True
    assert res["decision"] == "lancer"
    assert res["execution_task_id"] == "task_fake_42"
    assert chronologie == ["approve:e_ordre_1", "submit:e_ordre_1"]

    proj = fc.get_project(pid)
    tache = next(t for t in proj["backlog"] if t["id"] == "e_ordre_1")
    assert tache["approved"] is True
    assert tache["execution_task_id"] == "task_fake_42"

    # Mode lancer=False : journalise sans approuver ni soumettre
    chronologie.clear()
    res_prop = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [_cand("e_ordre_2", gain=8.0)],
        journal=journal,
        budget={"plafond_jour": 3},
        lancer=False,
    )
    assert res_prop["lance"] is False
    assert res_prop["decision"] == "propose"
    assert chronologie == []
    assert "e_ordre_2" in journal.read_text(encoding="utf-8")


def test_pilote_tick_dry_run_sans_admission_ni_approbation_ni_soumission(cowork_isole: Path, monkeypatch: pytest.MonkeyPatch):
    """Owner 01/12 : lancer=False = simulation SANS effet d'execution. Avant le correctif, l'admission RAM etait
    appelee AVANT la branche lancer=False (et un refus RAM masquait la proposition). Le dry-run ne touche ni
    l'admission, ni approve, ni la soumission, et journalise proposition + classement integral + inhibiteurs."""
    pid = fc.create_project("Mission dry-run", [])
    journal = cowork_isole / "JOURNAL_DRY_RUN.md"
    appels: list[str] = []

    def admission_espion(**k):
        appels.append("admission")
        return {"ok": False, "reason": "RAM 99% (ne doit jamais etre consultee en dry-run)"}

    monkeypatch.setattr(fc, "_verifier_admission_ressources", admission_espion)
    monkeypatch.setattr(fc, "approve", lambda *a, **k: appels.append("approve") or {"ok": True})
    monkeypatch.setattr(fc, "_submit_execution_task", lambda *a, **k: appels.append("submit") or ({"task_id": "x"}, None))

    res = fc.pilote_tick(
        pid,
        source_etat=lambda: {"transition": "OUVERT", "couche": "C1"},
        source_candidates=lambda: [
            _cand("e_dry_1", gain=12.0, valeur_epistemique=0.5, deblocage=2.0, cout=1.0),
            _cand("e_dry_2", gain=4.0),
            _cand("e_dry_inhibee", depend_de=["dependance_absente"]),
        ],
        journal=journal,
        budget={"plafond_jour": 3, "max_lourdes_en_vol": 1},
        admission_fn=admission_espion,
        lancer=False,
    )

    assert appels == [], f"le dry-run a produit un effet d'execution : {appels}"
    assert res["lance"] is False
    assert res["decision"] == "propose"
    assert res["choix"]["id"] == "e_dry_1"
    assert [c.get("id") if isinstance(c, dict) else c for c in res["classement"]][:2] == ["e_dry_1", "e_dry_2"]
    proj = fc.get_project(pid)
    assert not any(t.get("approved") or t.get("execution_task_id") for t in proj.get("backlog") or [])
    txt = journal.read_text(encoding="utf-8")
    assert "proposé (lancer=False)" in txt
    assert "| Classement intégral |" in txt
    assert "e_dry_1" in txt and "e_dry_2" in txt
    assert "e_dry_inhibee" in txt, "les inhibiteurs doivent figurer au journal du dry-run"


def test_garde_anti_fuite_forge_cowork_public():
    src = (RACINE / "app" / "forge_cowork.py").read_text(encoding="utf-8")
    assert MARQUEUR_PILOTE in src
    assert "sandbox/workspace" not in src.lower()
    assert "sandbox\\workspace" not in src.lower()

    section = src[src.index(MARQUEUR_PILOTE):]
    prives = RACINE / "config" / "sujets_prives.txt"
    motifs: list[str] = []
    if prives.is_file():
        for ligne in prives.read_text(encoding="utf-8", errors="replace").splitlines():
            s = ligne.strip()
            if s.startswith("mot "):
                motifs.append(s[4:].strip())
    fuites = [m for m in motifs if re.search(m, section, flags=re.IGNORECASE)]
    assert fuites == [], f"vocabulaire prive detecte dans la section pilote de forge_cowork.py : {fuites}"


def test_adaptateur_prive_catalogue_synthetique(tmp_path: Path):
    """Verifie l'adaptateur prive (si present dans le depot) sur un catalogue 100% synthetique."""
    mod_path = RACINE / "app" / "forge_soif_instruments_prives.py"
    if not mod_path.is_file():
        pytest.skip("module prive absent (distribution publique)")
    from nokido_agent.app import forge_soif_instruments_prives as sip

    cat_file = tmp_path / "catalogue_experiences.json"
    cat_file.write_text(
        json.dumps(
            [
                {
                    "id": "exp_syn_1",
                    "hypothese": "hypothese synthetique",
                    "couche": "C1",
                    "methode": "m1",
                    "fiche_source": "fiche.md",
                    "gain": 10.0,
                    "valeur_epistemique": None,
                    "deblocage": 1.0,
                    "cout": 2.0,
                    "lourdeur": "legere",
                    "depend_de": [],
                    "perimetre": "p1",
                    "consigne_modele": "consigne synthetique",
                },
                {
                    "id": "exp_syn_incomplet",
                    "hypothese": "hypothese champs omis",
                    "couche": "C1",
                    "methode": "m2",
                    "fiche_source": "fiche2.md",
                    "gain": 25.0,
                    "valeur_epistemique": 0.5,
                    "lourdeur": "legere",
                },
            ]
        ),
        encoding="utf-8",
    )
    exps = sip.charger_catalogue_experiences(cat_file)
    assert len(exps) == 2
    assert exps[0]["id"] == "exp_syn_1"
    # Tout champ manquant ou None est remplace par INCONNU (jamais None, jamais 0 silencieux)
    assert exps[0]["valeur_epistemique"] == fc.INCONNU
    assert exps[0]["valeur_epistemique"] != 0

    assert exps[1]["id"] == "exp_syn_incomplet"
    assert exps[1]["deblocage"] == fc.INCONNU
    assert exps[1]["cout"] == fc.INCONNU
    assert exps[1]["perimetre"] == fc.INCONNU
    assert exps[1]["consigne_modele"] == fc.INCONNU
    assert exps[1]["depend_de"] == []

    # Enchainement direct avec le selecteur : aucune conversion silencieuse en 0
    sel = fc.selectionner_experience({"transition": "OUVERT"}, exps, set(), {})
    assert sel["choix"] is not None
    assert all(item["score"] == fc.INCONNU for item in sel["classement"])

    cfg = sip.sources_pilote_prive(
        catalogue_path=cat_file,
        journal_path=tmp_path / "journal.md",
        fichier_arret=tmp_path / "PILOTE_STOP",
    )
    assert callable(cfg["source_etat"])
    assert callable(cfg["source_candidates"])
    assert cfg["source_candidates"]()[0]["id"] == "exp_syn_1"
    assert Path(cfg["fichier_arret"]).name == "PILOTE_STOP"


def test_formule_additive_soif_et_departage_ex_aequo():
    """Owner 01/12 : (1) une piste de SOIF a gain 0 n'est plus annulee ; (2) ex-aequo departages par deblocage desc,
    valeur_epistemique desc, cout asc, puis id ; (3) INCONNU jamais 0, apres les connues, meme departage."""
    etat = {"transition": "OUVERT", "couche": "C1"}
    soif = _cand("z_soif", gain=0.0, valeur_epistemique=1.0, deblocage=2.0, cout=2.0)     # (0+10)*2-2 = 18
    soin = _cand("a_soin", gain=6.0, valeur_epistemique=0.2, deblocage=1.0, cout=2.0)     # (6+2)*1-2 = 6
    r = fc.selectionner_experience(etat, [soin, soif], set(), {})
    assert r["choix"]["id"] == "z_soif"
    assert r["choix"]["score"] == pytest.approx(18.0)

    d1 = _cand("a_deb1", gain=6.0, valeur_epistemique=0.2, deblocage=1.0, cout=1.0)       # (6+2)*1-1 = 7
    d2 = _cand("b_deb2", gain=2.0, valeur_epistemique=0.2, deblocage=2.0, cout=1.0)       # (2+2)*2-1 = 7
    r = fc.selectionner_experience(etat, [d1, d2], set(), {})
    assert [x["id"] for x in r["classement"]] == ["b_deb2", "a_deb1"], "ex-aequo : deblocage desc avant l'id"

    u1 = _cand("a_inc", gain=None, valeur_epistemique=0.8, deblocage=1.0, cout=2.0)
    u2 = _cand("b_inc", gain=None, valeur_epistemique=0.8, deblocage=2.0, cout=2.0)
    connue = _cand("c_connue", gain=0.0, valeur_epistemique=0.0, deblocage=0.5, cout=1.0)  # -1
    r = fc.selectionner_experience(etat, [u1, u2, connue], set(), {})
    ids = [x["id"] for x in r["classement"]]
    assert ids == ["c_connue", "b_inc", "a_inc"], "INCONNU apres les connues, departage deblocage desc"
    assert all(x["score"] == fc.INCONNU for x in r["classement"][1:])


def _notation_valide(sip, ids, manifeste, cat_sha="cafe0000beef"):
    def champ(v, refs=("chunk:abc",), nature="ESTIMATION"):
        return {"references": list(refs), "justification": "motif propre au champ", "nature": nature, "valeur": v}
    return {
        "en_tete": {"catalogue_sha12": cat_sha, "manifeste_sha12": sip.empreinte_manifeste(manifeste)},
        "notes": [{"id": i, "gain": champ(4), "valeur_epistemique": champ(0.8), "deblocage": champ(1.5),
                   "cout": champ(2)} for i in ids],
    }


def test_validateur_notation_paliers_justifications_manifeste():
    """Owner 01/12 : la notation est un fichier SEPARE ; nombres a paliers ou INCONNU exact ; valeur connue =
    references (manifeste ferme, aucune URL) + justification + nature ; ordre references -> justification ->
    nature -> valeur ; empreintes catalogue et manifeste ; exactement les ids du catalogue."""
    mod_path = RACINE / "app" / "forge_soif_instruments_prives.py"
    if not mod_path.is_file():
        pytest.skip("module prive absent (distribution publique)")
    import copy
    from nokido_agent.app import forge_soif_instruments_prives as sip

    ids = ["X1", "X2"]
    manifeste = {"sources": [{"id": "chunk:abc"}, {"id": "docs/veilles/fiche_a.md"}]}
    ok = _notation_valide(sip, ids, manifeste)

    def valider(n, cat_sha="cafe0000beef"):
        return sip.valider_notation_catalogue(n, catalogue_sha12=cat_sha, ids_catalogue=ids, manifeste=manifeste)

    r = valider(ok)
    assert r["ok"] is True, r["erreurs"]
    assert r["notes"]["X1"]["gain"] == 4 and r["notes"]["X1"]["cout"] == 2

    def casse(mut):
        n = copy.deepcopy(ok)
        mut(n)
        return valider(n)

    cas = {
        "booleen": lambda n: n["notes"][0]["gain"].update(valeur=True),
        "chaine numerique": lambda n: n["notes"][0]["gain"].update(valeur="4"),
        "nan": lambda n: n["notes"][0]["gain"].update(valeur=float("nan")),
        "hors palier": lambda n: n["notes"][0]["gain"].update(valeur=3),
        "cout nul": lambda n: n["notes"][0]["cout"].update(valeur=0),
        "deblocage hors palier": lambda n: n["notes"][0]["deblocage"].update(valeur=0),
        "sans justification": lambda n: n["notes"][0]["gain"].update(justification=""),
        "sans reference": lambda n: n["notes"][0]["gain"].update(references=[]),
        "reference hors manifeste": lambda n: n["notes"][0]["gain"].update(references=["chunk:inconnu"]),
        "url": lambda n: n["notes"][0]["gain"].update(references=["https://example.org/x"]),
        "nature inconnue": lambda n: n["notes"][0]["gain"].update(nature="DEVINE"),
        "ordre valeur avant justification": lambda n: n["notes"][0].update(
            gain={"valeur": 4, "references": ["chunk:abc"], "justification": "j", "nature": "ESTIMATION"}),
        "id manquant": lambda n: n["notes"].pop(),
        "id en trop": lambda n: n["notes"].append(copy.deepcopy(n["notes"][0]) | {"id": "X9"}),
        "manifeste derive": lambda n: n["en_tete"].update(manifeste_sha12="000000000000"),
    }
    for nom, mut in cas.items():
        assert casse(mut)["ok"] is False, f"le validateur a laisse passer : {nom}"
    assert valider(ok, cat_sha="ffffffffffff")["ok"] is False, "derive d'empreinte du catalogue acceptee"

    # INCONNU exact : admis SANS justification (jamais 0)
    n = copy.deepcopy(ok)
    n["notes"][0]["gain"] = {"references": [], "justification": "", "nature": "INCONNU", "valeur": "INCONNU"}
    r = valider(n)
    assert r["ok"] is True, r["erreurs"]
    assert r["notes"]["X1"]["gain"] == fc.INCONNU


def _catalogue_statut_journal(tmp_path: Path) -> Path:
    cat_file = tmp_path / "catalogue_experiences.json"
    cat_file.write_text(json.dumps({"candidates": [
        _cand("A_faite", statut_journal="DEJA_FAITE (journal D5)"),
        _cand("B_refutee", statut_journal="REFUTEE", perimetre="perim_B"),
        _cand("C_nouvelle", statut_journal="NOUVELLE", depend_de=["A_faite"]),
        _cand("D_sur_refutee", statut_journal="NOUVELLE", depend_de=["B_refutee"]),
    ]}), encoding="utf-8")
    return cat_file


def test_point_entree_public_statut_journal_dry_run(cowork_isole: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verrou owner 01/12 : le NR passe par le SEUL point d'entree public `pilote_tick_takehome` (existant avant
    42f86db66) ; sur 60ca9c549 il echoue par ASSERTION metier (A_faite choisie), jamais par ImportError."""
    mod_path = RACINE / "app" / "forge_soif_instruments_prives.py"
    if not mod_path.is_file():
        pytest.skip("module prive absent (distribution publique)")
    from nokido_agent.app import forge_soif_instruments_prives as sip

    monkeypatch.setattr(sip, "source_etat_pilote_takehome", lambda **k: {"transition": "OUVERT", "couche": "C1"})
    pid = fc.create_project("Mission statut_journal public", [])
    res = sip.pilote_tick_takehome(
        pid, lancer=False, catalogue_path=_catalogue_statut_journal(tmp_path),
        journal_path=tmp_path / "journal.md", fichier_arret=tmp_path / "PILOTE_STOP",
        admission_fn=lambda **k: {"ok": False, "reason": "jamais en dry-run"},
    )
    motifs = {x["id"]: x["motif"] for x in res["selection"]["inhibees"]}
    assert res["decision"] == "propose"
    assert res["choix"]["id"] == "C_nouvelle", f"choix {res['choix']['id']} : statut_journal ignore"
    assert motifs.get("A_faite") == "DEJA_FAITE"
    assert motifs.get("B_refutee") == "REFUTE"
    assert motifs.get("D_sur_refutee") == "BLOQUE_PAR_DEPENDANCE"


def test_adaptateur_statut_journal_alimente_inhibiteurs_et_dependances(tmp_path: Path):
    """01/12 (tick1 job_cd7725a23c8d) : le catalogue ecrit `statut_journal`, le selecteur lisait `statut`/`verdict`
    -> une DEJA_FAITE choisie, 24 NOUVELLES bloquees par dependance sur des experiences deja faites."""
    mod_path = RACINE / "app" / "forge_soif_instruments_prives.py"
    if not mod_path.is_file():
        pytest.skip("module prive absent (distribution publique)")
    from nokido_agent.app import forge_soif_instruments_prives as sip

    cat_file = tmp_path / "catalogue_experiences.json"
    cat_file.write_text(json.dumps({"candidates": [
        _cand("A_faite", statut_journal="DEJA_FAITE (journal D5)"),
        _cand("B_refutee", statut_journal="REFUTEE", perimetre="perim_B"),
        _cand("C_nouvelle", statut_journal="NOUVELLE", depend_de=["A_faite"]),
        _cand("D_sur_refutee", statut_journal="NOUVELLE", depend_de=["B_refutee"]),
    ]}), encoding="utf-8")
    exps = sip.charger_catalogue_experiences(cat_file)
    hist = sip.historique_depuis_catalogue(exps)
    assert {h["id"] for h in hist} == {"A_faite", "B_refutee"}

    sel = fc.selectionner_experience({"transition": "OUVERT"}, exps, hist, {})
    motifs = {x["id"]: x["motif"] for x in sel["inhibees"]}
    assert sel["choix"]["id"] == "C_nouvelle", "dependance sur une DEJA_FAITE = satisfaite"
    assert motifs.get("A_faite") == "DEJA_FAITE"
    assert motifs.get("B_refutee") == "REFUTE"
    # Choix prudent : une dependance sur une experience REFUTEE reste NON satisfaite (visible, jamais silencieuse)
    assert motifs.get("D_sur_refutee") == "BLOQUE_PAR_DEPENDANCE"
