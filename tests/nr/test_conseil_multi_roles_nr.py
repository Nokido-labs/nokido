# -*- coding: utf-8 -*-
"""NR EX-ADV-01..06 (docs/gouvernance/SPEC_CONSEIL_MULTI_ROLES_2026-12-13.md) -- `conseiller(roles=...)`.

Owner 13/12 : « chaque prisme d'audit du corps (build_persona) donne son avis sur un fournisseur different ».
Extension RETROCOMPATIBLE de `forge_llm_router.conseiller` (EX-ADV-05), sans systeme parallele :
  - chaque role est un prisme DU CORPS (`forge_audit_personas.LENSES`), son prompt vient de `build_persona` ;
    un role inconnu est REFUSE en le disant, sans appel (EX-ADV-01) ;
  - chaque role passe par `LLMRouter.call(..., exclure=<slots deja entendus>)` : la diversite du fanout et les
    gardes de sortie (pre_flight, redact_text, SecretGuard) du routeur -- jamais un client brut (EX-ADV-02/03/06) ;
  - un echec est DIT par role (`avis=""`, `fournisseur=None`, `erreur`), jamais un faux consensus (EX-ADV-04) ;
  - le local est exclu d'entree : un avis de conseil vient d'un grand modele.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_llm_router as lr  # noqa: E402
from forge_audit_personas import LENSES, build_persona  # noqa: E402

CLES_HISTORIQUES = {"avis", "fournisseur", "escalade", "tronque", "contexte_tronque", "erreur"}


class _FauxRouteur:
    """Sert les slots de la chaine `conseil` dans l'ordre, en sautant ceux de `exclure` (comme _select_slot)."""

    def __init__(self, echoue=()):
        self.appels, self.cascades, self.echoue = [], 0, set(echoue)

    def call(self, prompt, use_case="general", max_tokens=500, temperature=0.7, system="", timeout=30, exclure=()):
        self.appels.append({"prompt": prompt, "use_case": use_case, "system": system, "exclure": tuple(exclure)})
        slot = next((s for s in lr.USE_CASE_CHAINS["conseil"] if s not in set(exclure)), None)
        if slot is None:
            return {"ok": False, "error": "diversite epuisee", "provider": None, "diversite_epuisee": True}
        if slot in self.echoue:
            return {"ok": False, "error": "HTTP 402", "provider": slot}
        return {"ok": True, "text": "avis de %s" % slot, "provider": slot}

    def call_cascade(self, prompt, use_case="general", max_tokens=500, max_attempts=1, **_kw):
        self.cascades += 1
        return {"ok": True, "text": "avis unique", "provider": "ollama_cloud_ultra", "attempts": []}


def _routeur(monkeypatch, **kw):
    r = _FauxRouteur(**kw)
    monkeypatch.setattr(lr, "get_router", lambda: r)
    return r


def test_ex_adv_05_retrocompatibilite_conseiller(monkeypatch):
    r = _routeur(monkeypatch)
    out = lr.conseiller("tache", "etape", "contexte")
    assert set(out) == CLES_HISTORIQUES and out["avis"] == "avis unique"
    assert r.cascades == 1 and r.appels == []          # sans roles : la cascade historique, rien d'autre


def test_ex_adv_01_personas_du_corps(monkeypatch):
    r = _routeur(monkeypatch)
    out = lr.conseiller("tache", "etape", "ctx", roles=[LENSES[0], "role_invente"])
    par_role = {a["role"]: a for a in out["roles"]}
    assert r.appels[0]["system"] == build_persona(LENSES[0]) and r.appels[0]["use_case"] == "conseil"
    assert len(r.appels) == 1                            # le role inconnu n'a declenche AUCUN appel
    inconnu = par_role["role_invente"]
    assert inconnu["avis"] == "" and inconnu["fournisseur"] is None and "inconnu" in inconnu["erreur"]


def test_ex_adv_03_diversite_fournisseurs_et_local_exclu(monkeypatch):
    r = _routeur(monkeypatch)
    out = lr.conseiller("tache", "etape", "ctx", roles=list(LENSES[:3]))
    fournisseurs = [a["fournisseur"] for a in out["roles"]]
    assert None not in fournisseurs and len(set(fournisseurs)) == len(fournisseurs) == 3
    assert out["fournisseurs_distincts"] is True
    assert all("ollama_local" in a["exclure"] for a in r.appels)
    assert r.appels[1]["exclure"] and fournisseurs[0] in r.appels[1]["exclure"]


def test_ex_adv_04_echec_dit_par_role_sans_faux_consensus(monkeypatch):
    premier = lr.USE_CASE_CHAINS["conseil"][0]
    _routeur(monkeypatch, echoue={premier})
    out = lr.conseiller("tache", "etape", "ctx", roles=list(LENSES[:2]))
    a, b = out["roles"]
    assert a["avis"] == "" and a["fournisseur"] is None and "402" in a["erreur"]
    assert b["fournisseur"] not in (None, premier) and b["erreur"] is None   # l'echec a ete ecarte, pas repris


def test_ex_adv_04_diversite_epuisee_est_dite(monkeypatch):
    monkeypatch.setattr(lr, "USE_CASE_CHAINS", dict(lr.USE_CASE_CHAINS, conseil=["seul_slot"]))
    _routeur(monkeypatch)
    out = lr.conseiller("tache", "etape", "ctx", roles=list(LENSES[:2]))
    assert out["roles"][0]["fournisseur"] == "seul_slot"
    assert out["roles"][1]["fournisseur"] is None and out["roles"][1]["diversite_epuisee"] is True


