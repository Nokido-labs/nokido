# -*- coding: utf-8 -*-
"""Services A LA DEMANDE : les lancer est un geste VOULU, jamais un effet de bord.

POURQUOI CE MODULE (demande owner, 2026-09-18)
-----------------------------------------------
Deux tuiles du portail -- « LLMchat » (:8091) et « LLM api swagger » (:8090) -- pointent
des services `disabled = true` dans `services.toml`. L'owner les a coupes le 2026-09-05
pour leur RAM et veut qu'ils le restent : *« les laisser eteints, mais vraiment les
renvoyer au moyen de les lancer alors, avec avertissement RAM »*.

Ce qui manquait n'etait donc ni leur activation, ni une capacite : c'etait un CHEMIN.
Cliquer une tuile eteinte renvoie vers `/launcher`, qui ne connait que `graph`, `hub` et
`tui_bridge` -- un renvoi vers une page sans bouton. C'est cela, une « tuile morte ».

ON NE CONSTRUIT RIEN DE NEUF. Le superviseur sait deja reveiller un service `disabled`
(`proxy_deno/core/supervisor.ts`, « fix wake-disabled 2026-06-03 » : `[service/start]
reveil on-demand "<nom>" (disabled -> state cree)`), et `forge_ensure_service` sait deja
lui parler. Ce module ne fait que rendre cette capacite ATTEIGNABLE depuis l'ecran, avec
le cout annonce AVANT le clic.

DEUX PRECAUTIONS QUI VIENNENT DE MESURES DU DEPOT :
- `ensure()` est SYNCHRONE et parle au superviseur : l'appeler dans la boucle gelerait le
  portail, defaut paye plusieurs fois ici meme. On le deporte (`asyncio.to_thread`).
- `POST /supervisor/restart` peut EXPIRER en AGISSANT. La reponse dit donc « demande »,
  jamais « demarre » : `REQUESTED != ACHIEVED`. C'est a l'ecran de constater l'effet en
  voyant le port s'ouvrir.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import socket

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

log = logging.getLogger("nokido.hub.ondemand")

router = APIRouter()

# Catalogue EXPLICITE. On n'expose pas « tous les services disabled » : 31 des 85 le sont
# (mesure du dépôt, 2026-08-19), et la plupart n'ont rien a faire sur un ecran. Ceux-ci
# sont exposes parce qu'une TUILE y renvoie deja.
#
# `cout_ram_go` n'est pas une estimation de confort : c'est le chiffre du journal du
# dépôt -- 73 arrets de llama-server:8091 en 7,6 jours pour 312,94 Go recharges, soit
# ~4,3 Go par chargement. Il est affiche AVANT le clic, pas apres.
ONDEMAND = {
    "llamacpp_chat": {
        "titre": "LLMchat (llama-server)",
        "port": 8091,
        "cout_ram_go": 4.3,
        "note": "Modele 7B sur GPU, contexte 32 768, avec draft 1B.",
        "avertissement": "≈4,3 Go de memoire au chargement (mesure du journal : "
                         "312,94 Go pour 73 demarrages).",
    },
    "llamacpp_api": {
        "titre": "LLM api swagger (llama_cpp.server)",
        "port": 8090,
        "cout_ram_go": 4.3,
        "note": "Le MEME modele 7B que LLMchat, servi en CPU (n_ctx 4096) — plus lent.",
        "avertissement": "≈4,3 Go, et c'est un DOUBLON du precedent : les deux servent "
                         "le meme modele. En lancer un seul suffit presque toujours.",
    },
}


def _port_ouvert(port: int, delai: float = 0.6) -> bool:
    s = socket.socket()
    s.settimeout(delai)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


@router.get("/api/services/ondemand")
async def api_ondemand() -> JSONResponse:
    """Etat des services a la demande. Le port fait foi, pas un registre."""
    out = []
    for cle, meta in ONDEMAND.items():
        ouvert = await asyncio.to_thread(_port_ouvert, meta["port"])
        out.append({"cle": cle, "actif": ouvert, **meta})
    return JSONResponse({"ok": True, "services": out})


async def _demander(cle: str, etat: str) -> JSONResponse:
    meta = ONDEMAND.get(cle)
    if meta is None:
        return JSONResponse({"ok": False, "error": "service inconnu : %s" % cle},
                            status_code=404)

    def _agir():
        import sys
        from pathlib import Path
        racine = Path(__file__).resolve().parents[2]
        for p in (str(racine / "tools"), str(racine)):
            if p not in sys.path:
                sys.path.insert(0, p)
        from nokido_agent.tools.forge_ensure_service import ensure
        return ensure(cle, etat)

    try:
        # SYNCHRONE et parle au superviseur : hors de la boucle, sinon le portail gele.
        detail = await asyncio.to_thread(_agir)
    except Exception as exc:  # noqa: BLE001 — on NOMME ce qui a empeche d'agir
        from app.web_hub import erreur_publique
        log.warning("service %s -> %s : %s", str(cle).replace("\r", "\\r").replace("\n", "\\n"), etat, type(exc).__name__)
        return JSONResponse({"ok": False, "error": erreur_publique(exc, "Erreur service")},
                            status_code=502)

    # REQUESTED != ACHIEVED. On ne dit pas « demarre » : le superviseur peut expirer en
    # agissant, et le modele met plusieurs secondes a charger. L'ecran constatera le port.
    return JSONResponse({
        "ok": True,
        "etat_demande": etat,
        "service": cle,
        "port": meta["port"],
        "detail": detail if isinstance(detail, (dict, list, str)) else str(detail),
        "avertissement": "demande transmise au superviseur ; le service est disponible "
                         "quand son port repond, pas quand cette reponse arrive",
    })


@router.post("/api/services/{cle}/start")
async def api_start(cle: str) -> JSONResponse:
    log.info("service a la demande : demarrage demande pour %s", str(cle).replace("\r", "\\r").replace("\n", "\\n"))
    return await _demander(cle, "running")


@router.post("/api/services/{cle}/stop")
async def api_stop(cle: str) -> JSONResponse:
    """Symetrique du demarrage : ce qu'on peut allumer, on doit pouvoir l'eteindre.

    Sans ce verbe, la seule facon de rendre les 4,3 Go serait un redemarrage complet --
    et l'ecran proposerait une action sans retour.
    """
    log.info("service a la demande : arret demande pour %s", str(cle).replace("\r", "\\r").replace("\n", "\\n"))
    return await _demander(cle, "stopped")


async def _parse_intention_body(request: Request) -> dict:
    raw = await request.body()
    if not raw:
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


@router.get("/api/services/etat")
async def api_services_etat() -> JSONResponse:
    """Etat en direct des services a la demande (`éteint` | `démarrage…` | `prêt`).

    Ne demarre JAMAIS de service : lecture pure + purge des baux expires.
    """
    from app.web_hub.service_intention import list_services_status

    items = await asyncio.to_thread(list_services_status)
    return JSONResponse({
        "ok": True,
        "services": items,
        "ready": [s for s in items if s.get("state") == "prêt"],
        "to_start": [s for s in items if s.get("state") != "prêt"],
    })


@router.post("/api/services/intention/open")
async def api_intention_open(request: Request) -> JSONResponse:
    """Declare une intention (porteur = page) -> reveil serveur gouverne."""
    from app.web_hub.service_intention import declare_intention

    body = await _parse_intention_body(request)
    service_id = str(body.get("service_id") or "")
    porteur = str(body.get("porteur") or "")
    ttl_s = body.get("ttl_s")
    res = await asyncio.to_thread(declare_intention, service_id, porteur, ttl_s)
    status = 200 if res.get("ok") else (403 if res.get("error") == "disabled_by_owner" else 400)
    return JSONResponse(res, status_code=status)


@router.post("/api/services/intention/heartbeat")
async def api_intention_heartbeat(request: Request) -> JSONResponse:
    """Renouvelle le bail court tant que la page porteur est visible."""
    from app.web_hub.service_intention import heartbeat_intention

    body = await _parse_intention_body(request)
    service_id = str(body.get("service_id") or "")
    porteur = str(body.get("porteur") or "")
    ttl_s = body.get("ttl_s")
    res = await asyncio.to_thread(heartbeat_intention, service_id, porteur, ttl_s)
    status = 200 if res.get("ok") else (403 if res.get("error") == "disabled_by_owner" else 400)
    return JSONResponse(res, status_code=status)


@router.post("/api/services/intention/close")
async def api_intention_close(request: Request) -> JSONResponse:
    """Relache l'intention d'un porteur ; endort le service s'il n'en reste plus."""
    from app.web_hub.service_intention import release_intention

    body = await _parse_intention_body(request)
    service_id = str(body.get("service_id") or "")
    porteur = str(body.get("porteur") or "")
    res = await asyncio.to_thread(release_intention, service_id, porteur)
    status = 200 if res.get("ok") else 400
    return JSONResponse(res, status_code=status)


_SERVICES_PAGE = """<!doctype html>
<html lang="fr" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Services — Nokido</title>
<link rel="stylesheet" href="/static/nokido.css">
</head>
<body>
<header class="nk-console-head">
  <div class="nk-console-title"><strong>Services</strong><span>supervision en direct · /api/services/etat</span></div>
  <div class="nk-hmetrics">
    <div class="nk-hm"><span class="nk-hm-val" id="svc-n-total">—</span><span class="nk-hm-lbl">services</span></div>
    <div class="nk-hdiv"></div>
    <div class="nk-hm"><span class="nk-hm-val ok" id="svc-n-ready">—</span><span class="nk-hm-lbl">prêts</span></div>
    <div class="nk-hdiv"></div>
    <div class="nk-hm"><span class="nk-hm-val warn" id="svc-n-starting">—</span><span class="nk-hm-lbl">démarrage</span></div>
    <div class="nk-hdiv"></div>
    <div class="nk-hm"><span class="nk-hm-val" id="svc-n-off">—</span><span class="nk-hm-lbl">éteints</span></div>
  </div>
