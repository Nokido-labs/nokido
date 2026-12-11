"""NR 07/12 (owner « refaire les 20 » avec les grands jures, b62ef4a3d) : le journal de calibration du tri s'ARCHIVE
(jamais supprime) pour repartir de zero ; et une veille archivee deux fois (wj_X.rouverte_*.json) n'est jugee qu'UNE
fois par passe (le glob wj_*.json capte les archives : 118 fichiers pour 30 veilles le 07/12)."""
import json

from nokido_agent.app import forge_watch_agent as W


def _rep(tmp_path):
    d = tmp_path / "docs" / "veilles" / W.ZONE_CANDIDATS / W._REP_DISPOSITIONS
    d.mkdir(parents=True)
    return d


def test_archiver_calibration_garde_le_journal(tmp_path):
    d = _rep(tmp_path)
    (d / W._JOURNAL_CALIBRATION).write_text('{"job_id": "wj_a"}\n{"job_id": "wj_b"}\n', encoding="utf-8")
    r = W.archiver_calibration(racine=tmp_path, motif="petits modeles")
    assert r["statut"] == "ARCHIVE" and r["lignes"] == 2, r
    assert not (d / W._JOURNAL_CALIBRATION).exists()
    assert (d / r["archive"]).read_text(encoding="utf-8").count("wj_") == 2
    assert not r["archive"].startswith("wj_")  # jamais relu comme une disposition


def test_archiver_sans_journal_le_dit(tmp_path):
    _rep(tmp_path)
    assert W.archiver_calibration(racine=tmp_path)["statut"] == "ABSENT"


def test_veille_archivee_deux_fois_jugee_une_fois(tmp_path):
    d = _rep(tmp_path)
    disp = {"statut": W.DISPOSITIONS_TERMINALES["ECARTE_PAR_TRI"], "job_id": "wj_x", "motif": "score 10/100",
            "ts": "1"}
    for nom in ("wj_x.rouverte_1.json", "wj_x.rouverte_2.json"):
        (d / nom).write_text(json.dumps(disp), encoding="utf-8")
    r = W.calibrer_tri(conn=object(), racine=tmp_path, n=2, juges=[lambda p: ""])
    lignes = [l for l in (d / W._JOURNAL_CALIBRATION).read_text(encoding="utf-8").splitlines() if l.strip()]
    assert r["faits"] == 1 and len(lignes) == 1, (r, lignes)
