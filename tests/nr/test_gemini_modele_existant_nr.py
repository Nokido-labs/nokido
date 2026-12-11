"""NR 07/12 (reel cmd-227fe0135806) : le fournisseur `gemini` demandait `gemini-flash-lite-latest` -> 404 NOT_FOUND
« not found for API version v1 » a CHAQUE appel (alias retire par Google) : l'etape gemini du jure 2 echouait a coup
sur, pas par charge. `gemini-3.1-flash-lite` existe (meme appel : 503 de charge, pas 404)."""
from nokido_agent.app import forge_agent_proxy as P


def test_gemini_ne_demande_plus_l_alias_retire():
    assert P.Gemini.model != "gemini-flash-lite-latest"
    assert P.Gemini.model


def test_le_repli_global_n_est_pas_l_alias_retire():
    import inspect
    assert '"gemini-flash-lite-latest"' not in inspect.getsource(P.Gemini.ask)
