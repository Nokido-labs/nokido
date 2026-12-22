# -*- coding: utf-8 -*-
"""NR 08/12 (owner « vectorisation Kaggle sur besoin, import auto si porte verte »).

Kaggle, base, :8099, membrane et tray sont FACTICES : aucune campagne reelle, aucun reseau.
"""
import gzip
import importlib.util
import json
import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from nokido_agent.tools import forge_embed_auto_trigger as T

RACINE = Path(__file__).resolve().parents[2]


def _base(tmp_path, lignes, index=True):
    chemin = tmp_path / "rag.db"
    c = sqlite3.connect(chemin)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, embedding BLOB)")
    if index:
        c.execute("CREATE INDEX idx_embedding_null ON rag_chunks(id) WHERE embedding IS NULL")
    c.executemany("INSERT INTO rag_chunks VALUES (?,?,?,?,NULL)", lignes)
    c.commit()
    c.close()
    return chemin


def _publics(n):
    return [("p%03d" % i, "doc publique %d" % i, "https://exemple.org/%d" % i, "reference") for i in range(n)]


@pytest.fixture
def monde(tmp_path, monkeypatch):
    politique = tmp_path / "vectorisation_deportee.json"
    politique.write_text(json.dumps({"vers": "kaggle", "par": "owner"}), encoding="utf-8")
    monkeypatch.setattr(T, "POLITIQUE_VECTORISATION", politique)
    monkeypatch.setattr(T, "CAMPAGNE_BATTEMENT", tmp_path / "campagne.heartbeat")
    monkeypatch.setattr(T, "DOSSIER_CAMPAGNES", tmp_path / "campagnes")
    m = SimpleNamespace(politique=politique, envoyes=[], imports=[], ordres=[], battements=[], rc=0,
                        tmp=tmp_path)

    def calcul(lot, sortie):
        m.battements.append(json.loads(T.CAMPAGNE_BATTEMENT.read_text(encoding="utf-8")))
        with gzip.open(lot, "rt", encoding="utf-8") as fh:
            m.envoyes = [json.loads(x) for x in fh]
        sortie.mkdir(parents=True, exist_ok=True)
        (sortie / "vecs_00.npz").write_bytes(b"factice")
        (sortie / "bilan.json").write_text("{}", encoding="utf-8")

    def importer(dossier):
        m.imports.append(Path(dossier))
        if m.rc:
            return m.rc, "ABORT: factice"
        return 0, 'RESULT: {"written": %d, "skipped_already_embedded": 0}' % len(m.envoyes)

    m.kw = dict(calcul=calcul, importer=importer, quota=lambda: 100_000.0,
                ordre=lambda texte, raison: m.ordres.append((texte, raison)),
                pre_flight=lambda texte: SimpleNamespace(ok="SECRET" not in texte, reason="dlp"),
                ids_sortie=lambda dossier: [r["id"] for r in m.envoyes])
    return m


def _vides(chemin):
    c = sqlite3.connect(chemin)
    n = len(c.execute("SELECT id FROM rag_chunks WHERE embedding IS NULL").fetchall())
    c.close()
    return n


def _lancer_main(monkeypatch):
    appels = {"drain": 0, "campagne": 0}

    def drain():
        appels["drain"] += 1
        return {"embedded": 0, "errors": 0}

    def campagne(**_k):
        appels["campagne"] += 1
        return {"statut": "COMPLETE", "ecrits": 3}

    monkeypatch.setattr(T, "run_pass", drain)
    monkeypatch.setattr(T, "campagne_kaggle", campagne)
    monkeypatch.setattr(T, "besoin_vectorisation", lambda: True)
    # 08/12 : tour_deporte jauge le tier chaud avant la campagne ; ce monde porte un lot chaud COMPLET (jamais la
    # vraie base : la jauge lit %NOKIDO_DATA%/embeddings.db). Le cas « moins d'un lot » vit dans test_vectorisation_kaggle_tier_chaud_nr.
    monkeypatch.setattr(T, "_chauds_en_attente", lambda limite: limite)
    monkeypatch.setattr(T, "_ram_pct", lambda: 10.0)
    monkeypatch.setattr(T, "_max_rowid", lambda: None)
    monkeypatch.setattr(T, "_save_heartbeat", lambda stats: None)
    monkeypatch.setattr(sys, "argv", ["x", "--once", "--max-passes", "1"])
    T.main()
    return appels


def test_a_politique_kaggle_et_besoin_campagne_sans_drain_local(monde, monkeypatch):
    assert _lancer_main(monkeypatch) == {"drain": 0, "campagne": 1}


def test_b_sans_index_refus(monde):
    base = _base(monde.tmp, _publics(30), index=False)
    bilan = T.campagne_kaggle(base=base, **monde.kw)
    assert bilan["statut"] == "REFUS" and "idx_embedding_null" in bilan["motif"], bilan
    assert not monde.envoyes and not monde.imports


