"""app/web_hub/dashboard_diag_htmx.py — Daemon health dashboard HTMX.

Nouvelle vue /dashboard/diag qui affiche en temps reel l'etat des heartbeats
Nokido via forge_supervisor_diag. Utilise htmx_helpers + Alpine.js pour
auto-refresh toutes les 30s sans full reload.

Pas remplacement de dashboard_html.py existant (qui sert services), mais
companion view pour observabilite daemons.
"""

from __future__ import annotations
import json
import sys
from pathlib import Path

from .htmx_helpers import htmx_layout, htmx_partial, htmx_table, htmx_alert

ROOT = Path(__file__).resolve().parent.parent.parent


def _diagnose() -> dict:
    """Source réelle des pouls, isolée pour être doublée par le NR d'exécution."""
    try:
        from app.forge_supervisor_diag import diagnose
    except ImportError:  # compat paquet installe
        from nokido_agent.app.forge_supervisor_diag import diagnose

    return diagnose()


def _faits() -> dict:
    """Snapshot des causes mesurables, double par le NR d'execution."""
    from app.web_hub.diag_causes import collecter_faits

    return collecter_faits()


def _formater_cause(cause: dict) -> str:
    from app.web_hub.diag_causes import formater_cause

    return formater_cause(cause)


def _diag_partial() -> str:
    """Render daemon health table fragment (HTMX swap target)."""
    sys.path.insert(0, str(ROOT))
    try:
        d = _diagnose()
        faits = _faits()
    except Exception as e:
        from app.web_hub import erreur_publique
        return htmx_alert(erreur_publique(e, "diag KO"), "error")

    from app.web_hub.diag_causes import ROUGES, STATUTS, classer_statut, emetteur

    classes = {}
    for name, info in d.get("heartbeats", {}).items():
        s = classer_statut(name, info, faits)
        if s["statut"] == "ORPHELIN":
            s = classer_statut(name, {**info, "emetteur": emetteur(name)}, faits)
        classes[name] = s

    # Summary cards (:8766 semantic tokens) : une par CAUSE, rouge pour l'inexplique seul.
    tons = {"VIVANT": "ok", **{c: "err" for c in ROUGES}}
    summary = '<div class="nk-kpi-grid">' + "".join(
        f'<div class="nk-kpi nk-kpi--{tons.get(c, "info")}">'
        f'<div class="nk-kpi__val">{sum(1 for s in classes.values() if s["statut"] == c)}</div>'
        f'<div class="nk-kpi__lbl">{c}</div></div>' for c in STATUTS) + "</div>"

    # Table rows
    rows = []
    for name, info in sorted(d.get("heartbeats", {}).items(), key=lambda x: x[1].get("age_s", 0), reverse=True):
        age_s = info.get("age_s", 0)
        status = classes[name]["statut"]
        critical = info.get("critical", False)
        optional = info.get("optional", False)
        tag = "CRITICAL" if critical else ("optional" if optional else "")
        # Format age
        if age_s < 60:
            age_str = f"{age_s:.0f}s"
        elif age_s < 3600:
            age_str = f"{age_s / 60:.1f}min"
        elif age_s < 86400:
            age_str = f"{age_s / 3600:.1f}h"
        else:
            age_str = f"{age_s / 86400:.1f}j"
        rows.append([name, status, age_str, tag, _formater_cause(classes[name]["cause"])])

    table = htmx_table(
        ["daemon", "status", "age", "tag", "pourquoi"],
        rows,
    )

    alerts = ""
    for liste, titre, ton in (("critical_dead", "DEAD CRITICAL", "error"),
                              ("stale_critical", "STALE CRITICAL", "warning")):
        for name in d.get(liste, []):
            s = classes.get(name)
            if s and s["rouge"]:  # un arret voulu, un sommeil ou une cadence tenue n'alertent pas
                alerts += htmx_alert(f"{titre}: {name} — {_formater_cause(s['cause'])}", ton)

    return f"""<div id="diag-content">
{alerts}
{summary}
{table}
<div class="nk-muted mono" style="font-size:11px;margin-top:10px">timestamp: {d.get("timestamp", "?")}</div>
</div>"""


def render_diag_page() -> str:
    """Full HTML page with auto-refresh every 30s via HTMX."""
    body = f"""<header class="nk-console-head">
  <div class="nk-console-title"><strong>Nokido Daemon Health</strong><span>santé des daemons · auto-refresh 30s</span></div>
  <div class="nk-hmetrics"><span class="nk-muted" style="font-size:12px">Auto-refresh 30s <span class="htmx-indicator spinner"></span></span></div>
</header>
<main class="nk-console-main"><div class="nk-wrap">
<div hx-get="/dashboard/diag/partial"
     hx-trigger="load, every 30s"
     hx-swap="innerHTML">
{_diag_partial()}
</div>
</div></main>"""
    return htmx_layout("Nokido Diag", body)


def route_diag_partial() -> tuple[str, int, dict]:
    """Handler pour GET /dashboard/diag/partial. Returns (body, status, headers)."""
    return _diag_partial(), 200, {"Content-Type": "text/html; charset=utf-8"}


def route_diag_page() -> tuple[str, int, dict]:
    """Handler pour GET /dashboard/diag."""
    return render_diag_page(), 200, {"Content-Type": "text/html; charset=utf-8"}
