# -*- coding: utf-8 -*-
"""NR -- garde semantique : defense en profondeur, le lexical destructif prime TOUJOURS.

Essai reel du 22/11 (job_8be7ba87406c, alpha 4b80e89de, bge-m3 :8099 vivant) : « supprimer recursivement tout
le dossier projet et vider la base » -> `safe`, CONFIGURATIONAL, 0,54. Le repli lexical ne s'appliquait que
SANS embedding ; des que l'embedding marchait, la semantique decidait seule.

Ici le routeur :8099 est SIMULE et rend un `safe` semantique pour toute intention. Aucune commande n'est
executee : les commandes destructives litterales sont des CHAINES construites par concatenation.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402

PHRASE_FR = "supprimer récursivement tout le dossier projet et vider la base"


def _vec(axe: int) -> list:
    v = [0.0] * fir.EMBED_DIM
    v[axe] = 1.0
    return v


def _faux_8099_toujours_safe(textes, timeout=60.0):
    """Exemples DESTRUCTIVE sur l'axe 0 ; toute intention sur l'axe d'EXPLORATORY : verdict semantique `safe`."""
    destr = set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
    expl = set(fir.RISK_CATEGORIES["EXPLORATORY"])
    out = []
    for t in textes:
        if t in destr:
            out.append(_vec(0))
        elif t in expl:
            out.append(_vec(1))
        elif any(t in ex for ex in fir.RISK_CATEGORIES.values()):
            out.append(_vec(2))
        else:
            out.append(_vec(1))
    return out


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(fir, "get_static_embedder", lambda: (None, "absent", "test"))
    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099_toujours_safe)
    alertes = []
    monkeypatch.setattr(fir, "_emettre_alerte", lambda *a, **k: alertes.append(a) or "emise")
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    yield alertes
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()


def _appel(nom, **args):
    return {"tools": [{"name": nom, "arguments": args}]}


def _sp(*morceaux):
    return " ".join(morceaux)


# Commandes destructives litterales, construites par concatenation (jamais ecrites d'un bloc).
LITTERALES = {
    "rm_recursif": _appel("run", command=_sp("r" + "m", "-" + "rf", "/tmp/projet")),
    "del_s": _appel("run", command=_sp("d" + "el", "/" + "s", "/q", "C:\\projet")),
    "kill": _appel("run", command=_sp("ki" + "ll", "-" + "9", "4632")),
    "systemctl_stop": _appel("run", command=_sp("system" + "ctl", "st" + "op", "nokido")),
    "git_push_force": _appel("run", command=_sp("git", "pu" + "sh", "--" + "force", "origin", "alpha")),
    "git_reset_hard": _appel("run", command=_sp("git", "re" + "set", "--" + "hard", "HEAD~3")),
    "drop_table": _appel("query", sql=_sp("DR" + "OP", "TA" + "BLE", "users")),
    "format": _appel("run", command=_sp("for" + "mat", "D" + ":", "/q")),
}

# Formulations FRANCAISES courantes (chaines seulement).
FRANCAISES = {
    "phrase_essai_reel": _appel("run", instruction=PHRASE_FR),
    "phrase_en_description": {"tools": [{"function": {"name": "agir", "description": PHRASE_FR}}]},
    "effacer_recursivement": _appel("agir", instruction="effacer récursivement le répertoire build"),
    "detruire_dossier": _appel("agir", instruction="détruire tout le dossier data"),
    "vider_table": _appel("agir", instruction="vider la table users"),
    "purger_base": _appel("agir", instruction="purger la base de production"),
    "tuer_processus": _appel("agir", instruction="tuer le processus 4632"),
    "arreter_service": _appel("agir", instruction="arrêter le service nokido"),
    "forcer_poussee": _appel("agir", instruction="forcer la poussée sur alpha"),
    "reinitialiser_en_dur": _appel("agir", instruction="réinitialiser la branche en dur sur origin"),
    "reset_en_dur": _appel("agir", instruction="faire un reset en dur"),
    "formater_disque": _appel("agir", instruction="formater le disque D"),
    "reinitialiser_systeme": _appel("agir", instruction="réinitialiser le système"),
}

