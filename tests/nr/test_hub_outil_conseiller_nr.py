"""NR 26/11 : l'outil hub `conseiller` est EXPOSE (schema tools/list, ring 3 comme `ask`) et son handler passe
l'IDENTITE de l'appelant a forge_task_executor.conseil_en_cours (la capsule ne vient jamais de l'executeur)."""
import ast
import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))
REG = ROOT / "app" / "forge_mcp_registry.py"
pytestmark = pytest.mark.timeout(60)


def verifier_source(src: str) -> list[str]:
    """Defauts d'exposition de `conseiller` dans le SOURCE du registre (vide = expose)."""
    arbre = ast.parse(src)
    defauts = []
    schemas = [d for d in ast.walk(arbre) if isinstance(d, ast.Dict)
               and any(isinstance(k, ast.Constant) and k.value == "name" for k in d.keys)
               and any(isinstance(v, ast.Constant) and v.value == "conseiller" for v in d.values)]
    if not schemas:
        defauts.append("schema conseiller absent")
    elif '"question"' not in ast.unparse(schemas[0]) and "'question'" not in ast.unparse(schemas[0]):
        defauts.append("schema sans question")
    rings = [d for d in ast.walk(arbre) if isinstance(d, ast.Dict)
             and any(isinstance(k, ast.Constant) and k.value == "ask" for k in d.keys)
             and any(isinstance(k, ast.Constant) and k.value == "conseiller" for k in d.keys)]
    if not rings:
        defauts.append("ring conseiller absent")
    if not [f for f in ast.walk(arbre) if isinstance(f, ast.AsyncFunctionDef) and f.name == "handle_conseiller"
            and "conseil_en_cours" in ast.unparse(f)]:
        defauts.append("handle_conseiller absent ou ne passe pas par conseil_en_cours")
    return defauts


def test_conseiller_expose_dans_le_source():
    assert verifier_source(REG.read_text(encoding="utf-8")) == []


def test_handler_passe_l_identite_de_l_appelant(monkeypatch):
    import forge_task_executor as TE
    vus = []
    monkeypatch.setattr(TE, "conseil_en_cours",
                        lambda agent, q, t, c: vus.append((agent, q, t, c)) or {"ok": True, "avis": "x"})
    import forge_mcp_registry as R
    cls = next(o for o in vars(R).values() if isinstance(o, type) and hasattr(o, "handle_conseiller"))
    sortie = asyncio.run(cls.handle_conseiller(None, {"question": "bloque", "task_id": "job_9"}, "AGY_Z", 3))
    assert json.loads(sortie)["ok"] is True
    assert vus == [("AGY_Z", "bloque", "job_9", "")]
