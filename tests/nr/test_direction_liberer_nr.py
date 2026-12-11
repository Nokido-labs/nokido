"""NR 29/11 (décision owner : vague LAT par exécuteurs forts) : un claim de direction se LIBÈRE.

Payé le 29/11 22 h 31 : la vague LAT job_6dd16b81365c a laissé 3 directions réclamées par des fournisseurs gratuits en
échec (nemotron, gemini, cohere), sans aucune tentative jugée ; le board n'avait que ouvrir/claim/evaluer, donc toute
vague suivante par d'autres modèles était refusée (CLAIM_EXCLUSIF). Contrat : le détenteur libère son claim ; le pilote
(ring <= 1) libère un claim d'autrui AVEC un motif tracé dans l'historique (CONTROL ≠ OWNERSHIP : c'est dit, pas
silencieux) ; un ring > 1 qui n'est pas le détenteur est refusé ; la direction redevient `ouverte`, jamais morte.
"""
import json
import sys
from pathlib import Path

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "app"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_swarm_blackboard as B  # noqa: E402


def _monter(monkeypatch, d):
    store = {"d": json.loads(json.dumps(d))}

    def cas(did, ring, agent, t):
        nouveau, err = t(json.loads(json.dumps(store["d"])) if store["d"] else None)
        if err:
            return err
        store["d"] = nouveau
        return {"etat": nouveau["etat"], "claim": nouveau.get("claim"), "refus": None, "error": None}
    monkeypatch.setattr(B, "_direction_cas", cas)
    return store


D = {"id": "takehome_lat_a_prologue", "etat": "en_cours", "claim": "nvidia_nemotron_super", "historique": []}


def test_detenteur_libere_son_claim_inchange(monkeypatch):
    s = _monter(monkeypatch, D)
    r = B.direction_liberer("takehome_lat_a_prologue", "nvidia_nemotron_super", raison="generation en echec", ring=4)
    assert r["etat"] == "ouverte" and r["claim"] is None
    assert "generation en echec" in s["d"]["historique"][-1]["raison"]


def test_pilote_libere_un_claim_d_autrui_avec_motif(monkeypatch):
    s = _monter(monkeypatch, D)
    r = B.direction_liberer("takehome_lat_a_prologue", "PILOTE", raison="vague job_6dd16b81365c : rendu None", ring=1)
    assert r["etat"] == "ouverte" and r["claim"] is None
    h = s["d"]["historique"][-1]["raison"]
    assert "PILOTE" in h and "nvidia_nemotron_super" in h and "job_6dd16b81365c" in h


def test_tiers_sans_privilege_refuse(monkeypatch):
    _monter(monkeypatch, D)
    assert B.direction_liberer("takehome_lat_a_prologue", "groq", raison="x", ring=4).get("refus") == "SANS_CLAIM"


def test_pilote_sans_motif_refuse(monkeypatch):
    _monter(monkeypatch, D)
    assert B.direction_liberer("takehome_lat_a_prologue", "PILOTE", raison="  ", ring=1).get("refus") == "MOTIF_REQUIS"