def test_b_plan_en_scan_refuse():
    assert T.plan_refuse(["SCAN rag_chunks"])
    assert T.plan_refuse(["SCAN rag_chunks USING INDEX idx_domain"])
    assert not T.plan_refuse(["SEARCH rag_chunks USING INDEX idx_embedding_null (id>?)"])
    assert not T.plan_refuse(["SCAN rag_chunks USING INDEX idx_embedding_null"])


def test_c_fragments_prives_ou_refuses_exclus_et_comptes(monde):
    prives = [("a_conv", "bavardage", "conv:1", "conv"),
              ("a_code", "def x(): pass", "app/x.py", "nokido_code"),
              ("a_mem", "souvenir", "session:9", "reference"),  # domaine public, source privee
              ("a_dlp", "SECRET jeton", "https://exemple.org/s", "reference")]
    base = _base(monde.tmp, prives + _publics(30))
    bilan = T.campagne_kaggle(base=base, **monde.kw)
    assert bilan["exclus_membrane"] == 4, bilan
    assert {r["id"] for r in monde.envoyes} == {r[0] for r in _publics(30)}
    assert all(set(r) == {"id", "text"} for r in monde.envoyes)


def test_c_membrane_en_panne_rien_ne_sort(monde):
    def casse(_texte):
        raise RuntimeError("membrane indisponible")

    base = _base(monde.tmp, _publics(30))
    bilan = T.campagne_kaggle(base=base, **{**monde.kw, "pre_flight": casse})
    assert bilan["exclus_membrane"] == 30 and not monde.envoyes, bilan


FROIDS = [("f_ext", "depot tiers", "github:o/r", "ext_repo"),
          ("f_sdk", "sdk", "gitingest:o/r", "sdk_gitingest"),
          ("f_nag", "manuel", "nagios.pdf", "nagios_core")]


def test_fragment_public_mais_froid_jamais_envoye(monde):
    base = _base(monde.tmp, FROIDS + _publics(30))
    bilan = T.campagne_kaggle(base=base, **monde.kw)
    assert bilan["hors_tier"] == 3 and bilan["exclus_membrane"] == 0, bilan
    assert not {r["id"] for r in monde.envoyes} & {r[0] for r in FROIDS}


def test_besoin_les_fragments_froids_ne_comptent_pas(monde, monkeypatch):
    from nokido_agent.app import forge_endocrine

    def illisible(_nom):
        raise RuntimeError("endocrine muet")

    monkeypatch.setattr(forge_endocrine, "read", illisible)
    monkeypatch.setattr(T, "DB_PATH", _base(monde.tmp, FROIDS))
    assert T.besoin_vectorisation() is False
    c = sqlite3.connect(T.DB_PATH)
    c.execute("INSERT INTO rag_chunks VALUES ('p1','doc','https://exemple.org','reference',NULL)")
    c.commit()
    c.close()
    assert T.besoin_vectorisation() is True
    monkeypatch.setattr(forge_endocrine, "read", lambda _nom: 0.0)
    assert T.besoin_vectorisation() is False  # TSH lisible et nulle : pas de besoin


