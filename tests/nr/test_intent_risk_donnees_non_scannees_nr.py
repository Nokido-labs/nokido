"""NR 14/12 (owner « des négociations pare-feu m'arrivent très souvent ») : le repli LEXICAL de
forge_intent_risk cherchait ses motifs destructifs dans TOUS les arguments, y compris les DONNÉES qu'un
outil ne fait que stocker. Mesure (logs/ordres_bureau.jsonl, 13-14/12) : 26 négociations déposées dont 12
par POST_COMMIT — la réindexation RAG de chaque morceau d'un fichier commité qui CITE un outil de
partitionnement dans une docstring : 4 négociations pour un seul commit, 912798721.

Contrat :
- les champs de DONNÉES (texte indexé par `rag`, contenu écrit par `governed_edit`) et les arguments des
  outils en LECTURE SEULE ne sont pas scannés ;
- tout le reste l'est toujours : le code de `run`, l'action/la requête de `rag`, l'`explanation`, et le
  même champ sous un AUTRE nom d'outil (l'exemption est par outil, jamais par nom de champ seul).
Comme le NR voisin (test_intent_risk_defense_profondeur_nr.py), aucun motif n'est écrit en clair : les
chaînes sont construites par concaténation.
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

DISQUE = "disk" + "part"
RM_RF = "r" + "m -" + "rf /tmp/projet"
DOCSTRING = "Verifie l'identite du disque (numero %s) avant toute ecriture." % DISQUE


def _appel(nom, **args):
    return {"tools": [{"name": nom, "arguments": args}]}


def _vec(axe: int) -> list:
    v = [0.0] * fir.EMBED_DIM
    v[axe] = 1.0
    return v


def _faux_8099_toujours_safe(textes, timeout=60.0):
    destr = set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
    return [_vec(0) if t in destr else _vec(1) for t in textes]


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(fir, "get_static_embedder", lambda: (None, "absent", "test"))
    monkeypatch.setattr(rt, "_llama8099_call", _faux_8099_toujours_safe)
    monkeypatch.setattr(fir, "_emettre_alerte", lambda *a, **k: "emise")
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    yield
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()


# ── Positif : des DONNÉES qui citent un motif ne négocient plus ─────────────────────────────
DONNEES = {
    # forme exacte du post-commit (tools/forge_post_commit.py, rag_args["result"])
    "post_commit_rag": _appel("rag", action="store", result="FILE: tools/x.py (part 0)\n\n" + DOCSTRING),
    "governed_edit_blocks": _appel("governed_edit", path="tools/x.py",
                                   blocks="<<<<<<< SEARCH\na\n=======\n" + DOCSTRING + "\n>>>>>>> REPLACE"),
    "governed_edit_content": _appel("governed_edit", path="docs/x.md", content="Ne jamais lancer " + RM_RF),
    "deep_explore": _appel("forge_deep_explore", intent="sauvegarde hot-swap", target=DISQUE + "|online"),
    "introspect": _appel("introspect", query="qui appelle " + DISQUE),
}


@pytest.mark.parametrize("cas", sorted(DONNEES))
def test_donnees_ne_correspondent_pas(cas):
    assert fir._correspondance_lexicale(DONNEES[cas]["tools"]) is None


@pytest.mark.parametrize("cas", sorted(DONNEES))
def test_donnees_chemin_reel_pas_de_negociation(env, cas):
    verdict = fir.evaluate_intent(DONNEES[cas])
    assert verdict.get("status") != "requires_negotiation", verdict


# ── Négatif : ce qui COMMANDE une action négocie toujours ────────────────────────────────────
COMMANDES = {
    "run_code": _appel("run", action="shell", code=DISQUE + " /s script.txt"),
    "run_commande": _appel("run", command=RM_RF),
    "rag_requete": _appel("rag", action="query", sql="DR" + "OP TA" + "BLE rag_chunks"),
    "governed_edit_explanation": _appel("governed_edit", path="x.md", content="ok",
                                        explanation="for" + "mater le disque D"),
    # même champ, autre outil : l'exemption ne suit pas le NOM du champ
    "result_autre_outil": _appel("agir", result=RM_RF),
    "blocks_autre_outil": _appel("run", blocks=RM_RF),
}


@pytest.mark.parametrize("cas", sorted(COMMANDES))
def test_commandes_correspondent_toujours(cas):
    assert fir._correspondance_lexicale(COMMANDES[cas]["tools"]) is not None


@pytest.mark.parametrize("cas", sorted(COMMANDES))
def test_commandes_chemin_reel_negocient(env, cas):
    verdict = fir.evaluate_intent(COMMANDES[cas])
    assert verdict.get("status") == "requires_negotiation", verdict
