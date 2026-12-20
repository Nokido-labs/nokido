# -*- coding: utf-8 -*-
"""Statistique publique de la vitrine : une petite carte SVG en bas du README de Nokido-labs/nokido.

Lance par l'Action quotidienne du depot PUBLIC (.github/workflows/stats-publiques.yml, decision owner
2026-10-13), stdlib seule. Archive dans la branche `stats` (GitHub ne garde le trafic que 14 jours
glissants) et rend `stats.svg`, que le bas du README affiche.

Sources, chacune DITE quand elle manque -- jamais un zero de remplacement :
- trafic (vues, visiteurs, clones) : API GitHub, jeton `STATS_TOKEN` (acces en lecture a
  l'administration du depot) ; sans jeton -> « trafic non mesure » ;
- clones de NOS CI : runs du workflow d'installation sur le depot public (chacun clone le depot) --
  sans cette correction, 248 clones en 14 jours se liraient comme 248 lecteurs ;
- telechargements PyPI 30 jours (pypistats.org), etoiles ;
- GLOBAL (owner 15/10 : « des stats globales, du reel pour PyPI, nos CI deduites du total ») : serie PyPI journaliere
  HORS MIROIRS archivee jour par jour (cumul depuis le premier jour connu, au-dela des 180 j de pypistats) ;
  telechargements de NOS CI deduits run par run (TIRAGES_PAR_JOB, lu dans le code des workflows) ; cumul des assets
  des releases GitHub, nos imports de pack deduits. Ce qui ne peut pas etre deduit est DIT (installations locales,
  spec illisible), jamais devine ;
- taille de l'organisme : le tampon `<!-- STATS:... -->` que tools/forge_post_commit.py ecrit deja
  dans le README -- relu, jamais recalcule (un seul producteur).

    python tools/forge_stats_publiques.py --depot Nokido-labs/nokido --sortie stats/ [--readme README.md]
"""
from __future__ import annotations

__FORGE_COLOR__ = "infra/deploy : statistique publique de la vitrine (trafic GitHub, PyPI, tampon STATS)"

import argparse
import datetime as _dt
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

PAQUETS = ("nokido-agent", "netcfg-agent", "netcfg-agent-mcp")
WORKFLOW_INSTALL = "installation-complete.yml"
WORKFLOW_RELEASE = "release.yml"
# Ce que CHAQUE job de nos CI publiques tire de PyPI ou des releases, sur un runner neuf (lu dans le code le 15/10) :
# installation-complete -> `pip install -e .` du clone + `_pack` (asset de release) ; organisme -> requirements-
# organisme.txt (netcfg-agent, netcfg-agent-mcp) ; paquet -> extra [organisme] (idem) + nokido-agent SI la spec vient de
# PyPI (sinon la wheel du clone). release.yml : l'etape « PyPI sert-il... » telecharge la wheel publiee.
TIRAGES_PAR_JOB = {
    "Installation complete": {"pack": 1},
    "Organisme complet": {"netcfg-agent": 1, "netcfg-agent-mcp": 1},
    "Parcours paquet": {"netcfg-agent": 1, "netcfg-agent-mcp": 1},
}
_SPEC = re.compile(r"SPEC_PAQUET:\s*(\S+)")
_TAMPON = re.compile(r"<!-- STATS:(?P<sha>\w+):(?P<date>[\d-]+) (?P<champs>[^>]*?) -->")
# Cible publique declaree (DIST-URL-001 dans tools/forge_dist_publish.py) ;
# surchargee par .github/workflows/miroirs-publics.yml si une cible litterale y figure.
CODEBERG_URL_DEFAUT = "https://codeberg.org/Naarob/nokido-public"
_CODEBERG_WF_DEFAUT = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "miroirs-publics.yml"
_CODEBERG_CIBLE_RX = re.compile(
    r"https://codeberg\.org/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?(?=[\s\"']|$)"
)
_CODEBERG_VAR_RX = re.compile(
    r"^\s*MIROIR_CODEBERG\s*:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\s*$", re.M
)


def _jeton(nom: str):
    """Le COFFRE fait autorite (poste de l'owner) ; l'environnement n'est qu'un repli -- le runner de l'Action
    GitHub n'a pas de coffre, il recoit le secret par `secrets.STATS_TOKEN` / `github.token`."""
    try:
        from nokido_agent.app.forge_secrets import get_secret

        valeur = get_secret(nom)
        if valeur:
            return valeur
    except Exception:  # noqa: BLE001 -- muet-ok : hors du poste, pas de coffre ; repli dit dans la docstring
        pass
    return os.environ.get(nom) or None


def _get_json(url: str, jeton: str | None = None):
    from urllib.parse import urlsplit
    hote = urlsplit(url).hostname or ""
    codeberg = hote == "codeberg.org" or hote.endswith(".codeberg.org")  # hote, pas sous-chaine
    accept = "application/json" if codeberg else "application/vnd.github+json"
    req = urllib.request.Request(url, headers={"Accept": accept,
                                               "User-Agent": "nokido-stats-publiques"})
    if jeton:
        req.add_header("Authorization", "Bearer " + jeton)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _essayer(url, jeton=None):
    """(donnees, None) ou (None, cause) : une source muette se nomme, elle ne vaut pas zero."""
    try:
        return _get_json(url, jeton), None
    except Exception as e:  # noqa: BLE001 -- la cause est rendue a l'appelant, jamais avalee
        return None, "%s: %s" % (type(e).__name__, str(e)[:120])


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401 -- on suit a la main, SANS le jeton
        return None


