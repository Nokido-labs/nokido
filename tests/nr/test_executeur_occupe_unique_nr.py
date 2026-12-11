"""NR : executeur_occupe, verdict unique OCCUPE/LIBRE/ILLISIBLE, pour les trois chemins de sommeil."""
import logging
import sqlite3
import sys
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app import forge_resource_manager as rm  # noqa: E402

EX = "NokidoTaskExecutorCodex"
AUTRE = "NokidoAutreService"


@pytest.fixture
def env(tmp_path, monkeypatch):
    toml = tmp_path / "services.toml"
    toml.write_text('[[services]]\nname = "%s"\nargs = ["--agent", "codex"]\n' % EX, encoding="utf-8")
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE tasks (id TEXT, status TEXT, agent TEXT)")
    c.commit()
    c.close()
    monkeypatch.setattr(rm, "_SERVICES_TOML_REGUL", toml)
    monkeypatch.setattr(rm, "_TASKS_DB_REGUL", db)
    posts = []

    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        posts.append(req.full_url)
        return _R()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(rm, "_supervisor_auth_headers", lambda *a, **k: {})
    monkeypatch.setattr(rm, "_non_essential_sains", lambda: [EX, AUTRE])
    monkeypatch.setattr(rm, "_observer_hamilton", lambda *a, **k: None)
    monkeypatch.setattr(rm, "_travail_en_vol", lambda s: [])
    monkeypatch.setattr(rm, "_audit_lifecycle", lambda *a, **k: None)
    monkeypatch.setattr(rm, "_ram_libre_gb", lambda: 100.0)
    monkeypatch.setattr(rm, "_retenir_evince", lambda s: None)

    def ajouter(statut):
        c2 = sqlite3.connect(str(db))
        c2.execute("INSERT INTO tasks VALUES ('t1', ?, 'CODEX')", (statut,))
        c2.commit()
        c2.close()

    return posts, ajouter, db


def _chemins(posts):
    rm._supervisor_sleep_non_essential()
    a = [p for p in posts if p.endswith("/sleep/" + EX)]
    posts.clear()
    rm._ordre_superviseur(EX, "SUSPENDRE")
    b = [p for p in posts if p.endswith("/sleep/" + EX)]
    posts.clear()
    ok, motif = rm._sleep_service_verdict(EX)
    c = [p for p in posts if p.endswith("/sleep/" + EX)]
    posts.clear()
    return a, b, c, ok, motif


@pytest.mark.parametrize("statut", ["pending", "running", "claimed"])
def test_occupe_pas_de_sommeil(env, statut):
    posts, ajouter, _ = env
    ajouter(statut)
    assert rm.executeur_occupe(EX) == "OCCUPE"
    a, b, c, ok, _m = _chemins(posts)
    assert a == [] and b == [] and c == [] and ok is False


def test_libre_sommeil_emis(env):
    posts, _, _ = env
    assert rm.executeur_occupe(EX) == "LIBRE"
    a, b, c, ok, _m = _chemins(posts)
    assert len(a) == 1 and len(b) == 1 and len(c) == 1 and ok is True


def test_base_illisible_pas_de_sommeil_et_motif(env, caplog):
    posts, _, db = env
    db.unlink()
    assert rm.executeur_occupe(EX) == "ILLISIBLE"
    with caplog.at_level(logging.WARNING):
        a, b, c, ok, _m = _chemins(posts)
    assert a == [] and b == [] and c == [] and ok is False
    assert "ILLISIBLE" in caplog.text


def test_correspondance_illisible(env, monkeypatch):
    def boom(s):
        raise OSError("toml")
    monkeypatch.setattr(rm, "_agent_du_service", boom)
    assert rm.executeur_occupe(EX) == "ILLISIBLE"


def test_non_executeur_inchange(env, monkeypatch):
    posts, ajouter, db = env
    ajouter("pending")
    assert rm.executeur_occupe(AUTRE) == "ILLISIBLE"
    rm._ordre_superviseur(AUTRE, "SUSPENDRE")
    assert any(p.endswith("/sleep/" + AUTRE) for p in posts)
    posts.clear()
    db.unlink()  # meme base illisible : un non-executeur dort comme avant
    rm._ordre_superviseur(AUTRE, "SUSPENDRE")
    ok, _m = rm._sleep_service_verdict(AUTRE)
    assert ok is True and len(posts) == 2


def test_exception_taches_illisible(env, monkeypatch):
    def boom(a):
        raise RuntimeError("db")
    monkeypatch.setattr(rm, "_taches_de_l_agent", boom)
    assert rm.executeur_occupe(EX) == "ILLISIBLE"


@pytest.mark.parametrize("val", [None, "3", -1, True, 1.5])
def test_valeur_inattendue_illisible(env, monkeypatch, val):
    monkeypatch.setattr(rm, "_taches_de_l_agent", lambda a: val)
    assert rm.executeur_occupe(EX) == "ILLISIBLE"


@pytest.mark.parametrize("nom", [AUTRE, "", None, 42, "XNokidoTaskExecutorCodex"])
def test_nom_hors_famille_illisible(env, nom):
    assert rm.executeur_occupe(nom) == "ILLISIBLE"


def test_urgence_vitale_endort_malgre_occupe(env, monkeypatch):
    """Doctrine 5edf7a439 : « sauf urgence vitale ». RAM lue SOUS le seuil vital : le delestage prime sur les 3 chemins."""
    posts, ajouter, _ = env
    ajouter("pending")
    monkeypatch.setattr(rm, "_EVICT_SEUIL_VITAL_GB", 2.0)
    monkeypatch.setattr(rm, "_ram_libre_gb", lambda: 0.3)
    assert rm.executeur_occupe(EX) == "OCCUPE"
    a, b, c, ok, _m = _chemins(posts)
    assert len(a) == 1 and len(b) == 1 and len(c) == 1 and ok is True


def test_urgence_vitale_endort_malgre_illisible(env, monkeypatch):
    posts, _, db = env
    db.unlink()
    monkeypatch.setattr(rm, "_EVICT_SEUIL_VITAL_GB", 2.0)
    monkeypatch.setattr(rm, "_ram_libre_gb", lambda: 0.3)
    assert rm.executeur_occupe(EX) == "ILLISIBLE"
    a, b, c, ok, _m = _chemins(posts)
    assert len(a) == 1 and len(b) == 1 and len(c) == 1 and ok is True


def test_ram_illisible_epargne_l_executeur_occupe(env, monkeypatch):
    """RAM non lue = pas de preuve d'urgence : l'executeur occupe reste epargne sur les 3 chemins."""
    posts, ajouter, _ = env
    ajouter("running")
    monkeypatch.setattr(rm, "_EVICT_SEUIL_VITAL_GB", 2.0)
    monkeypatch.setattr(rm, "_ram_libre_gb", lambda: None)
    a, b, c, ok, _m = _chemins(posts)
    assert a == [] and b == [] and c == [] and ok is False
