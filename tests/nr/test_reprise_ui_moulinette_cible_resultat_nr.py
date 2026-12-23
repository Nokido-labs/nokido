"""NR de reprise : les formulaires HTMX produisent toujours leur cible de resultat."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from tools import forge_ui_moulinette as ui


def test_la_cible_htmx_est_rendue_dans_le_formulaire():
    jschema = {"properties": {"question": {"type": "string", "description": "x" * 300}}, "required": ["question"]}
    tree = ui._form_tree("demo", jschema)
    form = tree["root"]
    htmx = form["htmx"]
    assert htmx["hx-target"] == "#result-demo"
    html = ui.render_form_html("demo", jschema)
    assert 'id="result-demo"' in html


def test_hint_est_borne_a_240_sur_un_espace():
    hint = ui._borner_hint("mot " + ("x" * 300))
    assert len(hint) <= 240
    assert hint.endswith("...")
    assert not hint.endswith(" x...")
