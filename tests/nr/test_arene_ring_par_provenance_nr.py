# -*- coding: utf-8 -*-
"""NR 24/11 : l'arene du merge_gate (_avis_arene) applique le ring de la PROVENANCE lu au registre,
jamais une exemption par chemin.

Invariants :
(a) provenance ring <= 1 + `import os` -> NON_APPLICABLE_RING (pas REFUS_AST) ;
(b) provenance ring >= 4 + `import os` -> REFUS_AST ;
(c) provenance au ring illisible (absent, inconnu, registre illisible, valeur invalide) -> REFUS_AST (UNKNOWN != NO) ;
(d) fichier sous `tools/` ou `tests/` de provenance ring 4 + `import os` -> REFUS_AST (anti-contournement par chemin).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nokido_agent.app import forge_videur as fv
from tools import forge_merge_gate as mg

CODE_AVEC_OS = "import os\n\ndef f():\n    return os.getcwd()\n"
CODE_SAIN = "def f(x):\n    return x + 1\n"


@pytest.fixture
def env_arene(tmp_path: Path, monkeypatch):
    """Isole JOURNAL_ARENE et le registre forge_videur._STORE dans tmp_path."""
    journal = tmp_path / "arene.jsonl"
    registre = tmp_path / "agent_identities.json"
    registre.write_text(
        json.dumps(
            {
                "version": 1,
                "agents": {
                    "OWNER_TEST": {"ring": 0, "aliases": ["usr_owner_test"]},
                    "CLAUDE": {"ring": 1, "aliases": ["agt_claude", "claude"]},
                    "OAUTH_NKC_AGY_HEADLESS_1": {"ring": 1},
                    "CLAUDE_HOOK": {"ring": 4, "aliases": ["agt_claude_hook", "claude_hook"]},
                    "SANS_RING": {"aliases": ["no_ring"]},
                    "RING_INVALIDE": {"ring": "quatre"},
                    "RING_BOOL": {"ring": True},
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mg, "JOURNAL_ARENE", journal)
    monkeypatch.setattr(fv, "_STORE", registre)
    return journal, registre


def test_ring_1_avec_import_os_non_applicable_ring(env_arene):
    """(a) Provenance ring 1 (cle, alias, OAuth) et ring 0 + `import os` -> NON_APPLICABLE_RING, jamais REFUS_AST."""
    journal, _ = env_arene
    for agent in ("CLAUDE", "agt_claude", "OAUTH_NKC_AGY_HEADLESS_1", "OWNER_TEST"):
        obs = mg._avis_arene([("app/exemple.py", CODE_AVEC_OS)], {"agent": agent, "sha": "abc123"})
        assert obs["fichiers"][0]["verdict"] == "NON_APPLICABLE_RING", (agent, obs)
        assert obs["fichiers"][0]["verdict"] != "REFUS_AST"
    lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines()]
    assert len(lignes) == 4
    assert all(l["mode"] == "observation" and l["fichiers"][0]["verdict"] == "NON_APPLICABLE_RING" for l in lignes)


def test_ring_4_avec_import_os_refus_ast(env_arene):
    """(b) Provenance ring 4 (cle ou alias) + `import os` -> REFUS_AST ; code sain -> NON_PROMOUVABLE."""
    for agent in ("CLAUDE_HOOK", "claude_hook"):
        obs = mg._avis_arene([("app/exemple.py", CODE_AVEC_OS)], {"agent": agent, "sha": "def456"})
        assert obs["fichiers"][0]["verdict"] == "REFUS_AST", (agent, obs)
        assert "os" in obs["fichiers"][0]["motif"]

    obs_sain = mg._avis_arene([("app/sain.py", CODE_SAIN)], {"agent": "CLAUDE_HOOK"})
    assert obs_sain["fichiers"][0]["verdict"] == "NON_PROMOUVABLE", obs_sain


@pytest.mark.parametrize(
    "provenance",
    [
        {},
        {"branch": "wip/claude"},
        {"agent": None},
        {"agent": ""},
        {"agent": "?"},
        {"agent": "AGENT_INCONNU_XYZ"},
        {"agent": "SANS_RING"},
        {"agent": "RING_INVALIDE"},
        {"agent": "RING_BOOL"},
    ],
)
def test_ring_illisible_strict_refus_ast(env_arene, provenance):
    """(c) Ring illisible (agent absent, inconnu, ou champ ring invalide) -> scan Ring 4 strict -> REFUS_AST."""
    obs = mg._avis_arene([("app/exemple.py", CODE_AVEC_OS)], provenance)
    assert obs["fichiers"][0]["verdict"] == "REFUS_AST", (provenance, obs)


def test_registre_absent_ou_corrompu_strict_refus_ast(env_arene, tmp_path: Path, monkeypatch):
    """(c bis) Registre illisible (absent ou JSON corrompu) meme pour CLAUDE -> pas de repli seed -> REFUS_AST."""
    monkeypatch.setattr(fv, "_STORE", tmp_path / "registre_absent.json")
    obs_absent = mg._avis_arene([("app/exemple.py", CODE_AVEC_OS)], {"agent": "CLAUDE"})
    assert obs_absent["fichiers"][0]["verdict"] == "REFUS_AST", obs_absent

    corrompu = tmp_path / "corrompu.json"
    corrompu.write_text("{json invalide", encoding="utf-8")
    monkeypatch.setattr(fv, "_STORE", corrompu)
    obs_corrompu = mg._avis_arene([("app/exemple.py", CODE_AVEC_OS)], {"agent": "CLAUDE"})
    assert obs_corrompu["fichiers"][0]["verdict"] == "REFUS_AST", obs_corrompu


@pytest.mark.parametrize("chemin", ["tools/forge_outil.py", "tests/nr/test_faux_nr.py"])
def test_tools_et_tests_ring_4_refus_ast_anti_contournement(env_arene, chemin):
    """(d) Aucune exemption par chemin : un fichier sous tools/ ou tests/ de provenance ring 4 reste REFUS_AST."""
    obs = mg._avis_arene([(chemin, CODE_AVEC_OS)], {"agent": "CLAUDE_HOOK"})
    assert obs["fichiers"][0]["verdict"] == "REFUS_AST", (chemin, obs)


def test_ring_declare_dans_provenance_ne_contourne_pas_registre(env_arene):
    """Anti-spoofing : un champ `ring: 1` passe dans provenance ne prime jamais sur le registre (ring 4)."""
    obs = mg._avis_arene([("tools/script.py", CODE_AVEC_OS)], {"agent": "CLAUDE_HOOK", "ring": 1})
    assert obs["fichiers"][0]["verdict"] == "REFUS_AST", obs
