"""NR 27/11 : une reclamation de Docker (claim_docker) inscrit son appelant, une fois par chaine et par 10 min.

Owner : Docker relance toutes les ~2 min apres son arret ; claims vides a chaque lecture, appelant ILLISIBLE.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_docker_keeper as k  # noqa: E402


def appelant_temoin():
    k.claim_docker("hub")


def test_reclamation_nomme_son_appelant_sans_rafale(monkeypatch):
    vus = []
    monkeypatch.setattr(k, "_audit", lambda action, reason="", **extra: vus.append((action, extra)))
    monkeypatch.setattr(k, "_lire_claims", lambda: [])
    monkeypatch.setattr(k, "_ecrire_claims", lambda c: None)
    monkeypatch.setattr(k, "_annuler_release_at", lambda *a, **kw: None)
    monkeypatch.setattr(k, "ensure_docker", lambda **kw: None)
    monkeypatch.setattr(k, "_DERNIER_AUDIT_CLAIM", {})

    for _ in range(2):          # meme chaine (meme ligne) : une seule trace
        appelant_temoin()

    assert len(vus) == 1, vus
    action, extra = vus[0]
    assert action == "claim"
    assert any("appelant_temoin" in v for v in extra.values()), extra