def test_ex_adv_06_passe_par_le_routeur_garde(monkeypatch):
    """Le multi-roles n'a pas d'autre sortie que `LLMRouter.call` (ses gardes de sortie) : un routeur SANS `call`
    fait echouer chaque role en le disant, jamais un repli sur un client brut."""
    monkeypatch.setattr(lr, "get_router", lambda: types.SimpleNamespace(call_cascade=lambda *a, **k: {}))
    out = lr.conseiller("tache", "etape", "ctx", roles=[LENSES[0]])
    assert out["roles"][0]["avis"] == "" and out["roles"][0]["erreur"]


def _executeur(monkeypatch, faux_conseiller):
    """`forge_task_executor` avec un faux `conseiller` la ou `_appeler_conseiller` l'importe."""
    if str(RACINE / "tools") not in sys.path:
        sys.path.insert(0, str(RACINE / "tools"))
    import forge_task_executor as m
    faux = types.ModuleType("forge_llm_router")
    faux.conseiller = faux_conseiller
    monkeypatch.setitem(sys.modules, "forge_llm_router", faux)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_llm_router", faux)
    monkeypatch.setattr(m, "_conseil_actif", lambda: True)
    monkeypatch.setattr(m, "_derniers_actes", lambda agent: ([], ""))
    return m


def test_ex_adv_04_le_conseil_en_cours_transmet_les_roles_et_dit_chaque_avis(monkeypatch):
    vus = {}

    def faux(tache, etape, contexte, roles=None):
        vus["roles"] = roles
        return {"roles": [{"role": "a", "avis": "x", "fournisseur": "s1", "erreur": None},
                          {"role": "b", "avis": "", "fournisseur": None, "erreur": "HTTP 402"}]}
    m = _executeur(monkeypatch, faux)
    out = m.conseil_en_cours("AGY", "bloque", task_id="job_nr_roles_1", roles=["a", "b"])
    assert vus["roles"] == ["a", "b"] and out["ok"] is True and out["avis"] == "[a] x"
    assert [a["erreur"] for a in out["roles"]] == [None, "HTTP 402"]


def test_ex_adv_04_sans_roles_l_appel_historique_est_inchange(monkeypatch):
    def faux(tache, etape, contexte):          # signature HISTORIQUE : un `roles` transmis lui ferait lever
        return {"avis": "unique", "fournisseur": "s1"}
    m = _executeur(monkeypatch, faux)
    out = m.conseil_en_cours("AGY", "bloque", task_id="job_nr_roles_2")
    assert out["ok"] is True and out["avis"] == "unique" and "roles" not in out


def test_roles_bornes_et_dedoublonnes(monkeypatch):
    r = _routeur(monkeypatch)
    out = lr.conseiller("t", "e", "c", roles=[LENSES[0], LENSES[0]] + ["x%d" % i for i in range(20)])
    assert [a["role"] for a in out["roles"]].count(LENSES[0]) == 1
    assert len(out["roles"]) == lr.CONSEIL_ROLES_MAX and out["roles_ignores"]
    assert len(r.appels) == 1


def _handler(monkeypatch):
    """`handle_conseiller` du registre MCP (chemin reel d'une surface), executeur remplace par un faux qui note."""
    import asyncio
    import json
    import forge_mcp_registry as reg
    vus = []

    def faux_conseil(agent, question, task_id="", consigne="", **kw):
        vus.append(dict(agent=agent, question=question, **kw))
        return {"ok": True, "avis": "x"}
    faux = types.ModuleType("forge_task_executor")
    faux.conseil_en_cours = faux_conseil
    monkeypatch.setitem(sys.modules, "nokido_agent.tools.forge_task_executor", faux)
    monkeypatch.setitem(sys.modules, "tools.forge_task_executor", faux)
    cls = next(c for c in vars(reg).values() if isinstance(c, type) and "handle_conseiller" in vars(c))

    def appeler(args):
        return json.loads(asyncio.run(cls.handle_conseiller(None, args, "AGY", 3)))
    return appeler, vus


def test_ex_adv_04_le_handler_mcp_transmet_les_roles(monkeypatch):
    """Table EX-ADV §3 « ce qui manque : parametre roles » : une surface MCP obtient le conseil multi-roles."""
    appeler, vus = _handler(monkeypatch)
    assert appeler({"question": "bloque", "roles": ["a", "b"]})["ok"] is True
    assert vus[-1]["roles"] == ["a", "b"]
    appeler({"question": "bloque", "roles": "a, b"})  # forme texte d'un client sans tableau
    assert vus[-1]["roles"] == ["a", "b"]


def test_ex_adv_04_handler_sans_roles_inchange_et_roles_malformes_refuses(monkeypatch):
    appeler, vus = _handler(monkeypatch)
    appeler({"question": "bloque"})
    assert "roles" not in vus[-1]  # appel historique : aucun parametre ajoute
    n = len(vus)
    out = appeler({"question": "bloque", "roles": [3, {"x": 1}]})
    assert out["ok"] is False and "roles" in out["erreur"] and len(vus) == n  # refus DIT, conseiller pas appele


def test_ex_adv_01_les_roles_ignores_remontent_a_l_appelant(monkeypatch):
    """Un role inconnu est refuse EXPLICITEMENT (EX-ADV-01) : le refus du routeur atteint la surface."""
    def faux(tache, etape, contexte, roles=None):
        return {"roles": [{"role": "a", "avis": "x", "fournisseur": "s1", "erreur": None}],
                "roles_ignores": ["inconnu"]}
    m = _executeur(monkeypatch, faux)
    out = m.conseil_en_cours("AGY", "bloque", task_id="job_nr_roles_ign", roles=["a", "inconnu"])
    assert out["roles_ignores"] == ["inconnu"]
