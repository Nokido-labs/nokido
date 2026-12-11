# tests/ — suites de tests

Suffixes : `_nr` = non-régression (comportement figé, golden datasets), `test_appui_*` = appui.

Marqueurs pytest (pyproject.toml) : unit, integration, nr, slow, security, asyncio,
filterwarnings. Suites hermétiques : `pytest -m unit`.

Ratchet PURE_TESTS : `tools/ci_local.py` + `docs/GIT_WORKFLOW.md` §2 (un test NR hors
PURE_TESTS ne protège aucune surface).

Durées mesurées : voir `tools/bench/` et les rapports `docs/rapports/`.