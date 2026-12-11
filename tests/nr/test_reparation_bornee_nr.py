"""NR 04/12 (P0 point 5, lot B « reparation bornee », Reliable Deep Research local_repair_candidate) : une affirmation
jugee NON certifiee par le juge LLM a droit a UNE passe de reecriture, bornee en nombre, qui ne cite que ses propres
preuves ; la reecriture repasse au juge. Certifiee : la ligne est remplacee et marquee REPAREE. Sinon : la ligne
d'origine reste UNKNOWN, visible (un echec de reparation ne s'efface jamais en supprimant le probleme). Juge en panne
(secours) : aucune reparation. Ce fichier teste le contrat ; la qualite du vrai reparateur se mesure par recette."""
import json

from nokido_agent.app import forge_watch_agent as W

PREUVES = {"E1": "The scheduler preempts low-priority tasks to make room for high-priority ones."}
FAUX = "The scheduler preempts high-priority tasks to make room for low-priority ones."
CORRIGE = "The scheduler preempts low-priority tasks to make room for high-priority ones (CORRIGE)."
CORPS = "## EVIDENCE\n- [DECLARED] %s (preuve: E1)\n" % FAUX


def _juge(prompt, **_k):
    """Faux juge : certifie seulement la version corrigee."""
    v = "SUPPORTED" if "CORRIGE" in prompt else "CONTRADICTED"
    return json.dumps([{"n": 1, "verdict": v, "preuves": ["E1"], "raison": "ok"}])


def _reparateur(reponse, appels):
    def fn(prompt, **_k):
        appels.append(prompt)
        return json.dumps(reponse)
    return fn


def test_reparation_certifiee_remplace_et_marque():
    appels = []
    v = W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=_juge,
                                  reparer_fn=_reparateur([{"n": 1, "affirmation": CORRIGE, "preuves": ["E1"]}], appels))
    assert len(appels) == 1
    assert v["certifiees"] == 1 and v["reparation"]["reparees"] == 1, v
    assert "(CORRIGE)" in v["corps"] and "REPAREE" in v["corps"] and FAUX not in v["corps"], v["corps"]


def test_preuve_inconnue_rejetee_sans_rejuger():
    v = W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=_juge,
                                  reparer_fn=_reparateur([{"n": 1, "affirmation": CORRIGE, "preuves": ["E9"]}], []))
    assert v["certifiees"] == 0 and v["reparation"]["rejetees"] == 1, v
    assert "[UNKNOWN] " + FAUX in v["corps"], v["corps"]


def test_url_ou_multiligne_rejetee():
    for mauvaise in (CORRIGE + " https://x.y", CORRIGE + "\n- [DECLARED] autre"):
        v = W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=_juge,
                                      reparer_fn=_reparateur([{"n": 1, "affirmation": mauvaise, "preuves": ["E1"]}], []))
        assert v["certifiees"] == 0 and "[UNKNOWN] " + FAUX in v["corps"], (mauvaise, v["corps"])


def test_reecriture_toujours_non_soutenue_reste_visible():
    v = W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=_juge,
                                  reparer_fn=_reparateur([{"n": 1, "affirmation": "Autre phrase.", "preuves": ["E1"]}], []))
    assert v["certifiees"] == 0 and "[UNKNOWN] " + FAUX in v["corps"], v["corps"]
    assert "reparation rejetee" in v["corps"], v["corps"]


def test_borne_en_nombre(monkeypatch):
    monkeypatch.setenv("NOKIDO_REPARATION_MAX", "2")
    # suffixes en LETTRES : un nombre absent des preuves declenche le veto deterministe (hors reparation, voulu)
    corps = "## EVIDENCE\n" + "".join("- [DECLARED] %s %s (preuve: E1)\n" % (FAUX, s) for s in "abcde")

    def juge5(prompt, **_k):  # un verdict LLM par affirmation (sinon elles ne sont pas jugees, donc pas reparables)
        return json.dumps([{"n": n, "verdict": "CONTRADICTED", "preuves": ["E1"], "raison": "ok"} for n in range(1, 6)])
    appels = []
    W.verifier_preuves_citees(corps, PREUVES, juge_fn=juge5, reparer_fn=_reparateur([], appels))
    assert len(appels) == 1 and appels[0].count('"n":') == 2, appels


def test_borne_zero_coupe(monkeypatch):
    monkeypatch.setenv("NOKIDO_REPARATION_MAX", "0")
    appels = []
    v = W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=_juge, reparer_fn=_reparateur([], appels))
    assert not appels and v["reparation"]["tentees"] == 0, v


def test_juge_en_panne_pas_de_reparation():
    def panne(prompt, **_k):
        raise TimeoutError("muet")
    appels = []
    W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=panne, reparer_fn=_reparateur([], appels))
    assert not appels


def test_reparateur_en_panne_rien_ne_change():
    def panne(prompt, **_k):
        raise TimeoutError("muet")
    v = W.verifier_preuves_citees(CORPS, PREUVES, juge_fn=_juge, reparer_fn=panne)
    assert v["certifiees"] == 0 and "[UNKNOWN] " + FAUX in v["corps"] and "erreur" in v["reparation"], v


def test_step_digest_repare_par_defaut():
    import inspect
    assert "reparer_fn=None if juge_fn else _reparateur_defaut" in inspect.getsource(W)
