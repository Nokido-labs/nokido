"""NR — la page /graph/ montre l'erreur de l'API, statut HTTP compris.

Campagne UI du 23/11 : node2vec faisait tomber le service ; la page affichait
« Internal Server Error » sans statut, puis la 503 du relais (« eteint ») sans
son detail, et `refreshStats` avalait tout (`catch(e) {}`). Une page qui se tait
sur une panne se lit comme une page saine.
"""
from __future__ import annotations

import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "app" / "forge_graph_explorer.py").read_text(
    encoding="utf-8")


def _corps_api() -> str:
    debut = SRC.index("async function api(")
    return SRC[debut:SRC.index("async function fetchBlob(", debut)]


def test_api_porte_le_statut_http_dans_le_message():
    corps = _corps_api()
    assert "r.status" in corps.replace("r.statusText", ""), (
        "api() doit inclure le code HTTP (r.status) dans le message d'erreur")


def test_api_lit_aussi_le_detail_du_relais():
    # La 503 du relais web hub rend {"status": "eteint", "service": ..., "detail": ...}
    corps = _corps_api()
    assert "e.status" in corps or "e.service" in corps, (
        "api() doit lire le corps du relais (status/service), pas seulement detail")


def test_aucun_catch_vide_hors_parse_json():
    vides = [m.start() for m in re.finditer(r"catch\s*\(\s*e\s*\)\s*\{\s*\}", SRC)]
    assert not vides, f"catch(e) {{}} vide : erreur avalee (offsets {vides})"
