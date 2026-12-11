"""NR 08/12 -- le veilleur de job affiche un DECOMPTE (owner : « tu peux pas afficher un decompte de temps dans
monitor ? »). `--battement S` : toutes les S secondes, une ligne avec l'heure de l'horloge, le temps ecoule depuis le
DEPART DU JOB (pas depuis le debut de la veille) et la derniere ligne du journal. Sans l'option : aucune ligne de plus
(le flux du Monitor reste selectif)."""
from __future__ import annotations

import importlib
import os

W = importlib.import_module("nokido_agent.tools.forge_job_watch_cli")


def _lancer(tmp_path, battement, fin_apres=5):
    log = tmp_path / "job_x.log"
    log.write_text("PURE_TESTS 10 | cibles 3\nlot 0 ===== 3 passed in 4.0s =====\n", encoding="utf-8")
    os.utime(log, (1000.0, 1000.0))
    t = {"now": 1100.0, "n": 0}
    lignes = []

    def dormir(s):
        t["now"] += s
        t["n"] += 1
        if t["n"] >= fin_apres:
            (tmp_path / "job_x.rc").write_text("0", encoding="utf-8")

    W.surveiller("job_x", gel_s=10_000, max_s=10_000, intervalle=20, ecrire=lignes.append, jobs_dir=tmp_path,
                 horloge=lambda: t["now"], dormir=dormir, activite=lambda pid: None, battement_s=battement,
                 depart_job=1000.0)
    return lignes


def test_battement_affiche_ecoule_depuis_le_depart_du_job_et_derniere_ligne(tmp_path):
    lignes = [l for l in _lancer(tmp_path, battement=40) if "en cours depuis" in l]
    assert len(lignes) >= 2, lignes
    assert "en cours depuis 1 min 40 s" in lignes[0], lignes[0]
    assert "lot 0" in lignes[0], lignes[0]


def test_sans_battement_aucune_ligne_de_plus(tmp_path):
    assert not [l for l in _lancer(tmp_path, battement=0) if "en cours depuis" in l]


def test_option_cli_presente():
    import inspect
    assert "--battement" in inspect.getsource(W.main)
