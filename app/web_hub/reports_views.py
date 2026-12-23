# -*- coding: utf-8 -*-
"""Rapports : journaux centralises par categorie (logs/), filtre et lecture fenetree.

  GET /reports, /reports/      page HTML (nokido.css partage, menu commun NavCommune)
  GET /api/reports/liste       fichiers de logs/ classes par categorie (JSON)
  GET /api/reports/fenetre     fenetre d'un fichier : offset (lignes sautees) + limit

Un fichier n'est JAMAIS livre en entier : fenetre bornee (plafond FENETRE_PLAFOND),
chaque ligne porte son numero 1-based (citation fichier:ligne), drapeau `a_suite`.
Le nombre de lignes n'est compte que sous COMPTE_MAX_OCTETS (sinon « — »).
Toute donnee est mesuree depuis logs/ ; absente = « — » + raison, jamais de demo.
"""
from __future__ import annotations

import asyncio
from collections import deque
import html
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse

router = APIRouter(tags=["reports"])

ROOT = Path(__file__).resolve().parents[2]
try:  # 10/12 : cliquet racine des donnees -- donnees via racine_donnees()
    from nokido_agent.app.forge_db_path import racine_donnees as _racine_donnees
except ImportError:
    from app.forge_db_path import racine_donnees as _racine_donnees
LOGS_DIR = _racine_donnees() / "logs"

# 11/12 : /reports/ rendait UNE ligne + UN bouton par journal (12 690 elements interactifs, 918 336 car. ;
# run 48772431316, capture impossible, page figee). Borne PAR CATEGORIE, les plus recents ; le reste se
# parcourt par GET /api/reports/liste?categorie=..&offset=..&limit=.. ou ?q=.. (jamais masque en silence).
MAX_ROWS_PAR_CAT = 20  # owner 11/12 : les 20 plus recents par categorie, le reste par « Voir tout »
LISTE_LIMITE_DEFAUT = 100
LISTE_LIMITE_PLAFOND = 500
FENETRE_DEFAUT = 60
FENETRE_PLAFOND = 200
FENETRE_OFFSET_PLAFOND = 10_000
FENETRE_MAX_OCTETS = 512 * 1024
FENETRE_MAX_LIGNE_OCTETS = 8192
# 24/11 : 20 Mo -> 1 Mo. Mesure : logs/ = 12 626 fichiers, 209 Mo relus a CHAQUE affichage (6,4 s puis 12 s ;
# sonde N10 : /reports RENDU_FIGE). Au-dela, « — » ; la lecture fenetree du fichier reste disponible.
COMPTE_MAX_OCTETS = 1024 * 1024
# Compte memorise par (chemin, taille, mtime_ns) : un journal inchange n'est jamais relu.
_COMPTES: dict = {}
# 26/11 : cache memoire vide apres reboot -> 12 597 journaux ouverts d'un coup, 47,4 s a froid (job_96471252ac53),
# sonde RENDU_FIGE (delai 20 s). Un rendu ne compte que pendant ce budget ; les journaux restants restent « — »
# (INCONNU), leur nombre est rendu (`non_comptes`) et le rendu suivant reprend ou il s'est arrete.
BUDGET_COMPTE_S = 4.0
_EXTENSIONS = (".log", ".jsonl", ".txt")

CATEGORIE_ORDRE = ["organe", "service", "securite", "ci", "delegations"]
CATEGORIE_LABELS = {"organe": "Organes", "service": "Services", "securite": "Securite",
                    "ci": "CI", "delegations": "Delegations"}
# Mots-cles compares a des JETONS du nom (decoupe sur non-alphanumerique) : « ci » ne
# s'accroche donc pas a n'importe quel mot qui le contient.
_MOTS = {
    "organe": {"organe", "organes", "pouls", "heartbeat", "anatomie", "vital", "vitals"},
    "service": {"service", "services", "monitor", "superviseur", "supervisor", "watcher"},
    "securite": {"securite", "security", "audit", "ctf", "exploit", "recon", "immunite"},
    "ci": {"ci", "pipeline", "build", "workflow", "github", "actions"},
    "delegations": {"delegation", "delegations", "delegate", "tache", "taches", "task",
                    "tasks", "acp", "swarm"},
}


