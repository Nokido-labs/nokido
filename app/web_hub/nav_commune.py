"""Navigation commune du portail Nokido (:7400).

Source unique : `config/ui_navigation.json`.
- Fournit le menu latéral commun injecté dans toute réponse `text/html` via `NavCommuneMiddleware`.
- Redirige (308) les alias déclarés vers leur adresse canonique.
- Génère les tuiles d'accueil sans doublon depuis la même source.
"""
from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi.responses import RedirectResponse

_NAV_JSON_PATH = Path(__file__).resolve().parents[2] / "config" / "ui_navigation.json"
_HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)
_BODY_OPEN_RE = re.compile(r"<body\b[^>]*>", re.IGNORECASE)


@lru_cache(maxsize=1)
def load_navigation() -> dict[str, Any]:
    """Charge `config/ui_navigation.json`."""
    raw = _NAV_JSON_PATH.read_text(encoding="utf-8")
    return json.loads(raw)


def clear_navigation_cache() -> None:
    """Vide le cache de navigation (utile pour les tests)."""
    load_navigation.cache_clear()


def get_alias_map() -> dict[str, str]:
    """Retourne `{alias: canonical}` pour toutes les entrées."""
    nav = load_navigation()
    aliases: dict[str, str] = {}
    for rubrique in nav.get("rubriques", []):
        for entry in rubrique.get("entries", []):
            canonical = entry["canonical"]
            for alias in entry.get("aliases", []):
                if alias and alias != canonical:
                    aliases[alias] = canonical
    return aliases


def render_nav_sidebar(active_path: str = "/") -> str:
    """Rend le menu latéral commun groupé par rubriques."""
    nav = load_navigation()
    groups_html: list[str] = []
    for rubrique in nav.get("rubriques", []):
        r_label = html.escape(str(rubrique.get("label", "")))
        links: list[str] = []
        for entry in rubrique.get("entries", []):
            canonical = str(entry["canonical"])
            label = html.escape(str(entry["label"]))
            desc = html.escape(str(entry.get("description", "")))
            is_active = active_path == canonical
            cls = "nk-nav-link is-active" if is_active else "nk-nav-link"
            # Entree `externe` (servie par un autre port local, p. ex. netcfg :7500) : nouvel onglet.
            cible = ' target="_blank" rel="noopener"' if entry.get("externe") else ""
            links.append(
                f'<a href="{html.escape(canonical)}" class="{cls}"{cible} '
                f'data-canonical="{html.escape(canonical)}" title="{desc}">'
                f'<span>{label}</span></a>'
            )
        groups_html.append(
            f'<div class="nk-nav-group">'
            f'<div class="nk-nav-group-title">{r_label}</div>'
            f'{"".join(links)}'
            f"</div>"
        )

    return (
        '<aside id="nokido-nav-aside" class="nk-nav-aside" aria-label="Navigation Nokido">'
        '<div class="nk-nav-head">'
        '<a href="/hub" class="nk-nav-brand">Nokido</a>'
        "</div>"
        f'<nav class="nk-nav-scroll">{"".join(groups_html)}</nav>'
        '<div class="nk-nav-foot">'
        '<form method="post" action="/auth/logout" class="nk-nav-lock-form">'
        '<button type="submit" class="nk-nav-lock" data-testid="nav-verrouiller">Verrouiller</button>'
        "</form>"
        "</div>"
        "</aside>"
    )


def render_nav_tiles(
    only_ready: bool = False,
    ondemand_states: dict[str, dict[str, Any]] | None = None,
) -> str:
    """Génère les tuiles de l'accueil depuis `config/ui_navigation.json` (aucun doublon).

    Si `only_ready=True`, masque les services à la demande qui ne servent pas encore
    (ils vivent dans la zone groupée « Services à démarrer ») et affiche les services
    à la demande prêts à servir.
    """
    nav = load_navigation()
    states = ondemand_states or {}
    tiles: list[str] = []
    seen_slugs: set[str] = set()
    for rubrique in nav.get("rubriques", []):
        r_label = html.escape(str(rubrique.get("label", "")))
        for entry in rubrique.get("entries", []):
            slug = str(entry["slug"])
            seen_slugs.add(slug)
            if only_ready and slug in states and states[slug].get("state") != "prêt":
                continue
            canonical = html.escape(str(entry["canonical"]))
            label = html.escape(str(entry["label"]))
            desc = html.escape(str(entry.get("description", "")))
            tiles.append(
                f'<a class="lf-module" href="{canonical}" data-testid="tile-{html.escape(slug)}">'
                f'<div class="lf-module__head"><strong>{label}</strong>'
                f'<span class="lf-badge">{r_label}</span></div>'
                f'<p class="lf-module__desc">{desc}</p>'
                f'<div class="lf-module__foot"><code>{canonical}</code></div>'
                f"</a>"
            )
    if only_ready:
        for slug, info in states.items():
            if slug in seen_slugs or info.get("state") != "prêt":
                continue
            href = html.escape(str(info.get("target") or f"/service/{slug}"))
            if not info.get("proxied"):
                href = html.escape(f"/service/{slug}")
            label = html.escape(str(info.get("label") or slug))
            desc = html.escape(str(info.get("desc") or ""))
            target_txt = html.escape(str(info.get("target") or ""))
            tiles.append(
                f'<a class="lf-module" href="{href}" data-testid="tile-{html.escape(slug)}" '
                f'data-dynamic-ondemand="1">'
                f'<div class="lf-module__head"><strong>{label}</strong>'
                f'<span class="lf-badge">prêt</span></div>'
                f'<p class="lf-module__desc">{desc}</p>'
                f'<div class="lf-module__foot"><code>{target_txt}</code></div>'
                f"</a>"
            )
    return "".join(tiles)