def test_d_porte_verte_import_sur_le_dossier_de_campagne(monde):
    base = _base(monde.tmp, _publics(30))
    bilan = T.campagne_kaggle(base=base, **monde.kw)
    assert bilan["statut"] == "COMPLETE" and bilan["ecrits"] == 30, bilan
    assert monde.imports == [Path(bilan["dossier"]) / "out"]
    assert monde.battements[0]["fini"] is False
    assert json.loads(T.CAMPAGNE_BATTEMENT.read_text(encoding="utf-8"))["fini"] is True
    etapes = [json.loads(x)["etape"] for x in
              (Path(bilan["dossier"]) / "journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert etapes == ["selection", "membrane", "push", "calcul", "porte", "import"]


@pytest.mark.parametrize("rc, porte", [(3, "ROUGE"), (2, "ABSTENTION")])
def test_e_f_porte_rouge_ou_abstention_quarantaine_et_ordre(monde, rc, porte):
    monde.rc = rc
    base = _base(monde.tmp, _publics(30))
    bilan = T.campagne_kaggle(base=base, **monde.kw)
    assert bilan["statut"] == "QUARANTAINE" and bilan["porte"] == porte, bilan
    assert _vides(base) == 30 and bilan["ecrits"] == 0
    assert (Path(bilan["dossier"]) / "quarantaine" / "vecs_00.npz").exists()
    assert len(monde.ordres) == 1 and "--in-dir" in monde.ordres[0][0]


def test_vecteurs_d_un_autre_lot_jamais_importes(monde):
    base = _base(monde.tmp, _publics(30))
    bilan = T.campagne_kaggle(base=base, **{**monde.kw, "ids_sortie": lambda d: ["autre"]})
    assert bilan["statut"] == "FAILED" and not monde.imports, bilan


def test_echec_kaggle_campagne_close_failed(monde):
    def casse(_lot, _sortie):
        raise RuntimeError("quota refuse")

    base = _base(monde.tmp, _publics(30))
    bilan = T.campagne_kaggle(base=base, **{**monde.kw, "calcul": casse})
    assert bilan["statut"] == "FAILED" and "quota refuse" in bilan["motif"] and not monde.imports
    assert json.loads(T.CAMPAGNE_BATTEMENT.read_text(encoding="utf-8"))["fini"] is True


def test_quota_illisible_lot_reduit_et_dit(monde, monkeypatch):
    monkeypatch.setattr(T, "KAGGLE_LOT_REDUIT", 25)
    base = _base(monde.tmp, _publics(40))
    bilan = T.campagne_kaggle(base=base, **{**monde.kw, "quota": lambda: None})
    assert len(monde.envoyes) == 25 and bilan["quota"] == "ILLISIBLE", bilan


def test_le_curseur_depasse_les_prives(monde, monkeypatch):
    # les exclus restent NULL : sans curseur, chaque campagne relirait les memes premiers ids
    monkeypatch.setenv("KAGGLE_BATCH", "30")
    prives = [("a%03d" % i, "x", "conv:%d" % i, "conv") for i in range(30)]
    base = _base(monde.tmp, prives + _publics(30))
    assert T.campagne_kaggle(base=base, **monde.kw)["statut"] == "VIDE"
    assert T.campagne_kaggle(base=base, **monde.kw)["statut"] == "COMPLETE"


def test_g_une_seule_campagne_a_la_fois(monde):
    T.CAMPAGNE_BATTEMENT.write_text(json.dumps({"ts": time.time(), "fini": False}), encoding="utf-8")
    lancees = []
    stats = T.tour_deporte(besoin=lambda: True, campagne=lambda: lancees.append(1))
    assert not lancees and "campagne" in stats["abstention"], stats


@pytest.mark.parametrize("contenu", [None, "{pas du json", "[]"])
def test_h_politique_absente_ou_illisible_aucune_campagne(monde, contenu, capsys):
    if contenu is None:
        monde.politique.unlink()
    else:
        monde.politique.write_text(contenu, encoding="utf-8")
    lancees = []
    stats = T.tour_deporte(besoin=lambda: True, campagne=lambda: lancees.append(1))
    assert not lancees
    assert "aucune campagne" in capsys.readouterr().out
    if contenu is None:
        assert stats is None  # pas de decision : le drain local garde sa regle d'avant
    else:
        assert "ILLISIBLE" in stats["abstention"]  # inconnu : ni cloud ni drain


@pytest.mark.parametrize("rc, porte", [(0, "VERTE"), (3, "ROUGE"), (2, "ILLISIBLE")])
def test_mesure_seule_porte_sur_le_lot_sans_import_ni_etat(monde, rc, porte):
    recus = []

    def porte_mesure(dossier, lot):
        recus.append((Path(dossier), Path(lot)))
        return rc, "GATE: n=48 cos mean=0.9990 min=0.9900"

    base = _base(monde.tmp, _publics(30))
    bilan = T.campagne_kaggle(base=base, mesure_seule=True, **{**monde.kw, "importer": porte_mesure})
    dossier = Path(bilan["dossier"])
    assert bilan["statut"] == "MESURE" and bilan["porte"] == porte, bilan
    assert recus == [(dossier / "out", dossier / "lot" / "lot.jsonl.gz")]
    assert (bilan["n"], bilan["cos_mean"], bilan["cos_min"]) == (48, 0.999, 0.99)
    assert any("idx_embedding_null" in d for d in bilan["plan"]) and bilan["duree_calcul_s"] >= 0
    assert _vides(base) == 30 and bilan["ecrits"] == 0 and not monde.ordres
    # ni curseur ni pause : la campagne reelle ne saute pas ce lot et n'attend pas
    assert not (T.DOSSIER_CAMPAGNES / "etat.json").exists()


def test_mesure_seule_lot_borne_et_curseur_de_depart(monde, monkeypatch):
    monkeypatch.setattr(T, "KAGGLE_LOT_REDUIT", 25)
    monkeypatch.setenv("KAGGLE_BATCH", "20000")
    base = _base(monde.tmp, _publics(60))
    bilan = T.campagne_kaggle(base=base, mesure_seule=True, curseur_depart="p009",
                              **{**monde.kw, "importer": lambda d, lot: (0, "")})
    assert [r["id"] for r in monde.envoyes] == ["p%03d" % i for i in range(10, 35)]
    assert bilan["curseur_suivant"] == "p034", bilan


def test_mesure_seule_la_porte_par_defaut_ne_peut_pas_ecrire(tmp_path, monkeypatch):
    import subprocess

    vus = []
    monkeypatch.setattr(subprocess, "run", lambda argv, **k: vus.append(argv) or SimpleNamespace(
        returncode=0, stdout="", stderr=""))
    T._importer_porte(tmp_path / "out", tmp_path / "lot.jsonl.gz")
    assert "--mesure-seule" in vus[0] and vus[0][vus[0].index("--lot") + 1] == str(tmp_path / "lot.jsonl.gz")


def test_import_accepte_le_dossier_de_campagne(tmp_path, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("kei_c", RACINE / "tools" / "forge_kaggle_embed_import.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(sys, "argv", ["x", "--in-dir", str(tmp_path / "vide")])
    assert m.main() == 2
    assert str(tmp_path / "vide") in capsys.readouterr().out
