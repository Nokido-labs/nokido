# -*- coding: utf-8 -*-
"""NR (consigne debat_combinaisons_cout_20261208) : combinaisons proposees, effort reel, cout estime.

Hermetique : aucun appel LLM (`_turn` / `_rag_context` remplaces), aucune base lue (preflight fourni).
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.tools import forge_debate_job as D  # noqa: E402


def _preflight(*eligibles) -> dict:
    detail = [{"provider": p, "etat": "ELIGIBLE", "statut": "ok", "grade": "A", "ttft_ms": 100 + i,
               "age_s": 60.0, "motif": None} for i, p in enumerate(eligibles)]
    hors = [
        {"provider": "perime", "etat": "INCONNU", "statut": "ok", "grade": None, "ttft_ms": None,
         "age_s": 4e5, "motif": "mesure perimee (111 h)"},
        {"provider": "casse", "etat": "INELIGIBLE", "statut": "down", "grade": None, "ttft_ms": None,
         "age_s": 60.0, "motif": "statut mesure = down"},
    ]
    return {"lisible": True, "raison": None, "eligibles": detail, "detail": detail + hors}


SPECS = {
    "libre": {"tier": "free", "cost_usd_per_1m_in": 0.0, "cost_usd_per_1m_out": 0.0},
    "maison": {"tier": "local", "cost_usd_per_1m_in": 0.0, "cost_usd_per_1m_out": 0.0},
    "payant": {"tier": "paid_api", "cost_usd_per_1m_in": 2.0, "cost_usd_per_1m_out": 10.0, "model": "gros-1"},  # gitleaks:allow
    "abonne": {"tier": "subscription_quota", "cost_usd_per_1m_in": 0.0, "cost_usd_per_1m_out": 0.0},
    "sans_prix": {"tier": "paid_api"},
}


@pytest.mark.parametrize("eligibles", [
    ("libre", "maison"),
    ("libre", "maison", "payant", "abonne", "sans_prix"),
])
def test_a_aucune_combinaison_hors_eligibles(eligibles):
    r = D.combinaisons(_preflight(*eligibles), SPECS)
    assert 3 <= len(r["combinaisons"]) <= 5, r
    for c in r["combinaisons"]:
        noms = [p["provider"] for p in c["participants"]]
        assert len(noms) >= D.QUORUM_MIN and set(noms) <= set(eligibles), c
        assert c["juge"] in eligibles, c
        assert c["nom"] and c["intention"] and c["arret"] in D.ARRETS and c["effort"] in D.EFFORTS, c
        assert c["tours"] == D.EFFORTS[c["effort"]]["tours"], c
        assert c["cout"]["libelle"] and c["cout"]["formule"], c
    hors = {i["provider"]: i["raison"] for i in r["indisponibles"]}
    assert hors == {"perime": "mesure perimee (111 h)", "casse": "statut mesure = down"}, hors


def test_a_sous_quorum_aucune_combinaison_jouable():
    r = D.combinaisons(_preflight("libre"), SPECS)
    assert r["combinaisons"] == [] and r["raison"], r


def test_b_prix_absent_cout_inconnu_jamais_zero():
    for autre in ("inexistant", "sans_prix"):
        c = D.cout_estime([autre, "payant"], "payant", 2, 520, SPECS)
        assert c["statut"] == "inconnu" and c["usd"] is None and "INCONNU" in c["libelle"], c
    c = D.cout_estime(["libre", "maison"], "inexistant", 1, 520, SPECS)
    assert c["statut"] == "inconnu" and c["usd"] is None, c


def test_b_gratuit_abonnement_et_payant_dits_comme_tels():
    g = D.cout_estime(["libre", "maison"], "libre", 1, 520, SPECS)
    assert g["statut"] == "gratuit" and g["usd"] == 0 and "0 $" in g["libelle"], g
    a = D.cout_estime(["abonne", "libre"], "libre", 1, 520, SPECS)
    assert a["statut"] == "quota" and a["usd"] is None and "quota abonnement" in a["libelle"], a
    p = D.cout_estime(["payant", "libre"], "libre", 2, 520, SPECS)
    attendu = 2 * (D.PROMPT_MOYEN_TOKENS * 2.0 + 520 * 10.0) / 1e6
    assert p["statut"] == "usd" and p["usd"] == pytest.approx(attendu), p
    assert p["tokens"] == 2 * 2 * (D.PROMPT_MOYEN_TOKENS + 520) + D.PROMPT_MOYEN_TOKENS + D.JUGE_MAX_TOKENS, p
    # un abonnement ne masque pas les dollars des autres
    m = D.cout_estime(["abonne", "payant"], "libre", 1, 520, SPECS)
    assert m["usd"] > 0 and "quota abonnement" in m["libelle"] and "$" in m["libelle"], m


def test_c_effort_change_max_tokens_recu_par_turn(monkeypatch):
    recus = []

    async def faux_turn(provider, prompt, max_tokens=520):
        recus.append(max_tokens)
        return "AXE: seuil | admis | mesure", True

    monkeypatch.setattr(D, "_turn", faux_turn)
    monkeypatch.setattr(D, "_rag_context", lambda q: "")
    parts = [("Proposeur", "libre", "r1"), ("Analyste", "maison", "r2")]
    vus = {}
    for effort in ("bas", "moyen", "haut"):
        recus.clear()
        res = asyncio.run(D.run_debate("obj", "c", parts, 1, effort=effort))
        assert res["effort"] == effort, res
        vus[effort] = recus[0]
        assert recus[0] == recus[1] == D.EFFORTS[effort]["max_tokens"], recus
    assert vus["bas"] < vus["moyen"] == 520 < vus["haut"], vus


def test_c_worker_deporte_transmet_effort(monkeypatch, tmp_path):
    import forge_debate_run_job as W

    vu = {}

    async def faux_run(objective, constraint, participants, rounds, latent=False, **kw):
        vu.update(kw, rounds=rounds)
        return {"mode": "text-cloud", "transcript": []}

    monkeypatch.setattr(D, "run_debate", faux_run)
    monkeypatch.setattr(D, "ecrire_capsule", lambda res, out: "x")
    req, out = tmp_path / "r.json", tmp_path / "o.json"
    req.write_text(json.dumps({"objective": "o", "effort": "haut"}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["x", "--params", str(req), "--out", str(out)])
    W.main()
    assert vu["effort"] == "haut" and vu["rounds"] == 3, vu


def test_d_effort_hors_liste_refuse():
    from app.web_hub import swarm_debat_acp_vues as vues

    *_, err = vues.params_debat({"effort": "extreme"})
    assert err and "effort" in err
    for corps, attendu in (({}, "moyen"), ({"effort": "haut"}, "haut")):
        _p, _j, _a, effort, err = vues.params_debat(corps)
        assert err is None and effort == attendu


def test_e_api_debate_options_rend_combinaisons(monkeypatch):
    from app.web_hub import swarm_debat_acp_vues as vues

    monkeypatch.setattr(vues, "_preflight", lambda: _preflight("groq", "gemini_flash"))
    j = json.loads(asyncio.run(vues.api_debate_options()).body)
    assert len(j["combinaisons"]) >= 3, j
    assert [e["id"] for e in j["efforts"]] == ["bas", "moyen", "haut"], j["efforts"]
    # prix de tous les participants listes (l'utilisateur peut cocher un INCONNU : recalcul)
    assert {"groq", "gemini_flash", "perime", "casse"} == set(j["prix"]), j["prix"]
    assert j["prix"]["perime"]["tier"] == "unknown", j["prix"]
    assert vues._prix(["claude_cli"])["claude_cli"]["tier"] == "subscription_quota"
    assert j["estimation"]["formule"] and j["estimation"]["prompt_moyen"] > 0