</header>
<main class="nk-console-main">
  <p id="svc-err" class="nk-console-err" hidden></p>
  <table class="nk-table-dense" aria-label="Services à la demande">
    <thead><tr><th>Service</th><th>État</th><th>Port</th><th>Porteurs</th><th>Cible</th><th>Description</th><th></th></tr></thead>
    <tbody id="svc-rows"><tr><td colspan="7">Chargement de l'état en direct…</td></tr></tbody>
  </table>
</main>
<script>
(function () {
  "use strict";
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  function cls(st) { return st === "prêt" ? "ok" : (st === "démarrage…" ? "warn" : "off"); }
  function refresh() {
    fetch("/api/services/etat", { cache: "no-store", credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        var items = (d && d.services) || [];
        var err = document.getElementById("svc-err"); err.hidden = true;
        var n = { ready: 0, starting: 0, off: 0 };
        var rows = items.map(function (s) {
          var st = s.state || "éteint";
          if (st === "prêt") n.ready++; else if (st === "démarrage…") n.starting++; else n.off++;
          return "<tr><td><strong>" + esc(s.label || s.slug) + "</strong></td>"
            + '<td><span class="nk-state nk-state--' + cls(st) + '">' + esc(st) + "</span></td>"
            + "<td class=\\"mono\\">" + esc(s.port) + "</td>"
            + "<td class=\\"mono\\">" + esc(s.active_holders || 0) + "</td>"
            + "<td class=\\"mono\\">" + esc(s.target) + "</td>"
            + "<td>" + esc(s.desc) + "</td>"
            + '<td><a class="lf-btn lf-btn--sm" href="/service/' + encodeURIComponent(s.slug) + '">Ouvrir</a></td></tr>';
        });
        document.getElementById("svc-rows").innerHTML = rows.length ? rows.join("")
          : '<tr><td colspan="7">Aucun service à la demande disponible sur ce nœud.</td></tr>';
        document.getElementById("svc-n-total").textContent = items.length;
        document.getElementById("svc-n-ready").textContent = n.ready;
        document.getElementById("svc-n-starting").textContent = n.starting;
        document.getElementById("svc-n-off").textContent = n.off;
      })
      .catch(function (e) {
        var err = document.getElementById("svc-err");
        err.textContent = "État des services illisible : " + e.message + " (ce n'est pas « tout éteint »).";
        err.hidden = false;
      });
  }
  refresh();
  setInterval(refresh, 4000);
})();
</script>
</body>
</html>"""


@router.get("/services", response_class=HTMLResponse)
async def services_page() -> HTMLResponse:
    """Page reelle de supervision (N6, 23/11) : l'entree « Services » du menu commun
    rendait 404. Etat lu EN DIRECT depuis /api/services/etat ; ne demarre rien."""
    return HTMLResponse(_SERVICES_PAGE)


async def render_service_demand(slug: str) -> HTMLResponse | None:
    """Page de demarrage N3 d'un service a la demande, ou None si slug inconnu.

    Partagee par `/service/{slug}` et par les racines `/ctf/`, `/recon/` (N6) : une
    racine de service endormi sert CETTE page, jamais une 404."""
    from app.web_hub.service_intention import ON_DEMAND_SERVICES, get_service_state

    spec = ON_DEMAND_SERVICES.get(slug)
    if not spec:
        return None
    info = await asyncio.to_thread(get_service_state, slug)
    label = html.escape(str(info.get("label") or spec["label"]))
    desc = html.escape(str(info.get("desc") or spec["desc"]))
    target = html.escape(str(spec["target"]))
    state = html.escape(str(info.get("state") or "démarrage…"))
    proxied_attr = "true" if spec.get("proxied") else "false"
    available_attr = "true" if info.get("available", True) else "false"
    open_hidden = "" if info.get("ready") else " hidden"
    ext_attrs = "" if spec.get("proxied") else ' target="_blank" rel="noopener"'
    if info.get("available", True):
        msg = "Intention déclarée — démarrage du service en cours, affichage automatique dès qu'il répond."
    else:
        # Opt-in absent (laforge-redteam) : on le DIT, sans pretendre demarrer quoi que ce soit.
        msg = ("Capacité opt-in non installée sur ce nœud (laforge-redteam absent) : "
               "rien à démarrer ici.")
    body = f"""<!doctype html>
