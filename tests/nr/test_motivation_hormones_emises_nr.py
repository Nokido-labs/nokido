"""NR 20/11 (contre-expertise externe, MESUREE avant correction) : reward()/punish() passaient `metadata=` a
forge_endocrine.release, qui n'accepte que `meta=` (mot-cle seul) -> TypeError avalee en debug : DOPAMINE_SUCCESS et
CORTISOL_FRUSTRATION n'etaient JAMAIS emis. La doublure est STRICTE : elle lie les arguments sur la signature REELLE
de release, un mauvais mot-cle casse ici comme en production."""
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_motivation as M  # noqa: E402
import nokido_agent.app.forge_endocrine as E  # noqa: E402


def _release_stricte(vus):
    sig = inspect.signature(E.release)

    def f(*a, **k):
        b = sig.bind(*a, **k)
        vus.append((b.arguments["hormone"], b.arguments))
        return {}

    return f


def test_reward_emet_la_dopamine_avec_meta(tmp_path, monkeypatch):
    vus = []
    monkeypatch.setattr(E, "release", _release_stricte(vus))
    monkeypatch.setattr(M, "DEFAULT_DB", tmp_path / "motivation.db")
    M.reward("methode_nr", 1.0, n_steps=1, success=True, target="t")
    emis = dict(vus)
    assert "DOPAMINE_SUCCESS" in emis
    assert emis["DOPAMINE_SUCCESS"]["meta"]["method"] == "methode_nr"


def test_punish_emet_le_cortisol_avec_meta(tmp_path, monkeypatch):
    vus = []
    monkeypatch.setattr(E, "release", _release_stricte(vus))
    monkeypatch.setattr(M, "DEFAULT_DB", tmp_path / "motivation.db")
    M.punish("methode_nr", error="x", target="t")
    emis = dict(vus)
    assert "CORTISOL_FRUSTRATION" in emis
    assert emis["CORTISOL_FRUSTRATION"]["meta"]["fail_count"] == 1
