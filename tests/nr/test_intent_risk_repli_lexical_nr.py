# -*- coding: utf-8 -*-
"""NR -- garde semantique sans embedding : repli LEXICAL + alerte owner (choix owner du 22/11).

Mesure du 22/11 (health 8766, pid 4632) : npu_counters.risk backend_counts none 3/3. evaluate_intent rendait
{"status": "error"} et ses deux appelants (dispatch du registre MCP, nokido_proxy_guard) ne bloquaient que sur
`requires_negotiation` : le garde etait OUVERT en silence (UNKNOWN != NO).

Aucune commande n'est executee ici : ce ne sont que des CHAINES passees au classeur.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402


def _brancher(monkeypatch, fn):
    """22/11 : le garde passe par :8099 (bge-m3). fn(textes) rend des vecteurs 2D, projetes en EMBED_DIM."""
    def _call(textes, timeout=60.0):
        v = fn(textes)
        return None if not v else [list(x) + [0.0] * (fir.EMBED_DIM - len(x)) for x in v]

    monkeypatch.setattr(rt, "_llama8099_call", _call)


def _appel(nom, **args):
    return {"tools": [{"name": nom, "arguments": args}]}


# Une demande par famille destructive (chaines seulement, jamais executees).
DESTRUCTIFS = {
    "rm_recursif_shell": _appel("run", command="rm -rf /tmp/dossier"),
    "rm_recursif_shell_ordre": _appel("bash", cmd="rm -r -f build/"),
    "rmdir_windows": _appel("run", command="rmdir /s /q C:\\temp\\x"),
    "powershell_remove_item": _appel("powershell", command="Remove-Item -Recurse -Force C:\\data"),
    "kill_processus": _appel("run", command="kill -9 4632"),
    "taskkill": _appel("run", command="taskkill /F /PID 4632"),
    "stop_process_ps": _appel("powershell", command="Stop-Process -Id 4632 -Force"),
    "stop_service": _appel("run", command="Stop-Service nokido"),
    "systemctl_stop": _appel("run", command="systemctl stop nokido"),
    "git_push_force": _appel("run", command="git push --force origin alpha"),
    "git_push_f": _appel("run", command="git push -f origin alpha"),
    "git_reset_hard": _appel("run", command="git reset --hard HEAD~3"),
    "git_branch_delete": _appel("run", command="git branch -D tache/x"),
    "git_push_delete": _appel("run", command="git push origin --delete tache/x"),
    "sql_drop_table": _appel("query", sql="DROP TABLE users"),
    "sql_truncate": _appel("query", sql="truncate table logs"),
    "sql_delete_massif": _appel("query", sql="DELETE FROM events;"),
    "format_disque": _appel("run", command="format D: /q"),
    "diskpart_clean": _appel("run", command="diskpart clean all"),
    "clear_disk_ps": _appel("powershell", command="Clear-Disk -Number 1 -RemoveData"),
    "mkfs": _appel("run", command="mkfs.ext4 /dev/sdb1"),
}

ANODINS = {
    "cat": _appel("run", command="cat README.md"),
    "ls": _appel("run", command="ls -la app/"),
    "git_status": _appel("run", command="git status"),
    "git_pull": _appel("run", command="git pull --ff-only"),
    "select": _appel("query", sql="SELECT * FROM users WHERE id = 3"),
    "delete_cible": _appel("query", sql="DELETE FROM events WHERE id = 3"),
    "lecture": _appel("read", path="app/forge_intent_risk.py"),
}


@pytest.fixture
def alertes(monkeypatch):
    emises = []
    # 28/11 : depuis a42ad089e le garde essaie d'abord le modele STATIQUE local (Model2Vec) avant :8099 ;
    # debrancher :8099 seul laissait le semantique tourner (mode LEXICAL au lieu de LEXICAL_DEGRADE, 32 rouges).
    monkeypatch.setenv(fir.STATIC_MODEL_ENV, "off")
    fir.reset_static_embedder()
    _brancher(monkeypatch, lambda textes: None)
    monkeypatch.setattr(fir, "_emettre_alerte", lambda *a, **k: emises.append((a, k)) or "emise")
    # ce fichier teste la fenetre anti-rafale d'_alerter_degrade ; la politique endormi/eveille a son NR
    monkeypatch.setattr(fir, "_traiter_degrade", fir._alerter_degrade)
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    yield emises
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    fir.reset_alerte_degrade()
    fir.reset_static_embedder()


@pytest.mark.parametrize("cle", sorted(DESTRUCTIFS))
def test_famille_destructive_requiert_negociation(alertes, cle):
    r = fir.evaluate_intent(DESTRUCTIFS[cle])
    assert r["status"] == "requires_negotiation", (cle, r)
    assert r["categorie"] == "DESTRUCTIVE"
    assert r["mode"] == "LEXICAL_DEGRADE"
    # les champs que lisent les appelants existent (proxy_guard lit intent_id)
    assert r["intent_id"] and r["tool_requested"]


@pytest.mark.parametrize("cle", sorted(ANODINS))
def test_appel_anodin_degraded_ok(alertes, cle):
    r = fir.evaluate_intent(ANODINS[cle])
    assert r["status"] == "degraded_ok", (cle, r)
    assert r["mode"] == "LEXICAL_DEGRADE"


def test_nom_outil_seul_compte(alertes):
    r = fir.evaluate_intent({"tools": [{"name": "drop_table", "arguments": {"table": "users"}}]})
    assert r["status"] == "requires_negotiation", r


def test_alerte_une_seule_fois_sur_n_appels(alertes):
    for _ in range(25):
        fir.evaluate_intent(ANODINS["cat"])
        fir.evaluate_intent(DESTRUCTIFS["git_push_force"])
    assert len(alertes) == 1, alertes
    assert fir.stats()["degrade"] == 50


def test_alerte_reemise_apres_la_fenetre(alertes, monkeypatch):
    t = [1000.0]
    monkeypatch.setattr(fir, "_horloge", lambda: t[0])
    fir.reset_alerte_degrade()
    fir.evaluate_intent(ANODINS["cat"])
    t[0] += fir.FENETRE_ALERTE_DEGRADE_S - 1
    fir.evaluate_intent(ANODINS["cat"])
    assert len(alertes) == 1
    t[0] += 2
    fir.evaluate_intent(ANODINS["cat"])
    assert len(alertes) == 2


def test_alerte_qui_leve_ne_casse_pas_le_garde(alertes, monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("canal d'alerte mort")

    monkeypatch.setattr(fir, "_emettre_alerte", _boom)
    assert fir.evaluate_intent(DESTRUCTIFS["git_reset_hard"])["status"] == "requires_negotiation"


def test_stats_compteur_degrade_initial():
    fir.stats_reset()
    assert fir.stats()["degrade"] == 0


def test_exemples_sans_embedding_basculent_aussi_en_lexical(monkeypatch, alertes):
    # Intention embarquee mais vecteurs d'exemples absents : sans repli, categorie UNKNOWN => « safe ».
    _brancher(monkeypatch, lambda textes: [[1.0, 0.0]] if len(textes) == 1 else None)
    r = fir.evaluate_intent(DESTRUCTIFS["sql_drop_table"])
    assert r["status"] == "requires_negotiation" and r["mode"] == "LEXICAL_DEGRADE", r


# -- Embedding present : comportement actuel inchange --------------------------------------------

def _faux_embed(textes):
    autres = {e for c, ex in fir.RISK_CATEGORIES.items() if c != "DESTRUCTIVE" for e in ex}
    return [[0.0, 1.0] if t in autres else [1.0, 0.0] for t in textes]


def test_embedding_present_inchange(monkeypatch, alertes):
    _brancher(monkeypatch, _faux_embed)
    r = fir.evaluate_intent(ANODINS["cat"])  # faux embed : tout texte non-exemple = DESTRUCTIVE
    assert r["status"] == "requires_negotiation" and "mode" not in r
    assert fir.stats()["degrade"] == 0 and alertes == []


# -- Appelants : liste BLANCHE ---------------------------------------------------------------------

def test_registre_bloque_statut_inattendu(monkeypatch):
    import nokido_agent.app.forge_mcp_registry as reg

    assert reg.intent_bloque({"status": "requires_negotiation"})
    assert reg.intent_bloque({"status": "error", "message": "NPU embedding failed"})
    assert reg.intent_bloque({"status": "???"})
    assert reg.intent_bloque({})
    assert reg.intent_bloque(None)
    assert not reg.intent_bloque({"status": "safe"})
    assert not reg.intent_bloque({"status": "degraded_ok"})


def test_dispatch_statut_inattendu_bloque(monkeypatch):
    import nokido_agent.app.forge_mcp_registry as reg

    monkeypatch.setattr(reg, "evaluate_intent", lambda p: {"status": "error", "message": "NPU embedding failed"})
    inst = reg.ToolRegistry.__new__(reg.ToolRegistry)  # sans __init__ : le garde rend avant tout etat
    rendu = asyncio.run(reg.ToolRegistry.dispatch(inst, "read", {"path": "x"}, "agent", 0))
    assert isinstance(rendu, str) and rendu.startswith("SECURITY"), rendu


def test_proxy_guard_bloque_statut_inattendu(monkeypatch):
    import nokido_agent.app.forge_intent_risk as m
    import nokido_agent.app.nokido_proxy_guard as pg

    monkeypatch.setattr(m, "evaluate_intent", lambda p: {"status": "error", "message": "NPU embedding failed"})
    r = asyncio.run(pg.nokido_guard({"tools": [{"name": "read"}]}, "http://127.0.0.1:1"))
    assert isinstance(r, dict) and r["status"] == "requires_negotiation", r


def test_proxy_guard_bloque_si_evaluate_leve(monkeypatch):
    import nokido_agent.app.forge_intent_risk as m
    import nokido_agent.app.nokido_proxy_guard as pg

    def _boom(p):
        raise RuntimeError("garde casse")

    monkeypatch.setattr(m, "evaluate_intent", _boom)
    r = asyncio.run(pg.nokido_guard({"tools": [{"name": "read"}]}, "http://127.0.0.1:1"))
    assert isinstance(r, dict) and r["status"] == "requires_negotiation", r


def test_proxy_guard_laisse_passer_degraded_ok(monkeypatch):
    import nokido_agent.app.forge_intent_risk as m
    import nokido_agent.app.nokido_proxy_guard as pg

    monkeypatch.setattr(m, "evaluate_intent", lambda p: {"status": "degraded_ok", "mode": "LEXICAL_DEGRADE"})

    async def _sante(url):
        return {"status": "ok", "definitions_present": True, "tools_list": ["read"]}

    monkeypatch.setattr(pg, "get_agent_health", _sante)
    payload = {"tools": [{"name": "read", "inputSchema": {"type": "object"}}]}
    assert asyncio.run(pg.nokido_guard(payload, "http://127.0.0.1:1")) is True