def _categorie_de(nom: str) -> str:
    jetons = set(re.split(r"[^a-z0-9]+", nom.lower()))
    for cat in CATEGORIE_ORDRE:
        if jetons & _MOTS[cat]:
            return cat
    return "autre"


def _resoudre(chemin: str) -> Path:
    """`chemin` (avec ou sans prefixe logs/) resolu sous LOGS_DIR ; sortie d'arbre refusee."""
    rel = chemin.replace("\\", "/")
    if rel.startswith("logs/"):
        rel = rel[5:]
    base = LOGS_DIR.resolve()
    cible = (base / rel).resolve()
    cible.relative_to(base)  # ValueError si hors logs/
    return cible


def _compter_lignes(p: Path, taille: int, mtime_ns: int = 0) -> int | None:
    if taille > COMPTE_MAX_OCTETS:
        return None
    cle = (str(p), int(taille), int(mtime_ns))
    if mtime_ns and cle in _COMPTES:
        return _COMPTES[cle]
    try:
        n, dernier = 0, b"\n"
        with open(p, "rb") as f:
            while True:
                bloc = f.read(1 << 20)
                if not bloc:
                    break
                n += bloc.count(b"\n")
                dernier = bloc[-1:]
        total = n + (0 if dernier == b"\n" else 1)
    except OSError:  # muet-ok : journal illisible -> compte INCONNU affiche « — », jamais 0 (UNKNOWN != NO)
        return None
    if mtime_ns:
        _COMPTES[cle] = total
    return total


def _lister() -> dict[str, Any]:
    fichiers: list[dict[str, Any]] = []
    echeance = time.monotonic() + BUDGET_COMPTE_S
    non_comptes = 0
    if LOGS_DIR.is_dir():
        # 11/12 : UN parcours (os.scandir rend type, taille et date avec l'entree). iterdir + is_file + stat interrogeait le
        # disque par fichier : 1,4 a 4,4 s par affichage pour 12 648 journaux, contre 0,04 s. Reserve : sous Windows, la
        # taille d'un journal encore ouvert en ecriture peut dater de sa derniere fermeture ; « Ouvrir » lit le fichier reel.
        with os.scandir(LOGS_DIR) as it:
            entrees = sorted(it, key=lambda e: e.name)
        for e in entrees:
            p = LOGS_DIR / e.name
            try:
                if p.suffix.lower() not in _EXTENSIONS or not e.is_file():
                    continue
                st = e.stat()
            except OSError:  # muet-ok : journal disparu pendant le parcours (rotation) -> simplement absent de la liste
                continue
            cle = (str(p), int(st.st_size), int(st.st_mtime_ns))
            if cle in _COMPTES or st.st_size > COMPTE_MAX_OCTETS or time.monotonic() < echeance:
                lignes = _compter_lignes(p, st.st_size, st.st_mtime_ns)
            else:
                lignes = None
                non_comptes += 1
            fichiers.append({
                "categorie": _categorie_de(p.name),
                "nom": p.name,
                "chemin": "logs/" + p.name,
                "taille": st.st_size,
                "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "mtime_ts": st.st_mtime,
                "lignes": lignes,
            })
    fichiers.sort(key=lambda f: (CATEGORIE_ORDRE.index(f["categorie"])
                                 if f["categorie"] in CATEGORIE_ORDRE else 99, f["nom"]))
    return {"total_fichiers": len(fichiers),
            "total_lignes": sum(f["lignes"] or 0 for f in fichiers),
            "non_comptes": non_comptes,
            "categories": CATEGORIE_LABELS, "fichiers": fichiers}