<html lang="fr" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{label} — Nokido</title>
<link rel="stylesheet" href="/static/nokido.css">
<script src="/static/service_demand.js" defer></script>
<style>
  body {{ margin: 0; background: var(--bg-0); color: var(--text-primary); font-family: var(--font-sans); }}
  .nk-od-wrap {{ max-width: 620px; margin: 48px auto; padding: 24px; }}
  .nk-od-card {{ background: var(--bg-1); border: 1px solid var(--border); border-radius: var(--radius-md); padding: 24px; }}
  .nk-od-head {{ display: flex; align-items: center; gap: 12px; justify-content: space-between; }}
  .nk-od-badge {{ font-family: var(--font-mono); font-size: 12px; padding: 4px 10px; border-radius: 999px;
                  background: var(--bg-2); border: 1px solid var(--border); color: var(--text-primary); }}
  .nk-od-actions {{ display: flex; gap: 10px; margin-top: 18px; flex-wrap: wrap; }}
</style>
</head>
<body>
<main class="nk-od-wrap" id="nk-service-demand"
      data-slug="{html.escape(slug)}" data-target="{target}" data-proxied="{proxied_attr}" data-available="{available_attr}">
  <div class="nk-od-card">
    <div class="nk-od-head">
      <h1 style="margin:0;font-size:1.2rem">{label}</h1>
      <span id="nk-svc-state" class="nk-od-badge" data-state="{state}">{state}</span>
    </div>
    <p style="color:var(--text-secondary)">{desc}</p>
    <p id="nk-svc-msg">{msg}</p>
    <div class="nk-od-actions">
      <a id="nk-svc-open" class="lf-btn" href="{target}"{ext_attrs}{open_hidden}>Ouvrir l'interface →</a>
      <a class="lf-btn lf-btn--ghost" href="/hub">Retour à l'accueil</a>
    </div>
  </div>
</main>
</body>
</html>"""
    return HTMLResponse(body)


@router.get("/service/{slug}", response_class=HTMLResponse)
async def service_demand_page(slug: str) -> HTMLResponse:
    """Page d'ouverture d'un service a la demande : declare une intention, affiche
    « démarrage… » (jamais une page d'erreur), puis affiche/ouvre quand il sert."""
    page = await render_service_demand(slug)
    if page is None:
        return HTMLResponse(
            "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
            "<title>Service inconnu — Nokido</title>"
            "<link rel='stylesheet' href='/static/nokido.css'></head>"
            "<body><main style='padding:32px'><h1>Service inconnu</h1>"
            "<p><a href='/hub'>Retour au portail</a></p></main></body></html>",
            status_code=404,
        )
    return page
