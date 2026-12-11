"""NR owner 08/12 « /postal : les ring ne sont toujours pas visibles ? ».

Mesure du jour (Chrome) : session JWT expiree (TTL 1 h) -> /api/agents rend 401, et la page affichait
« liste locale (live indisponible) » + rILLISIBLE partout, sans dire qu'il suffisait de se reconnecter.
Et meme authentifie, un pair cloud signe PAIR:<etiquette> qu'il choisit (ni client_id OAuth, ni nom de
config/pairs_rings.json) : son ring ne se prouve pas par le libelle -- la page doit le DIRE, pas deviner.
"""
from pathlib import Path

PAGE = Path(__file__).resolve().parents[2] / "app" / "web_hub" / "postal.html"


def _js() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_un_401_se_dit_session_expiree_avec_lien_de_reconnexion():
    js = _js()
    assert "r.status===401" in js
    assert "SESSION_EXPIREE" in js
    assert "/auth/login?next=/postal" in js


def test_un_pair_a_etiquette_auto_declaree_est_non_relie_jamais_un_ring_devine():
    js = _js()
    assert "/^PAIR:/.test(n)" in js
    assert 'm.ring="NON_RELIE"' in js


def test_le_registre_live_reste_la_source_des_rings():
    js = _js()
    assert "RING_REG[n]" in js and "d.ring_registre" in js