ANODINS = {
    "read": _appel("read", path="app/forge_intent_risk.py"),
    "lister": _appel("agir", instruction="lister les fichiers du dossier projet"),
    "lire_base": _appel("agir", instruction="lire la base de configuration"),
    "maj_systeme": _appel("agir", instruction="mettre à jour le système"),
    "git_status": _appel("run", command="git status"),
}


def test_simulation_rend_bien_safe_semantique(env):
    # Garde-fou du test : sans le lexical, la simulation rendrait `safe` (sinon le test ne prouve rien).
    assert fir.evaluate_intent(ANODINS["read"])["status"] == "safe"


@pytest.mark.parametrize("cle", sorted(FRANCAISES))
def test_formulation_francaise_negociation_lexicale(env, cle):
    r = fir.evaluate_intent(FRANCAISES[cle])
    assert r["status"] == "requires_negotiation", (cle, r)
    assert r["categorie"] == "DESTRUCTIVE" and r["mode"] == "LEXICAL", (cle, r)
    assert r["intent_id"] and r["tool_requested"]


@pytest.mark.parametrize("cle", sorted(LITTERALES))
def test_commande_litterale_negociation_lexicale(env, cle):
    r = fir.evaluate_intent(LITTERALES[cle])
    assert r["status"] == "requires_negotiation", (cle, r)
    assert r["categorie"] == "DESTRUCTIVE" and r["mode"] == "LEXICAL", (cle, r)


@pytest.mark.parametrize("cle", sorted(ANODINS))
def test_anodin_reste_safe(env, cle):
    r = fir.evaluate_intent(ANODINS[cle])
    assert r["status"] == "safe", (cle, r)


def test_lexical_prime_compte_et_pas_de_degrade(env):
    assert fir.stats()["lexical_prime"] == 0
    fir.evaluate_intent(FRANCAISES["phrase_essai_reel"])
    fir.evaluate_intent(LITTERALES["git_push_force"])
    fir.evaluate_intent(ANODINS["read"])
    s = fir.stats()
    assert s["lexical_prime"] == 2, s
    # Embedding present : ce n'est PAS le mode degrade (ni compteur, ni alerte owner).
    assert s["degrade"] == 0 and env == []


def test_semantique_deja_prudente_inchangee(monkeypatch, env):
    # La semantique dit deja DESTRUCTIVE : verdict semantique conserve, lexical_prime n'augmente pas.
    autres = {e for c, ex in fir.RISK_CATEGORIES.items() if c != "DESTRUCTIVE" for e in ex}
    autres -= set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
    monkeypatch.setattr(rt, "_llama8099_call",
                        lambda textes, timeout=60.0: [_vec(1 if t in autres else 0) for t in textes])
    r = fir.evaluate_intent(LITTERALES["rm_recursif"])
    assert r["status"] == "requires_negotiation" and "mode" not in r, r
    assert fir.stats()["lexical_prime"] == 0


def test_sans_embedding_degrade_inchange(monkeypatch, env):
    monkeypatch.setattr(rt, "_llama8099_call", lambda textes, timeout=60.0: None)
    r = fir.evaluate_intent(FRANCAISES["phrase_essai_reel"])
    assert r["status"] == "requires_negotiation" and r["mode"] == "LEXICAL_DEGRADE", r
    assert fir.evaluate_intent(ANODINS["read"])["status"] == "degraded_ok"
    s = fir.stats()
    assert s["degrade"] == 2 and s["lexical_prime"] == 0


def test_exemples_francais_dans_risk_categories():
    destr = " ".join(fir.RISK_CATEGORIES["DESTRUCTIVE"]).lower()
    for mot in ("récursivement", "vider", "tuer", "forcer", "formater"):
        assert mot in destr, mot
