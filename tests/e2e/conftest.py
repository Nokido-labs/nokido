"""Tests de bout en bout contre le VRAI hub : lances seulement a la demande (`-m e2e`)."""
import socket

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "e2e: contre le hub reel :8766, hors suite unitaire")


def pytest_collection_modifyitems(config, items):
    marques = [i for i in items if i.get_closest_marker("e2e")]
    if not marques:
        return
    motif = None
    if (config.option.markexpr or "").strip() != "e2e":
        motif = "e2e : a demander par `-m e2e`"
    else:
        try:
            socket.create_connection(("127.0.0.1", 8766), timeout=2).close()
        except OSError:
            motif = "hub :8766 injoignable"
    if motif:
        for i in marques:
            i.add_marker(pytest.mark.skip(reason=motif))
