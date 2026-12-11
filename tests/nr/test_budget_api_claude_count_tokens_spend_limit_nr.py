# -*- coding: utf-8 -*-
"""NR 08/12 (owner « Budget API executable ») : l'executeur `CLAUDE_HEADLESS` (cle API payante) estime avant d'envoyer,
releve la depense reelle et distingue un PLAFOND epuise (repli OAuth + exclusion datee) d'un debit limite (attente).

Chemin reel `_delegate_to_claude`, harness et HTTP simules : aucun reseau, aucune cle reelle.
"""
# pylint: disable=missing-function-docstring,protected-access
from __future__ import annotations

import contextlib
import io
import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402

OK = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "fait", "total_cost_usd": 0.1})


def _erreur(code: str, statut: int = 429, type_: str = "rate_limit_error") -> str:
    corps = {"type": "error", "error": {"type": type_, "message": "refus", "details": {"error_code": code}}}
    return json.dumps({"type": "result", "subtype": "success", "is_error": True,
                       "result": "API Error: %d %s" % (statut, json.dumps(corps))})


@pytest.fixture
def banc(monkeypatch, tmp_path):
    """Doublures autour du chemin reel ; `etat` garde les jobs lances, les clotures et les reaffectations."""
    etat = {"jobs": [], "clos": [], "reaff": [], "sorties": {"claude_api": OK, "claude_abo": OK}}
    wt = tmp_path / "wt"
    (wt / ".git").mkdir(parents=True)
    base = tmp_path / "tasks.db"
    with contextlib.closing(sqlite3.connect(base)) as c:
        c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, agent TEXT, description TEXT)")
        c.execute("INSERT INTO tasks VALUES ('job_b', 'running', 'CLAUDE_HEADLESS', 'Fais le travail')")
        c.commit()
    etat["base"] = base

    def _harness(job, delai_s, attente_file_s=None, task_id=None):
        j = json.loads(Path(job).read_text(encoding="utf-8"))
        etat["jobs"].append(j)
        return {"ok": True, "output": etat["sorties"][j["agent"]]}

    for nom, val in {
            "_HARNESS_JOBS": tmp_path / "jobs", "SANDBOX": tmp_path,
            "_CLAUDE_BUDGET": tmp_path / "claude_headless_budget.json",
            "_FICHIER_INDISPO": tmp_path / "surfaces.json", "_CLAUDE_PLAFOND_JOUR_USD": 10.0,
            "_workdir_claude": lambda oauth=False: wt, "_harness_attente_oubli": lambda task_id: None,
            "precharger_corps_consigne": lambda consigne, workdir=None, max_caracteres=0: consigne,
            "_config_mcp_claude": lambda *a, **k: None,
            "_battement_delegation": lambda *a, **k: contextlib.nullcontext(),
            "_committer_pour_agent": lambda *a, **k: "", "ecrire_trace_tache": lambda *a, **k: None,
            "_finaliser_effet": lambda tid, ok, effet: ok, "_hub_call": lambda *a, **k: {},
            "_consigner_verdict_auto": lambda *a, **k: None, "_attendre_harness": _harness,
            "_db": lambda: sqlite3.connect(base),
            "_juger_livraison": lambda ok, detail, wt_, avant, desc=None: (ok, "commits produits : 0", None),
            "_reaffecter": lambda *a, **k: etat["reaff"].append(a),
            "_clore_delegation": lambda tid, tok, ok, detail, intent=None, workdir=None, *, verdict=None:
                etat["clos"].append((ok, detail)),
    }.items():
        monkeypatch.setattr(T, nom, val)
    monkeypatch.setenv("LAFORGE_CARTE_DELEGATION", "0")
    monkeypatch.setenv("LAFORGE_CLAUDE_COUNT_TOKENS", "0")
    T._SURFACES_INDISPONIBLES.clear()
    getattr(T, "_DEBIT_ESSAIS", {}).clear()
    yield etat
    T._SURFACES_INDISPONIBLES.clear()


def _deleguer():
    T._delegate_to_claude({"id": "job_b", "agent": "CLAUDE_HEADLESS", "description": "Fais le travail"}, "jeton")


def _agents(etat):
    return [j["agent"] for j in etat["jobs"]]


def _faux_http(monkeypatch, reponse: dict, cles: dict):
    """Faux client HTTP + faux coffre : rend la liste des requetes emises."""
    vues = []

    def _ouvrir(req, timeout=None):
        vues.append(req)
        return io.BytesIO(json.dumps(reponse).encode("utf-8"))

    monkeypatch.setattr(T, "_ouvrir_api_anthropic", _ouvrir)
    monkeypatch.setattr(T, "_secret_anthropic", cles.get)
    return vues


# (a) estimation > reste -> refus avant envoi + repli
def test_estimation_au_dessus_du_reste_refuse_et_replie(monkeypatch, banc):
    monkeypatch.setenv("LAFORGE_CLAUDE_COUNT_TOKENS", "1")
    vues = _faux_http(monkeypatch, {"input_tokens": 900_000}, {"ANTHROPIC_API_KEY_ORG": "factice"})
    T._CLAUDE_BUDGET.write_text(json.dumps({time.strftime("%Y-%m-%d"): {"usd": 9.5}}), encoding="utf-8")
    _deleguer()
    assert [r.full_url for r in vues] == ["https://api.anthropic.com/v1/messages/count_tokens"]
    assert _agents(banc) == ["claude_abo"], "rien n'est envoye sur la cle API"
    assert not T.surface_est_indisponible("CLAUDE_HEADLESS"), "un prompt trop gros n'epuise pas la surface"


