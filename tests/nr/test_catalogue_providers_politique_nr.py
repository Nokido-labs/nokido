"""NR 23/11 (audit GUI owner) : /llm_dashboard rendait 500 sur /api/providers/catalogue parce qu'UNE cle interdite
par politique (ANTHROPIC_API_KEY, decision owner 20/11) levait PolicyDisabledError dans list_providers. Constitution :
DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE -- l'etat se DIT par provider, il ne casse jamais le catalogue entier."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), str(RACINE / "app")]

import forge_provider_admin as A  # noqa: E402
from nokido_agent.app import forge_secrets as S  # noqa: E402


def test_une_cle_interdite_par_politique_ne_casse_pas_le_catalogue(monkeypatch):
    def _refus(cle, *a, **k):
        raise S.PolicyDisabledError("DISABLED_BY_POLICY: %r interdite par politique owner" % cle)

    monkeypatch.setattr(S, "get_secret", _refus)
    sortie = A.list_providers()
    avec_cle = [p for p in sortie if p.get("vault_key")]
    assert avec_cle, "aucun provider a cle : le NR ne prouverait rien"
    for p in avec_cle:
        assert p["has_key"] is False
        assert "DISABLED_BY_POLICY" in (p.get("disabled_by_policy") or "")


def test_sans_politique_le_champ_reste_vide(monkeypatch):
    monkeypatch.setattr(S, "get_secret", lambda cle, *a, **k: "x")
    for p in A.list_providers():
        assert p.get("disabled_by_policy") is None
