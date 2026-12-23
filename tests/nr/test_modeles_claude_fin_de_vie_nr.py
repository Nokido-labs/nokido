"""NR 08/12 : identifiants de modeles Claude en fin de vie.

La liste vit dans config/modeles_claude_fin_de_vie.json (seul endroit) ; ce test ne recopie aucun identifiant.
"""
import json
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))

# Code et configuration vivants ; docs, rapports, sandbox et skills sont de l'historique.
ZONES = ("app", "tools", "config", "proxy_deno")
EXTENSIONS = {".py", ".toml", ".json", ".yaml", ".yml", ".ts", ".ini", ".env", ".ps1"}


import pytest  # noqa: E402

# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _liste_fictive(tmp_path, fin):
    f = tmp_path / "fins.json"
    f.write_text(json.dumps({"modeles": [
        {"id": "claude-fictif-1", "fin_de_vie": fin, "successeur": "claude-fictif-2"}]}), encoding="utf-8")
    return f


def test_aucune_occurrence_vivante():
    import forge_modeles_fin_de_vie as g

    vus, trouves = 0, []
    for zone in ZONES:
        for f in (RACINE / zone).rglob("*"):
            if f.suffix not in EXTENSIONS or "node_modules" in f.parts or f == g.LISTE or not f.is_file():
                continue
            vus += 1
            for s in g.signaler(f.read_text(encoding="utf-8", errors="ignore")):
                trouves.append(f"{f.relative_to(RACINE)} : {s['id']} -> {s['successeur']}")
    assert vus > 100, "balayage vide : la garde ne prouverait rien"
    assert not trouves, "\n".join(trouves)


def test_la_garde_signale_un_identifiant_perime():
    import forge_modeles_fin_de_vie as g

    entrees = g.charger()
    assert entrees
    for e in entrees:
        trouves = g.signaler(f'model = "anthropic/{e["id"]}"', aujourdhui=date(2026, 12, 8))
        assert [s["id"] for s in trouves] == [e["id"]]
        assert trouves[0]["successeur"] == e["successeur"]


def test_un_successeur_ou_un_voisin_n_est_pas_signale():
    import forge_modeles_fin_de_vie as g

    for e in g.charger():
        assert g.signaler(e["successeur"]) == []
        assert g.signaler(e["id"] + "9") == []


def test_date_future_avertit_date_passee_refuse(tmp_path):
    import forge_modeles_fin_de_vie as g

    f = _liste_fictive(tmp_path, "2027-01-22")
    avant = g.verifier_modele("claude-fictif-1", aujourdhui=date(2027, 1, 21), liste=f)
    assert avant["statut"] == "AVERTISSEMENT" and avant["successeur"] == "claude-fictif-2"
    for jour in (date(2027, 1, 22), date(2027, 1, 23)):
        assert g.verifier_modele("claude-fictif-1", aujourdhui=jour, liste=f)["statut"] == "REFUS"
    assert g.verifier_modele("claude-fictif-2", aujourdhui=date(2027, 2, 1), liste=f)["statut"] == "OK"


def test_la_liste_est_lue_a_l_appel(tmp_path):
    import forge_modeles_fin_de_vie as g

    f = _liste_fictive(tmp_path, "2027-01-22")
    assert g.verifier_modele("claude-fictif-1", aujourdhui=date(2026, 1, 1), liste=f)["statut"] == "AVERTISSEMENT"
    _liste_fictive(tmp_path, "2025-01-01")
    assert g.verifier_modele("claude-fictif-1", aujourdhui=date(2026, 1, 1), liste=f)["statut"] == "REFUS"
