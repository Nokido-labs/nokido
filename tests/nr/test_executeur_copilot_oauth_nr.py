# -*- coding: utf-8 -*-
"""NR — Executeur Copilot CLI OAuth (famille copilot, outils brides, ring 1)."""
from __future__ import annotations

import ast

import pytest
import contextlib
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as fte


def test_identite_copilot_headless_oauth_ring1():
    cfg = json.loads((ROOT / "config" / "agent_identities.json").read_text(encoding="utf-8"))
    entry = cfg["agents"]["COPILOT_HEADLESS_OAUTH"]
    assert entry["ring"] == 1
    assert entry["kind"] == "daemon"
    # Connexion OAuth DU CLI : aucun jeton du coffre, donc jamais de token_env (lecture du coffre interdite)
    assert "token_env" not in entry


def test_agents_executables_et_dispatch_copilot():
    assert fte.COPILOT_HEADLESS_OAUTH_AGENT == "COPILOT_HEADLESS_OAUTH"
    assert fte.agents_executables()["COPILOT_HEADLESS_OAUTH"] == "copilot"
    assert fte._delegation_pour("COPILOT_HEADLESS_OAUTH") is fte._delegate_to_copilot
    assert fte._capacite_pour("COPILOT_HEADLESS_OAUTH") is fte._peut_lancer_copilot


@pytest.fixture(autouse=True)
def _consignes_copilot_isolees(tmp_path, monkeypatch):
    """17/12 : sous un compte de bac, %LOCALAPPDATA% vaut C:/Users/Default/AppData/Local (refuse) -- les consignes
    du test vont dans tmp_path, jamais dans le dossier reel de l'executeur (job_64985b6826a8 : 3 echecs d'environnement)."""
    monkeypatch.setattr(fte, "DOSSIER_CONSIGNES_COPILOT", tmp_path / "consignes_copilot")


def test_job_copilot_args_brides(tmp_path):
    job = fte._job_copilot("task_123", "fais un test", tmp_path)
    assert job["agent"] == "copilot"
    assert job["cwd"] == str(tmp_path)          # acces fichiers de Copilot borne au repertoire courant
    args = job["args"]
    # -p EXIGE son texte (copilot --help 17/12) : le jeton suivant n'est jamais un drapeau
    i = args.index("-p")
    assert not args[i + 1].startswith("-")
    for requis in ("-s", "--no-ask-user", "--sandbox", "--disallow-temp-dir"):
        assert requis in args
    idx_fmt = args.index("--output-format")
    assert args[idx_fmt + 1] == "json"
    regles = [args[k + 1] for k, a in enumerate(args) if a == "--allow-tool"]
    refus = [args[k + 1] for k, a in enumerate(args) if a == "--deny-tool"]
    # deny l'emporte sur tout allow : un refus global du shell rendrait la liste blanche inoperante
    assert "shell" not in refus
    assert "shell(git push)" in refus
    assert "write" in regles
    shell = {r for r in regles if r.startswith("shell(")}
    assert shell and all(r[6:].split(":")[0] in fte._SHELL_AUTORISE_COPILOT for r in shell)
    for forbidden in ("--yolo", "--allow-all", "--allow-all-tools", "--allow-all-paths", "--allow-all-urls"):
        assert forbidden not in args


def test_job_copilot_argv_ampute_refuse(tmp_path):
    import pytest

    for ampute in (
        ["-p", "consigne", "--no-ask-user"],
        ["-p", "consigne", "-s"],
        ["-s", "--no-ask-user"],
        ["-p", "-s", "--no-ask-user"],
    ):
        with pytest.raises(ValueError, match="IDN-COP-003"):
            fte._valider_args_copilot(ampute)

    for interdit in fte._INTERDITS_COPILOT:
        with pytest.raises(ValueError, match="IDN-COP-003"):
            fte._valider_args_copilot(["-p", "consigne", "-s", "--no-ask-user", interdit])

    with patch.object(fte, "_args_copilot", return_value=["-p", "consigne", "--no-ask-user"]):
        with pytest.raises(ValueError, match="IDN-COP-003"):
            fte._job_copilot("task_123", "fais un test", tmp_path)


def test_cliquet_ast_aucun_drapeau_dangereux_copilot():
    src = (ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    cibles = {"_args_copilot", "_job_copilot", "_delegate_to_copilot"}
    interdits = {"--yolo", "--allow-all-tools", "--allow-all-paths", "--allow-all-urls"}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in cibles:
            for sub in ast.walk(node):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    for bad in interdits:
                        assert bad not in sub.value, f"{bad} trouve dans {node.name}"


def test_harness_mort_attend_sans_executer():
    task = {"id": "t_copilot_wait", "agent": "COPILOT_HEADLESS_OAUTH", "description": "Consigne test"}
    with (
        patch.object(fte, "_harness_vivant", return_value=(False, "harness arrete")),
        patch.object(fte, "_attendre_harness_dependance") as mock_wait,
        patch.object(fte, "_attendre_harness") as mock_run,
    ):
        fte._delegate_to_copilot(task, "tok")
    mock_wait.assert_called_once_with(task, "tok", "harness arrete", "copilot -p")
    mock_run.assert_not_called()


def test_sortie_429_echoue(tmp_path):
    task = {"id": "t_copilot_429", "agent": "COPILOT_HEADLESS_OAUTH", "description": "Consigne test"}
    wt = tmp_path / "wt"
    wt.mkdir()
    # ExitStack : plus de 20 gestionnaires dans un seul `with` depassent la limite statique de Python (le rendu
    # initial ne compilait pas : « too many statically nested blocks »).
    simples = {
        "_harness_vivant": (True, "ok"), "_preparer_consigne_executant": ("Consigne test", None),
        "_workdir_copilot": wt, "servir_documents_cites": ("Consigne test", {}),
        "_contexte_prive_refuse_avant_lancement": False, "_etat_git": "abc123", "_sales_avant_de": set(),
        "_conseil_plan": "", "_ignorer_si_remplacee": False, "_classer_aucun_effet": (False, "KO"),
        "_finaliser_effet": False, "_motif_reaffectation_apres": None,
        "_attendre_harness": {"ok": True, "output": "Error: 429 Too Many Requests"},
    }
    with contextlib.ExitStack() as pile:
        for nom, val in simples.items():
            pile.enter_context(patch.object(fte, nom, return_value=val))
        for nom in ("_harness_attente_oubli", "_consigner_manifeste_contexte", "_purger_marqueurs_harness",
                    "_consigner_verdict_auto", "_fin_de_voie"):
            pile.enter_context(patch.object(fte, nom))
        pile.enter_context(patch.object(fte, "precharger_corps_consigne", side_effect=lambda d, **kw: d))
        pile.enter_context(patch.object(fte, "_HARNESS_JOBS", tmp_path / "jobs"))
        pile.enter_context(patch.object(fte, "_battement_delegation",
                                        return_value=MagicMock(__enter__=lambda s: None, __exit__=lambda s, *a: None)))
        mock_commit = pile.enter_context(patch.object(fte, "_committer_pour_agent"))
        mock_juge = pile.enter_context(patch.object(fte, "_juger_livraison", return_value=(False, "KO", "ERR_INTERNAL")))
        mock_close = pile.enter_context(patch.object(fte, "_clore_delegation"))
        fte._delegate_to_copilot(task, "tok")
    # _panne_cli REEL : une sortie 429 annule le ok du harness AVANT le jugement, et rien n'est committe
    assert mock_juge.call_args[0][0] is False
    mock_commit.assert_not_called()
    mock_close.assert_called_once()
    assert mock_close.call_args[0][2] is False