def _journal_job(api: str, job_id, jeton: str | None) -> str:
    """Journal d'un job. L'API redirige vers un stockage signe : on suit la redirection SANS le jeton (le transmettre
    a l'hote du blob le ferait refuser, et l'exposerait)."""
    req = urllib.request.Request("%s/actions/jobs/%s/logs" % (api, job_id),
                                 headers={"User-Agent": "nokido-stats-publiques"})
    if jeton:
        req.add_header("Authorization", "Bearer " + jeton)
    try:
        with urllib.request.build_opener(_SansRedirection).open(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        cible = e.headers.get("Location") if e.code in (301, 302, 303, 307, 308) else None
        if not cible:
            raise
        with urllib.request.urlopen(urllib.request.Request(cible, headers={"User-Agent": "nokido-stats-publiques"}),
                                    timeout=60) as r:
            return r.read().decode("utf-8", "replace")


def tirages_ci(api: str, jeton: str | None, deja: set, get=None, journal=None) -> tuple[dict, dict]:
    """({run_id: {jour, workflow, comptes, inconnus}}, manques) pour les runs TERMINES pas encore comptes.

    Un run deja dans l'archive n'est jamais recompte (idempotent d'un releve a l'autre). La spec du parcours paquet
    n'est lue dans le journal que pour un lancement manuel (un push construit toujours la wheel du clone) ; illisible,
    elle compte dans `inconnus`, jamais comme un telechargement ni comme zero."""
    get = get or _essayer
    journal = journal or _journal_job
    runs, manques = {}, {}
    for wf in (WORKFLOW_INSTALL, WORKFLOW_RELEASE):
        for page in range(1, 6):
            d, err = get("%s/actions/workflows/%s/runs?per_page=100&status=completed&page=%d" % (api, wf, page), jeton)
            if err:
                manques["ci:" + wf] = err
                break
            lot = d.get("workflow_runs") or []
            for run in lot:
                rid = str(run.get("id") or "")
                if not rid or rid in deja or run.get("status", "completed") != "completed":
                    continue
                jobs, err = get("%s/actions/runs/%s/jobs?per_page=100" % (api, rid), jeton)
                if err:
                    manques["ci:run:" + rid] = err
                    continue
                comptes, inconnus = {}, 0
                for job in jobs.get("jobs") or []:
                    if job.get("conclusion") in (None, "skipped", "cancelled") and not job.get("steps"):
                        continue
                    nom = job.get("name") or ""
                    if wf == WORKFLOW_RELEASE:
                        if any((s.get("name") or "").startswith("PyPI sert-il") and s.get("conclusion") == "success"
                               for s in job.get("steps") or []):
                            comptes["nokido-agent"] = comptes.get("nokido-agent", 0) + 1
                        continue
                    for prefixe, tirage in TIRAGES_PAR_JOB.items():
                        if nom.startswith(prefixe):
                            for p, n in tirage.items():
                                comptes[p] = comptes.get(p, 0) + n
                    if nom.startswith("Parcours paquet") and run.get("event") == "workflow_dispatch":
                        try:
                            m = _SPEC.search(journal(api, job.get("id"), jeton))
                        except Exception:  # noqa: BLE001 -- muet-ok : la spec illisible est COMPTEE dans inconnus
                            m = None
                        if m is None:
                            inconnus += 1
                        elif "nokido-agent" in m.group(1) and not m.group(1).endswith(".whl"):
                            comptes["nokido-agent"] = comptes.get("nokido-agent", 0) + 1
                runs[rid] = {"jour": (run.get("created_at") or "")[:10], "workflow": wf, "comptes": comptes,
                             "inconnus": inconnus}
            if len(lot) < 100:
                break
    return runs, manques


def _entier_ou_none(v: object) -> int | None:
    """Convertit un nombre mesure en int ou retourne None (jamais 0 par defaut ni bool)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(v)


def _depot_codeberg(workflow: Path | None = None) -> str:
    """Retourne <owner>/<repo> Codeberg depuis le workflow miroirs-publics ou la constante publique."""
    wf = workflow or _CODEBERG_WF_DEFAUT
    try:
        texte = wf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        texte = ""
    if texte:
        m = _CODEBERG_CIBLE_RX.search(texte) or _CODEBERG_VAR_RX.search(texte)
        if m:
            return m.group(1)
    return CODEBERG_URL_DEFAUT.split("codeberg.org/", 1)[1]


def _etats_codeberg(etoiles: int | None, forks: int | None, watchers: int | None,
                    archives_par_tag: dict | None, assets: dict | None) -> dict[str, str]:
    """Calcule l'etat (MESUREE / PARTIELLE / NON_MESUREE) de chaque metrique Codeberg."""
    etats = {
        "etoiles": "MESUREE" if etoiles is not None else "NON_MESUREE",
        "forks": "MESUREE" if forks is not None else "NON_MESUREE",
        "watchers": "MESUREE" if watchers is not None else "NON_MESUREE",
    }
    for kind in ("zip", "tar_gz"):
        cle = "archives_" + kind
        if not isinstance(archives_par_tag, dict) or not archives_par_tag:
            etats[cle] = "NON_MESUREE"
        else:
            n_ok = sum(
                1 for v in archives_par_tag.values()
                if isinstance(v, dict) and _entier_ou_none(v.get(kind)) is not None
            )
            if n_ok == len(archives_par_tag):
                etats[cle] = "MESUREE"
            elif n_ok > 0:
                etats[cle] = "PARTIELLE"
            else:
                etats[cle] = "NON_MESUREE"
    if etats["archives_zip"] == "MESUREE" and etats["archives_tar_gz"] == "MESUREE":
        etats["archives"] = "MESUREE"
    elif etats["archives_zip"] == "NON_MESUREE" and etats["archives_tar_gz"] == "NON_MESUREE":
        etats["archives"] = "NON_MESUREE"
    else:
        etats["archives"] = "PARTIELLE"
    if not isinstance(assets, dict):
        etats["assets"] = "NON_MESUREE"
    elif not assets:
        etats["assets"] = "MESUREE"
    else:
        n_ok = sum(1 for v in assets.values() if _entier_ou_none(v) is not None)
        if n_ok == len(assets):
            etats["assets"] = "MESUREE"
        elif n_ok > 0:
            etats["assets"] = "PARTIELLE"
        else:
            etats["assets"] = "NON_MESUREE"
    return etats


def _collecter_codeberg(depot_cb: str | None = None) -> tuple[dict, dict]:
    """Collecte les metriques Codeberg (API Forgejo publique, sans jeton) via _essayer."""
    depot_cb = depot_cb or _depot_codeberg()
    cb_api = "https://codeberg.org/api/v1/repos/" + depot_cb
    cb_manques: dict[str, str] = {}
    manques_globaux: dict[str, str] = {}

    meta, err = _essayer(cb_api)
    if err or (isinstance(meta, dict) and "message" in meta and "stars_count" not in meta):
        cause = err or str(meta.get("message"))[:120]
        cb_manques["depot"] = cause
        manques_globaux["codeberg_depot"] = cause
        etoiles = forks = watchers = None
    elif isinstance(meta, dict):
        etoiles = _entier_ou_none(meta.get("stars_count"))
        forks = _entier_ou_none(meta.get("forks_count"))
        watchers = _entier_ou_none(meta.get("watchers_count"))
    else:
        etoiles = forks = watchers = None

    rel, err = _essayer(cb_api + "/releases")
    if err or (isinstance(rel, dict) and "message" in rel):
        cause = err or str(rel.get("message"))[:120]
        cb_manques["releases"] = cause
        manques_globaux["codeberg_releases"] = cause
        assets = None
        assets_total = None
    elif not isinstance(rel, list):
        assets = None
        assets_total = None
    else:
        assets = {}
        for item in rel:
            if not isinstance(item, dict):
                continue
            for asset in item.get("assets") or []:
                if not isinstance(asset, dict):
                    continue
                nom = str(asset.get("name") or asset.get("id") or "(sans nom)")
                dc = _entier_ou_none(asset.get("download_count"))
                if dc is None:
                    assets.setdefault(nom, None)
                else:
                    prev = assets.get(nom)
                    assets[nom] = (prev if isinstance(prev, int) else 0) + dc
        if not assets:
            assets_total = 0
        elif any(isinstance(v, int) for v in assets.values()):
            assets_total = sum(v for v in assets.values() if isinstance(v, int))
        else:
            assets_total = None

    tags, err = _essayer(cb_api + "/tags")
    if err or (isinstance(tags, dict) and "message" in tags):
        cause = err or str(tags.get("message"))[:120]
        cb_manques["tags"] = cause
        manques_globaux["codeberg_tags"] = cause
        archives_par_tag = None
        archives_par_type: dict[str, int | None] = {"zip": None, "tar_gz": None}
    elif not isinstance(tags, list):
        archives_par_tag = None
        archives_par_type = {"zip": None, "tar_gz": None}
    else:
        archives_par_tag = {}
        for tag in tags:
            if not isinstance(tag, dict):
                continue
            nom_tag = str(tag.get("name") or tag.get("tag_name") or "(sans tag)")
            adc = tag.get("archive_download_count")
            if isinstance(adc, dict):
                zv = _entier_ou_none(adc.get("zip"))
                tv = _entier_ou_none(adc.get("tar_gz"))
            else:
                zv = tv = None
            archives_par_tag[nom_tag] = {"zip": zv, "tar_gz": tv}
        archives_par_type = {}
        for kind in ("zip", "tar_gz"):
            vals = [v[kind] for v in archives_par_tag.values() if isinstance(v.get(kind), int)]
            archives_par_type[kind] = sum(vals) if vals else None

    etats = _etats_codeberg(etoiles, forks, watchers, archives_par_tag, assets)
    return {
        "depot": depot_cb,
        "etoiles": etoiles,
        "forks": forks,
        "watchers": watchers,
        "archives_par_tag": archives_par_tag,
        "archives_par_type": archives_par_type,
        "assets": assets,
        "assets_total": assets_total,
        "manques": cb_manques,
        "etats": etats,
    }, manques_globaux


def collecter(depot: str, jeton: str | None, jeton_actions: str | None, readme: str = "",
              deja: set | None = None) -> dict:
    api = "https://api.github.com/repos/" + depot
    jour = _dt.date.today().isoformat()
    r: dict = {"date": jour, "depot": depot, "manques": {}}
    if jeton:
        for cle, chemin in (("vues", "/traffic/views"), ("clones", "/traffic/clones")):
            d, err = _essayer(api + chemin, jeton)
            if err:
                r["manques"][cle] = err
            else:
                serie = d.get("views") or d.get("clones") or []
                r[cle] = {x["timestamp"][:10]: [x["count"], x["uniques"]] for x in serie}
                r[cle + "_14j"] = {"count": d.get("count"), "uniques": d.get("uniques")}
    else:
        r["manques"]["trafic"] = "pas de jeton STATS_TOKEN : trafic NON mesure"
    meta, err = _essayer(api, jeton_actions)
    if err:
        r["manques"]["depot"] = err
    else:
        r["etoiles"] = meta.get("stargazers_count")
    runs, err = _essayer("%s/actions/workflows/%s/runs?per_page=100&created=>=%s" % (
        api, WORKFLOW_INSTALL, (_dt.date.today() - _dt.timedelta(days=14)).isoformat()), jeton_actions)
    if err:
        r["manques"]["runs_ci"] = err
    else:
        par_jour: dict = {}
        for run in runs.get("workflow_runs", []):
            j = run["created_at"][:10]
            par_jour[j] = par_jour.get(j, 0) + 1
        r["runs_ci"] = par_jour
    r["pypi_30j"], r["pypi_jours"] = {}, {}
    for p in PAQUETS:
        d, err = _essayer("https://pypistats.org/api/packages/%s/recent" % p)
        if err:
            r["manques"]["pypi:" + p] = err
        else:
            r["pypi_30j"][p] = (d.get("data") or {}).get("last_month")
        # Serie JOURNALIERE hors miroirs, ventilee par version de Python DECLAREE : pip et uv la declarent, les robots
        # (scanners, indexeurs) non. Mesure du 15/10 : nokido-agent 2 036 « hors miroirs » dont 1 976 sans Python
        # declare -- 60 installations reelles. Archivee jour par jour : cumul global au-dela des 180 j gardes.
        d, err = _essayer("https://pypistats.org/api/packages/%s/python_major?mirrors=false" % p)
        donnees = (d or {}).get("data") if not err else None
        if err or not isinstance(donnees, list):
            r["manques"]["pypi_global:" + p] = err or "reponse sans serie journaliere"
        else:
            r["pypi_jours"][p], r.setdefault("pypi_robots", {})[p] = {}, {}
            for x in donnees:
                if not x.get("date"):
                    continue
                cible = r["pypi_robots"][p] if x.get("category") in (None, "null") else r["pypi_jours"][p]
                cible[x["date"]] = cible.get(x["date"], 0) + int(x.get("downloads") or 0)
    rel, err = _essayer(api + "/releases?per_page=100", jeton_actions)
    if err or not isinstance(rel, list):
        r["manques"]["releases"] = err or "reponse sans liste de releases"
    else:
        par_version: dict[str, int] = {}
        for x in rel:
            if not isinstance(x, dict):
                continue
            dl = sum(int(a.get("download_count") or 0) for a in (x.get("assets") or []) if isinstance(a, dict))
            tag = str(x.get("tag_name") or x.get("name") or "(sans tag)")
            par_version[tag] = par_version.get(tag, 0) + dl
        r["releases"] = {
            "total": sum(a.get("download_count", 0) for x in rel for a in x.get("assets") or []),
            "n": len(rel),
            "par_version": par_version,
        }
    r["ci_runs"], manques_ci = tirages_ci(api, jeton_actions, deja or set())
    r["manques"].update(manques_ci)
    r["codeberg"], manques_cb = _collecter_codeberg()
    r["manques"].update(manques_cb)
    m = _TAMPON.search(readme or "")
    if m:
        champs = dict(kv.split("=", 1) for kv in m.group("champs").split() if "=" in kv)
        r["organisme"] = {"sha": m.group("sha"), "date": m.group("date"), **champs}
    return r


def fusionner(archive: dict, releve: dict) -> dict:
    """Archive par JOUR : la serie de 14 jours de chaque releve met a jour ses jours, le plus recent fait foi."""
    a = {"jours": dict(archive.get("jours") or {}), "dernier": releve}
    for cle in ("vues", "clones"):
        for jour, (n, u) in (releve.get(cle) or {}).items():
            a["jours"].setdefault(jour, {})[cle] = [n, u]
    for jour, n in (releve.get("runs_ci") or {}).items():
        a["jours"].setdefault(jour, {})["runs_ci"] = n
    for cle_releve, cle_jour in (("pypi_jours", "pypi"), ("pypi_robots", "pypi_robots")):
        for p, serie in (releve.get(cle_releve) or {}).items():
            for jour, n in serie.items():
                a["jours"].setdefault(jour, {}).setdefault(cle_jour, {})[p] = n
    a["ci_runs"] = {**(archive.get("ci_runs") or {}), **(releve.get("ci_runs") or {})}
    if isinstance(releve.get("codeberg"), dict) and releve.get("date"):
        a["jours"].setdefault(releve["date"], {})["codeberg"] = releve["codeberg"]
    return a


def global_pypi(archive: dict) -> dict:
    """Cumul GLOBAL hors miroirs, nos CI deduites. Un run de CI n'est deduit que s'il tombe dans la periode couverte
    par la serie du paquet (sinon on retirerait un telechargement jamais compte). Une deduction superieure au total
    n'est pas ecretee en silence : elle est rendue dans `incoherences`."""
    jours = archive.get("jours") or {}
    tot, depuis = {}, {}
    for j in sorted(jours):
        j_data = jours[j]
        if not isinstance(j_data, dict):
            continue
        pypi_d = j_data.get("pypi")
        if isinstance(pypi_d, dict):
            for p, n in pypi_d.items():
                if isinstance(n, (int, float)):
                    tot[p] = tot.get(p, 0) + int(n)
                    depuis.setdefault(p, j)
    ci, inconnus, pack = {}, 0, 0
    for run in (archive.get("ci_runs") or {}).values():
        if not isinstance(run, dict):
            continue
        inconnus += run.get("inconnus", 0)
        comptes = run.get("comptes")
        if isinstance(comptes, dict):
            for p, n in comptes.items():
                if p == "pack":
                    pack += n
                elif p in depuis and run.get("jour", "") >= depuis[p]:
                    ci[p] = ci.get(p, 0) + n
    reels = {p: tot[p] - ci.get(p, 0) for p in tot}
    sans_python = sum(
        int(n)
        for j in jours.values()
        if isinstance(j, dict)
        for cle_cat in ("pypi_robots", "pypi_sans_python")
        if isinstance(j.get(cle_cat), dict)
        for n in j[cle_cat].values()
        if isinstance(n, (int, float))
    )
    return {"depuis": min(depuis.values()) if depuis else None, "total": sum(tot.values()) if tot else None,
            "sans_version_python": sans_python,
            "ci": sum(ci.values()), "reel": sum(reels.values()) if tot else None,
            "par_paquet": {p: {"total": tot[p], "ci": ci.get(p, 0), "reel": reels[p]} for p in tot},
            "pack_ci": pack, "inconnus": inconnus, "incoherences": [p for p, v in reels.items() if v < 0]}


MIROIRS_CONNUS = ("GitLab", "Codeberg", "SourceForge", "Hugging Face")


def _valeur_jour_non_attribues(j_data: dict) -> int | None:
    """Somme des telechargements PyPI sans version Python declaree pour un jour donne, ou None si absent."""
    if not isinstance(j_data, dict):
        return None
    present = False
    total = 0
    for cle_cat in ("pypi_robots", "pypi_sans_python"):
        cat = j_data.get(cle_cat)
        if isinstance(cat, dict) and cat:
            present = True
            total += sum(int(v) for v in cat.values() if isinstance(v, (int, float)))
    return total if present else None


def _resumer_codeberg(cb: object, manques: dict) -> dict:
    """Normalise le releve Codeberg avec un etat par metrique (jamais visiteurs ni clones)."""
    if not isinstance(cb, dict):
        return {
            "depot": _depot_codeberg(),
            "etoiles": None,
            "forks": None,
            "watchers": None,
            "archives_par_tag": None,
            "archives_par_type": {"zip": None, "tar_gz": None},
            "assets": None,
            "assets_total": None,
            "manques": {},
            "etats": _etats_codeberg(None, None, None, None, None),
        }
    cb_manques = dict(cb.get("manques") or {})
    for cle_g, cle_c in (("codeberg_depot", "depot"), ("codeberg_releases", "releases"), ("codeberg_tags", "tags")):
        if cle_g in manques and cle_c not in cb_manques:
            cb_manques[cle_c] = manques[cle_g]

    etoiles = None if "depot" in cb_manques else _entier_ou_none(cb.get("etoiles"))
    forks = None if "depot" in cb_manques else _entier_ou_none(cb.get("forks"))
    watchers = None if "depot" in cb_manques else _entier_ou_none(cb.get("watchers"))

    raw_tags = None if "tags" in cb_manques else cb.get("archives_par_tag")
    if isinstance(raw_tags, dict):
        archives_par_tag: dict[str, dict[str, int | None]] | None = {
            str(k): {
                "zip": _entier_ou_none(v.get("zip")) if isinstance(v, dict) else None,
                "tar_gz": _entier_ou_none(v.get("tar_gz")) if isinstance(v, dict) else None,
            }
            for k, v in raw_tags.items()
        }
        archives_par_type: dict[str, int | None] = {}
        for kind in ("zip", "tar_gz"):
            vals = [v[kind] for v in archives_par_tag.values() if isinstance(v.get(kind), int)]
            archives_par_type[kind] = sum(vals) if vals else None
    else:
        archives_par_tag = None
        raw_type = cb.get("archives_par_type") if "tags" not in cb_manques else None
        archives_par_type = {
            "zip": _entier_ou_none(raw_type.get("zip")) if isinstance(raw_type, dict) else None,
            "tar_gz": _entier_ou_none(raw_type.get("tar_gz")) if isinstance(raw_type, dict) else None,
        }

    raw_assets = None if "releases" in cb_manques else cb.get("assets")
    if isinstance(raw_assets, dict):
        assets: dict[str, int | None] | None = {str(k): _entier_ou_none(v) for k, v in raw_assets.items()}
        if not assets:
            assets_total: int | None = 0
        elif any(isinstance(v, int) for v in assets.values()):
            assets_total = sum(v for v in assets.values() if isinstance(v, int))
        else:
            assets_total = None
    else:
        assets = None
        assets_total = None if "releases" in cb_manques else _entier_ou_none(cb.get("assets_total"))

    etats = _etats_codeberg(etoiles, forks, watchers, archives_par_tag, assets)
    return {
        "depot": str(cb.get("depot") or _depot_codeberg()),
        "etoiles": etoiles,
        "forks": forks,
        "watchers": watchers,
        "archives_par_tag": archives_par_tag,
        "archives_par_type": archives_par_type,
        "assets": assets,
        "assets_total": assets_total,
        "manques": cb_manques,
        "etats": etats,
    }


def resume(archive: dict, fenetre: int | None = None) -> dict:
    """Cumul sur TOUTE l'archive par defaut (owner 15/10 : « des stats globales, pas juste 14 ou 30 jours »)."""
    jours = sorted(archive.get("jours", {}))
    jours = jours[-fenetre:] if fenetre else jours
    somme = lambda cle, i: sum((archive["jours"][j].get(cle) or [0, 0])[i] for j in jours)  # noqa: E731
    dernier = archive.get("dernier") or {}
    manques = dernier.get("manques") or {}
    vues_mesurees = ("trafic" not in manques and "vues" not in manques
                     and any(archive["jours"][j].get("vues") is not None for j in jours))
    clones_mesures = ("trafic" not in manques and "clones" not in manques
                      and any(archive["jours"][j].get("clones") is not None for j in jours))
    vues_14j = (dernier.get("vues_14j") or {}).get("uniques") if vues_mesurees else None
    journees_visiteurs = somme("vues", 1) if vues_mesurees else None
    rel_obj = dernier.get("releases")
    releases_total = (rel_obj.get("total") if isinstance(rel_obj, dict)
                      else (rel_obj if isinstance(rel_obj, int) else None))
    par_version = (dict(rel_obj["par_version"])
                   if isinstance(rel_obj, dict) and isinstance(rel_obj.get("par_version"), dict) else None)
    runs_ci_present = "runs_ci" not in manques or any("runs_ci" in archive["jours"][j] for j in jours)
    runs_ci_total = sum(int(archive["jours"][j].get("runs_ci") or 0) for j in jours) if runs_ci_present else None
    miroirs = dict(dernier["miroirs"]) if isinstance(dernier.get("miroirs"), dict) else {}
    codeberg = _resumer_codeberg(dernier.get("codeberg"), manques)
    cb_etats = set(codeberg["etats"].values())
    if cb_etats == {"MESUREE"}:
        cb_etat_global = "MESUREE"
    elif cb_etats == {"NON_MESUREE"}:
        cb_etat_global = "NON_MESUREE"
    else:
        cb_etat_global = "PARTIELLE"
    etat_miroirs = "MESUREE" if miroirs else ("PARTIELLE" if cb_etat_global != "NON_MESUREE" else "NON_MESUREE")
    etats = {
        "vues": "MESUREE" if vues_mesurees else "NON_MESUREE",
        "clones": "MESUREE" if clones_mesures else "NON_MESUREE",
        "runs_ci": "MESUREE" if runs_ci_present else "NON_MESUREE",
        "etoiles": "NON_MESUREE" if "depot" in manques else "MESUREE",
        "releases_total": "NON_MESUREE" if "releases" in manques else "MESUREE",
        "releases_par_version": "MESUREE" if par_version is not None else "NON_MESUREE",
        "miroirs": etat_miroirs,
        "codeberg": cb_etat_global,
    }
    pypi_series = {}
    for p in PAQUETS:
        pypi_series[p] = [
            (int(archive["jours"][j]["pypi"][p])
             if isinstance(archive["jours"][j].get("pypi"), dict)
             and isinstance(archive["jours"][j]["pypi"].get(p), (int, float)) else None)
            for j in jours
        ]
    return {
        "vues": somme("vues", 0) if vues_mesurees else None,
        "visiteurs_uniques_14j": vues_14j,
        "journees_visiteurs": journees_visiteurs,
        "clones": somme("clones", 0) if clones_mesures else None,
        "runs_ci": runs_ci_total,
        "pypi_30j": sum(v for v in (dernier.get("pypi_30j") or {}).values() if isinstance(v, int)),
        "etoiles": dernier.get("etoiles"),
        "organisme": dernier.get("organisme"),
        "date": dernier.get("date"),
        "depot": dernier.get("depot") or "Nokido-labs/nokido",
        "periode": (jours[0], jours[-1]) if jours else None,
        "pypi_global": global_pypi(archive),
        "releases_total": releases_total,
        "releases_par_version": par_version,
        "miroirs": miroirs,
        "codeberg": codeberg,
        "series": {
            "jours": jours,
            "pypi": pypi_series,
            "pypi_non_attribues": [_valeur_jour_non_attribues(archive["jours"][j]) for j in jours],
            "vues": [(archive["jours"][j].get("vues") if vues_mesurees else None) for j in jours],
            "clones": [(archive["jours"][j].get("clones") if clones_mesures else None) for j in jours],
            "runs_ci": [archive["jours"][j].get("runs_ci") for j in jours],
        },
        "trafic_depuis": next((j for j in sorted(archive.get("jours", {})) if archive["jours"][j].get("vues")), None),
        "etats": etats,
    }


def _esc(texte: object) -> str:
    """Echappe les caracteres speciaux XML pour texte et attributs SVG."""
    return (str(texte)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;"))


def _fmt(v: int | float | None) -> str:
    """Formate un entier mesure ou retourne 'n/d' si absent."""
    if v is None:
        return "n/d"
    return "{:,}".format(int(v)).replace(",", " ")


def _svg_texte(x: float, y: float, contenu: str, *, taille: int = 12, couleur: str = "#24292f",
               gras: bool = False, ancre: str = "start") -> str:
    """Produit un element <text> SVG statique avec echappement XML."""
    poids = ' font-weight="600"' if gras else ""
    anc = f' text-anchor="{ancre}"' if ancre != "start" else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="Segoe UI,Helvetica,Arial,sans-serif" '
            f'font-size="{taille}"{poids}{anc} fill="{couleur}">{_esc(contenu)}</text>')


def _svg_graphe_series(x: int, y: int, w: int, h: int, jours: list[str], courbes: list[dict], *,
                       axe_droit: dict | None = None, msg_vide: str = "n/d") -> str:
    """Rend un graphique statique de series temporelles (grille, axes, polylines/points, ou n/d si vide)."""
    pad_g, pad_d, pad_h, pad_b = 52, (52 if axe_droit else 18), 14, 24
    pw, ph = max(w - pad_g - pad_d, 10), max(h - pad_h - pad_b, 10)
    px, py = x + pad_g, y + pad_h
    morceaux = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#ffffff" stroke="#d0d7de"/>']

    vals_g = [v for c in courbes for v in c.get("valeurs", []) if isinstance(v, (int, float))]
    vals_d = [v for v in (axe_droit or {}).get("valeurs", []) if isinstance(v, (int, float))]
    if not jours or (not vals_g and not vals_d):
        morceaux.append(_svg_texte(x + w / 2, y + h / 2 + 4, msg_vide, taille=13, couleur="#8c959f", ancre="middle"))
        return "".join(morceaux)

    max_g = max(vals_g, default=0)
    denom_g = max(max_g, 1)
    for ratio in (0.0, 0.5, 1.0):
        gy = py + ph - ph * ratio
        morceaux.append(f'<line x1="{px}" y1="{gy:.1f}" x2="{px + pw}" y2="{gy:.1f}" '
                        'stroke="#eaeef2" stroke-width="1"/>')
        val_tick = int(round(max_g * ratio)) if vals_g else 0
        morceaux.append(_svg_texte(px - 6, gy + 4, _fmt(val_tick) if vals_g else "n/d",
                                   taille=10, couleur="#57606a", ancre="end"))

    if axe_droit and vals_d:
        max_d = max(vals_d, default=0)
        denom_d = max(max_d, 1)
        for ratio in (0.0, 0.5, 1.0):
            gy = py + ph - ph * ratio
            morceaux.append(_svg_texte(px + pw + 6, gy + 4, _fmt(int(round(max_d * ratio))),
                                       taille=10, couleur="#8c959f", ancre="start"))
    else:
        denom_d = 1

    n_jours = len(jours)
    def _coord_x(idx: int) -> float:
        return px + pw / 2 if n_jours <= 1 else px + pw * idx / (n_jours - 1)

    indices_x = [0] if n_jours == 1 else ([0, n_jours - 1] if n_jours == 2 else [0, n_jours // 2, n_jours - 1])
    for ix in indices_x:
        cx = _coord_x(ix)
        ancre = "middle" if (n_jours == 1 or ix == n_jours // 2 and n_jours > 2) else ("start" if ix == 0 else "end")
        morceaux.append(_svg_texte(cx, py + ph + 16, jours[ix], taille=10, couleur="#57606a", ancre=ancre))

    def _tracer(valeurs: list, denom: float, couleur: str, tiret: bool = False) -> None:
        pts = [(_coord_x(i), py + ph - (ph * float(v) / denom))
               for i, v in enumerate(valeurs[:n_jours]) if isinstance(v, (int, float))]
        if not pts:
            return
        if len(pts) >= 2:
            pts_str = " ".join(f"{cx:.1f},{cy:.1f}" for cx, cy in pts)
            dash = ' stroke-dasharray="5,4"' if tiret else ""
            morceaux.append(f'<polyline fill="none" stroke="{couleur}" stroke-width="2"{dash} points="{pts_str}"/>')
        if len(pts) <= 31:
            for cx, cy in pts:
                morceaux.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="{couleur}"/>')

    for c in courbes:
        _tracer(c.get("valeurs") or [], denom_g, c["couleur"], bool(c.get("tiret")))
    if axe_droit:
        _tracer(axe_droit.get("valeurs") or [], denom_d, axe_droit.get("couleur", "#8c959f"), True)
    return "".join(morceaux)


def _svg_panneau_releases(x: int, y: int, w: int, h: int, s: dict, pack_ci: int) -> str:
    """Rend le panneau des releases GitHub par version."""
    rel = s.get("releases_total")
    rel_reel = None if rel is None else rel - pack_ci
    par_ver = s.get("releases_par_version")
    parts = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>',
        _svg_texte(x + 16, y + 24, "Releases GitHub — téléchargements par version", taille=14, gras=True),
        _svg_texte(
            x + 16, y + 44,
            f"releases GitHub {_fmt(rel_reel)} (nos CI déduites : −{_fmt(pack_ci)}) · brut {_fmt(rel)}",
            taille=12, couleur="#57606a",
        ),
    ]
    if not isinstance(par_ver, dict) or not par_ver:
        parts.append(_svg_texte(x + w / 2, y + 115, "par version : n/d", taille=13, couleur="#8c959f", ancre="middle"))
        return "".join(parts)

    items = [(str(k), int(v)) for k, v in par_ver.items() if isinstance(v, (int, float))][:5]
    if not items:
        parts.append(_svg_texte(x + w / 2, y + 115, "par version : n/d", taille=13, couleur="#8c959f", ancre="middle"))
        return "".join(parts)

    vmax = max((v for _, v in items), default=0)
    denom = max(vmax, 1)
    bar_x, bar_max_w = x + 170, w - 260
    for i, (tag, val) in enumerate(items):
        ry = y + 70 + i * 20
        bw = (bar_max_w * val / denom) if val > 0 else 2
        parts.append(_svg_texte(x + 16, ry + 11, tag[:22], taille=11, couleur="#24292f"))
        parts.append(f'<rect x="{bar_x}" y="{ry}" width="{bar_max_w}" height="12" rx="3" fill="#eaeef2"/>')
        parts.append(f'<rect x="{bar_x}" y="{ry}" width="{bw:.1f}" height="12" rx="3" fill="#0969da"/>')
        parts.append(_svg_texte(bar_x + bar_max_w + 10, ry + 11, _fmt(val), taille=11, couleur="#24292f"))
    return "".join(parts)


def _svg_panneau_miroirs(x: int, y: int, w: int, h: int, s: dict) -> str:
    """Rend le panneau des forges et miroirs sans additionner d'unites heterogenes."""
    miroirs = s.get("miroirs") if isinstance(s.get("miroirs"), dict) else {}
    cb = s.get("codeberg") if isinstance(s.get("codeberg"), dict) else _resumer_codeberg(None, {})
    parts = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>',
        _svg_texte(x + 16, y + 24, "Forges & miroirs (mesurés séparément, sans addition)", taille=14, gras=True),
        _svg_texte(x + 16, y + 44, "aucun total agrégé entre forges — téléchargements par type et par source",
                   taille=11, couleur="#57606a"),
    ]
    cles_norm = {str(k).lower(): v for k, v in miroirs.items()}
    autres = [nom for nom in MIROIRS_CONNUS if nom != "Codeberg"]
    for i, nom in enumerate(autres):
        ry = y + 76 + i * 26
        donnee = cles_norm.get(nom.lower()) or cles_norm.get(nom.lower().replace(" ", "_"))
        if isinstance(donnee, dict) and donnee.get("valeur") is not None:
            unite = donnee.get("unite") or ""
            txt = f"{_fmt(donnee.get('valeur'))} {unite}".strip()
            coul = "#24292f"
        elif isinstance(donnee, (int, float)):
            txt = _fmt(donnee)
            coul = "#24292f"
        else:
            txt = "n/d (non mesuré)"
            coul = "#8c959f"
        parts.append(_svg_texte(x + 16, ry, nom, taille=12, gras=True, couleur="#24292f"))
        parts.append(_svg_texte(x + 125, ry, txt, taille=12, couleur=coul))

    bx, by, bw, bh = x + 286, y + 56, w - 302, h - 68
    par_type = cb.get("archives_par_type") if isinstance(cb.get("archives_par_type"), dict) else {}
    assets = cb.get("assets")
    par_tag = cb.get("archives_par_tag")
    cb_manques = cb.get("manques") if isinstance(cb.get("manques"), dict) else {}

    if isinstance(assets, dict) and assets:
        items_a = [f"{k}: {_fmt(v)}" for k, v in assets.items()][:3]
        detail_a = ", ".join(items_a)
        if len(assets) > 3:
            detail_a += ", …"
        if len(detail_a) > 36:
            detail_a = detail_a[:35] + "…"
        assets_txt = f"{_fmt(cb.get('assets_total'))} ({detail_a})"
    elif isinstance(assets, dict):
        assets_txt = "0 (aucun fichier)"
    else:
        assets_txt = "n/d (non mesuré)"

    if isinstance(par_tag, dict) and par_tag:
        items_t = [
            f"{t} (zip {_fmt(v.get('zip'))}, tar.gz {_fmt(v.get('tar_gz'))})"
            for t, v in list(par_tag.items())[:2] if isinstance(v, dict)
        ]
        tags_txt = " · ".join(items_t)
        if len(par_tag) > 2:
            tags_txt += " …"
        if len(tags_txt) > 56:
            tags_txt = tags_txt[:55] + "…"
    elif "tags" in cb_manques:
        tags_txt = "n/d (erreur API)"
    else:
        tags_txt = "n/d"

    cb_parts = [
        '<g id="codeberg">',
        f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="4" fill="#ffffff" stroke="#d0d7de"/>',
        _svg_texte(bx + 12, by + 18, f"Codeberg — {cb.get('depot') or _depot_codeberg()}",
                   taille=12, gras=True, couleur="#24292f"),
        _svg_texte(bx + 12, by + 38,
                   f"★ {_fmt(cb.get('etoiles'))} · forks {_fmt(cb.get('forks'))} · watchers {_fmt(cb.get('watchers'))}",
                   taille=11, couleur="#24292f"),
        _svg_texte(bx + 12, by + 58,
                   f"archives (tél.) : zip {_fmt(par_type.get('zip'))} · tar.gz {_fmt(par_type.get('tar_gz'))}",
                   taille=11, couleur="#24292f"),
        _svg_texte(bx + 12, by + 77, f"assets : {assets_txt}", taille=11, couleur="#24292f"),
        _svg_texte(bx + 12, by + 95, f"tags : {tags_txt}", taille=10, couleur="#57606a"),
        "</g>",
    ]
    parts.extend(cb_parts)
    return "".join(parts)


def rendre_svg(s: dict) -> str:
    g = s.get("pypi_global") or {}
    pp = g.get("par_paquet") or {}
    sans_py = g.get("sans_version_python")
    pack_ci = g.get("pack_ci") or 0
    org = s.get("organisme") or {}
    series = s.get("series") or {}
    jours = series.get("jours") or []
    periode = s.get("periode")
    periode_txt = f"{periode[0]} → {periode[1]}" if isinstance(periode, (tuple, list)) and len(periode) == 2 else "n/d"
    depot = s.get("depot") or "Nokido-labs/nokido"

    ligne_pypi = (f"PyPI depuis le {g.get('depuis') or 'n/d'} : {_fmt(g.get('reel'))} installations réelles "
                  f"(pip/uv ; nos CI déduites : −{_fmt(g.get('ci'))} ; "
                  f"{_fmt(sans_py)} sans version Python déclarée)")
    detail_pypi = " · ".join(f"{p} {_fmt((pp.get(p) or {}).get('reel'))}" for p in PAQUETS)

    trafic = (f"depuis le {s['trafic_depuis']}" if s.get("trafic_depuis") else "non mesuré (jeton)")
    ligne_vues = (f"Trafic {trafic} : {_fmt(s.get('vues'))} vues · "
                  f"{_fmt(s.get('visiteurs_uniques_14j'))} visiteurs uniques 14 j "
                  f"({_fmt(s.get('journees_visiteurs'))} journées-visiteurs)")
    ligne_clones = f"{_fmt(s.get('clones'))} clones · {_fmt(s.get('runs_ci'))} runs CI (non déduits des clones)"

    reserve = []
    if g.get("inconnus"):
        reserve.append(f"{g['inconnus']} job(s) CI à spec illisible non déduits")
    if g.get("incoherences"):
        reserve.append(f"déduction > total pour {', '.join(g['incoherences'])}")
    reserve.append("installations locales non déduites")
    ligne_pied = (f"relevé du {s.get('date') or 'n/d'} — {' ; '.join(reserve)} · "
                  f"{org.get('modules', 'n/d')} modules · {org.get('rag_chunks', 'n/d')} fragments RAG")
    ligne_prov = (f"Provenance : {depot} (GitHub API trafic/releases/actions) · "
                  f"codeberg.org (Forgejo API publique) · pypistats.org (hors miroirs) · tampon STATS · "
                  f"Période archive : {periode_txt}")

    couleurs_paquets = {"nokido-agent": "#0969da", "netcfg-agent": "#1a7f37", "netcfg-agent-mcp": "#8250df"}
    pypi_series = series.get("pypi") or {}
    courbes_pypi = [
        {"label": p, "valeurs": pypi_series.get(p) or [], "couleur": couleurs_paquets.get(p, "#0969da"), "tiret": False}
        for p in PAQUETS
    ]
    axe_non_attr = {"valeurs": series.get("pypi_non_attribues") or [], "couleur": "#8c959f"}

    vues_brut = series.get("vues") or []
    courbes_vues = [
        {"label": "vues", "valeurs": [v[0] if isinstance(v, (list, tuple)) and len(v) >= 1 else None for v in vues_brut],
         "couleur": "#0969da", "tiret": False},
        {"label": "uniques/j",
         "valeurs": [v[1] if isinstance(v, (list, tuple)) and len(v) >= 2 else None for v in vues_brut],
         "couleur": "#54aeff", "tiret": True},
    ]

    clones_brut = series.get("clones") or []
    courbes_clones = [
        {"label": "clones",
         "valeurs": [c[0] if isinstance(c, (list, tuple)) and len(c) >= 1 else None for c in clones_brut],
         "couleur": "#bf8700", "tiret": False},
        {"label": "runs CI",
         "valeurs": [v if isinstance(v, (int, float)) else None for v in (series.get("runs_ci") or [])],
         "couleur": "#cf222e", "tiret": True},
    ]

    elements = [
        '<rect width="1440" height="900" rx="8" fill="#ffffff" stroke="#d0d7de"/>',
        '<rect x="24" y="20" width="1392" height="72" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>',
        _svg_texte(40, 48, "Nokido — Tableau de bord des statistiques publiques", taille=19, gras=True),
        _svg_texte(40, 72, f"Provenance : {depot} · GitHub API · codeberg.org · pypistats.org · tampon STATS",
                   taille=12, couleur="#57606a"),
        _svg_texte(1400, 48, f"Période : {periode_txt} · Relevé du {s.get('date') or 'n/d'}",
                   taille=12, couleur="#24292f", ancre="end"),
        _svg_texte(1400, 72, f"★ {_fmt(s.get('etoiles'))} · {org.get('modules', 'n/d')} modules · "
                   f"{org.get('rag_chunks', 'n/d')} fragments RAG",
                   taille=12, couleur="#57606a", ancre="end"),

        '<rect x="24" y="108" width="1392" height="280" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>',
        _svg_texte(40, 132, "PyPI (hors miroirs) — une courbe par paquet + série non attribués", taille=14, gras=True),
        _svg_texte(40, 152, ligne_pypi, taille=12, couleur="#24292f"),
        _svg_texte(40, 171, f"{detail_pypi} · non attribués (sans version Python déclarée) {_fmt(sans_py)}",
                   taille=12, couleur="#57606a"),
        _svg_texte(1400, 132, "nokido-agent (bleu) · netcfg-agent (vert) · netcfg-agent-mcp (violet) · "
                   "non attribués (gris, axe droit)", taille=11, couleur="#57606a", ancre="end"),
        _svg_graphe_series(40, 184, 1360, 190, jours, courbes_pypi, axe_droit=axe_non_attr,
                           msg_vide="PyPI : n/d"),

        '<rect x="24" y="404" width="684" height="240" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>',
        _svg_texte(40, 428, "Trafic GitHub — Vues", taille=14, gras=True),
        _svg_texte(40, 448, ligne_vues, taille=12, couleur="#24292f"),
        _svg_graphe_series(40, 464, 652, 166, jours, courbes_vues, msg_vide="vues : n/d"),

        '<rect x="732" y="404" width="684" height="240" rx="6" fill="#f6f8fa" stroke="#d0d7de"/>',
        _svg_texte(748, 428, "Trafic GitHub — Clones (séparés des vues)", taille=14, gras=True),
        _svg_texte(748, 448, ligne_clones, taille=12, couleur="#24292f"),
        _svg_graphe_series(748, 464, 652, 166, jours, courbes_clones, msg_vide="clones : n/d"),

        _svg_panneau_releases(24, 660, 684, 176, s, pack_ci),
        _svg_panneau_miroirs(732, 660, 684, 176, s),

        _svg_texte(24, 862, ligne_pied, taille=12, couleur="#57606a"),
        _svg_texte(24, 882, ligne_prov, taille=11, couleur="#8c959f"),
    ]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 900" width="1440" height="900" '
            f'role="img" aria-label="Statistiques publiques de Nokido">{"".join(elements)}</svg>')


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--depot", default="Nokido-labs/nokido")
    ap.add_argument("--sortie", required=True, help="dossier de la branche stats (archive.json, stats.svg)")
    ap.add_argument("--readme", default="README.md", help="README dont on relit le tampon STATS")
    a = ap.parse_args(argv)
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    try:
        readme = Path(a.readme).read_text(encoding="utf-8", errors="replace")
    except OSError:
        readme = ""
    fichier = sortie / "archive.json"
    try:
        archive = json.loads(fichier.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        archive = {}
    # Les runs deja comptes ne sont plus relus : l'archive porte leur deduction (les journaux expirent a 90 j).
    releve = collecter(a.depot, _jeton("STATS_TOKEN"), _jeton("GITHUB_TOKEN"), readme,
                       deja=set((archive.get("ci_runs") or {}).keys()))
    archive = fusionner(archive, releve)
    fichier.write_text(json.dumps(archive, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    (sortie / "stats.svg").write_text(rendre_svg(resume(archive)), encoding="utf-8")
    for cle, cause in sorted(releve["manques"].items()):
        print("[stats] NON MESURE %s : %s" % (cle, cause))
    print("[stats] archive : %d jour(s) ; carte : %s" % (len(archive["jours"]), sortie / "stats.svg"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
