"""NR -- un Nokido.env ILLISIBLE ne casse pas l'import de gemini_poll_daemon (2026-12-18).

Mesure : sous le compte bac, `import gemini_poll_daemon` levait `PermissionError` sur Nokido.env (lu au niveau
module pour HUB_URL / POLL_INTERVAL / POLL_MODE, reglages non secrets) ; toute la collecte `pytest tests/nr`
s'arretait (job_31db374c4462). Illisible != absent : la valeur par defaut est prise ET l'illisibilite journalisee.
"""
import importlib
import logging
import pathlib
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE, RACINE / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def _importer_avec_env_illisible(monkeypatch):
    lire = pathlib.Path.read_text

    def read_text(self, *a, **k):
        if self.name == "Nokido.env":
            raise PermissionError(13, "Permission denied", str(self))
        return lire(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    monkeypatch.setattr(pathlib.Path, "exists", lambda self, *a, **k: True if self.name == "Nokido.env"
                        else pathlib.os.path.exists(self))
    for k in ("FORGE_HUB_URL", "GEMINI_POLL_INTERVAL_S", "GEMINI_POLL_MODE"):
        monkeypatch.delenv(k, raising=False)
    sys.modules.pop("gemini_poll_daemon", None)
    return importlib.import_module("gemini_poll_daemon")


def test_env_illisible_donne_les_defauts_sans_lever(monkeypatch):
    D = _importer_avec_env_illisible(monkeypatch)
    assert D.HUB_URL == "http://127.0.0.1:8766"
    assert D.POLL_INTERVAL == 30 and D.POLL_MODE == "passive"


def test_env_illisible_est_journalise(monkeypatch, caplog):
    with caplog.at_level(logging.WARNING):
        D = _importer_avec_env_illisible(monkeypatch)
        caplog.clear()
        assert D._env_from_nokido("CLE_QUELCONQUE", "defaut") == "defaut"
    assert "illisible" in caplog.text.lower()


def test_une_variable_d_environnement_reste_prioritaire(monkeypatch):
    D = _importer_avec_env_illisible(monkeypatch)
    monkeypatch.setenv("CLE_X", "valeur_os")
    assert D._env_from_nokido("CLE_X", "defaut") == "valeur_os"
