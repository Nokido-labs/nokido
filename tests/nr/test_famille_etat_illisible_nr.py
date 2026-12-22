"""NR famille « etat illisible = etat neuf » (revue externe 18/12 ; cas homeostasie : test_homeostasis_phases_etat_nr).

Pour chaque lecteur : absent -> depart normal ; corrompu -> ABSTENTION et fichier conserve.
1. forge_embed_backfill_cool : curseur illisible -> le drain ne demarre pas (la base n'est jamais ouverte).
2. forge_circadian : etat illisible -> dette INCONNUE ; pas de sommeil tire hors creneau ni malgre la charge.
3. forge_offline_trainer : etat illisible -> entrainement reporte, pas immediat.
Hermetique : chemins rediriges vers tmp_path ; %NOKIDO_DATA%/embeddings.db jamais ouverte (sqlite3.connect piege).
"""
import json
import time
from datetime import datetime

import pytest


# --- 1. backfill ---------------------------------------------------------------------------------
@pytest.fixture
def bf():
    return pytest.importorskip("forge_embed_backfill_cool")


@pytest.fixture
def ot():
    return pytest.importorskip("forge_offline_trainer")


@pytest.fixture
def bf_iso(bf, tmp_path, monkeypatch):
    monkeypatch.setattr(bf, "CURSEUR_FICHIER", tmp_path / "curseur.json")
    monkeypatch.setattr(bf, "INTERRUPTEUR", tmp_path / "absent.off")
    monkeypatch.setattr(bf.backfill, "_curseur", "", raising=False)
    monkeypatch.setattr(bf, "set_idle_priority", lambda: None)  # ne pas baisser la priorite du runner
    ouvertures = []

    def _piege(*a, **k):
        ouvertures.append(a)
        raise RuntimeError("base ouverte")

    monkeypatch.setattr(bf.sqlite3, "connect", _piege)
    return tmp_path, ouvertures


def test_backfill_curseur_corrompu_ne_demarre_pas(bf, bf_iso):
    tmp, ouvertures = bf_iso
    (tmp / "curseur.json").write_text("{casse", encoding="utf-8")
    r = bf.backfill(limit=10, batch_size=5, sleep_between=0, cpu_max=99, ram_max=99)
    assert r["stopped"] == "etat_illisible"
    assert not ouvertures, "le drain a ouvert la base malgre un curseur illisible"
    assert (tmp / "curseur.json").read_text(encoding="utf-8") == "{casse"


def test_backfill_curseur_absent_demarre(bf, bf_iso):
    _tmp, ouvertures = bf_iso
    with pytest.raises(RuntimeError, match="base ouverte"):
        bf.backfill(limit=10, batch_size=5, sleep_between=0, cpu_max=99, ram_max=99)
    assert len(ouvertures) == 1, "un curseur absent doit laisser le drain demarrer (premier passage)"


def test_backfill_ecriture_curseur_ko_rend_false(bf, tmp_path, monkeypatch):
    dossier = tmp_path / "pas_un_fichier"
    dossier.mkdir()
    monkeypatch.setattr(bf, "CURSEUR_FICHIER", dossier)
    assert bf._etat_ecrire({"curseur": "x"}) is False


def test_backfill_curseur_non_persiste_arrete_le_drain(bf, tmp_path, monkeypatch):
    import sqlite3
    db = tmp_path / "rag_factice.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE rag_chunks(id TEXT, text TEXT, embedding BLOB, embedding_model TEXT, domain TEXT)")
    c.execute("CREATE INDEX idx_embedding_null ON rag_chunks(id) WHERE embedding IS NULL")
    c.execute("INSERT INTO rag_chunks VALUES ('a', ?, NULL, NULL, NULL)", ("x" * 80,))
    c.commit()
    c.close()
    monkeypatch.setattr(bf, "DB", db)
    monkeypatch.setattr(bf, "_DB_DRIVE", str(tmp_path))
    monkeypatch.setattr(bf, "CURSEUR_FICHIER", tmp_path / "curseur.json")
    monkeypatch.setattr(bf, "INTERRUPTEUR", tmp_path / "absent.off")
    monkeypatch.setattr(bf, "set_idle_priority", lambda: None)
    monkeypatch.setattr(bf.backfill, "_curseur", "", raising=False)
    monkeypatch.setattr(bf, "_etat_ecrire", lambda etat: False)
    embeds = []
    monkeypatch.setattr(bf, "brain_batch", lambda *a, **k: embeds.append(a) or [])
    r = bf.backfill(limit=10, batch_size=5, sleep_between=0, cpu_max=99, ram_max=99)
    assert r["stopped"] == "curseur_non_persiste"
    assert not embeds, "le drain a travaille sans curseur persiste"