@router.get("/api/reports/liste")
async def api_liste(categorie: str = "", q: str = "", offset: int = 0, limit: int = 0) -> JSONResponse:
    """Sans parametre : tout (contrat historique). Avec `categorie`, `q` (sous-chaine du nom),
    `offset` ou `limit` : sous-ensemble du plus recent au plus ancien, plus `total_filtre` exact."""
    d = await asyncio.to_thread(_lister)
    categorie, q = str(categorie or ""), str(q or "").strip().lower()
    offset, limit = max(0, int(offset or 0)), int(limit or 0)
    if not (categorie or q or offset or limit):
        return JSONResponse(d)
    sel = [f for f in d["fichiers"]
           if (not categorie or f["categorie"] == categorie) and (not q or q in f["nom"].lower())]
    sel.sort(key=lambda f: (-f.get("mtime_ts", 0), f["nom"]))
    limit = LISTE_LIMITE_DEFAUT if limit <= 0 else min(limit, LISTE_LIMITE_PLAFOND)
    d = dict(d)
    d.update({"fichiers": sel[offset:offset + limit], "total_filtre": len(sel),
              "offset": offset, "limit": limit, "categorie": categorie, "q": q})
    return JSONResponse(d)


def _lire_ligne_bornee(f, max_ligne: int, restant: int) -> tuple[str | None, int, bool]:
    """Lit une ligne bornee en octets depuis `f` ; retourne (texte|None si EOF, octets_lus, tronquee)."""
    if restant <= 0:
        return None, 0, False
    limite = min(max_ligne, restant)
    raw = f.readline(limite)
    if not raw:
        return None, 0, False
    lus = len(raw)
    tronquee = False
    if not raw.endswith(b"\n") and len(raw) == limite:
        tronquee = True
        while lus < restant:
            morceau = f.readline(min(65536, restant - lus))
            if not morceau:
                break
            lus += len(morceau)
            if morceau.endswith(b"\n"):
                break
        texte = raw.decode("utf-8", errors="replace") + " ... [ligne tronquee]"
    else:
        texte = raw.rstrip(b"\r\n").decode("utf-8", errors="replace")
    return texte, lus, tronquee


