"""NR -- mypy cible la version Python MINIMALE du paquet (audit packaging, 2026-12-18).

Mesure : `[tool.mypy] python_version = "3.14"` dans pyproject.toml ET app/pyproject.toml, alors que
`requires-python` annonce 3.12 : du code n'acceptant que 3.13+ passait la verification et cassait a
l'installation sur 3.12. Consommateur mesure : `make lint` (Makefile l.38) ; aucune gate CI.
"""
import re
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _minimale() -> str:
    rp = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))["project"]["requires-python"]
    m = re.search(r">=\s*(\d+\.\d+)", rp)
    assert m, f"requires-python illisible : {rp!r}"
    return m.group(1)


def test_la_version_minimale_est_lue():
    assert _minimale() == "3.12"


def test_chaque_config_mypy_cible_la_version_minimale():
    attendu = _minimale()
    for f in ("pyproject.toml", "app/pyproject.toml"):
        cfg = tomllib.loads((RACINE / f).read_text(encoding="utf-8")).get("tool", {}).get("mypy")
        assert cfg is not None, f"{f} : plus de [tool.mypy] -- mettre a jour ce test"
        assert cfg.get("python_version") == attendu, f"{f} : mypy cible {cfg.get('python_version')}, paquet >= {attendu}"
