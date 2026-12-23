# -*- coding: utf-8 -*-
"""NR 17/12 : le diagnostic de secours n'interroge plus NSSM pour NokidoRSSWatcher.

Le service NSSM NokidoRSSWatcher (python direct sous le compte owner, sans lanceur) a ete desinstalle sur decision owner
(job_3f50a069054f : cle absente) ; le service vit sous le superviseur (services.toml, runAs sandbox-online). Un
`nssm status` sur ce nom rendrait « service introuvable » et ferait lire une panne fictive."""
import subprocess

from tools import forge_rescue as R


def test_le_diagnostic_nssm_ne_vise_plus_rss(monkeypatch):
    vus = []

    def faux_run(cmd, **_k):
        vus.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, 0, stdout="SERVICE_RUNNING", stderr="")

    monkeypatch.setattr(R.subprocess, "run", faux_run)
    etat = R._nssm_state()
    assert "NokidoRSSWatcher" not in vus
    assert "NokidoRSSWatcher" not in etat
    assert vus, "aucun service NSSM interroge : diagnostic vide"