def _lire_fenetre(
    chemin: str,
    offset: int = 0,
    limit: int = FENETRE_DEFAUT,
    depuis_fin: bool = False,
) -> tuple[dict[str, Any], int]:
    """Lecture bornee (octets, lignes et longueur de ligne) destinee a tourner hors boucle."""
    try:
        p = _resoudre(chemin)
    except ValueError:
        return {"erreur": "chemin hors logs/"}, 400
    if not p.is_file():
        return {"erreur": "fichier introuvable"}, 404
    offset = max(0, int(offset))
    if offset > FENETRE_OFFSET_PLAFOND:
        return {"erreur": "offset hors borne (max %d)" % FENETRE_OFFSET_PLAFOND}, 400
    limit = max(1, min(int(limit), FENETRE_PLAFOND))

    lignes: list[dict[str, Any]] = []
    vu = 0
    a_suite = False
    tronque = False
    octets_lus = 0

    try:
        if depuis_fin:
            taille = p.stat().st_size
            depart = max(0, taille - FENETRE_MAX_OCTETS)
            tronque = depart > 0
            tampon: deque[tuple[int, str]] = deque(maxlen=offset + limit + 1)
            with open(p, "rb") as f:
                if depart > 0:
                    f.seek(depart)
                    # Ecarte la premiere ligne potentiellement coupee au milieu
                    discard = f.readline(FENETRE_MAX_OCTETS)
                    octets_lus += len(discard)
                idx = 0
                while octets_lus < FENETRE_MAX_OCTETS:
                    texte, lus, ligne_tronq = _lire_ligne_bornee(
                        f, FENETRE_MAX_LIGNE_OCTETS, FENETRE_MAX_OCTETS - octets_lus
                    )
                    if texte is None:
                        break
                    octets_lus += lus
                    tronque = tronque or ligne_tronq
                    idx += 1
                    tampon.append((idx, texte))
            toutes = list(tampon)
            fin = len(toutes) - offset if offset else len(toutes)
            debut = max(0, fin - limit)
            sel = toutes[debut:max(0, fin)]
            lignes = [{"numero": num, "texte": txt} for num, txt in sel]
            vu = idx
            a_suite = tronque or debut > 0
            return {
                "chemin": "logs/" + p.name,
                "nom": p.name,
                "offset": offset,
                "limit": limit,
                "total_lignes": vu,
                "total_exact": not tronque,
                "a_suite": a_suite,
                "tronque": tronque,
                "depuis_fin": True,
                "lignes": lignes,
            }, 200

        with open(p, "rb") as f:
            while True:
                restant = FENETRE_MAX_OCTETS - octets_lus
                if restant <= 0:
                    if f.read(1):
                        a_suite = True
                        tronque = True
                    break
                texte, lus, ligne_tronq = _lire_ligne_bornee(f, FENETRE_MAX_LIGNE_OCTETS, restant)
                if texte is None:
                    break
                octets_lus += lus
                tronque = tronque or ligne_tronq
                vu += 1
                if vu <= offset:
                    continue
                if vu > offset + limit:
                    a_suite = True
                    break
                lignes.append({"numero": vu, "texte": texte})
    except OSError as exc:
        return {"erreur": "lecture impossible (%s)" % type(exc).__name__}, 500

    # total_lignes : exact si le fichier a ete lu jusqu'au bout sans troncature.
    return {
        "chemin": "logs/" + p.name,
        "nom": p.name,
        "offset": offset,
        "limit": limit,
        "total_lignes": vu,
        "total_exact": not a_suite and not tronque,
        "a_suite": a_suite,
        "tronque": tronque,
        "lignes": lignes,
    }, 200


@router.get("/api/reports/fenetre")
async def api_fenetre(
    chemin: str,
    offset: int = 0,
    limit: int = FENETRE_DEFAUT,
    depuis_fin: bool = False,
) -> JSONResponse:
    """Lignes offset+1 .. offset+limit (1-based) ou fenetre depuis la fin. Execution hors boucle."""
    payload, code = await asyncio.to_thread(_lire_fenetre, chemin, offset, limit, depuis_fin)
    return JSONResponse(payload, status_code=code)


def _e(t: Any) -> str:
    return html.escape(str(t), quote=True)


def _taille(o: int) -> str:
    if o >= 1_048_576:
        return "%.2f Mo" % (o / 1_048_576)
    return "%.1f Ko" % (o / 1024) if o >= 1024 else "%d o" % o


