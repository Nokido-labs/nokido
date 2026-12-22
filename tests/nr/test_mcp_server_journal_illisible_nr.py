# -*- coding: utf-8 -*-
"""NR 17/12 : un journal illisible ne fait plus planter l'import de tools.nokido_mcp_server.

Mesure : IDN-RBAC-003 rouge x3 (job_6053afd24d30), PermissionError sur logs/mcp_service.log a l'IMPORT depuis le
compte de test. Le serveur stdio doit retomber sur stderr (jamais stdout : il porte le protocole)."""
import importlib
import logging
import sys

import pytest


@pytest.fixture(name="serveur")
def _serveur():
    """Module du serveur stdio, importe tel qu'en service."""
    return importlib.import_module("tools.nokido_mcp_server")


def test_journal_impossible_a_ouvrir_repli_sur_stderr(serveur, tmp_path, capsys):
    """Un DOSSIER ouvert comme fichier est refuse par l'OS, comme le journal vu du compte de test."""
    h = serveur._handler_journal(tmp_path)  # pylint: disable=protected-access
    assert isinstance(h, logging.StreamHandler) and h.stream is sys.stderr
    assert "repli sur stderr" in capsys.readouterr().err


def test_journal_ouvrable_reste_un_fichier_tournant(serveur, tmp_path):
    """Journal ouvrable : comportement d'avant inchange (fichier tournant)."""
    from logging.handlers import RotatingFileHandler  # pylint: disable=import-outside-toplevel

    h = serveur._handler_journal(tmp_path / "mcp_service.log")  # pylint: disable=protected-access
    try:
        assert isinstance(h, RotatingFileHandler)
    finally:
        h.close()


def test_jamais_stdout(serveur, tmp_path):
    """stdout porte le protocole stdio : le repli ne l'emprunte jamais."""
    h = serveur._handler_journal(tmp_path)  # pylint: disable=protected-access
    assert getattr(h, "stream", None) is not sys.stdout
