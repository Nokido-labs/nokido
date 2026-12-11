"""NR 22/11 : les traces brutes des sous-buts compactes (`_TRACES_SOUS_BUT`, memoire du hub) sont BORNEES (LRU,
LAFORGE_COMPACT_SUBGOAL_TRACES_MAX lu a chaque appel) ; une trace evincee rend None (UNKNOWN), jamais une trace
fabriquee. Livraison eb79ccbd2 (OPENCODE_GLM) sans NR : ajoute a l'integration."""
import importlib

ho = importlib.import_module("nokido_agent.app.forge_handoff")


def _sous_but_clos(i: int) -> list:
    return [{"role": "assistant", "content": f"etape {i}", "subgoal": f"sb{i}", "subgoal_closed": True},
            {"role": "assistant", "content": "ouvert", "subgoal": "courant", "subgoal_closed": False}]


def test_traces_bornees_et_plus_ancienne_evincee(monkeypatch):
    monkeypatch.setenv("LAFORGE_COMPACT_SUBGOAL_CLOSED", "1")
    monkeypatch.setenv("LAFORGE_COMPACT_SUBGOAL_TRACES_MAX", "5")
    monkeypatch.setattr(ho, "_TRACES_SOUS_BUT", {})
    ids = []
    for i in range(8):
        sortie = ho.compacter_par_sous_but(_sous_but_clos(i))
        ids.append(next(m["subgoal_id"] for m in sortie if m.get("subgoal_id")))
    assert len(ho._TRACES_SOUS_BUT) <= 5
    assert ho.relire_trace_sous_but(ids[0]) is None          # evincee : UNKNOWN
    assert ho.relire_trace_sous_but(ids[-1])[0]["content"] == "etape 7"


def test_drapeau_eteint_no_op(monkeypatch):
    monkeypatch.delenv("LAFORGE_COMPACT_SUBGOAL_CLOSED", raising=False)
    entree = _sous_but_clos(1)
    assert ho.compacter_par_sous_but(entree) == entree
