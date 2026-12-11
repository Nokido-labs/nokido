"""NR 28/11 (choix owner) : le gate cognitif rendait IMPOSSIBLE la creation de tout module neuf (tools/forge_wolfram.py
refuse 3 fois « JAMAIS » apres 2 introspect et 1 sweep). Une CREATION passe `verdict_cognitif` si une consultation
FRAICHE de CET agent a prouve l'ABSENCE du module (resultat rendu, module jamais cite, fichier absent) ET si le contenu
porte le protocole de creation de CLAUDE.md §3 (__FORGE_COLOR__ + « Pourquoi »). Revue Codex 17/10 PRESERVEE :
`consultation_du_domaine` d'un nom inexistant reste non vue ; citer un nom ne suffit pas."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_introspect as I  # noqa: E402

VIDE = {"symboles_trouves": [], "modules_trouves": [], "fichiers_procedures": [], "procedures_connues": []}
PROTOCOLE = '"""Module neuf.\n\n__FORGE_COLOR__ = "organe/role"\n\nPourquoi ce module : rien n\'existe."""\n\ndef f():\n    return 1\n'


@pytest.fixture
def trace(tmp_path, monkeypatch):
    monkeypatch.setattr(I, "TRACE", tmp_path / "introspect_trace.json")
    monkeypatch.setattr(I, "SERIE", tmp_path / "introspect_serie.jsonl")
    monkeypatch.setattr(I, "ROOT", tmp_path)
    (tmp_path / "tools").mkdir()
    (tmp_path / "app").mkdir()
    return tmp_path


def test_creation_passe_avec_absence_prouvee_et_protocole(trace):
    I.noter_consultation("AGENT", "forge_neuf", dict(VIDE))
    assert I.verdict_cognitif("AGENT", "tools/forge_neuf.py", PROTOCOLE) is None


def test_creation_refusee_sans_protocole(trace):
    I.noter_consultation("AGENT", "forge_neuf", dict(VIDE))
    v = I.verdict_cognitif("AGENT", "tools/forge_neuf.py", "def f():\n    return 1\n")
    assert str(v).startswith("COGNITIF :")


def test_creation_refusee_sans_consultation_rendue(trace):
    I.noter_consultation("AGENT", "forge_neuf", None)
    assert str(I.verdict_cognitif("AGENT", "tools/forge_neuf.py", PROTOCOLE)).startswith("COGNITIF :")


def test_creation_refusee_pour_un_autre_agent(trace):
    I.noter_consultation("AUTRE", "forge_neuf", dict(VIDE))
    assert str(I.verdict_cognitif("AGENT", "tools/forge_neuf.py", PROTOCOLE)).startswith("COGNITIF :")


RENDU = {"symboles_trouves": [{"definitions": [{"file": "app/forge_autre.py"}]}]}


def test_delegue_question_sans_le_nom_du_module_neuf_passe(trace):
    """09/12 : la question ne nomme pas le module neuf, mais la consultation a rendu -> creation acceptee."""
    I.noter_consultation("CLAUDE_HEADLESS", "garde des pipelines", dict(RENDU))
    assert I.verdict_cognitif("CLAUDE_HEADLESS", "app/netcfg/forge_pipelines_gate.py", PROTOCOLE) is None


def test_delegue_sans_aucune_consultation_refuse(trace):
    v = I.verdict_cognitif("CLAUDE_HEADLESS", "app/forge_pipelines_gate.py", PROTOCOLE)
    assert str(v).startswith("COGNITIF :")


def test_delegue_module_existant_refuse(trace):
    (trace / "app" / "forge_pipelines_gate.py").write_text("x=1\n", encoding="utf-8")
    I.noter_consultation("CLAUDE_HEADLESS", "garde", dict(RENDU))
    v = I.verdict_cognitif("CLAUDE_HEADLESS", "app/forge_pipelines_gate.py", PROTOCOLE + "def g():\n    return 2\n")
    assert str(v).startswith("COGNITIF :")


def test_revue_codex_preservee_le_nom_ne_couvre_pas_le_domaine(trace):
    I.noter_consultation("AGENT", "forge_neuf", dict(VIDE))
    assert I.consultation_du_domaine("AGENT", "tools/forge_neuf.py")["vu"] is False