@router.get("/reports")
@router.get("/reports/")
def page_reports() -> HTMLResponse:
    d = _lister()
    par_cat: dict[str, list[dict[str, Any]]] = {c: [] for c in CATEGORIE_ORDRE + ["autre"]}
    for f in d["fichiers"]:
        par_cat[f["categorie"]].append(f)
    blocs = []
    for cat in CATEGORIE_ORDRE + ["autre"]:
        label = CATEGORIE_LABELS.get(cat, "Autres")
        rows = par_cat[cat]
        if not rows:
            blocs.append(
                '<section class="nk-rep-cat" id="cat-%s" data-cat="%s"><div class="nk-rep-cat-head">%s</div>'
                '<p class="nk-rep-empty">— aucun journal de cette categorie dans logs/</p></section>'
                % (cat, cat, _e(label)))
            continue
        total_cat = len(rows)
        rows = sorted(rows, key=lambda f: (-f.get("mtime_ts", 0), f["nom"]))[:MAX_ROWS_PAR_CAT]
        borne = total_cat > len(rows)
        compte = ("%d sur %d" % (len(rows), total_cat)) if borne else ("%d" % total_cat)
        voir_tout = (' · <a href="/api/reports/liste?categorie=%s&amp;offset=%d&amp;limit=%d">Voir tout (%d autres, JSON pagine)</a>'
                     % (cat, len(rows), LISTE_LIMITE_PLAFOND, total_cat - len(rows))) if borne else ""
        tr = "".join(
            '<tr><td><code>%s</code></td><td>%s</td><td>%s</td><td>%s</td>'
            '<td><button class="laforge-btn laforge-btn-ghost" data-action="ouvrir" data-chemin="%s">Ouvrir</button></td></tr>'
            % (_e(f["nom"]), _taille(f["taille"]), _e(f["mtime"]),
               ("%d" % f["lignes"]) if f["lignes"] is not None else "— (trop gros)", _e(f["chemin"]))
            for f in rows)
        blocs.append(
            '<section class="nk-rep-cat" id="cat-%s" data-cat="%s"><div class="nk-rep-cat-head">%s · %s fichier(s)%s</div>'
            '<table class="laforge-table nk-table-dense"><thead><tr><th>Fichier</th><th>Taille</th>'
            '<th>Modifie</th><th>Lignes</th><th></th></tr></thead><tbody>%s</tbody></table></section>'
            % (cat, cat, _e(label), compte, voir_tout, tr))
    tabs = "".join('<button class="nk-tab-rep%s" data-filtre="%s">%s</button>'
                   % (" is-active" if c == "tout" else "", c, "Tout" if c == "tout" else CATEGORIE_LABELS[c])
                   for c in ["tout"] + CATEGORIE_ORDRE)
    return HTMLResponse(_PAGE.replace("@@TOTAL@@", str(d["total_fichiers"]))
                        .replace("@@LIGNES@@", str(d["total_lignes"]) if not d["non_comptes"] else
                                 ">= %d (%d journaux pas encore comptes)" % (d["total_lignes"], d["non_comptes"]))
                        .replace("@@TABS@@", tabs).replace("@@BLOCS@@", "".join(blocs)))


