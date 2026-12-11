"""NR : un refus anonyme ne s'ecrit jamais « ring -1 » (-1 = ring MAITRE).

Mesure 21/11 : deux entrees `status ERR:401, agent no_auth, ring -1` ; le tray affichait
« requete sans jeton refusee a ring -1 ». `_resolve_ring` garde (-1, "no_auth") (decision d'auth
inchangee) ; seul ce qui est JOURNALISE et AFFICHE dit « anonyme (sans jeton) ».
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_presence as fp  # noqa: E402


def test_helper_ring_journalise_anonyme_devient_none():
    assert fp.ring_journalise("no_auth", -1) is None
    assert fp.ring_journalise("BAD_TOKEN", -1) is None


def test_helper_ne_touche_pas_le_vrai_maitre():
    assert fp.ring_journalise("CLAUDE", -1) == -1
    assert fp.ring_journalise("no_auth", 3) == 3


def test_presence_anonyme_sans_ring_maitre(tmp_path):
    import json
    import time
    d = tmp_path / "presence"
    d.mkdir()
    (d / "NO_AUTH.seen").write_text(str(time.time()))
    (tmp_path / "presence_no_auth.seen").write_text(json.dumps(
        {"agent": "no_auth", "ring": -1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}))
    out = fp.etat_presence(dossier=d, identites={}, clients={})
    e = [x for x in out if x["agent"] == "NO_AUTH"][0]
    assert e["anonyme"] and e["ring"] is None


def test_ligne_tray_anonyme_dit_anonyme():
    src = (ROOT / "tools" / "nokido_tray.py").read_text(encoding="utf-8")
    assert "anonyme (sans jeton)" in src


def test_journal_reseau_du_hub_passe_par_le_helper():
    src = (ROOT / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    corps = src.split("def _log_network(", 1)[1].split("\ndef ", 1)[0]
    assert "ring_journalise" in corps
