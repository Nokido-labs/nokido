# -*- coding: utf-8 -*-
"""NR 22/11 (choix owner « Sonde automatique ») : une tache AGY de taille L n'attend plus sans fin.

Mesure du 22/11 (logs/supervisor/NokidoTaskExecutorAntigravity.log) : job_77dbd901 (taille L) laisse `pending`
12 cycles en 21 min, motif « aucune preuve recente (< 6 h) que gemini-4-hydrogen-high est sain ». La cause racine
(preuve non ecrite) est corrigee par 32ebf93cc ; reste a BORNER l'attente.

Contrat :
1. attente L < 10 min : pending, motif journalise, aucune sonde ;
2. attente L >= 10 min sans preuve : UNE tache sonde (ANTIGRAVITY, taille S), une seule tant qu'elle n'est pas terminale ;
   son succes ecrit la preuve de famille (chemin normal) et leve l'attente ;
3. sonde en echec (ou sans terminal apres 15 min) : chaque tache L en attente passe `failed` avec
   « AUCUN_MODELE_L_PROUVE : sonde <id> <issue> » -- jamais silencieux, jamais de repli vers un modele faible ;
4. la ligne d'attente cite l'id de la sonde en vol.

Temps, creation de tache et lecture de statut INJECTES : aucune vraie tache, aucun appel AGY, registre en tmp_path.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te  # noqa: E402
import forge_quota_tracker as qt  # noqa: E402

pytestmark = pytest.mark.timeout(60)

T0 = 1_800_000_000.0


@pytest.fixture(autouse=True)
def isole(tmp_path, monkeypatch):
    sb = tmp_path / "sandbox"
    sb.mkdir(parents=True, exist_ok=True)
    f = sb / "surfaces_indisponibles.json"
    f.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(te, "_FICHIER_INDISPO", f)
    monkeypatch.setattr(te, "_SURFACES_INDISPONIBLES", {})
    monkeypatch.setattr(te, "_L_ATTENTE_DEPUIS", {})
    monkeypatch.setattr(te, "_SONDES_AGY", {})
    monkeypatch.setattr(qt, "ROOT", tmp_path)
    monkeypatch.delenv("LAFORGE_AGY_MODEL", raising=False)
    return f


@pytest.fixture
def bus(monkeypatch):
    """Faux bus : creation de sonde et statut des taches, en memoire."""
    etat = {"creees": [], "statut": {}}

    def creer(modele: str) -> str:
        sid = "sonde_%d" % (len(etat["creees"]) + 1)
        etat["creees"].append((sid, modele))
        etat["statut"][sid] = "pending"
        return sid

    monkeypatch.setattr(te, "_CREER_SONDE_AGY", creer)
    monkeypatch.setattr(te, "_LIRE_STATUT_TACHE", lambda tid: etat["statut"].get(tid))
    return etat


def test_moins_de_10_min_pas_de_sonde(bus):
    assert te._modele_agy("taille: L", maintenant=T0) is None
    assert te._modele_agy("taille: L", maintenant=T0 + 9 * 60) is None
    assert bus["creees"] == []


def test_10_min_une_sonde_et_une_seule_sur_deux_cycles(bus, caplog):
    te._modele_agy("taille: L", maintenant=T0)
    with caplog.at_level(logging.WARNING):
        assert te._modele_agy("taille: L", maintenant=T0 + 10 * 60) is None
        assert te._modele_agy("taille: L", maintenant=T0 + 11 * 60) is None
    assert len(bus["creees"]) == 1, bus["creees"]
    sid, modele = bus["creees"][0]
    assert modele.startswith("gemini-4-hydrogen"), modele
    # 4. la ligne d'attente cite la sonde en vol
    assert any(sid in r.getMessage() for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_consigne_de_sonde_minimale_taille_S():
    c = te._consigne_sonde_agy("gemini-4-hydrogen-high")
    assert "taille: S" in c
    assert "sonde_sante_agy.txt" in c and "OK" in c
    assert "taille: L" not in c


def test_sonde_ok_leve_l_attente(bus):
    te._modele_agy("taille: L", maintenant=T0)
    te._modele_agy("taille: L", maintenant=T0 + 10 * 60)
    sid, _ = bus["creees"][0]
    # la sonde S reussit : le chemin normal ecrit la preuve de famille
    assert te._noter_succes_agy("gemini-4-hydrogen-low") is True
    bus["statut"][sid] = "done"
    m = te._modele_agy("taille: L", maintenant=T0 + 12 * 60)
    assert m is not None and m.startswith("gemini-4-hydrogen"), m
    assert te._SONDES_AGY == {}


def test_sonde_ko_taches_L_failed_avec_motif_exact(bus, monkeypatch):
    clos, differes = [], []
    monkeypatch.setattr(te, "_clore_delegation",
                        lambda tid, tok, ok, detail, intent=None, workdir=None, *, verdict=None:
                        clos.append((tid, ok, detail)))
    monkeypatch.setattr(te, "_differer_tache", lambda conn, tid, delai_s=None: differes.append(tid))
    monkeypatch.setattr(te, "_db", lambda: type("C", (), {"close": lambda self: None})())

    te._modele_agy("taille: L", maintenant=T0)
    te._modele_agy("taille: L", maintenant=T0 + 10 * 60)
    sid, _ = bus["creees"][0]
    bus["statut"][sid] = "failed"

    for tid in ("job_L1", "job_L2"):
        assert te._modele_agy("taille: L", maintenant=T0 + 13 * 60) is None   # jamais de repli faible
        te._sans_modele_agy(tid, "jeton")
    assert differes == []
    assert [c[0] for c in clos] == ["job_L1", "job_L2"]
    for _, ok, detail in clos:
        assert ok is False
        assert "AUCUN_MODELE_L_PROUVE : sonde %s failed" % sid in detail
    assert len(bus["creees"]) == 1


def test_sonde_sans_terminal_apres_15_min_echoue(bus):
    te._modele_agy("taille: L", maintenant=T0)
    te._modele_agy("taille: L", maintenant=T0 + 10 * 60)
    sid, _ = bus["creees"][0]
    assert te._modele_agy("taille: L", maintenant=T0 + 24 * 60) is None
    assert te._issue_attente_L() is None          # 14 min : encore en vol
    assert te._modele_agy("taille: L", maintenant=T0 + 25 * 60) is None
    assert te._issue_attente_L() == "AUCUN_MODELE_L_PROUVE : sonde %s sans_terminal_15min" % sid
    assert len(bus["creees"]) == 1


def test_attente_sans_sonde_reste_differee(bus, monkeypatch):
    differes = []
    monkeypatch.setattr(te, "_differer_tache", lambda conn, tid, delai_s=None: differes.append(tid))
    monkeypatch.setattr(te, "_db", lambda: type("C", (), {"close": lambda self: None})())
    monkeypatch.setattr(te, "_clore_delegation", lambda *a, **k: pytest.fail("aucun echec avant verdict de sonde"))
    te._modele_agy("taille: L", maintenant=T0)
    te._sans_modele_agy("job_L1", "jeton")
    assert differes == ["job_L1"]
