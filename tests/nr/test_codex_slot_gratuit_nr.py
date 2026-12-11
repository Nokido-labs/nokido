"""NR 24/11 : slot Codex sur fournisseur gratuit compatible OpenAI (groq en premier, sinon openrouter :free).
Verifie : config.toml avec model_provider sans cle en clair ; cle injectee uniquement dans l'env de l'enfant ;
bascule automatique si quota atteint ou erreur de limite d'usage ; slot normal si abonnement disponible.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None


@pytest.mark.skipif(tomllib is None, reason="tomllib requis")
def test_config_slot_gratuit_sans_cle_en_clair(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_PROFILS_HEADLESS", tmp_path / "profils_headless")
    monkeypatch.setattr(T, "_lire_cle_fournisseur", lambda nom: "gsk_secret_factice_123" if nom == "GROQ_API_KEY" else None)

    env, prov, modele = T._env_codex_gratuit("1")
    assert prov == "groq"
    assert modele == "openai/gpt-oss-120b"
    assert env["GROQ_API_KEY"] == "gsk_secret_factice_123"
    assert Path(env["CODEX_HOME"]) == tmp_path / "profils_headless" / "codex_1_free"

    cfg_text = (Path(env["CODEX_HOME"]) / "config.toml").read_text(encoding="utf-8")
    assert "gsk_secret_factice_123" not in cfg_text
    parsed = tomllib.loads(cfg_text)
    assert parsed["model_provider"] == "groq"
    assert parsed["model_providers"]["groq"]["env_key"] == "GROQ_API_KEY"
    assert parsed["model_providers"]["groq"]["wire_api"] == "openai"


def _preparer_faux_delegate(monkeypatch, tmp_path, quota_actuel, sorties_harness):
    wt = tmp_path / "wt"
    wt.mkdir()
    harness = tmp_path / "harness"
    harness.mkdir()
    monkeypatch.setattr(T, "_workdir_codex", lambda: wt)
    monkeypatch.setattr(T, "_HARNESS_JOBS", harness)
    monkeypatch.setattr(T, "_quota_codex", lambda: quota_actuel)
    monkeypatch.setattr(T, "_consommer_quota_codex", lambda: quota_actuel + 1)
    monkeypatch.setattr(T, "_env_codex", lambda: {"CODEX_HOME": str(tmp_path / "codex_normal")})
    monkeypatch.setattr(T, "_env_codex_gratuit", lambda: ({"CODEX_HOME": str(tmp_path / "codex_1_free"), "GROQ_API_KEY": "gsk_test"}, "groq", "openai/gpt-oss-120b"))
    monkeypatch.setattr(T, "_etat_git", lambda w: ("HEAD", 0))
    monkeypatch.setattr(T, "_sales_avant_de", lambda w: frozenset())
    monkeypatch.setattr(T, "_committer_pour_codex", lambda *a, **k: None)
    monkeypatch.setattr(T, "_juger_livraison", lambda ok, d, *a, **k: (ok, "OK" if ok else "KO", "OK_DONE"))
    monkeypatch.setattr(T, "_classer_aucun_effet", lambda ok, e, *a, **k: (ok, e))
    monkeypatch.setattr(T, "_finaliser_effet", lambda tid, ok, e: ok)
    monkeypatch.setattr(T, "_consigner_verdict_auto", lambda *a, **k: None)
    monkeypatch.setattr(T, "_motif_reaffectation_apres", lambda *a, **k: None)
    monkeypatch.setattr(T, "_clore_delegation", lambda *a, **k: None)
    monkeypatch.setattr(T, "_preparer_consigne_executant", lambda d: (d, None))
    monkeypatch.setattr(T, "precharger_corps_consigne", lambda d, **k: d)
    monkeypatch.setattr(T, "servir_documents_cites", lambda d, **k: (d, {}))
    monkeypatch.setattr(T, "_consigner_manifeste_contexte", lambda *a, **k: None)
    monkeypatch.setattr(T, "_contexte_prive_refuse_avant_lancement", lambda *a, **k: False)

    lancements = []

    def _faux_attendre(job, *a, **k):
        data = json.loads(Path(job).read_text(encoding="utf-8"))
        lancements.append(data["env"])
        return sorties_harness.pop(0)

    monkeypatch.setattr(T, "_attendre_harness", _faux_attendre)
    return lancements


def test_quota_atteint_bascule_slot_gratuit(monkeypatch, tmp_path):
    lancements = _preparer_faux_delegate(
        monkeypatch, tmp_path, T.CODEX_QUOTA_JOUR, [{"ok": True, "output": "done"}]
    )
    T._delegate_to_codex({"id": "job_q1", "description": "tache test"}, "tok")
    assert len(lancements) == 1
    assert lancements[0].get("GROQ_API_KEY") == "gsk_test"


def test_erreur_limite_bascule_slot_gratuit(monkeypatch, tmp_path):
    lancements = _preparer_faux_delegate(
        monkeypatch, tmp_path, 0,
        [{"ok": False, "error": "Rate limit reached"}, {"ok": True, "output": "done free"}],
    )
    T._delegate_to_codex({"id": "job_q2", "description": "tache test"}, "tok")
    assert len(lancements) == 2
    assert "GROQ_API_KEY" not in lancements[0]
    assert lancements[1].get("GROQ_API_KEY") == "gsk_test"


def test_abonnement_disponible_reste_slot_normal(monkeypatch, tmp_path):
    lancements = _preparer_faux_delegate(
        monkeypatch, tmp_path, 0, [{"ok": True, "output": "done normal"}]
    )
    T._delegate_to_codex({"id": "job_q3", "description": "tache test"}, "tok")
    assert len(lancements) == 1
    assert "GROQ_API_KEY" not in lancements[0]
