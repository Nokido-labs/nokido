"""NR 20/12 : la voie Codex sonde le harness worker AVANT de deposer son job (comme Vibe, l.~9936).
Vecu : worker absent apres le restart de pile de 03 h 12, job codex_job_d39d885c reste 17 min en file, aucun reveil ;
_attendre_harness l'aurait rendu « harness OCCUPE » apres 1800 s (ABSENT != OCCUPE). Pouls non prouve frais ->
_attendre_harness_dependance (tache laissee pending + reveil NokidoHarnessWorker), rien d'autre ne tourne."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as TE  # noqa: E402


@pytest.mark.parametrize("etat", [(False, "pouls perime de 1664 s"), (None, "pouls absent")])
def test_codex_attend_le_harness_quand_le_pouls_n_est_pas_frais(monkeypatch, etat):
    appels = []
    monkeypatch.setattr(TE, "_harness_vivant", lambda: etat)
    monkeypatch.setattr(TE, "_attendre_harness_dependance",
                        lambda task, token, motif, nom: appels.append((task["id"], motif, nom)))

    def _interdit(*a, **k):
        raise AssertionError("la delegation Codex a continue malgre un harness non prouve vivant")
    monkeypatch.setattr(TE, "_env_codex", _interdit)
    monkeypatch.setattr(TE, "_args_codex", _interdit)
    TE._delegate_to_codex({"id": "job_test_codex", "description": "x"}, "jeton")
    assert appels == [("job_test_codex", etat[1], "Codex")]


def test_pouls_frais_ne_bloque_pas(monkeypatch):
    monkeypatch.setattr(TE, "_harness_vivant", lambda: (True, "pouls frais"))
    monkeypatch.setattr(TE, "_attendre_harness_dependance",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("attente a tort")))
    vu = []
    monkeypatch.setattr(TE, "_delegate_to_codex_corps", lambda task, token: vu.append(task["id"]))
    TE._delegate_to_codex({"id": "job_ok"}, "jeton")
    assert vu == ["job_ok"]
