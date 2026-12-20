"""NR -- Audit famille 4 : XSS (reflechie, stockee, DOM), redirection ouverte et cliquet web_hub.

Couvre les 7 constats verifies sur app/web_hub :
  1. epistemic.py (_render_html) : {topic} echappe en HTML et serialise sur en <script>.
  2. epistemic.py (_render_html) : text/source des conflits et specs Vega-Lite neutralises.
  3. forge_feed.html : aucun innerHTML, topicPrefix assaini, rendu via textContent.
  4. recon_demo.html : aucun innerHTML, champs recon ecrits via textContent + allowlist CSS.
  5. swarm_graphe.py (graphe_taches) : title vis-network echappe via html.escape(..., quote=True).
  6. ui_generate.py (generate_openui_render) : render_name choisi par le LLM assaini + echappe.
  7. login_html.py (render_login) : redirect_to protocole-relatif (//) ou antislash (/\\) rejete.

Plus cliquet statique sur app/web_hub/ :
  - recensement des affectations `.innerHTML =` / `+=` avec liste d'exceptions justifiees ;
  - recensement AST des f-strings HTML de valeurs de requete non echappees.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB_HUB = ROOT / "app" / "web_hub"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.web_hub import epistemic, login_html, swarm_graphe, ui_generate  # noqa: E402


# ---------------------------------------------------------------------------
# Constats 1 & 2 : epistemic.py
# ---------------------------------------------------------------------------


def _patch_epistemic_vide(monkeypatch, *, chunks=None, conflicts=None, heatmap=None):
    monkeypatch.setattr(epistemic, "_topic_chunks", lambda topic, limit=100: list(chunks or []))
    monkeypatch.setattr(epistemic, "_conflicts_top", lambda limit=20: list(conflicts or []))
    monkeypatch.setattr(epistemic, "_heatmap_predicates", lambda topic, limit_predicates=30: list(heatmap or []))


def test_epistemic_topic_positif_intact(monkeypatch):
    _patch_epistemic_vide(monkeypatch)
    html_out = epistemic._render_html("python_async")
    assert "<title>Epistemic Dashboard - python_async</title>" in html_out
    assert "<h1>Epistemic Dashboard - python_async</h1>" in html_out
    assert 'topic: "python_async"' in html_out


@pytest.mark.parametrize(
    "payload",
    [
        "<script>alert(1)</script>",
        '"><img onerror=alert(1)>',
        "x';alert(1);//</script>",
    ],
)
def test_epistemic_topic_negatif_echappe(monkeypatch, payload):
    _patch_epistemic_vide(monkeypatch)
    html_out = epistemic._render_html(payload)
    assert payload not in html_out
    assert "<img onerror=" not in html_out
    assert "<script>alert(1)</script>" not in html_out
    assert "Epistemic Dashboard -" in html_out


def test_epistemic_erreur_base_echappee(monkeypatch):
    def _boom(topic, limit=100):
        raise epistemic.BaseIllisible('"><img onerror=alert(1)>')

    monkeypatch.setattr(epistemic, "_topic_chunks", _boom)
    html_out = epistemic._render_html("rag")
    assert "<img onerror=" not in html_out
    # 20/12 (stack-trace) : le message de l'exception ne part plus au client, meme echappe ; la charge est absente.
    assert "onerror" not in html_out


def test_epistemic_chunks_et_predicats_positif_intact(monkeypatch):
    _patch_epistemic_vide(
        monkeypatch,
        chunks=[
            {
                "id": 1,
                "text": "Le RAG hybride combine BM25 et dense.",
                "source": "docs/rag.md",
                "ingested_at": "2026-12-01T10:00:00",
                "epistemic_weight": 0.85,
                "domain": "rag",
            }
        ],
        conflicts=[
            {
                "chunk_id": 1,
                "text": "Claim rag neutre",
                "source": "docs/rag.md",
                "n_refutations": 2,
                "epistemic_weight": 0.42,
            }
        ],
        heatmap=[{"predicate": "combines", "n_chunks": 3, "avg_weight": 0.75}],
    )
    html_out = epistemic._render_html("rag")
    assert "<strong>Claim rag neutre</strong>" in html_out
    assert "Source: docs/rag.md" in html_out
    assert '"predicate": "combines"' in html_out


def test_epistemic_chunks_et_predicats_negatif_neutralises(monkeypatch):
    payload_script = "</script><script>alert(1)</script>"
    payload_img = '"><img onerror=alert(2)>'
    _patch_epistemic_vide(
        monkeypatch,
        chunks=[
            {
                "id": 1,
                "text": payload_script + payload_img,
                "source": payload_img,
                "ingested_at": "2026-12-01T10:00:00",
                "epistemic_weight": 0.5,
                "domain": "rag",
            }
        ],
        conflicts=[
            {
                "chunk_id": 1,
                "text": f"rag {payload_script} {payload_img}",
                "source": payload_img,
                "n_refutations": 1,
                "epistemic_weight": 0.3,
            }
        ],
        heatmap=[{"predicate": f"</script><script>alert(3)</script>", "n_chunks": 2, "avg_weight": 0.4}],
    )
    html_out = epistemic._render_html("rag")
    assert "<script>alert(1)</script>" not in html_out
    assert "<script>alert(3)</script>" not in html_out
    assert "<img onerror=" not in html_out
    assert "&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "&quot;&gt;&lt;img onerror=alert(2)&gt;" in html_out
    assert "\\u003c/script\\u003e\\u003cscript\\u003ealert(3)\\u003c/script\\u003e" in html_out


# ---------------------------------------------------------------------------
# Constats 3 & 4 : forge_feed.html et recon_demo.html (statique)
# ---------------------------------------------------------------------------


def _analyser_html_dom(chemin: Path) -> dict:
    contenu = chemin.read_text(encoding="utf-8")
    return {
        "innerhtml": re.findall(r"\.\s*innerHTML\b", contenu),
        "textcontent": re.findall(r"\.\s*textContent\b", contenu),
        # `^` ECHAPPE : non echappe, il agissait comme ancre et le motif ne pouvait jamais correspondre.
        "topic_sanitize": bool(re.search(r"replace\(/\[\^a-zA-Z0-9_-\]/g", contenu)),
        "cls_allowlist": bool(re.search(r"ALLOWED_LOG_CLS", contenu)),
    }


def test_forge_feed_html_sans_innerHTML_et_topic_assaini():
    info = _analyser_html_dom(WEB_HUB / "forge_feed.html")
    assert info["innerhtml"] == [], f"innerHTML interdit dans forge_feed.html : {info['innerhtml']}"
    assert len(info["textcontent"]) >= 5
    assert info["topic_sanitize"], "topicPrefix doit etre assaini avant insertion dans className"


def test_recon_demo_html_sans_innerHTML_et_textContent():
    info = _analyser_html_dom(WEB_HUB / "recon_demo.html")
    assert info["innerhtml"] == [], f"innerHTML interdit dans recon_demo.html : {info['innerhtml']}"
    assert len(info["textcontent"]) >= 4
    assert info["cls_allowlist"], "la classe CSS de log() doit passer par ALLOWED_LOG_CLS"


# ---------------------------------------------------------------------------
# Constat 5 : swarm_graphe.py
# ---------------------------------------------------------------------------


def test_swarm_graphe_positif_intact():
    g = swarm_graphe.graphe_taches([("tache_42", "claude", "running", "Verifier les routes")])
    noeud = next(n for n in g["nodes"] if n["groupe"] == "item")
    assert noeud["title"] == "tache_42 [running]\nVerifier les routes"


def test_swarm_graphe_negatif_echappe_tooltip():
    g = swarm_graphe.graphe_taches(
        [
            (
                "<script>t1</script>",
                "claude",
                '"><img onerror=alert(1)>',
                '<script>alert(1)</script>"><img onerror=alert(2)>',
            )
        ]
    )
    noeud = next(n for n in g["nodes"] if n["groupe"] == "item")
    titre = noeud["title"]
    assert "<script>" not in titre
    assert "<img" not in titre
    assert '"' not in titre
    assert "&lt;script&gt;" in titre
    assert "&quot;&gt;&lt;img onerror=alert(1)&gt;" in titre


# ---------------------------------------------------------------------------
# Constat 6 : ui_generate.py
# ---------------------------------------------------------------------------


def _patch_openui(monkeypatch, schema_return, *, skel_override=None):
    import nokido_agent.app.forge_orchestration_gate as gate
    import nokido_agent.tools.forge_ui_moulinette as moulinette

    class _Dec:
        def to_dict(self):
            return {"lane": "local", "target": "test", "reason": "nr"}

    monkeypatch.setattr(gate, "classify", lambda action: _Dec())
    monkeypatch.setattr(moulinette, "schema_from_spec", lambda spec: dict(schema_return))
    if skel_override is not None:
        monkeypatch.setattr(moulinette, "skeleton_from_schema", lambda schema: dict(skel_override))


def test_ui_generate_render_name_positif_intact(monkeypatch):
    _patch_openui(
        monkeypatch,
        {"name": "daemon_health", "root": {"tag": "div", "text": "ok"}},
    )
    out = ui_generate.generate_openui_render("Affiche sante daemons")
    assert out["render_name"] == "render_daemon_health"
    assert out["html"] == "<div>ok</div>"


def test_ui_generate_render_name_negatif_llm_neutralise(monkeypatch):
    _patch_openui(
        monkeypatch,
        {"name": '"><img onerror=alert(1)><script>x</script>', "root": {"tag": "div", "text": "ok"}},
    )
    out = ui_generate.generate_openui_render("Widget test", include_code=True)
    rn = out["render_name"]
    assert "<" not in rn and ">" not in rn and '"' not in rn and "'" not in rn
    assert re.fullmatch(r"render_[a-zA-Z0-9_]+", rn), f"render_name non identifiant: {rn!r}"
    assert "def " + rn + "(" in out["render_code"]


def test_ui_generate_render_name_defense_profonde_skel(monkeypatch):
    _patch_openui(
        monkeypatch,
        {"name": "ok", "root": {"tag": "div", "text": "ok"}},
        skel_override={"name": 'render_<script>alert(1)</script>"><img onerror=1>', "code": "", "holes": []},
    )
    out = ui_generate.generate_openui_render("Widget test")
    assert "<script>" not in out["render_name"]
    assert "<img" not in out["render_name"]
    assert "&lt;script&gt;" in out["render_name"]


# ---------------------------------------------------------------------------
# Constat 7 : login_html.py
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cible", ["/", "/hub", "/epistemic/rag?tab=1#top"])
def test_login_html_redirect_positif_local_intact(cible):
    page = login_html.render_login("1.2.3", error="", redirect_to=cible)
    assert f'name="redirect_to" value="{cible}"' in page


@pytest.mark.parametrize(
    "cible_dangereuse",
    [
        "//evil.example",
        "/\\evil.example",
        "///evil.example",
        "https://evil.example/login",
        "http://evil.example",
        "javascript:alert(1)",
        "/\t//evil.example",
        "/\n/evil.example",
        "",
    ],
)
def test_login_html_redirect_negatif_replie_sur_accueil(cible_dangereuse):
    page = login_html.render_login("1.2.3", error="", redirect_to=cible_dangereuse)
    assert 'name="redirect_to" value="/"' in page
    assert "evil.example" not in page
    assert "javascript:" not in page


def test_login_html_xss_error_version_redirect_echappes():
    page = login_html.render_login(
        "<script>v</script>",
        error='"><img onerror=alert(1)>',
        redirect_to='/hub"><img onerror=alert(2)>',
    )
    assert "<script>v</script>" not in page
    assert "<img onerror=" not in page
    assert "&lt;script&gt;v&lt;/script&gt;" in page
    assert "&quot;&gt;&lt;img onerror=alert(1)&gt;" in page


# ---------------------------------------------------------------------------
# Cliquet sur app/web_hub : innerHTML + f-strings HTML de valeurs de requete
# ---------------------------------------------------------------------------

_VENDOR_JS = frozenset(
    {
        "alpine.min.js",
        "babel.min.js",
        "cytoscape.min.js",
        "htmx.min.js",
        "hub-compiled.js",
        "lucide.min.js",
        "react-dom.min.js",
        "react.min.js",
        "redoc.standalone.js",
        "swagger-ui-bundle.js",
        "tailwind.min.js",
        "vega-embed.min.js",
        "vega-lite.min.js",
        "vega.min.js",
        "vis-network.min.js",
    }
)

# Liste fermee d'exceptions historiques justifiees (plafond par fichier ; ne peut que decroitre).
EXCEPTIONS_INNERHTML: dict[str, tuple[int, str]] = {
    "app/web_hub/anatomy.html": (6, "5 resets = '' + renderLegend via esc()"),
    "app/web_hub/edge_maison.html": (5, "3 KPI numeriques + 1 reset '' + renderFleet via escHtml()"),
    "app/web_hub/graph_viz.html": (3, "legende via echapper() + stats numeriques + fallback JSON"),
    "app/web_hub/postal.html": (7, "rendu bus postal/agents/log via esc()"),
    "app/web_hub/rag_dashboard.html": (5, "cards/bars/tokenize via esc()"),
    "app/web_hub/rag_stream.html": (6, "1 reset '' + status + chunk via escapeHtml()"),
    "app/web_hub/sidebar.html": (2, "bulles chat avec remplacement < -> &lt;"),
    "app/web_hub/swarm.html": (3, "logEv/panelFor via esc() + 1 reset ''"),
    "app/web_hub/static/hub_services_live.js": (2, "tuiles/liste services via esc()"),
    "app/web_hub/static/icontest.html": (2, "page de test statique d'icones lucide"),
    "app/web_hub/static/nokido_vitals.js": (2, "1 reset '' + lignes vitaux via esc()"),
    "app/web_hub/static/providers.js": (1, "reset vide td.innerHTML = ''"),
    "app/web_hub/hub_onglets_vues.py": (6, "gabarits JS inline via escH()"),
    "app/web_hub/launcher_html.py": (4, "2 resets '' + mkCard/mkOndemand via esc()"),
    "app/web_hub/mcp_lab.py": (6, "health/tools via esc() + injection formulaire HTML du serveur"),
    "app/web_hub/rbac_views.py": (12, "page admin RBAC interne (auth admin requise)"),
    "app/web_hub/reports_views.py": (2, "1 reset '' + fenetre log via esc()"),
    "app/web_hub/services_views.py": (1, "tableau services via esc()"),
}

_RE_INNERHTML_ASSIGN = re.compile(r"\.\s*innerHTML\s*\+?=")


def _recenser_innerhtml(racine_web_hub: Path) -> dict[str, int]:
    trouves: dict[str, int] = {}
    for p in sorted(racine_web_hub.rglob("*")):
        if not p.is_file() or p.suffix not in (".html", ".js", ".py"):
            continue
        if p.name in _VENDOR_JS or p.name.endswith(".min.js"):
            continue
        texte = p.read_text(encoding="utf-8", errors="replace")
        n = len(_RE_INNERHTML_ASSIGN.findall(texte))
        if n:
            rel = p.relative_to(racine_web_hub.parents[1]).as_posix()
            trouves[rel] = n
    return trouves


def test_cliquet_innerHTML_web_hub():
    trouves = _recenser_innerhtml(WEB_HUB)
    assert "app/web_hub/forge_feed.html" not in trouves
    assert "app/web_hub/recon_demo.html" not in trouves

    nouveaux = {k: v for k, v in trouves.items() if k not in EXCEPTIONS_INNERHTML}
    assert not nouveaux, f"Nouvelles affectations innerHTML dans web_hub : {nouveaux}"

    depasses = {
        k: (v, EXCEPTIONS_INNERHTML[k][0])
        for k, v in trouves.items()
        if k in EXCEPTIONS_INNERHTML and v > EXCEPTIONS_INNERHTML[k][0]
    }
    assert not depasses, f"Hausse d'affectations innerHTML dans web_hub : {depasses}"


_ESCAPE_FUNCS = frozenset(
    {
        "escape",
        "_e",
        "_echap",
        "_node_text",
        "_safe_redirect_path",
        "_safe_json_for_script",
        "_safe_component_name",
        "int",
        "float",
        "len",
        "round",
    }
)
_REQ_PARAM_NAMES = frozenset(
    {
        "request",
        "topic",
        "slug",
        "tool",
        "redirect_to",
        "next",
        "description",
        "data_source",
        "request_body",
        "body",
        "params",
        "query",
        "q",
        "error",
        "version",
    }
)
_RE_HTML_TAG = re.compile(r"<[a-zA-Z!/]|</[a-zA-Z]+>")

# Exceptions justifiees d'f-strings HTML de valeurs de requete non echappees (hors perimetre de ce lot).
EXCEPTIONS_FSTRING_HTML: dict[str, str] = {
    "app/web_hub/app.py::ui_generate_route": (
        "render_name est deja assaini en amont dans ui_generate.py ; app.py hors perimetre de ce lot"
    ),
    # Assembleurs de HTML : `body` y est du HTML PAR CONTRAT (docstring « Body = HTML string »), pas une valeur de
    # requete ; l'echappement incombe aux appelants. Signales seulement parce que `body` est dans _REQ_PARAM_NAMES.
    "app/web_hub/htmx_helpers.py::htmx_layout": "body = HTML par contrat (assembleur de page), echappe par l'appelant",
    "app/web_hub/htmx_helpers.py::htmx_modal": "body = HTML par contrat ; title echappe (safe_title) ; modal_id fixe",
}


def _expr_echappee(expr: ast.AST, vars_sures: set[str], fmt_spec: ast.AST | None) -> bool:
    if fmt_spec is not None:
        spec_txt = "".join(
            c.value for c in ast.walk(fmt_spec) if isinstance(c, ast.Constant) and isinstance(c.value, str)
        )
        if spec_txt.endswith(("f", "d")):
            return True
    if isinstance(expr, ast.Constant):
        return True
    if isinstance(expr, ast.IfExp):
        # `"true" if spec.get(...) else "false"` : la CONDITION lit une valeur de requete, mais seules les
        # branches atteignent le HTML. Sure si les deux branches le sont (faux positif mesure sur
        # services_views.render_service_demand) ; une branche contaminee reste signalee.
        return _expr_echappee(expr.body, vars_sures, None) and _expr_echappee(expr.orelse, vars_sures, None)
    if isinstance(expr, ast.Name):
        return expr.id in vars_sures
    if isinstance(expr, ast.Call):
        nom = expr.func.attr if isinstance(expr.func, ast.Attribute) else getattr(expr.func, "id", "")
        if nom in _ESCAPE_FUNCS:
            return True
    return False


def _est_route_ou_entree_requete(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for dec in fn.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
            if getattr(dec.func.value, "id", "") in ("router", "app"):
                return True
    noms_args = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
    return bool(noms_args & _REQ_PARAM_NAMES)


def _recenser_fstrings_html_non_echappees(source: str, rel: str) -> list[str]:
    arbre = ast.parse(source)
    trouves: list[str] = []
    for fn in ast.walk(arbre):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not _est_route_ou_entree_requete(fn):
            continue
        vars_sures: set[str] = set()
        tainted: set[str] = {a.arg for a in fn.args.args + fn.args.kwonlyargs} & _REQ_PARAM_NAMES

        for _passe in range(3):
            for node in ast.walk(fn):
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    cible = node.targets[0].id
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        vars_sures.add(cible)
                    elif _expr_echappee(node.value, vars_sures, None):
                        vars_sures.add(cible)
                    elif any(isinstance(n, ast.Name) and n.id in tainted for n in ast.walk(node.value)):
                        tainted.add(cible)

        for node in ast.walk(fn):
            if not isinstance(node, ast.JoinedStr):
                continue
            texte_const = "".join(
                v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)
            )
            if not _RE_HTML_TAG.search(texte_const):
                continue
            for v in node.values:
                if not isinstance(v, ast.FormattedValue):
                    continue
                if _expr_echappee(v.value, vars_sures, v.format_spec):
                    continue
                noms_expr = {n.id for n in ast.walk(v.value) if isinstance(n, ast.Name)}
                if noms_expr & tainted:
                    cle = f"{rel}::{fn.name}"
                    if cle not in trouves:
                        trouves.append(cle)
                    break
    return trouves


def test_cliquet_fstrings_html_requete_non_echappees():
    trouves: list[str] = []
    for p in sorted(WEB_HUB.rglob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        trouves.extend(_recenser_fstrings_html_non_echappees(p.read_text(encoding="utf-8", errors="replace"), rel))

    for corrige in (
        "app/web_hub/epistemic.py::_render_html",
        "app/web_hub/login_html.py::render_login",
        "app/web_hub/mcp_lab.py::tool_form",
        "app/web_hub/services_views.py::render_service_demand",
    ):
        assert corrige not in trouves, f"Regression HTML f-string non echappee dans {corrige}"

    non_listes = [c for c in trouves if c not in EXCEPTIONS_FSTRING_HTML]
    assert not non_listes, f"Nouvelles f-strings HTML de requete non echappees : {non_listes}"


def test_cliquet_sait_mordre():
    code_piege = (
        "def route_demo(topic: str):\n"
        "    return f'<h1>{topic}</h1>'\n"
    )
    assert _recenser_fstrings_html_non_echappees(code_piege, "app/web_hub/demo.py") == [
        "app/web_hub/demo.py::route_demo"
    ]
    code_sur = (
        "import html\n"
        "def route_demo(topic: str):\n"
        "    return f'<h1>{html.escape(topic, quote=True)}</h1>'\n"
    )
    assert _recenser_fstrings_html_non_echappees(code_sur, "app/web_hub/demo.py") == []
    # Expression conditionnelle : branches constantes = sure ; une branche contaminee mord toujours.
    code_ifexp_sur = (
        "def route_demo(topic: str):\n"
        "    attr = 'true' if topic else 'false'\n"
        "    return f'<main data-x=\"{attr}\"></main>'\n"
    )
    assert _recenser_fstrings_html_non_echappees(code_ifexp_sur, "app/web_hub/demo.py") == []
    code_ifexp_piege = (
        "def route_demo(topic: str):\n"
        "    attr = topic if topic else 'vide'\n"
        "    return f'<main data-x=\"{attr}\"></main>'\n"
    )
    assert _recenser_fstrings_html_non_echappees(code_ifexp_piege, "app/web_hub/demo.py") == [
        "app/web_hub/demo.py::route_demo"
    ]
