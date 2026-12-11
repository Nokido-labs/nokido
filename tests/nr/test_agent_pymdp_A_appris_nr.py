"""NR : matrice A apprise (Dirichlet) pour l'agent inference active."""

import pytest

from app import forge_active_inference_agent as m


def test_flag_off_par_defaut(monkeypatch):
    monkeypatch.delenv("NOKIDO_LEARNED_A", raising=False)
    assert m.learned_a_enabled() is False


def test_flag_lu_a_chaque_appel(monkeypatch):
    monkeypatch.setenv("NOKIDO_LEARNED_A", "1")
    assert m.learned_a_enabled() is True
    monkeypatch.setenv("NOKIDO_LEARNED_A", "0")
    assert m.learned_a_enabled() is False


def test_A_reflete_frequences_colonnes_normalisees():
    counts = [[8, 2], [0, 10]]  # counts[state][obs]
    A = m.compute_dirichlet_A(counts, pseudo=1.0)  # A[obs][state]
    assert A[0][0] == pytest.approx(9 / 12)
    assert A[1][0] == pytest.approx(3 / 12)
    assert A[0][1] == pytest.approx(1 / 12)
    for s in range(2):
        assert sum(A[o][s] for o in range(2)) == pytest.approx(1.0)


def test_A_deterministe():
    counts = [[3, 1, 0], [0, 2, 5]]
    assert m.compute_dirichlet_A(counts) == m.compute_dirichlet_A(counts)


def test_pymdp_absent_rend_unknown(monkeypatch):
    monkeypatch.setattr(m, "_PYMDP_OK", False)
    monkeypatch.setenv("NOKIDO_LEARNED_A", "1")
    assert m.build_cyber_agent(2, 2, 2, counts=[[1, 2], [3, 4]]) == "UNKNOWN"


def test_flag_eteint_comportement_inchange(monkeypatch):
    monkeypatch.setattr(m, "_PYMDP_OK", False)
    monkeypatch.delenv("NOKIDO_LEARNED_A", raising=False)
    with pytest.raises(RuntimeError):
        m.build_cyber_agent(2, 2, 2, counts=[[1, 2], [3, 4]])
