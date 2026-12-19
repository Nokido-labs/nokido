"""NR -- statebus des sessions AGY : lecture du flux stream-json (contrat docs/gouvernance/CONTRAT_STATEBUS_AGY_STREAM_2026-12-15.md).

Fixe tire de la reference openagents antigravity-stream.js (parseAgyEvent / AgyRunState) : NDJSON a champ `event`.
L'emplacement de l'usage et du modele effectif est INCONNU tant qu'aucune session reelle n'a ete relevee : le fixe
ne les porte pas, et le lecteur doit dire UNKNOWN, jamais 0.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "app"))
import forge_task_executor as fte  # noqa: E402
from forge_llm_usage_adapters import depuis_agy  # noqa: E402

FLUX = [
    {"event": "init", "conversation_id": "c1"},
    {"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 0, "state": "ACTIVE",
                                             "text_delta": "Je lis "}},
    {"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 0, "state": "DONE",
                                             "text_delta": "le fichier."}},
    {"event": "step_update", "step_update": {"step_type": "tool", "step_index": 1, "state": "ACTIVE",
                                             "tool_info": {"name": "view_file", "parameters": {"AbsolutePath": "x.py"}}}},
    {"event": "step_update", "step_update": {"step_type": "tool", "step_index": 1, "state": "DONE",
                                             "tool_info": {"name": "view_file", "parameters": {"AbsolutePath": "x.py"}}}},
    {"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 2, "state": "DONE",
                                             "text_delta": "Fini."}},
    "Model ID gemini-4-hydrogen-high not in local config, defaulting",
    {"event": "telemetry", "x": 1},
    {"event": "result", "result": {"status": "SUCCESS", "response": "Reponse finale", "conversation_id": "c1"}},
]


def _lignes(flux):
    return [x if isinstance(x, str) else json.dumps(x) for x in flux]


def _lire(flux, modele="gemini-pro-orchestrator"):
    f = fte.FluxAgy("t1", modele)
    evs = []
    for ligne in _lignes(flux):
        evs += f.consommer(ligne)
    return f, evs


def test_sb2_un_evenement_par_etape_outil_distincte():
    _, evs = _lire(FLUX)
    outils = [e for e in evs if e["type"] == "agy.step" and e["step_type"] == "tool"]
    assert len(outils) == 1 and outils[0]["outil"] == "view_file" and outils[0]["tache"] == "t1"


def test_sb3_etat_remplace_et_date():
    f, _ = _lire(FLUX)
    e = f.etat()
    assert e["dernier_outil"] == "view_file" and e["n_outils"] == 1 and e["conversation"] == "c1"
    assert e["statut"] == "SUCCESS" and isinstance(e["dernier_signe"], float)


def test_sb4_inconnu_garde_brut_jamais_jete():
    f, evs = _lire(FLUX)
    assert f.etat()["inconnus"] == 2
    bruts = [e["brut"] for e in evs if e["type"] == "agy.inconnu"]
    assert any("defaulting" in b for b in bruts) and any("telemetry" in b for b in bruts)


def test_sb5_modele_effectif_unknown_tant_que_non_lu():
    f, _ = _lire(FLUX)
    assert f.etat()["modele_demande"] == "gemini-pro-orchestrator"
    assert f.etat()["modele_effectif"] == "UNKNOWN"
    f2, _ = _lire([{"event": "init", "conversation_id": "c2", "model": "gemini-4-neon"}])
    assert f2.etat()["modele_effectif"] == "gemini-4-neon"


def test_sb6_tokens_unknown_sans_usage_et_quota_refuse():
    f, _ = _lire(FLUX)
    assert f.etat()["tokens"] == "UNKNOWN"
    avec = FLUX[:-1] + [{"event": "result", "result": {"status": "SUCCESS", "response": "r",
                                                       "usage": {"input_tokens": 10, "output_tokens": 4}}}]
    f2, _ = _lire(avec)
    # lot 3 (mesure reelle 15/12) : cinq compteurs ; ceux que la ligne ne porte pas valent UNKNOWN, jamais None
    assert f2.etat()["tokens"] == {"entree": 10, "sortie": 4, "reflexion": "UNKNOWN", "cache_lu": "UNKNOWN",
                                   "total": "UNKNOWN"}
    assert depuis_agy({"event": "result", "result": {"usage": {"input_tokens": 3, "output_tokens": 1}}}) is not None
    assert depuis_agy({"event": "result", "quota": {}, "result": {"usage": {"input_tokens": 3}}}) is None


def test_sb7_sortie_finale_result_sinon_dernier_bloc_apres_outil():
    f, _ = _lire(FLUX)
    assert f.sortie_finale()["reponse"] == "Reponse finale"
    f2, _ = _lire(FLUX[:-1])
    assert f2.sortie_finale()["reponse"] == "Fini."
    assert f2.etat()["statut"] == "UNKNOWN"


def test_sb8_erreur_chaine_ou_objet_lue_avec_les_mots_d_agy():
    for err, mot in (("authentication failed or timed out", "authentication"),
                     ({"type": "QUOTA", "message": "Individual quota reached"}, "quota")):
        f, _ = _lire([{"event": "result", "result": {"status": "ERROR", "error": err}}])
        s = f.sortie_finale()
        assert s["statut"] == "ERROR" and mot in s["erreur"].lower()
