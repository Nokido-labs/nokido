"""NR : la matiere des veilles (C:/tmp/drafts) n'est jamais purgeable par la retention tmp.

Politique owner 18/12 : prouver la sortie de zone avant purge. 27 veilles ingere_non_digere au 18/12 ;
la revue du lot TMP 3 (552d5c47a) a trouve `drafts` en CACHE TTL 7 j -- en mode actif, la matiere
non digeree serait partie.
"""
import os
import time

from nokido_agent.tools import forge_log_retention as R


def test_drafts_resolu_non_purgeable():
    nature, ttl = R._resoudre_famille_tmp("drafts")
    assert ttl is R.NON_PURGEABLE, (nature, ttl)
    assert nature not in R.NATURES_PURGEABLES


def test_drafts_survit_au_mode_actif(tmp_path, monkeypatch):
    vieux = tmp_path / "drafts" / "wj_x" / "page.md"
    vieux.parent.mkdir(parents=True)
    vieux.write_text("matiere", encoding="utf-8")
    t = time.time() - 90 * 86400
    os.utime(vieux, (t, t))
    monkeypatch.setenv("LAFORGE_TMP_PURGE", "actif")
    R._surveiller_et_purger_tmp_familles(dry=False, racine=tmp_path)
    assert vieux.exists()


def test_temoin_une_famille_temporaire_reste_purgeable():
    nature, ttl = R._resoudre_famille_tmp("p0s")
    assert nature in R.NATURES_PURGEABLES and isinstance(ttl, int)
