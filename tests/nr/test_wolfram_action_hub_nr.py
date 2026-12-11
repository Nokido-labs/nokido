"""NR Lot 1 — action hub `run action=wolfram` par le chemin reel (`ToolRegistry.dispatch` / `handle_run`).

Contrat (owner 30/11) :
  - `wolfram` declaree dans le catalogue du hub (`run.inputSchema.properties.action.enum`), visible pour ring <= 2 ;
  - egress uniquement via le levier gouverne `network=true` (absent ou false -> refus sans appel reseau) ;
  - question neutre sur faux transport -> `ok=True`, texte rendu ;
  - une erreur reseau ne contient JAMAIS `WOLFRAM_APP_ID` ;
  - ring > 2 refuse ;
  - identifiant metier, chemin, code ou sujet prive refuses AVANT egress (`ILLISIBLE_REFUS_LOCAL`, 0 appel reseau).
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import nokido_agent.app.forge_corrigibility as CORR  # noqa: E402
import nokido_agent.app.forge_mcp_registry as REG  # noqa: E402
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402
import tools.forge_task_executor as TE  # noqa: E402
import tools.forge_wolfram as W  # noqa: E402

pytestmark = pytest.mark.timeout(30)

APPID = "WOLF-SECRET-9876ZY"


class _PareFeu:
    def __init__(self, ok=True):
        self.ok = ok
        self.vu = []

    def pre_flight(self, task, **kw):
        self.vu.append(("pre", task, kw))
        return SimpleNamespace(ok=self.ok, reason="" if self.ok else "DLP", safe_task=task if self.ok else "")

    def post_flight(self, response, **kw):
        self.vu.append(("post", response))
        return SimpleNamespace(ok=True, reason="", response=response)


def _registry_isole(tmp_path: Path, monkeypatch) -> ToolRegistry:
    """Construit un ToolRegistry isole (sans DB live ni serveur embed :8099)."""
    monkeypatch.setattr(REG, "evaluate_intent", lambda payload: {"status": "safe"})
    monkeypatch.setattr(CORR, "corrigibility_gate", lambda *a, **k: (True, "ok_nr"))
    monkeypatch.setenv("LAFORGE_TOOLS_LIST_ROLESCOPE", "0")
    reg = ToolRegistry()
    reg.db_path = tmp_path / "vide_test.db"
    return reg


def _brancher_faux_wolfram(monkeypatch, ouvrir_fn, *, declencheur=None, pare_feu=None):
    monkeypatch.setattr(W, "_ouvrir_http", ouvrir_fn)
    monkeypatch.setattr(W, "_secret_coffre", lambda nom: APPID if nom == W.NOM_SECRET else None)
    monkeypatch.setattr(W, "_pare_feu_defaut", lambda: pare_feu or _PareFeu(ok=True))
    monkeypatch.setattr(TE, "_declencheur_sujet_prive", declencheur or (lambda texte: None))


def test_action_wolfram_declaree_au_catalogue_et_visible_ring_2(tmp_path, monkeypatch):
    reg = _registry_isole(tmp_path, monkeypatch)
    for ring in (0, 1, 2):
        outils = reg.get_tool_list(ring=ring, agent="AGY")
        run_tool = next((t for t in outils if t["name"] == "run"), None)
        assert run_tool is not None, f"outil `run` absent du catalogue pour ring={ring}"
        enum_actions = run_tool["inputSchema"]["properties"]["action"]["enum"]
        assert "wolfram" in enum_actions, f"`wolfram` absent de run.action.enum pour ring={ring}"


@pytest.mark.parametrize("ring", [0, 1, 2])
def test_chemin_reel_dispatch_ok_sur_question_neutre(tmp_path, monkeypatch, ring):
    reg = _registry_isole(tmp_path, monkeypatch)
    appels = []

    def faux_ouvrir(url, timeout):
        appels.append((url, timeout))
        return "Result:\n1/3"

    _brancher_faux_wolfram(monkeypatch, faux_ouvrir)

    brut = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": "integrate x^2 from 0 to 1", "network": True, "timeout": 15},
            agent="AGY",
            ring=ring,
        )
    )
    assert isinstance(brut, str), brut
    data = json.loads(brut)
    assert data["ok"] is True, data
    assert "1/3" in data["texte"]
    assert len(appels) == 1
    assert appels[0][1] == 15.0
    assert "llm-api" in appels[0][0]
    assert APPID not in brut


@pytest.mark.parametrize("ring", [3, 4])
def test_ring_superieur_a_2_refuse_sans_appel_reseau(tmp_path, monkeypatch, ring):
    reg = _registry_isole(tmp_path, monkeypatch)
    appels = []
    _brancher_faux_wolfram(monkeypatch, lambda u, timeout: appels.append(u) or "Result: 4")

    res = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": "2 + 2", "network": True},
            agent="EXTERN",
            ring=ring,
        )
    )
    assert not appels, "aucun appel reseau ne doit partir pour ring > 2"
    if isinstance(res, dict):
        assert res.get("error") == "forbidden"
    else:
        assert "SECURITY" in res or "forbidden" in res.lower()


@pytest.mark.parametrize("extra", [{}, {"network": False}, {"network": "false"}, {"network": "oui"}])
def test_egress_refuse_sans_levier_network_true(tmp_path, monkeypatch, extra):
    reg = _registry_isole(tmp_path, monkeypatch)
    appels = []
    _brancher_faux_wolfram(monkeypatch, lambda u, timeout: appels.append(u) or "Result: 4")

    brut = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": "2 + 2", **extra},
            agent="AGY",
            ring=2,
        )
    )
    data = json.loads(brut)
    assert data["ok"] is False
    assert not appels, "aucun appel reseau ne doit partir sans network=true"
    assert "network" in data["raison"].lower()


def test_erreur_transport_ne_fuit_jamais_appid(tmp_path, monkeypatch):
    reg = _registry_isole(tmp_path, monkeypatch)

    def faux_ouvrir_erreur(url, timeout):
        raise OSError(f"HTTP 502 upstream failure on {url}")

    _brancher_faux_wolfram(monkeypatch, faux_ouvrir_erreur)

    brut = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": "limit sin(x)/x as x -> 0", "network": True},
            agent="CLAUDE",
            ring=1,
        )
    )
    data = json.loads(brut)
    assert data["ok"] is False
    assert APPID not in brut
    assert APPID not in data["raison"]
    assert "[CAVIARDE]" in data["raison"]


@pytest.mark.parametrize(
    "requete_interdite",
    [
        "forge_bench_takehome + 1",
        "hash_kernel_cycles * 2",
        "%USERPROFILE%/secret.py",
        "paradigm 861",
        "import os; os.system('whoami')",
        "nokido_agent.app.forge_ssot",
    ],
)
def test_identifiant_metier_ou_code_refuse_avant_egress(tmp_path, monkeypatch, requete_interdite):
    reg = _registry_isole(tmp_path, monkeypatch)
    appels = []
    _brancher_faux_wolfram(monkeypatch, lambda u, timeout: appels.append(u) or "Result: 0")

    brut = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": requete_interdite, "network": True},
            agent="AGY",
            ring=2,
        )
    )
    data = json.loads(brut)
    assert data["ok"] is False
    assert data["verdict"] == "ILLISIBLE_REFUS_LOCAL"
    assert not appels, f"egress declenche sur requete interdite : {requete_interdite!r}"


def test_sujet_prive_refuse_avant_egress(tmp_path, monkeypatch):
    reg = _registry_isole(tmp_path, monkeypatch)
    appels = []
    _brancher_faux_wolfram(
        monkeypatch,
        lambda u, timeout: appels.append(u) or "Result: 4",
        declencheur=lambda texte: "mot #1 de sujets_prives",
    )

    brut = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": "2 + 2", "network": True},
            agent="AGY",
            ring=2,
        )
    )
    data = json.loads(brut)
    assert data["ok"] is False
    assert data["verdict"] == "ILLISIBLE_REFUS_LOCAL"
    assert not appels


def test_metadonnees_pont_oauth_tolerees_et_cle_inconnue_refusee(tmp_path, monkeypatch):
    reg = _registry_isole(tmp_path, monkeypatch)
    appels = []
    _brancher_faux_wolfram(monkeypatch, lambda u, timeout: appels.append(u) or "Result: 4")

    ok_brut = asyncio.run(
        reg.dispatch(
            "run",
            {
                "action": "wolfram",
                "question": "2 + 2",
                "network": "true",
                "_br_agent": "OAUTH_AGY",
                "_br_ts": 1234.5,
            },
            agent="AGY",
            ring=2,
        )
    )
    assert json.loads(ok_brut)["ok"] is True
    assert len(appels) == 1

    ko_brut = asyncio.run(
        reg.dispatch(
            "run",
            {"action": "wolfram", "question": "2 + 2", "network": True, "commande": "calc.exe"},
            agent="AGY",
            ring=2,
        )
    )
    ko = json.loads(ko_brut)
    assert ko["ok"] is False
    assert "hors liste blanche" in ko["raison"]
    assert len(appels) == 1
