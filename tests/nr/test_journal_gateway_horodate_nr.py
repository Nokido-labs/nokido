# -*- coding: utf-8 -*-
"""NR 16/11 (score a 100) : logs/docker_mcp_gateway.log recevait la sortie BRUTE du Gateway (« > No secret found
in response. ») et comptait SANS date (audit_journal_timestamps). Contrat : chaque ligne recopiee porte une date ISO."""
import io
import re

from tools import forge_docker_mcp_gateway as gw


def test_chaque_ligne_recopiee_est_datee(tmp_path):
    journal = tmp_path / "gw.log"
    flux = io.BytesIO("- Reading profile configuration...\n> Initialized in 37.8s\n".encode("utf-8"))
    gw._horodater_flux(flux, journal)
    lignes = journal.read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 2
    assert all(re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", l) for l in lignes), lignes
    assert lignes[1].endswith("> Initialized in 37.8s")