_STATIC_REF_RE = re.compile(
    r"""((?:href|src)\s*=\s*)(["'])(/static/[^"'?#]+\.(?:css|js))\2""", re.IGNORECASE
)
_STATIC_DIR = Path(__file__).resolve().parent / "static"


def _empreinte_statique(url_path: str) -> str:
    """Empreinte courte d'un fichier statique : sha1 du contenu, sinon mtime, sinon '0'."""
    import hashlib

    f = _STATIC_DIR / url_path[len("/static/"):]
    try:
        return hashlib.sha1(f.read_bytes()).hexdigest()[:10]
    except OSError:
        try:
            return str(int(f.stat().st_mtime))
        except OSError:
            return "0"


def version_static_assets(body_html: str) -> str:
    """Ajoute `?v=<empreinte>` a tout CSS/JS local `/static/...` (point unique, N7).

    Un navigateur qui garde l'ancien nokido.css en cache recharge des que le fichier change."""
    return _STATIC_REF_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}?v={_empreinte_statique(m.group(3))}{m.group(2)}",
        body_html,
    )


def inject_nav_into_html(body_html: str, active_path: str = "/") -> str:
    """Insère les assets `/static/nokido_nav.*` et le menu latéral dans une page HTML."""
    if 'id="nokido-nav-aside"' in body_html:
        return version_static_assets(body_html)
    return version_static_assets(_inject_nav(body_html, active_path))


def _inject_nav(body_html: str, active_path: str) -> str:

    extra_js = ""
    # N8 (23/11, report manuel de 04c5e9049) : la page de demarrage embarque deja ce script ;
    # une double injection = double sondage, ce qui nourrissait la rafale de 400 sur /ctf/.
    if (
        any(active_path == p or active_path.startswith(p + "/") for p in ("/graph", "/tui", "/recon"))
        and "/static/service_demand.js" not in body_html
    ):
        extra_js = '<script src="/static/service_demand.js" defer></script>'
    assets = (
        '<link rel="stylesheet" href="/static/nokido_nav.css">'
        f'{extra_js}'
        '<script src="/static/nokido_nav.js" defer></script>'
    )
    if "/static/nokido_nav.css" not in body_html:
        if _HEAD_CLOSE_RE.search(body_html):
            body_html = _HEAD_CLOSE_RE.sub(lambda m: assets + m.group(0), body_html, count=1)
        else:
            body_html = assets + body_html

    sidebar = render_nav_sidebar(active_path=active_path)
    if _BODY_OPEN_RE.search(body_html):
        body_html = _BODY_OPEN_RE.sub(lambda m: m.group(0) + sidebar, body_html, count=1)
    else:
        body_html = sidebar + body_html
    return body_html


class NavCommuneMiddleware:
    """Middleware ASGI : redirige les alias (308) et injecte le menu commun dans text/html."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = (scope.get("method") or "GET").upper()
        alias_map = get_alias_map()
        if method in ("GET", "HEAD") and path in alias_map:
            await RedirectResponse(url=alias_map[path], status_code=308)(scope, receive, send)
            return

        start_message: dict[str, Any] | None = None
        body_chunks: list[bytes] = []
        is_html_200 = False

        async def _send(message: dict[str, Any]) -> None:
            nonlocal start_message, is_html_200
            msg_type = message["type"]
            if msg_type == "http.response.start":
                status = int(message.get("status", 200))
                headers = {
                    k.decode("latin-1").lower(): v.decode("latin-1")
                    for k, v in message.get("headers", [])
                }
                ctype = headers.get("content-type", "").lower()
                if status == 200 and "text/html" in ctype and path != "/auth/login":
                    is_html_200 = True
                    start_message = message
                    return
                await send(message)
                return

            if msg_type == "http.response.body" and is_html_200:
                body_chunks.append(message.get("body", b""))
                if not message.get("more_body", False):
                    raw_body = b"".join(body_chunks)
                    try:
                        decoded = raw_body.decode("utf-8")
                        injected = inject_nav_into_html(decoded, active_path=path)
                        new_body = injected.encode("utf-8")
                    except UnicodeDecodeError:
                        new_body = raw_body

                    assert start_message is not None
                    new_headers = [
                        (k, v)
                        for k, v in start_message.get("headers", [])
                        if k.decode("latin-1").lower() != "content-length"
                    ]
                    new_headers.append((b"content-length", str(len(new_body)).encode("latin-1")))
                    start_message["headers"] = new_headers
                    await send(start_message)
                    await send({"type": "http.response.body", "body": new_body, "more_body": False})
                return

            await send(message)

        await self.app(scope, receive, _send)
