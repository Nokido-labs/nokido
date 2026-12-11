"""NR 21/11 (anti-embolie event_loop) : `handle_read_function_body` ne doit pas bloquer la boucle du hub."""
import ast
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "app", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_mcp_registry as fmr  # noqa: E402

_APPELS = []
_REAL_AST_PARSE = ast.parse


def _ast_parse_lent(*args, **kwargs):
    _APPELS.append(time.monotonic())
    time.sleep(0.5)
    return _REAL_AST_PARSE(*args, **kwargs)


def test_read_function_body_ne_bloque_pas_la_boucle(monkeypatch, tmp_path):
    cible = tmp_path / "dummy.py"
    cible.write_text("def hello():\n    return 42\n", encoding="utf-8")

    monkeypatch.setattr(ast, "parse", _ast_parse_lent)
    monkeypatch.setattr(fmr, "_hors_portee", lambda agent, path: None)

    reg = fmr.ToolRegistry(root_dir=tmp_path)

    async def scenario():
        battements = []

        async def battement():
            for _ in range(16):
                await asyncio.sleep(0.05)
                battements.append(time.monotonic())

        tache = asyncio.create_task(battement())
        await asyncio.sleep(0.15)
        res = await reg.handle_read_function_body(
            {"file_path": str(cible), "function_name": "hello"},
            agent="test",
            ring=1,
        )
        await tache
        return res, max(b - a for a, b in zip(battements, battements[1:]))

    _APPELS.clear()
    res, pire = asyncio.run(scenario())
    attendu = f"### {cible} — hello (L1–L2)\n```python\ndef hello():\n    return 42\n```"
    assert _APPELS, "ast.parse n'a pas ete atteint"
    assert res == attendu
    assert pire < 0.3, "handle_read_function_body a bloque la boucle %.2f s" % pire