# --- 2. circadien --------------------------------------------------------------------------------
def test_circadien_fiche_job_illisible_compte_en_vol(tmp_path):
    (tmp_path / "job_casse.json").write_text("{casse", encoding="utf-8")
    assert C._jobs_detaches_en_vol(tmp_path, time.time()) == 1, \
        "une fiche de job illisible a ete lue comme une absence de job (UNKNOWN pris pour CALM)"


def test_circadien_fiche_job_finie_ne_compte_pas(tmp_path):
    (tmp_path / "job_fini.json").write_text(json.dumps({"status": "done"}), encoding="utf-8")
    assert C._jobs_detaches_en_vol(tmp_path, time.time()) == 0


from nokido_agent.app import forge_circadian as C  # noqa: E402


def _heure_ou(pred):
    for h in range(24):
        now = datetime(2026, 12, 18, h, 30)
        if pred(C.current_phase(now)):
            return now
    pytest.skip("aucune heure ne satisfait le predicat")


def test_circadien_etat_corrompu_mis_de_cote_et_marque(tmp_path, monkeypatch):
    p = tmp_path / "circadian_state.json"
    p.write_text("{casse", encoding="utf-8")
    monkeypatch.setattr(C, "_STATE_PATH", p)
    st = C.load_state()
    assert st.illisible
    assert list(tmp_path.glob("circadian_state.json.illisible.*"))


def test_circadien_illisible_pas_de_sommeil_hors_creneau(tmp_path):
    now = _heure_ou(lambda ph: ph not in C.PHASES_SOMMEIL)
    vide = C.PhysiologicalState()
    p_avant, _ = C.phase_a_tirer(now, vide, inactif=True)
    assert p_avant in C.PHASES_SOMMEIL, "precondition : un etat vide tirait le sommeil hors creneau"
    ill = C.PhysiologicalState(illisible="JSONDecodeError")
    p, raison = C.phase_a_tirer(now, ill, inactif=True)
    assert p == C.current_phase(now) and p not in C.PHASES_SOMMEIL
    assert "ILLISIBLE" in raison


def test_circadien_illisible_sommeil_sous_charge_differe():
    now = _heure_ou(lambda ph: ph in C.PHASES_SOMMEIL)
    p, raison = C.phase_a_tirer(now, C.PhysiologicalState(illisible="x"), inactif=False)
    assert p is None and "ILLISIBLE" in raison


def test_circadien_absent_inchange(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_STATE_PATH", tmp_path / "absent.json")
    assert C.load_state().illisible == ""


# --- 3. offline trainer --------------------------------------------------------------------------
def test_offline_trainer_corrompu_reporte(ot, tmp_path, monkeypatch):
    p = tmp_path / "offline_trainer_state.json"
    p.write_text("[casse", encoding="utf-8")
    monkeypatch.setattr(ot, "STATE_FILE", p)
    avant = time.time()
    st = ot._load_state()
    assert st["last_trained_ts"] >= avant, "un etat illisible declenchait un reentrainement immediat"
    assert st.get("etat_precedent_illisible")
    assert list(tmp_path.glob("offline_trainer_state.json.illisible.*"))


def test_offline_trainer_absent_et_sain(ot, tmp_path, monkeypatch):
    p = tmp_path / "offline_trainer_state.json"
    monkeypatch.setattr(ot, "STATE_FILE", p)
    assert ot._load_state()["last_trained_ts"] == 0.0
    p.write_text(json.dumps({"last_trained_ts": 12.0, "last_trace_count": 3}), encoding="utf-8")
    assert ot._load_state()["last_trained_ts"] == 12.0
