"""NR : la sonde d'interface ne concatene plus deux URL (URL absolue non prefixee)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_ui_campaign as campaign  # noqa: E402


def test_url_de_chemin_relatif():
    url = campaign.url_de("/ui#dashboard")
    assert url == campaign.BASE + "/ui#dashboard"


def test_url_de_url_absolue_http_non_prefixee():
    cible = "http://127.0.0.1:7500/ui#dashboard"
    url = campaign.url_de(cible)
    assert url == cible
    assert "http://" not in url[len("http://"):]


def test_url_de_url_absolue_https_non_prefixee():
    cible = "https://127.0.0.1:7500/ui#dashboard"
    url = campaign.url_de(cible)
    assert url == cible
    assert "https://" not in url[len("https://"):]
