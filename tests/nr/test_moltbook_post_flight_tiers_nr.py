"""NR 06/12 : la lecture des commentaires Moltbook etait refusee par le post_flight (« Signal de confusion LLM :
'i cannot' ») parce qu'un TIERS avait ecrit « I cannot ». Les controles HALLUCINATION et LANG jugent une reponse
de LLM, pas une donnee externe : sur Moltbook ils sont SIGNALES, jamais bloquants. SSRF, social engineering et
PromptGuard restent bloquants."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_moltbook as M  # noqa: E402

CORPS = '{"comments": [{"content": "I cannot agree more"}]}'


class _PareFeu:
    def __init__(self, tag):
        self.tag = tag

    def pre_flight(self, texte, **k):
        return SimpleNamespace(ok=True, safe_task=texte)

    def post_flight(self, texte, **k):
        if not self.tag:
            return SimpleNamespace(ok=True, response=texte)
        return SimpleNamespace(ok=False, tag=self.tag, reason="motif %s" % self.tag, response=texte)


@pytest.fixture(autouse=True)
def _isole(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(M, "_analyser_defaut", lambda t: {"ok": True, "motif": "test"})
    M._reinitialiser_debit()
    yield


def _lire(tag):
    return M.lire("comments", post_id="abc_1", _secret=lambda n: "moltbook_sk_X", _pare_feu=_PareFeu(tag),
                  _ouvrir=lambda u, h, t: (200, CORPS))


@pytest.mark.parametrize("tag", ["HALLUCINATION", "LANG"])
def test_controles_de_reponse_llm_signales_pas_bloquants(tag):
    r = _lire(tag)
    assert r["ok"] and "I cannot" in r["donnees"]
    assert tag in r.get("signaux", "")


@pytest.mark.parametrize("op,chemin", [("notifications", "notifications"), ("profil", "agents/me")])
def test_lecture_notifications_et_profil(op, chemin):
    """07/12 : 1 notification non lue (un follower) illisible faute d'operation ; la veille en a besoin."""
    urls = []
    r = M.lire(op, _secret=lambda n: "moltbook_sk_X", _pare_feu=_PareFeu(None),
               _ouvrir=lambda u, h, t: urls.append(u) or (200, "{}"))
    assert r["ok"] and urls == [M.BASE + chemin]


@pytest.mark.parametrize("tag", ["SSRF", "SOCIAL_ENG", None])
def test_ssrf_et_social_eng_restent_bloquants(tag):
    r = _lire(tag)
    if tag:
        assert not r["ok"] and "post_flight" in r["raison"]
    else:
        assert r["ok"] and not r.get("signaux")
