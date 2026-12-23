"""NR audit Cloudflare 18/12 (controle Mammouth check-003) -- worker ACP face a un compte bac qui ecrit dans acp_jobs :
F-1c13607312 : un job geant est REFUSE avant authentification, sans etre lu en entier ;
F-a9543270d1 : l'ecriture du resultat ne suit pas un .tmp prevu et piege (nom aleatoire exclusif)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acp_worker_faux as F  # noqa: E402

try:
    from nokido_agent.tools import forge_acp_worker as W
except ImportError:  # pragma: no cover
    import forge_acp_worker as W


@pytest.fixture
def env(tmp_path):
    rt = F.routeur(tmp_path)
    yield tmp_path, rt, F.worker(tmp_path, rt)
    F.fermer_tout(rt)


def test_job_geant_refuse_avant_authentification(env, monkeypatch):
    tmp_path, _rt, wk = env
    monkeypatch.setenv("LAFORGE_ACP_JOB_MAX_OCTETS", "4096")
    vus = []
    monkeypatch.setattr(wk, "authentifier", lambda jws, stem: vus.append(stem) or (False, "x", None))
    (tmp_path / "jobs").mkdir(exist_ok=True)
    (tmp_path / "jobs" / "geant.json").write_text("A" * 50000, encoding="utf-8")
    wk.scan()
    r = json.loads((tmp_path / "jobs" / "geant.result.json").read_text(encoding="utf-8"))
    assert r["ok"] is False and "depasse" in r["refus"]
    assert vus == [], "un job hors plafond ne doit pas atteindre l'authentification"


def test_job_sous_le_plafond_va_a_l_authentification(env, monkeypatch):
    tmp_path, _rt, wk = env
    monkeypatch.setenv("LAFORGE_ACP_JOB_MAX_OCTETS", "4096")
    vus = []
    monkeypatch.setattr(wk, "authentifier", lambda jws, stem: vus.append(jws) or (False, "non signe", None))
    (tmp_path / "jobs").mkdir(exist_ok=True)
    (tmp_path / "jobs" / "petit.json").write_text("abc.def.ghi", encoding="utf-8")
    wk.scan()
    assert vus == ["abc.def.ghi"]


def test_tmp_previsible_n_est_plus_suivi(tmp_path):
    cible = tmp_path / "job.result.json"
    piege = tmp_path / "job.result.json.tmp"
    piege.write_text("NE PAS TOUCHER", encoding="utf-8")
    W._ecrire_atomique(cible, '{"ok": true}')
    assert cible.read_text(encoding="utf-8") == '{"ok": true}'
    assert piege.read_text(encoding="utf-8") == "NE PAS TOUCHER", "l'ancien nom previsible a ete ecrit"
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp") and p != piege], "temporaire laisse"
