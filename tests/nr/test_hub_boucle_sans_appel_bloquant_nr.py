import asyncio, re, time
from pathlib import Path
from nokido_agent.app import forge_mcp_registry as R

SRC = Path(R.__file__).read_text(encoding="utf-8")


def test_lifecycle_hors_boucle(monkeypatch):
    monkeypatch.setattr(R, "handle_manage_forge_lifecycle",
                        lambda **k: (time.sleep(1), {"ok": True})[1])
    reg = R.ToolRegistry.__new__(R.ToolRegistry)
    lags = []

    async def main():
        async def tic():
            for _ in range(8):
                t = time.monotonic()
                await asyncio.sleep(0.1)
                lags.append(time.monotonic() - t - 0.1)
        t = asyncio.create_task(tic())
        await R.ToolRegistry.handle_manage_forge_lifecycle(
            reg, {"organ_name": "x", "action": "STATUS"}, "a", 1)
        await t
    asyncio.run(main())
    assert max(lags) < 0.2


def test_governed_edit_capacites_hors_boucle():
    assert re.search(r"to_thread\(\s*capacites_touchees", SRC)
