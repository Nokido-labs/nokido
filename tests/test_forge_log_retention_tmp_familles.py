from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from tools import forge_log_retention as flr


def _creer_fichier_age(chemin: Path, age_jours: int, taille_octets: int = 128) -> Path:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"x" * taille_octets)
    ts = time.time() - age_jours * 86400
    os.utime(chemin, (ts, ts))
    return chemin


def test_observation_ne_retire_rien(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("LAFORGE_TMP_PURGE", raising=False)
    # Famille CACHE temoin : kaggle_embed (drafts = matiere des veilles, non purgeable depuis la revue du 18/12).
    vieux_cache = _creer_fichier_age(tmp_path / "kaggle_embed" / "old.txt", age_jours=60)
    vieux_temp = _creer_fichier_age(tmp_path / "p0s" / "old.bin", age_jours=60)

    res = flr._surveiller_et_purger_tmp_familles(dry=False, racine=tmp_path, seuil_go=20.0)

    assert res["mode"] == "observation"
    assert vieux_cache.exists()
    assert vieux_temp.exists()
    assert res["familles"]["kaggle_embed"]["eligibles"] == 1
    assert res["familles"]["kaggle_embed"]["purges"] == 0
    assert res["familles"]["p0s"]["eligibles"] == 1
    assert res["familles"]["p0s"]["purges"] == 0


def test_actif_ne_retire_jamais_inconnu_preuve_secret_sauvegarde(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LAFORGE_TMP_PURGE", "actif")
    inconnu = _creer_fichier_age(tmp_path / "dossier_inconnu_xyz" / "keep.txt", age_jours=365)
    preuve = _creer_fichier_age(tmp_path / "cor" / "rapport.json", age_jours=365)
    secret = _creer_fichier_age(tmp_path / "kaggle_cfg" / "kaggle.json", age_jours=365)
    sauvegarde = _creer_fichier_age(tmp_path / "nokido-dist-SAUVEGARDE" / "bak.tar", age_jours=365)
    cache_expire = _creer_fichier_age(tmp_path / "kaggle_embed" / "expire.txt", age_jours=30)
    cache_recent = _creer_fichier_age(tmp_path / "kaggle_embed" / "recent.txt", age_jours=1)

    res = flr._surveiller_et_purger_tmp_familles(dry=False, racine=tmp_path, seuil_go=20.0)

    assert res["mode"] == "actif"
    assert inconnu.exists()
    assert preuve.exists()
    assert secret.exists()
    assert sauvegarde.exists()
    assert not cache_expire.exists()
    assert cache_recent.exists()
    assert res["familles"]["dossier_inconnu_xyz"]["nature"] == "INCONNU"
    assert res["familles"]["dossier_inconnu_xyz"]["ttl_jours"] is flr.NON_PURGEABLE
    assert res["familles"]["cor"]["nature"] == "PREUVE"
    assert res["familles"]["kaggle_embed"]["purges"] == 1


def test_alerte_taille_emise_au_dela_seuil(tmp_path: Path, monkeypatch, caplog) -> None:
    monkeypatch.delenv("LAFORGE_TMP_PURGE", raising=False)
    _creer_fichier_age(tmp_path / "drafts" / "gros.bin", age_jours=1, taille_octets=2048)

    with caplog.at_level(logging.WARNING, logger="log_retention"):
        res_ok = flr._surveiller_et_purger_tmp_familles(dry=True, racine=tmp_path, seuil_go=1.0)
        assert res_ok["alerte_emise"] is False
        assert not caplog.records

        res_alerte = flr._surveiller_et_purger_tmp_familles(dry=True, racine=tmp_path, seuil_go=1e-7)
        assert res_alerte["alerte_emise"] is True
        assert any("tmp_racine" in r.message and "seuil" in r.message for r in caplog.records)
