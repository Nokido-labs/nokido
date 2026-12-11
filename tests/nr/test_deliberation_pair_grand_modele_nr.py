# -*- coding: utf-8 -*-
"""NR — deliberation d'un pair : grand modele (non latent), aucun chemin prive, retour prouve.
Moteur de debat et fournisseurs SIMULES : aucun reseau."""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ID = "pair_0123456789abcdef"
PRIVE = "C:" + "\\Users\\user\\Script\\"

# Forme REELLE rendue par run_debate (mode non latent) : valeurs factices, cles copiees.
REUSSI_REEL = {
    "objective": "o", "effort": "normal", "rounds": 2, "tours_joues": 2, "arret": "tours_fixes",
    "juge": "router", "verdict": "ADOPTE", "verdict_motif": None, "preflight": None,
    "n_repondus": 4, "n_structures": 4, "mode": "text-cloud",
    "transcript": [{"name": "a", "provider": "p", "ok": True, "text": "AXE: x | admis | y"}],
    "deliberation": {"tour": 2, "axes": {}, "tensions": [], "acquis": []},
    "deliberation_indisponible": None, "synthesis": "CONSENSUS: oui", "captured_intents": [],
    "rag_context": "",
}


def _monde(monkeypatch, tmp_path, client="nouveau", resultat=None):
    base = tmp_path / "m2m.db"
    con = sqlite3.connect(base)
    con.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)")
    charge = {"intent": "HANDOFF_NEXT", "genre": "deliberer", "texte": "question",
              "provenance": {"client": client}}
    con.execute("INSERT INTO agent_messages VALUES (?,?,?,?,?,?,?,?)",
                (ID, "PAIR:" + client, "OWNER_APPROBATION", ID, "pair.soumettre_tache",
                 json.dumps(charge), "approuve", "2026-12-09T09:00:00+00:00"))
    con.commit()
    con.close()
    spec = importlib.util.spec_from_file_location("fpq_delib_nr", ROOT / "tools" / "forge_pair_quarantaine.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    appels = []

    async def moteur(objectif, contrainte, participants, tours, latent=True, **kw):
        appels.append(latent)
        if resultat is not None:
            return resultat
        return {"mode": "text-cloud", "verdict": "ADOPTE", "n_repondus": 8, "n_structures": 4,
                "objective": PRIVE + "y.md"}

    def capsule(res, fichier):
        cible = Path(fichier).with_name(Path(fichier).stem + ".capsule.json")
        cible.write_text(json.dumps({"verdict": res.get("verdict"), "provenance": {
            "resultat_ref": PRIVE + Path(fichier).name}}), encoding="utf-8")
        return str(cible)

    monkeypatch.setattr(q, "chemin_m2m", lambda: str(base))
    monkeypatch.setattr(q, "dossier_capsules", lambda: tmp_path / "caps")
    monkeypatch.setattr(q, "_moteur_debat", lambda: moteur)
    monkeypatch.setattr(q, "_debat_capsule", capsule)
    return q, base, appels


def _tout(base, tmp_path):
    con = sqlite3.connect(base)
    msgs = json.dumps(con.execute("SELECT payload FROM agent_messages").fetchall())
    con.close()
    caps = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "caps").glob("*.json"))
    return msgs + caps


def _capsule(tmp_path):
    caps = list((tmp_path / "caps").glob("*.capsule.json"))
    return json.loads(caps[0].read_text(encoding="utf-8"))


def test_mode_non_latent_et_aucun_chemin_prive(monkeypatch, tmp_path):
    q, base, appels = _monde(monkeypatch, tmp_path)
    r = q.deliberer(ID)
    assert r["ok"] and appels == [False]
    tout = _tout(base, tmp_path)
    assert "Users" not in tout and "user" not in tout


def test_aucun_grand_modele_joignable_dit_unknown(monkeypatch, tmp_path):
    q, base, _ = _monde(monkeypatch, tmp_path, resultat={"mode": "aucun", "verdict": "NEEDS_MEASUREMENT"})
    q.deliberer(ID)
    c = _capsule(tmp_path)
    assert c["verdict"] == "UNKNOWN" and c["status"] == "unreachable"


def test_resultat_reel_reussi_garde_son_verdict(monkeypatch, tmp_path):
    q, base, _ = _monde(monkeypatch, tmp_path, resultat=dict(REUSSI_REEL))
    q.deliberer(ID)
    c = _capsule(tmp_path)
    assert c["verdict"] == "ADOPTE" and "status" not in c


def test_resultat_reel_sans_reponse_dit_unreachable(monkeypatch, tmp_path):
    muet = {**REUSSI_REEL, "n_repondus": 0, "n_structures": 0,
            "transcript": [{"name": "a", "provider": "p", "ok": False, "text": ""}]}
    q, base, _ = _monde(monkeypatch, tmp_path, resultat=muet)
    q.deliberer(ID)
    c = _capsule(tmp_path)
    assert c["verdict"] == "UNKNOWN" and c["status"] == "unreachable"


def test_client_vide_refuse(monkeypatch, tmp_path):
    q, base, _ = _monde(monkeypatch, tmp_path, client="")
    r = q.deliberer(ID)
    assert not r["ok"]
    con = sqlite3.connect(base)
    n = con.execute("SELECT COUNT(*) FROM agent_messages WHERE method='pair.reponse'").fetchone()[0]
    con.close()
    assert n == 0


def test_suivi_remplit_repondu(monkeypatch, tmp_path):
    q, base, _ = _monde(monkeypatch, tmp_path)
    from nokido_agent.app import forge_postal
    monkeypatch.setattr(forge_postal, "DB", tmp_path / "postal.db")
    q.deliberer(ID)
    assert len(q.suivi(ID)["etapes"]["repondu"]) == 1
