"""NR 29/11 : board des directions de recherche (décision owner 26/11, construit le 29/11).

Décidé le 26/11 (fiche_evolution_agentique_colonies_2026-11-26) et jamais construit : la colonie n'avait aucun organe
pour dire quelle direction est ouverte, prise, stagnante ou morte. Contrat : zone `directions` du tableau noir (pas une
2e mémoire) ; états ouverte/en_cours/stagne/morte ; claim EXCLUSIF ; patience 5 évaluations sans amélioration avant
la mort ; historique des transitions ; un candidat refusé ou non vérifié n'est JAMAIS une découverte.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_swarm_blackboard as BB  # noqa: E402


def _base(tmp_path, monkeypatch):
    monkeypatch.setattr(BB, "_DB", tmp_path / "bb.db")
    BB.init_db()


def _ok(**kw):
    return {"statut": "VALEUR", "admissible": True, **kw}


def test_ouverture_claim_exclusif(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    d = BB.direction_ouvrir("L_agy", "structure de l'arbre", "moins de loads profonds", provenance="consigne@0ff8",
                            identite="ANTIGRAVITY_GCP", ring=1)
    assert d["etat"] == "ouverte" and d["claim"] is None
    assert BB.direction_claim("L_agy", "ANTIGRAVITY_GCP", ring=1)["etat"] == "en_cours"
    r = BB.direction_claim("L_agy", "CLAUDE_HEADLESS_OAUTH", ring=1)
    assert r.get("refus") == "CLAIM_EXCLUSIF" and r["claim"] == "ANTIGRAVITY_GCP"
    assert "error" in BB.direction_ouvrir("L_agy", "x", "y", provenance="p", identite="i", ring=1)   # pas de doublon


def test_patience_5_stagne_puis_morte(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    BB.direction_ouvrir("D", "t", "h", provenance="p", identite="A", ring=1)
    BB.direction_claim("D", "A", ring=1)
    assert BB.direction_evaluer("D", "A", _ok(cycles=950), ring=1)["etat"] == "en_cours"   # 1re mesure = meilleure
    etats = [BB.direction_evaluer("D", "A", _ok(cycles=960), ring=1)["etat"] for _ in range(5)]
    assert etats == ["en_cours", "en_cours", "stagne", "stagne", "morte"]
    d = BB.direction_lire("D")
    assert d["claim"] is None and d["meilleur"]["cycles"] == 950 and d["sans_amelioration"] == 5
    assert [h["vers"] for h in d["historique"]] == ["ouverte", "en_cours", "stagne", "morte"]
    assert BB.direction_claim("D", "B", ring=1).get("refus") == "DIRECTION_MORTE"


def test_amelioration_remet_a_zero(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    BB.direction_ouvrir("D", "t", "h", provenance="p", identite="A", ring=1)
    BB.direction_claim("D", "A", ring=1)
    BB.direction_evaluer("D", "A", _ok(cycles=955), ring=1)
    for _ in range(3):
        BB.direction_evaluer("D", "A", _ok(cycles=955), ring=1)          # égal = pas une amélioration
    assert BB.direction_lire("D")["etat"] == "stagne"
    r = BB.direction_evaluer("D", "A", _ok(cycles=951), ring=1)
    assert r["etat"] == "en_cours" and r["sans_amelioration"] == 0 and r["meilleur"]["cycles"] == 951


def test_non_verifie_jamais_une_decouverte(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    BB.direction_ouvrir("D", "t", "h", provenance="p", identite="A", ring=1)
    BB.direction_claim("D", "A", ring=1)
    for res in ({"statut": "VALEUR", "admissible": False, "cycles": 800},      # refusé par admissible()
                {"statut": "ERREUR", "cycles": 700},                            # juge en erreur
                {"cycles": 600}):                                               # non jugé
        r = BB.direction_evaluer("D", "A", res, ring=1)
        assert r["meilleur"] is None
    assert BB.direction_lire("D")["sans_amelioration"] == 3


def test_evaluer_sans_claim_refuse_et_acl(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    BB.direction_ouvrir("D", "t", "h", provenance="p", identite="A", ring=1)
    assert BB.direction_evaluer("D", "A", _ok(cycles=900), ring=1).get("refus") == "SANS_CLAIM"
    assert "error" in BB.direction_ouvrir("E", "t", "h", provenance="p", identite="X", ring=4)   # ring > 2