def test_estimation_illisible_ne_refuse_pas(monkeypatch, banc):
    monkeypatch.setenv("LAFORGE_CLAUDE_COUNT_TOKENS", "1")
    _faux_http(monkeypatch, {}, {"ANTHROPIC_API_KEY_ORG": "factice"})
    _deleguer()
    assert _agents(banc) == ["claude_api"]
    args = banc["jobs"][0]["args"]
    assert float(args[args.index("--max-budget-usd") + 1]) == pytest.approx(10.0)


# (b) 429 plafond de depense -> repli OAuth dans la tache + exclusion datee
@pytest.mark.parametrize("code,statut", [("enforced_spend_limit_reached", 429),
                                         ("contract_spend_limit_reached", 429), ("organization_on_hold", 400)])
def test_plafond_epuise_replie_et_exclut(banc, code, statut):
    banc["sorties"]["claude_api"] = _erreur(code, statut)
    _deleguer()
    assert _agents(banc) == ["claude_api", "claude_abo"]
    entree = json.loads(T._FICHIER_INDISPO.read_text(encoding="utf-8"))["CLAUDE_HEADLESS"]
    assert entree["classe"] == "BUDGET" and entree["jusqu_a"] > time.time()
    assert [a[0]["agent"] for a in banc["reaff"] if a[0]["agent"] != "CLAUDE_HEADLESS_OAUTH"] == [], \
        "ce qui suit le repli s'impute a l'abonnement, jamais a la surface API"


# (c) 429 debit -> attente puis nouvel essai, aucune exclusion
@pytest.mark.parametrize("code", ["rate_limit", "ramp_limit_exceeded"])
def test_debit_limite_attend_sans_exclure(banc, code):
    banc["sorties"]["claude_api"] = _erreur(code)
    _deleguer()
    assert _agents(banc) == ["claude_api"] and not banc["clos"] and not banc["reaff"]
    assert not T.surface_est_indisponible("CLAUDE_HEADLESS") and not T._FICHIER_INDISPO.exists()
    with contextlib.closing(sqlite3.connect(banc["base"])) as c:
        statut, quand = c.execute("SELECT status, next_retry_at FROM tasks").fetchone()
    assert statut == "pending" and quand


def test_debit_limite_borne(banc):
    banc["sorties"]["claude_api"] = _erreur("rate_limit")
    for _ in range(T._DEBIT_ESSAIS_MAX + 1):
        _deleguer()
    assert len(banc["clos"]) == 1 and banc["clos"][0][0] is False
    assert not T.surface_est_indisponible("CLAUDE_HEADLESS")


def test_prose_qui_cite_le_code_ne_declenche_rien(banc):
    banc["sorties"]["claude_api"] = json.dumps({"type": "result", "subtype": "success", "is_error": False,
                                                "result": "j'ai traite enforced_spend_limit_reached",
                                                "total_cost_usd": 0.1})
    _deleguer()
    assert _agents(banc) == ["claude_api"] and not T._FICHIER_INDISPO.exists()


# (d) cout reel absent -> ILLISIBLE, jamais 0
def test_cout_absent_est_illisible(banc):
    banc["sorties"]["claude_api"] = json.dumps({"type": "result", "subtype": "success", "is_error": False})
    _deleguer()
    d = json.loads(T._CLAUDE_BUDGET.read_text(encoding="utf-8"))
    assert d["derniere_execution"]["cout_reel_usd"] == "ILLISIBLE"
    assert d[time.strftime("%Y-%m-%d")]["usd"] == float(T._CLAUDE_COUT_INCONNU_USD)


def test_cout_et_usage_reels_releves(banc):
    banc["sorties"]["claude_api"] = json.dumps({
        "type": "result", "is_error": False, "total_cost_usd": 0.42,
        "usage": {"input_tokens": 3, "output_tokens_details": {"thinking_tokens": 7}}})
    _deleguer()
    d = json.loads(T._CLAUDE_BUDGET.read_text(encoding="utf-8"))["derniere_execution"]
    assert d["cout_reel_usd"] == 0.42 and d["usage"]["output_tokens_details"]["thinking_tokens"] == 7


# 4bis : credit mesure par la cle ADMIN seule
def test_credit_sans_cle_admin_est_illisible_sans_appel(monkeypatch, banc):
    vues = _faux_http(monkeypatch, {}, {"ANTHROPIC_API_KEY_ORG": "factice"})
    assert T._mesurer_depense_api()["etat"] == "ILLISIBLE"
    assert not vues


@pytest.mark.parametrize("plafond_cents,reste", [("100000", 3.5), ("800", 1.5)])
def test_credit_mesure_en_cents_alimente_le_reste(monkeypatch, banc, plafond_cents, reste):
    jour = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
    cout = {"data": [{"starting_at": jour, "results": [{"amount": "650.0"}]}], "has_more": False}
    plafonds = {"data": [{"amount": plafond_cents, "period": "monthly", "is_enabled": True,
                          "scope": {"type": "organization"}}]}
    vues = []

    def _ouvrir(req, timeout=None):
        vues.append(req)
        return io.BytesIO(json.dumps(cout if "cost_report" in req.full_url else plafonds).encode("utf-8"))

    monkeypatch.setattr(T, "_ouvrir_api_anthropic", _ouvrir)
    monkeypatch.setattr(T, "_secret_anthropic", {"ANTHROPIC_ADMIN_API_KEY": "factice"}.get)
    assert T._reste_budget_claude() == pytest.approx(reste)
    assert vues[1].get_header("Anthropic-beta") == "spend-limit-reads-2026-09-26"
    d = json.loads(T._CLAUDE_BUDGET.read_text(encoding="utf-8"))["credit_api"]
    assert d["etat"] == "MESURE" and d["depense_usd"] == pytest.approx(6.5) and d["reste_usd"] == pytest.approx(reste)
