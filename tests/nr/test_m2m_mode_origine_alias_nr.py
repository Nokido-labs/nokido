"""NR audit Cloudflare 18/12, F-b23000df58 (second controle Mammouth) : le durcissement M2M par emetteur
(LAFORGE_M2M_ORIGINE_ERROR_ISS) s'applique a l'ACTEUR, pas seulement au nom brut. Avant : un alias du meme
acteur (AGY pour ANTIGRAVITY) restait en `observe` et un message non signe passait sous l'identite protegee."""
import pytest

try:
    from nokido_agent.app import forge_m2m_protocol as m2m
except ImportError:  # pragma: no cover - lancement hors paquet
    import forge_m2m_protocol as m2m

_ACTEURS = {"agy": "ANTIGRAVITY", "agy_cli": "ANTIGRAVITY", "antigravity": "ANTIGRAVITY", "codex": "CODEX"}


@pytest.fixture
def registre(monkeypatch):
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_MODE", raising=False)
    monkeypatch.setattr(m2m, "acteur_de", lambda nom: _ACTEURS.get(str(nom).strip().lower()))


def test_alias_du_meme_acteur_est_durci(registre, monkeypatch):
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", "ANTIGRAVITY")
    assert m2m.mode_origine("AGY") == "error"
    assert m2m.mode_origine("agy_cli") == "error"


def test_alias_liste_durcit_l_acteur(registre, monkeypatch):
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", "AGY")
    assert m2m.mode_origine("ANTIGRAVITY") == "error"


def test_autre_acteur_reste_en_observe(registre, monkeypatch):
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", "ANTIGRAVITY")
    assert m2m.mode_origine("CODEX") == "observe"


def test_registre_illisible_garde_la_comparaison_brute(monkeypatch):
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_MODE", raising=False)
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", "Antigravity")

    def _casse(nom):
        raise OSError("registre illisible")
    monkeypatch.setattr(m2m, "acteur_de", _casse)
    assert m2m.mode_origine("ANTIGRAVITY") == "error"
    assert m2m.mode_origine("CODEX") == "observe"
