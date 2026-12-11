"""NR N7 : CSS/JS versionnes (?v=) et bandeau /hub branche sur des champs reellement rendus."""
import re

from app.web_hub import app as web_app
from app.web_hub.hub_shell_html import _SHELL, render_hub_shell
from app.web_hub.nav_commune import inject_nav_into_html

_REF = re.compile(r"""(?:href|src)\s*=\s*["'](/static/[^"']+\.(?:css|js))(\?[^"']*)?["']""")


def _page():
    return inject_nav_into_html(render_hub_shell({}, "t", ondemand_states={"x": {"state": "prêt"}}), "/hub")


def test_chaque_css_js_local_porte_v():
    refs = _REF.findall(_page())
    assert refs, "aucune ressource locale trouvee"
    sans = [p for p, q in refs if not re.fullmatch(r"\?v=[0-9a-z]+", q or "")]
    assert not sans, f"sans ?v= : {sans}"


def test_js_bandeau_lit_des_champs_rendus(monkeypatch):
    import nokido_agent.app.forge_network_logger as nl

    monkeypatch.setattr(nl, "net_history", lambda n=40, **k: [
        {"ts": 1.0, "tool": "t", "provider": "ollama", "latency_ms": 12, "status": "OK"}])
    rows = __import__("json").loads(web_app.api_hub_provenance().body)
    champs = set(rows[0])
    lus = set(re.findall(r"\brow\.(\w+)", _SHELL.split("loadMetrics(){")[1].split("loadVitals(){")[0]))
    assert lus <= champs, f"champs lus mais non rendus : {lus - champs}"


def test_reponse_vide_donne_tiret_avec_raison():
    js = _SHELL.split("loadMetrics(){")[1].split("loadVitals(){")[0]
    assert "rows.length ?" in js or "!rows.length" in js, "reponse vide non geree"
    assert "tip" in js and ':title="m.tip' in _SHELL
