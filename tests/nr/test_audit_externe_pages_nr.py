# -*- coding: utf-8 -*-
"""NR audit externe v0.21.0 (Z.ai, 2026-11-13) : pages du web hub.

B5  llm_debate.html  : la constante du jeton masquait le compteur de jetons (`tok`).
B9  anatomy.html     : le dialogue de levee du kill switch promettait l'inverse du POST.
B11 postal.html      : donnees d'evenements posees par innerHTML sans echappement
                       (or /api/events/publish est joignable sans session).
S6  nokido_vitals.js : cles et valeurs concatenees brutes avant innerHTML.

Les pages sont du HTML/JS statique : le NR lit le source (aucun navigateur, aucun reseau).
"""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "app" / "web_hub"


def _lire(nom: str) -> str:
    return (WEB / nom).read_text(encoding="utf-8")


def test_llm_debate_le_jeton_ne_masque_plus_le_compteur():
    src = _lire("llm_debate.html")
    assert "const tok = document.querySelector('meta" not in src
    assert "const bearer = document.querySelector('meta[name=\"laforge-bearer\"]')" in src
    # la condition de l'en-tete porte sur le jeton, pas sur l'element compteur (toujours vrai)
    assert '...(bearer ? {"Authorization": "Bearer " + bearer' in src
    assert "(tok ? {" not in src
    # le compteur reste alimente par l'element [data-tokens]
    assert 'root.querySelector("[data-tokens]")' in src
    assert "tok.textContent" in src


def test_anatomy_le_dialogue_de_levee_dit_ce_que_fait_le_post():
    src = _lire("anatomy.html")
    m = re.search(r"async function releaseKillSwitch\(\)\s*\{(.*?)\n\}", src, re.S)
    assert m, "releaseKillSwitch introuvable"
    corps = m.group(1)
    assert "préservés" not in corps
    assert "STANDARD" in corps.split("fetch(")[0], "le dialogue doit annoncer le niveau STANDARD"
    assert 'level: "STANDARD", lock: false' in corps


_BRUTES_INTERDITES = (
    "m.from", "m.to", "m.body||''", "m.channel||meta(m.from).ch", "st", "TK[st]||st",
    "a.name", "a.last", "ev.kind", "n.slice(0,9)",
)


def test_postal_aucune_donnee_d_evenement_brute_dans_le_html():
    src = _lire("postal.html")
    assert 'const esc = s => String(s ?? "")' in src
    for expr in _BRUTES_INTERDITES:
        assert "${%s}" % expr not in src, "interpolation brute : ${%s}" % expr
    assert "'+d.agent+'" not in src
    assert "${a.act||" not in src
    assert ".map(k=>k+'='+String(d[k])" not in src
    # 09/12 : le Chat (23/11, 5cf78b27d) rend `esc(m.from||'?')` -- toujours echappe, plus le litteral exact.
    # On exige l'ECHAPPEMENT (esc( suivi de l'expression), pas une forme d'ecriture.
    for attendu in ("esc(m.from", "esc(m.to", "esc(a.name)", "esc(a.act)", "esc(ev.kind)",
                    "esc(d.agent)", "esc(n.slice(0,9))", "esc(st)"):
        assert attendu in src, "echappement manquant : %s" % attendu
    for brut in ("${m.from", "${m.to"):
        assert brut not in src, "interpolation brute : %s" % brut
    # les deux rendus de `ev.kind` (essaim, journal) passent par esc
    assert src.count("${esc(ev.kind)}") == 2


def test_vitals_cles_et_valeurs_echappees_sans_effacer_zero():
    src = _lire("static/nokido_vitals.js")
    assert "esc(k)" in src and "esc(vs)" in src
    assert "'<span class=\"lf-k\">' + k + '</span>'" not in src
    # `s || ""` effacerait 0 et false : seule l'absence devient vide
    assert 'String(s || "")' not in src
    assert 'String(s == null ? "" : s)' in src
