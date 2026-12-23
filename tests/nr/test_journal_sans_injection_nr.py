# -*- coding: utf-8 -*-
"""NR cliquet : les valeurs venues du client ne partent plus brutes dans un appel de journal.

CodeQL public py/log-injection (19/12, 15 alertes) : une cle de service, un nom de module, un nom d'outil, un modele
ou un evenement ACP/A2A fournis par l'appelant etaient journalises tels quels ; un retour de ligne y forgeait une
fausse ligne de journal. Chaque site neutralise \\r et \\n. provider_views (`libelle`, constante de l'appelant) est un
faux positif documente dans docs/ci/TRIAGE_CODEQL_PUBLIC_2026-12-19.md.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SURVEILLES = {
    "app/web_hub/services_views.py": {"cle"},
    "app/web_hub/launcher.py": {"mod"},
    "app/web_hub/acp_views.py": {"path"},
    "app/nokido_proxy_guard.py": {"tool_name"},
    "tools/nokido_mcp_proxy.py": {"payload.model"},
    "tools/forge_acp_server.py": {"evenement", "detail"},
    "tools/forge_a2a_server.py": {"evenement", "detail"},
}
JOURNAUX = {"log", "logger", "_lg", "lg", "logging", "_log", "LOG"}
NIVEAUX = {"debug", "info", "warning", "error", "exception", "critical"}


def _brut(n: ast.AST, noms: set[str]) -> bool:
    if isinstance(n, ast.JoinedStr):
        return any(isinstance(v, ast.FormattedValue) and _brut(v.value, noms) for v in n.values)
    try:
        return ast.unparse(n) in noms
    except Exception:  # noqa: BLE001
        return False


def _fautes(src: str, noms: set[str]) -> list[int]:
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in NIVEAUX \
                and isinstance(n.func.value, ast.Name) and n.func.value.id in JOURNAUX \
                and any(_brut(a, noms) for a in n.args):
            out.append(n.lineno)
    return out


def test_detecteur():
    assert _fautes('log.info("x %s", cle)\n', {"cle"})
    assert _fautes('logger.error(f"x {tool_name}")\n', {"tool_name"})
    assert not _fautes('log.info("x %s", str(cle).replace("\\r", "").replace("\\n", ""))\n', {"cle"})


def test_aucune_valeur_client_brute_au_journal():
    fautes = []
    for f, noms in SURVEILLES.items():
        fautes += ["%s:%d" % (f, n) for n in _fautes((ROOT / f).read_text(encoding="utf-8"), noms)]
    assert fautes == [], fautes
