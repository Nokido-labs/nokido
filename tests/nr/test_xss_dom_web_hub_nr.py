"""NR CodeQL js/xss-through-dom (19/12) : rag_stream.html et service_demand.js.

- rag_stream.html : la saisie `q` n'entre jamais dans une affectation innerHTML (template `${q}`).
- service_demand.js : la cible lue dans data-target passe par cibleSure, qui n'admet que http: et https:.
Negatif : le detecteur mord sur l'ancienne ligne de rag_stream et sur une lecture directe de data-target.
Famille (19/12, job_cb6bdfad6ebf) : toute interpolation ${...} d'un gabarit innerHTML/outerHTML/insertAdjacentHTML du
web_hub est soit echappee (esc, escapeHtml, encodeURIComponent, Number, remplacement &<>...), soit RELUE et listee
dans RELUES (numerique, constante, chaine deja construite avec esc). Toute nouvelle interpolation brute fait echouer.
"""
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "app" / "web_hub"
INNER_Q = re.compile(r"innerHTML\s*=\s*`[^`]*\$\{\s*q\s*\}", re.S)
CIBLE_DIRECTE = re.compile(r"var\s+target\s*=\s*root\.getAttribute\(\s*\"data-target\"\s*\)")


def test_rag_stream_saisie_hors_innerhtml():
    assert not INNER_Q.search((WEB / "rag_stream.html").read_text(encoding="utf-8"))


def test_service_demand_cible_filtree_http_s():
    js = (WEB / "static" / "service_demand.js").read_text(encoding="utf-8")
    assert not CIBLE_DIRECTE.search(js), "data-target lu sans cibleSure"
    assert re.search(r"var\s+target\s*=\s*cibleSure\(", js)
    corps = js[js.index("function cibleSure"):][:400]
    assert '"http:"' in corps and '"https:"' in corps and 'return ""' in corps.replace("'", '"')


GABARIT = re.compile(r"(innerHTML|outerHTML|insertAdjacentHTML)\s*(\+?=|\()\s*`([^`]*)`", re.S)
INTERP = re.compile(r"\$\{([^}]*)\}")
ECHAPPEE = re.compile(r"^\s*(esc|escape|escapeHtml|escHtml|_esc|htmlEscape|encodeURIComponent|Number|parseInt|"
                      r"parseFloat)\s*\(|toFixed\(|\.replace\(/\[&<>")
RELUES = {  # relues le 19/12 : numerique, constante, ou chaine deja construite avec esc
    "graph_viz.html": {"x.n_files", "x.n_edges", "x.scan_duration_s"},
    "postal.html": {"E", "Nn", "t", "line", "d.agent?(' · <b>'+esc(d.agent)+'</b>'):''"},
    "rag_dashboard.html": {"d.tokens.toLocaleString()"},
    "rag_stream.html": {"data.total", "dt", "n"},
    "swarm.html": {"c"},
}


def interpolations_brutes(texte: str) -> list[str]:
    return [e.strip() for m in GABARIT.finditer(texte) for e in INTERP.findall(m.group(3)) if not ECHAPPEE.search(e)]


def test_famille_innerhtml_aucune_interpolation_brute_non_relue():
    ecarts = []
    for p in sorted(WEB.rglob("*")):
        if p.suffix not in (".html", ".js", ".py") or "node_modules" in p.parts:
            continue
        brutes = interpolations_brutes(p.read_text(encoding="utf-8", errors="replace"))
        ecarts += ["%s: %s" % (p.name, e) for e in brutes if e not in RELUES.get(p.name, set())]
    assert ecarts == [], ecarts


def test_detecteurs_mordent_sur_les_anciennes_formes():
    assert interpolations_brutes("tr.innerHTML = `<td><code>${e.entity_id}</code></td><td>${e.actor}</td>`;") == [
        "e.entity_id", "e.actor"]
    assert interpolations_brutes("s.innerHTML = `ERR: ${data.error}`") == ["data.error"]
    assert interpolations_brutes("s.innerHTML = `ERR: ${escapeHtml(String(data.error))} ${esc(e.actor)}`") == []
    assert INNER_Q.search('status.innerHTML = `<span>streaming</span> query=<code>${q}</code>`;')
    assert CIBLE_DIRECTE.search('var target = root.getAttribute("data-target") || "";')
