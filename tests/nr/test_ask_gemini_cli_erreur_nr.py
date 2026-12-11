# -*- coding: utf-8 -*-
"""NR 21/11 -- une erreur du CLI AGY (provider `gemini_cli`) n'est plus un FAUX VERT.

Mesure : `ask provider=gemini_cli` depuis le hub a rendu
`{"ok": true, "text": "{\"status\":\"ERROR\",\"error\":\"authentication failed or timed out\",\"finished_reason\":\"error\"}"}`
apres 65 s. Un echec du CLI etait donc compte comme une reponse par tout consommateur (debats, sondes de panel) :
REQUESTED n'est pas ACHIEVED, un signal n'est pas une preuve.

Contrat : sortie JSON avec `status` = ERROR (ou `finished_reason` = error) -> `ok: false` + message du CLI ;
vraie reponse JSON (status SUCCESS) -> `ok: true` + texte, inchangee ; sortie non-JSON -> comportement d'avant.
Aucun agy lance, aucun reseau : la sortie du CLI est simulee.
"""
import asyncio
import importlib
import json
import subprocess
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

P = importlib.import_module("nokido_agent.app.forge_agent_proxy")

# Sorties REELLES documentees par `agy --print --output-format json` (cf. tools/forge_task_executor.lire_sortie_agy).
ERREUR = json.dumps({"status": "ERROR", "error": "authentication failed or timed out",
                     "finished_reason": "error", "duration_seconds": 65.2})
SUCCES = json.dumps({"status": "SUCCESS", "response": "voici la reponse", "duration_seconds": 3.1})
BRUT = "voici une reponse brute, sans enveloppe JSON"


class _LM:
    """Verrou de workdir en memoire : le vrai ecrit un fichier hors du bac de test."""

    async def lock(self, cle, owner, timeout=0):
        return "jeton"

    async def release(self, jeton):
        return None


def _faux_run(sortie):
    def _run(*a, **k):
        return types.SimpleNamespace(stdout=sortie, stderr="", returncode=0)
    return _run


def _cli(monkeypatch, sortie):
    """Le VRAI GeminiCLI, mais le sous-processus agy rend la sortie simulee (hermetique)."""
    monkeypatch.setattr(P.GeminiCLI, "_demander_relais",
                        staticmethod(lambda message, system_prompt: None))
    monkeypatch.setattr(P.GeminiCLI, "is_available", lambda self: True)
    monkeypatch.setattr(subprocess, "run", _faux_run(sortie))

    verrou = types.ModuleType("nokido_agent.app.forge_lock_manager")
    verrou.cle_workdir_agy = lambda wd: "agy:workdir"
    verrou.get_lock_manager = lambda: _LM()
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_lock_manager", verrou)

    # Mutex OAuth : hors sujet ici, et sa base vit hors du bac de test.
    mutex = types.ModuleType("nokido_agent.app.forge_oauth_mutex")
    mutex.OAUTH_CLIS = set()
    mutex.oauth_mutex = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_oauth_mutex", mutex)

    # Effets de bord de l'appel (compteurs, bus) : hors contrat, et leurs bases vivent hors du bac.
    monkeypatch.setattr(P, "_record_provider_call", lambda *a, **k: None)
    monkeypatch.setattr(P, "_emit", lambda *a, **k: None)
    return P.GeminiCLI()


def _ask(monkeypatch, sortie):
    cli = _cli(monkeypatch, sortie)
    monkeypatch.setattr(P, "get_provider", lambda nom: cli if nom == "gemini_cli" else None)
    return asyncio.run(P.ask("gemini_cli", "ping", rag_context=False, raw=True, _bascule=False))


def test_erreur_json_du_cli_rend_ok_false(monkeypatch):
    """Le defaut mesure : `ok: true` sur `{"status":"ERROR",...}`. Il doit devenir `ok: false` + le message."""
    res = _ask(monkeypatch, ERREUR)
    assert res["ok"] is False, res
    assert res["text"] == "", res
    assert "authentication failed or timed out" in res["error"], res


def test_l_echec_du_cli_est_journalise_avec_son_message(monkeypatch):
    """Un echec qui n'ecrit rien fabrique un faux « 100 % sain » : le motif doit arriver au journal."""
    vus = []
    monkeypatch.setattr(P, "_journaliser_echec_fournisseur",
                        lambda *a, **k: vus.append(a))
    res = _ask(monkeypatch, ERREUR)
    assert res["ok"] is False
    assert vus and "authentication failed or timed out" in str(vus[0]), vus


def test_succes_json_reste_ok_true_avec_le_texte(monkeypatch):
    res = _ask(monkeypatch, SUCCES)
    assert res["ok"] is True, res
    assert res["text"] == "voici la reponse", res


def test_texte_brut_garde_le_comportement_actuel(monkeypatch):
    res = _ask(monkeypatch, BRUT)
    assert res["ok"] is True, res
    assert res["text"] == BRUT, res
