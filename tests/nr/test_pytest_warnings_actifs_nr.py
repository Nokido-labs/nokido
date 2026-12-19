"""NR -- pytest garde son plugin `warnings` (audit packaging, 2026-12-18).

`-p no:warnings` dans addopts desenregistrait le plugin : 115 warnings masques et les marqueurs
`filterwarnings` de 6 NR INERTES. Mesure avant retrait (job_3c32ba46f047) : memes 4 echecs avec et sans
plugin (anterieurs, sans lien), 0 echec nouveau ; seuls les warnings apparaissent.
"""
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def test_le_plugin_warnings_n_est_pas_desactive():
    addopts = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]["addopts"]
    assert "no:warnings" not in addopts.replace(" ", ""), f"plugin warnings desactive : {addopts!r}"
