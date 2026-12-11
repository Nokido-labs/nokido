"""NR 09/12 -- gel de fin de suite (CI GitHub figee a 99 %, lot 4 local job_6b09c91fdd72 GEL en 650 s) :
le fichier d'armement des metriques OTel est un etat MACHINE ; present, il armait aussi les workers pytest (et le runner
auto-heberge, meme machine). publier_vitaux() demarrait alors le fil [otel-surfaces], dont un capteur natif levait
`Windows fatal exception: access violation` (forge_vitals_channels.echantillon) -> worker mort, controleur xdist fige.
Interrupteur lu a CHAQUE appel : LAFORGE_OTEL_METRIQUES=0 desarme, quel que soit le fichier ; la suite le pose."""
from __future__ import annotations

import importlib
import os

OE = importlib.import_module("nokido_agent.tools.forge_otel_export")


def test_l_interrupteur_desarme_malgre_le_fichier(tmp_path, monkeypatch):
    arme = tmp_path / "arme"
    arme.write_text("1", encoding="utf-8")
    monkeypatch.setattr(OE, "METRIQUES_FICHIER_ARME", str(arme))
    monkeypatch.setenv("LAFORGE_OTEL_METRIQUES", "0")
    assert OE.metriques_armees() is False


def test_sans_interrupteur_le_fichier_arme_toujours(tmp_path, monkeypatch):
    arme = tmp_path / "arme"
    arme.write_text("1", encoding="utf-8")
    monkeypatch.setattr(OE, "METRIQUES_FICHIER_ARME", str(arme))
    monkeypatch.delenv("LAFORGE_OTEL_METRIQUES", raising=False)
    assert OE.metriques_armees() is True


def test_la_suite_tourne_desarmee():
    assert os.environ.get("LAFORGE_OTEL_METRIQUES") == "0"
