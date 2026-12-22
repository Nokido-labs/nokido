"""NR BUS-C03 : porte thalamique (journal du corps -> percept parietal)."""
from __future__ import annotations

import types

import pytest

try:
    from nokido_agent.app import forge_critical_events as fce
    from nokido_agent.app import forge_parietal_fusion as fpf
except Exception:  # noqa: BLE001
    import forge_critical_events as fce  # type: ignore
    import forge_parietal_fusion as fpf  # type: ignore


class _FauxAmygdale:
    def __init__(self):
        self.expo: dict = {}

    def appraise(self, texte, context=""):
        return types.SimpleNamespace(salience=0.5, valence=0.0, tag="neutral")

    def _habituer(self, cle):
        n = self.expo.get(cle, 0)
        self.expo[cle] = n + 1
        return 0.5 ** n


@pytest.fixture
def porte(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False, raising=False)
    monkeypatch.setattr(fce, "_JOURNAL_PRET", "", raising=False)
    faux = _FauxAmygdale()
    monkeypatch.setattr(fce, "_amygdale_porte", lambda: faux)
    monkeypatch.setattr(fce, "_incident_ouvert", lambda kind, avant_id: False)
    return faux


def _j(kind="evt", sev="info", **kw):
    return fce.journaliser(kind, "prod", {"severity": sev}, **kw)


def test_montes_visibles_par_tous_les_lecteurs(porte):
    """Revue Claude 16/12 : le percept a PLUSIEURS lecteurs (outil vitals, UI). La porte avance son curseur une
    fois, mais ce qui est monte reste visible une fenetre (`montes_recents`) : le premier lecteur ne mange rien."""
    s = _j("ALARME", "critical")
    assert [e["seq"] for e in fce.monter_vers_cognition()] == [s]
    assert fce.monter_vers_cognition() == []          # curseur avance : rien de neuf a examiner
    for _ in range(2):                                 # deux lecteurs successifs voient la meme alarme
        assert [e["seq"] for e in fce.montes_recents()] == [s]
    assert fce.montes_recents(fenetre_s=0.0) == []     # hors fenetre : plus servi (le journal, lui, garde tout)
    assert [e["seq"] for e in fce.lire_journal()] == [s]
    src = fpf._fuse_calcule.__code__.co_names
    assert "montes_recents" in src


def test_critical_monte_apres_100_repetitions(porte):
    for _ in range(100):
        _j("boom", "critical")
    m = fce.monter_vers_cognition(limite=500)
    assert len(m) == 100 and all(e["saillance"] == 1.0 for e in m)
    _j("boom", "critical")
    assert fce.monter_vers_cognition()[0]["saillance"] == 1.0


def test_high_monte_avec_saillance_min(porte):
    _j("lourd", "high")
    m = fce.monter_vers_cognition()
    assert m and m[0]["saillance"] >= 0.6


def test_info_repete_decroit(porte):
    for _ in range(3):
        _j("bruit", "info")
    m = fce.monter_vers_cognition()
    s = [e["saillance"] for e in m]
    assert s == sorted(s, reverse=True) and s[0] > s[-1] or len(s) < 3


def test_reprise_sans_doublon_ni_trou(porte):
    a = [_j("k%d" % i, "critical") for i in range(3)]
    assert [e["seq"] for e in fce.monter_vers_cognition()] == a
    b = [_j("z%d" % i, "critical") for i in range(2)]
    assert [e["seq"] for e in fce.monter_vers_cognition()] == b
    assert fce.monter_vers_cognition() == []


def test_curseur_inchange_si_traitement_leve(porte, monkeypatch):
    s1 = _j("a", "info")
    s2 = _j("b", "info")

    def boom(*a, **k):
        raise RuntimeError("panne")

    monkeypatch.setattr(porte, "appraise", boom)
    with pytest.raises(RuntimeError):
        fce.monter_vers_cognition()
    monkeypatch.undo() if False else None
    monkeypatch.setattr(porte, "appraise", lambda t, c="": types.SimpleNamespace(salience=0.9))
    assert [e["seq"] for e in fce.monter_vers_cognition()] == [s1, s2]


def test_filtre_reste_dans_journal(porte):
    for _ in range(6):
        _j("bruit", "info")
    fce.monter_vers_cognition()
    assert len(fce.lire_journal(0, 100)) == 6


def test_hypothesis_monte_etiquete(porte):
    _j("idee", "high", epistemic="HYPOTHESIS")
    m = fce.monter_vers_cognition()
    assert m and m[0]["epistemic"] == "HYPOTHESIS"


def _isoler_fuse(monkeypatch):
    from nokido_agent.app import forge_anatomy_state as fas
    monkeypatch.setattr(fas, "get_anatomy_state", lambda *a, **k: {})


def test_fuse_inclut_critical_monte(monkeypatch):
    _isoler_fuse(monkeypatch)
    # Revue 16/12 : le percept fait avancer la porte, puis LIT les montes recents (vus par tous les lecteurs).
    # 20/12 (garde-pure, rouge joue SEUL job_155fe329efe5) : _fuse_calcule importe nokido_agent.app.forge_critical_events ;
    # si l'import du test est retombe sur le nom nu, ce sont DEUX objets module : on double les deux.
    import importlib
    import sys as _sys
    cibles = {id(fce): fce}
    for nom in ("nokido_agent.app.forge_critical_events", "forge_critical_events"):
        try:
            m = _sys.modules.get(nom) or importlib.import_module(nom)
            cibles[id(m)] = m
        except Exception:  # noqa: BLE001 - nom non importable ici : rien a doubler
            pass
    for m in cibles.values():
        monkeypatch.setattr(m, "monter_vers_cognition", lambda limite=200, **k: [])
        monkeypatch.setattr(m, "montes_recents", lambda fenetre_s=900.0, limite=8: [
            {"kind": "boom", "producer": "prod", "seq": 7, "saillance": 1.0, "epistemic": "OBSERVATION"}])
    p = fpf._fuse_calcule()
    assert "boom@prod (7)" in p["focus"] and p["salience"] >= 1.0


def test_fuse_survit_a_panne_de_la_porte(monkeypatch):
    _isoler_fuse(monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("porte HS")

    monkeypatch.setattr(fce, "monter_vers_cognition", boom)
    p = fpf._fuse_calcule()
    assert "salience" in p and "focus" in p