_PAGE = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Rapports - Journaux centralises - Nokido</title>
<link rel="stylesheet" href="/static/nokido.css">
<style>
.nk-rep-wrap{max-width:1300px;margin:0 auto;padding:16px 20px}
.nk-rep-head{display:flex;align-items:baseline;gap:14px;margin-bottom:14px;flex-wrap:wrap}
.nk-rep-title{font-size:16px;font-weight:700;color:var(--purple)}
.nk-rep-metrique{font-size:12px;color:var(--text-dim)}
.nk-tabs-rep{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.nk-tab-rep{padding:7px 14px;font-size:12px;background:transparent;border:1px solid var(--border);border-radius:6px;color:var(--text-dim);cursor:pointer}
.nk-tab-rep.is-active{color:var(--purple);border-color:var(--purple)}
.nk-rep-cat{margin-top:12px;border:1px solid var(--border);border-radius:8px;overflow:hidden}
.nk-rep-cat.is-cache{display:none}
.nk-rep-cat-head{padding:8px 14px;background:var(--bg-1);font-weight:600;font-size:12.5px}
.nk-rep-empty{color:var(--text-dim);padding:10px 14px;font-size:12.5px}
.nk-viewer{margin-top:14px;border:1px solid var(--border);border-radius:8px;overflow:hidden;display:none}
.nk-viewer.is-visible{display:block}
.nk-viewer-head{padding:8px 14px;background:var(--bg-1);display:flex;gap:10px;font-size:12px;flex-wrap:wrap}
.nk-viewer-pre{padding:10px 14px;overflow:auto;max-height:460px;background:#0b0e11;color:#c9d1d9;font-family:monospace;font-size:12px}
.nk-viewer pre{margin:0}
.nk-viewer .ln{color:var(--text-dim);display:inline-block;min-width:5ch;user-select:none}
.nk-pager{padding:6px 14px;background:var(--bg-1);display:flex;gap:8px;align-items:center;font-size:12px}
.nk-source{font-size:10.5px;color:var(--text-dim);font-family:monospace;padding:6px 14px}
.nk-erreur{color:var(--red);font-size:12.5px;padding:0 14px}
</style></head><body>
<div class="nk-rep-wrap">
  <div class="nk-rep-head">
    <div class="nk-rep-title">Rapports - Journaux centralises</div>
    <div class="nk-rep-metrique"><strong>@@TOTAL@@</strong> fichier(s) · <strong>@@LIGNES@@</strong> ligne(s) comptees</div>
    <div class="nk-rep-metrique">Source : <code>logs/</code> (cite fichier:ligne)</div>
  </div>
  <div class="nk-tabs-rep">@@TABS@@</div>
  <div id="nk-rep-liste">@@BLOCS@@</div>
  <div class="nk-viewer" id="nk-viewer">
    <div class="nk-viewer-head"><span id="v-nom">-</span><span id="v-compteur">-</span></div>
    <div class="nk-viewer-pre" id="v-pre"></div>
    <div class="nk-pager">
      <button id="v-prev" disabled>&laquo; Precedent</button>
      <span id="v-range">-</span>
      <button id="v-next" disabled>Suivant &raquo;</button>
      <span style="margin-left:auto;color:var(--text-dim);font-size:11px">fenetre bornee - jamais fichier entier</span>
    </div>
    <div class="nk-source" id="v-source-line">fichier:ligne</div>
    <div id="v-erreur" class="nk-erreur"></div>
  </div>
</div>
<script>
(function () {
  var courant = null, offset = 0, LIMIT = 60;
  var onglets = document.querySelectorAll('[data-filtre]');
  onglets.forEach(function (btn) {
    btn.addEventListener('click', function () {
      onglets.forEach(function (b) { b.classList.remove('is-active'); });
      btn.classList.add('is-active');
      var f = btn.getAttribute('data-filtre');
      document.querySelectorAll('.nk-rep-cat').forEach(function (s) {
        s.classList.toggle('is-cache', !(f === 'tout' || s.getAttribute('data-cat') === f));
      });
    });
  });
  document.querySelectorAll('[data-action="ouvrir"]').forEach(function (btn) {
    btn.addEventListener('click', function () { courant = btn.getAttribute('data-chemin'); offset = 0; charger(); });
  });
  function esc(t) { return String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
  function charger() {
    var $ = function (i) { return document.getElementById(i); };
    $('nk-viewer').classList.add('is-visible');
    $('v-erreur').textContent = '';
    fetch('/api/reports/fenetre?chemin=' + encodeURIComponent(courant) + '&offset=' + offset + '&limit=' + LIMIT)
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.erreur) { $('v-erreur').textContent = d.erreur; $('v-pre').innerHTML = ''; return; }
        var l = d.lignes || [];
        $('v-nom').textContent = d.chemin;
        $('v-compteur').textContent = l.length ? ('lignes ' + l[0].numero + '-' + l[l.length-1].numero +
            (d.total_exact ? ' sur ' + d.total_lignes : ' (suite)')) : '- (fenetre vide)';
        $('v-range').textContent = 'offset ' + d.offset + ' / limit ' + d.limit;
        $('v-pre').innerHTML = '<pre>' + l.map(function (x) {
          return '<span class="ln">' + x.numero + '</span>' + esc(x.texte); }).join('\\n') + '</pre>';
        $('v-source-line').textContent = l.length ? (d.chemin + ':' + l[0].numero + '-' + l[l.length-1].numero) : '-';
        $('v-prev').disabled = d.offset <= 0;
        $('v-next').disabled = !d.a_suite;
      })
      .catch(function () { $('v-erreur').textContent = 'erreur de chargement'; });
  }
  document.getElementById('v-prev').addEventListener('click', function () { offset = Math.max(0, offset - LIMIT); charger(); });
  document.getElementById('v-next').addEventListener('click', function () { offset += LIMIT; charger(); });
})();
</script>
</body></html>"""
