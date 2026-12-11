"""NR -- recreer crawl4ai ne depend pas d'un pull quand l'image epinglee est deja locale.

Mesure 2026-11-19 : `forge_crawl4ai_jeton.py --recreer` (compte LaForgeTrusted) rendait
ECHEC_PULL -- « error getting credentials ... A specified logon session does not exist » :
l'assistant d'identifiants Docker n'a pas de session sous ce compte. Or l'image
unclecode/crawl4ai:0.9.4 etait deja presente : le pull n'apportait rien et bloquait
l'application d'un correctif de configuration (healthcheck).

Un pull en echec ne doit donc pas arreter la recreation : on tente `up --pull never`, qui
reussit si l'image est locale et echoue franchement sinon. Le verdict DIT que le pull a manque.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_crawl4ai_jeton as J  # noqa: E402


def _lanceur(rc_pull, rc_up, vus):
    def lancer(cmd, **_k):
        vus.append(cmd)
        rc = rc_pull if "pull" in cmd and "up" not in cmd else rc_up
        return SimpleNamespace(returncode=rc, stdout="", stderr="error getting credentials" if rc else "")
    return lancer


def test_pull_impossible_mais_image_locale_recree_quand_meme():
    vus = []
    r = J.recreer(lire=lambda _c: "jeton-factice", lanceur=_lanceur(1, 0, vus))
    assert r["verdict"] == "RECREE_SANS_PULL"
    up = [c for c in vus if "up" in c][-1]
    assert "--force-recreate" in up and up[up.index("--pull") + 1] == "never"


def test_pull_impossible_et_image_absente_echoue_franchement():
    r = J.recreer(lire=lambda _c: "jeton-factice", lanceur=_lanceur(1, 1, []))
    assert r["verdict"] == "ECHEC_UP"
    assert [e["etape"] for e in r["etapes"]] == ["pull", "up"]


def test_pull_reussi_garde_le_chemin_nominal():
    vus = []
    r = J.recreer(lire=lambda _c: "jeton-factice", lanceur=_lanceur(0, 0, vus))
    assert r["verdict"] == "RECREE"
    assert "never" not in [c for c in vus if "up" in c][-1]


def test_le_jeton_ne_sort_jamais_dans_le_verdict():
    r = J.recreer(lire=lambda _c: "jeton-factice", lanceur=_lanceur(1, 0, []))
    assert "jeton-factice" not in repr(r)
