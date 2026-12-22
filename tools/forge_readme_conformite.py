# -*- coding: utf-8 -*-
"""forge_readme_conformite -- les README publics sont conformes en TOUS points, ou la CI s'arrete.

Owner 1/11 : « sur le readme tu parles de la version 14 [...] mets en place un gate de verification absolument pour
respecter la conformite du readme en TOUS points ». Mesure du jour : au tag v0.20.15, README.md et ses 7 traductions
annoncaient `pip install ...==0.20.14` (page PyPI de 0.20.15 figee ainsi) et le bloc pip des traductions etait reste
en anglais.

Ce module COMPOSE l'existant (forge_readme_pip pour le bloc pip ; la doctrine des chemins morts) sur deux familles --
README.md + docs/i18n/README.*.md, et docs/README_complet.md + docs/i18n/README_complet.*.md (owner 1/11 : « etends
aussi aux README_complet ») -- et rend la liste des ecarts :
  1. une seule version annoncee partout ; en release (`--version X`), c'est X ;
  2. le bloc pip est celui que SA langue genere (forge_readme_pip.coherence par langue) ;
  3. meme structure de titres que l'anglais (hors blocs de code) ;
  4. tout lien relatif mene a un fichier existant, resolu depuis le fichier qui le porte ;
  5. aucune fuite (depot prive, CI auto-hebergee, ancien nom) ;
  6. aucun titre reste en anglais dans une traduction (identique a l'anglais au meme rang, hors mots invariants) ;
  7. toute affirmation factuelle reconnue par la table blanche `AFFIRMATIONS_CI` est prouvee par `.github/workflows/*.yml` ;
  8. (sous drapeau `INVENTAIRE_ACTIF`) inventaire des preuves (liste blanche) : dans les sections/tableaux qui affirment
     (Statut, Requirements), toute ligne porte sa preuve verifiable (test NR, job workflow, script de mesure date),
     sauf les lignes non declaratives (`🟡` / `declared`, `⏸️`, `🔬`).

Consommateurs : tests/nr/test_readme_conformite_nr.py (suite pure : bloque la CI), forge_release_gate
(ctrl_readme_conforme), .github/workflows/release.yml (avant le build, `--version` du tag).
Usage : forge_readme_conformite.py [--racine DIR] [--version X.Y.Z]   -> rc 0 conforme, 1 ecart(s).
"""
from __future__ import annotations

__FORGE_COLOR__ = "observabilite/audit : conformite des README publics en tous points (livraison)"

import argparse
import ast
import re
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

_ICI = Path(__file__).resolve().parent
if str(_ICI) not in sys.path:
    sys.path.insert(0, str(_ICI))

import forge_readme_pip as P  # noqa: E402

# Drapeau d'activation sur le README reel : a basculer a True lorsque README.md porte sa colonne Proof.
INVENTAIRE_ACTIF: bool = False

LANGUES = ("en", *P.TEXTES)
FUITES = ("nokido-private", "ci-selfhosted", "user/Nokido")
_RE_LIEN = re.compile(r"\]\(([^)\s]+)\)")
_RE_TITRE = re.compile(r"^(#{1,6})\s", re.M)
_RE_CODE = re.compile(r"```.*?```", re.S)
_RE_EXTERNE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)", re.I)
_RE_TITRE_TEXTE = re.compile(r"^#{1,6}\s+(.*)$", re.M)
# Mots qui s'ecrivent pareil dans les langues servies : un titre fait de ceux-la seuls n'est pas un oubli.
INVARIANTS = {"nokido", "architecture", "documentation", "mcp", "wiki", "acp", "a2a", "m2m", "rag", "hub",
              "installation",
              # 1/11, mesure sur les README_complet : nom de licence, produit, et mots identiques dans la langue cible
              "agplv3orlater", "docker", "option", "a", "intelligence", "homeostasis"}


def _familles(racine: Path) -> list[tuple[Path, list[Path]]]:
    """(reference anglaise, traductions) : la structure et les titres se jugent DANS une famille."""
    i18n = racine / "docs" / "i18n"
    return [(racine / "README.md", sorted(i18n.glob("README.*.md"))),
            (racine / "docs" / "README_complet.md", sorted(i18n.glob("README_complet.*.md")))]


class Ecart(NamedTuple):
    """NamedTuple, pas @dataclass : forge_dist_publish et forge_release_gate chargent ce module par fichier sans
    l'inscrire dans sys.modules, et @dataclass (annotations differees) y cherche son module -> AttributeError
    (promotion v0.20.16 morte le 1/11, job_abb7d280a8dd)."""
    point: int
    fichier: str
    detail: str

    def __str__(self) -> str:
        return "point %d  %s  %s" % (self.point, self.fichier, self.detail)


def _titres(texte: str) -> list[int]:
    return [len(m.group(1)) for m in _RE_TITRE.finditer(_RE_CODE.sub("", texte))]


def _textes_titres(texte: str) -> list[str]:
    return [re.sub(r"[^\w\s]", "", m.group(1)).strip() for m in _RE_TITRE_TEXTE.finditer(_RE_CODE.sub("", texte))]


def _resume(niveaux: list[int]) -> str:
    return " ".join("h%d=%d" % (n, niveaux.count(n)) for n in sorted(set(niveaux))) or "aucun"


def verifier(racine, version: str | None = None, *, inventaire: bool | None = None) -> list[Ecart]:
    """Les ecarts de conformite des README sous `racine` ; liste vide = conforme."""
    racine = Path(racine)
    textes = {p: p.read_text(encoding="utf-8") for p in P.fichiers(racine)}
    ecarts: list[Ecart] = []

    def rel(p: Path) -> str:
        return p.relative_to(racine).as_posix()

    # 1. version annoncee
    versions = {}
    for p, t in textes.items():
        d = P.lire(t)
        if d is None:
            ecarts.append(Ecart(1, rel(p), "aucun bloc <!-- PIP:BEGIN --> : version non annoncee"))
        else:
            versions[p] = d["version"]
    vues = sorted(set(versions.values()))
    if len(vues) > 1:
        for p, v in versions.items():
            ecarts.append(Ecart(1, rel(p), "annonce %s ; versions vues : %s" % (v, ", ".join(vues))))
    if version:
        for p, v in versions.items():
            if v != version:
                ecarts.append(Ecart(1, rel(p), "annonce %s, la release construit %s" % (v, version)))

    # 2. bloc pip dans SA langue
    for p, t in textes.items():
        langue = P.langue_de(p)
        if langue not in LANGUES:
            ecarts.append(Ecart(2, rel(p), "langue %r sans rendu du bloc pip (forge_readme_pip.TEXTES)" % langue))
            continue
        if p in versions:
            statut, note = P.coherence(t, P.PAQUET, langue)
            if statut != P.ALIGNE:
                ecarts.append(Ecart(2, rel(p), note))

    # 3. structure de titres (par famille)
    for anglais, traductions in _familles(racine):
        if anglais not in textes:
            continue
        ref = _titres(textes[anglais])
        for p in traductions:
            if p in textes and _titres(textes[p]) != ref:
                ecarts.append(Ecart(3, rel(p), "titres %s, l'anglais %s"
                                    % (_resume(_titres(textes[p])), _resume(ref))))

    # 4. liens relatifs
    for p, t in textes.items():
        for cible in _RE_LIEN.findall(t):
            if _RE_EXTERNE.match(cible):
                continue
            chemin = cible.split("#", 1)[0].split("?", 1)[0]
            if chemin and not (p.parent / chemin).exists():
                ecarts.append(Ecart(4, rel(p), "lien mort : %s" % cible))

    # 6. titres restes en anglais (par famille)
    for anglais, traductions in _familles(racine):
        if anglais not in textes:
            continue
        ref_txt = _textes_titres(textes[anglais])
        for p in traductions:
            if p not in textes:
                continue
            for i, titre in enumerate(_textes_titres(textes[p])):
                mots = {m.lower() for m in titre.split()}
                if i < len(ref_txt) and titre == ref_txt[i] and mots - INVARIANTS:
                    ecarts.append(Ecart(6, rel(p), "titre non traduit : %r" % titre))

    # 5. fuites
    for p, t in textes.items():
        for f in FUITES:
            if f in t:
                ecarts.append(Ecart(5, rel(p), "fuite : %r" % f))

    # 7. affirmations factuelles prouvees par la CI (si .github/workflows est present)
    if (racine / ".github" / "workflows").is_dir():
        ecarts.extend(verifier_affirmations_ci(racine, textes))

    # 8. inventaire des preuves (liste blanche) dans les tableaux Statut / Requirements
    if INVENTAIRE_ACTIF if inventaire is None else inventaire:
        ecarts.extend(verifier_inventaire_preuves(racine, textes))
    return ecarts


_RE_BLOC_SCALAIRE = re.compile(r"^[|>][+-]?\d*$")
_RE_MATRIX_REF = re.compile(r"\$\{\{\s*matrix\.([A-Za-z0-9_-]+)\s*\}\}")
_RE_DOCKER_COMPOSE = re.compile(r"\bdocker(?:\s+|-)compose\b", re.I)


def _indent_of(ligne: str) -> int:
    return len(ligne) - len(ligne.lstrip(" "))


def _next_meaningful(lines: list[str], i: int) -> int:
    while i < len(lines):
        s = lines[i].strip()
        if s and not s.startswith("#"):
            return i
        i += 1
    return i


def _strip_comment(s: str) -> str:
    in_sq = False
    in_dq = False
    i = 0
    while i < len(s):
        c = s[i]
        if c == "'" and not in_dq:
            if in_sq and i + 1 < len(s) and s[i + 1] == "'":
                i += 2
                continue
            in_sq = not in_sq
        elif c == "\\" and in_dq:
            i += 2
            continue
        elif c == '"' and not in_sq:
            in_dq = not in_dq
        elif c == "#" and not in_sq and not in_dq and (i == 0 or s[i - 1].isspace()):
            return s[:i].rstrip()
        i += 1
    return s.rstrip()


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return s


def _split_top_level(s: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    in_sq = False
    in_dq = False
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "'" and not in_dq:
            if in_sq and i + 1 < len(s) and s[i + 1] == "'":
                cur.append("''")
                i += 2
                continue
            in_sq = not in_sq
        elif c == "\\" and in_dq:
            cur.append(s[i:i + 2])
            i += 2
            continue
        elif c == '"' and not in_sq:
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if c in "[{":
                depth += 1
            elif c in "]}":
                depth = max(0, depth - 1)
            elif c == sep and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
                i += 1
                continue
        cur.append(c)
        i += 1
    tail = "".join(cur).strip()
    if tail or parts:
        parts.append(tail)
    return parts


def _split_key_val(s: str) -> tuple[str, str] | None:
    in_sq = False
    in_dq = False
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "'" and not in_dq:
            if in_sq and i + 1 < len(s) and s[i + 1] == "'":
                i += 2
                continue
            in_sq = not in_sq
        elif c == "\\" and in_dq:
            i += 2
            continue
        elif c == '"' and not in_sq:
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if c in "[{":
                depth += 1
            elif c in "]}":
                depth = max(0, depth - 1)
            elif c == ":" and depth == 0 and (i + 1 == len(s) or s[i + 1].isspace()):
                return s[:i].strip(), s[i + 1:].strip()
        i += 1
    return None


def _parse_scalar(val: str) -> Any:
    val = val.strip()
    if val == "":
        return None
    if len(val) >= 2 and ((val[0] == "'" and val[-1] == "'") or (val[0] == '"' and val[-1] == '"')):
        return _unquote(val)
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(x) for x in _split_top_level(inner, ",") if x != ""]
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        out: dict[str, Any] = {}
        for part in _split_top_level(inner, ","):
            if not part:
                continue
            kv = _split_key_val(part)
            if kv is not None:
                out[_unquote(kv[0])] = _parse_scalar(kv[1])
        return out
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "~"):
        return None
    return val


def _read_block_scalar(lines: list[str], i: int, parent_indent: int) -> tuple[str, int]:
    j = i
    while j < len(lines) and not lines[j].strip():
        j += 1
    if j >= len(lines) or _indent_of(lines[j]) <= parent_indent:
        return "", i
    block_indent = _indent_of(lines[j])
    collected: list[str] = []
    k = i
    while k < len(lines):
        ligne = lines[k]
        if not ligne.strip():
            p = k + 1
            while p < len(lines) and not lines[p].strip():
                p += 1
            if p >= len(lines) or _indent_of(lines[p]) <= parent_indent:
                break
            collected.append("")
            k += 1
            continue
        if _indent_of(ligne) <= parent_indent:
            break
        collected.append(ligne[min(block_indent, _indent_of(ligne)):])
        k += 1
    return "\n".join(collected), k


def _parse_sequence(lines: list[str], i: int, seq_indent: int) -> tuple[list[Any], int]:
    out: list[Any] = []
    while i < len(lines):
        i = _next_meaningful(lines, i)
        if i >= len(lines) or _indent_of(lines[i]) != seq_indent:
            break
        contenu = lines[i].lstrip(" ")
        if not (contenu == "-" or contenu.startswith("- ")):
            break
        apres = contenu[1:].lstrip(" ")
        apres_nc = _strip_comment(apres)
        if apres_nc == "":
            nxt = _next_meaningful(lines, i + 1)
            if nxt < len(lines) and _indent_of(lines[nxt]) > seq_indent:
                val, i = _parse_block(lines, nxt, _indent_of(lines[nxt]))
            else:
                val, i = None, i + 1
            out.append(val)
            continue
        if _RE_BLOC_SCALAIRE.match(apres_nc):
            val, i = _read_block_scalar(lines, i + 1, seq_indent)
            out.append(val)
            continue
        kv = _split_key_val(apres_nc)
        if kv is not None:
            key_col = seq_indent + (len(contenu) - len(apres))
            k = _unquote(kv[0])
            rest = _strip_comment(kv[1])
            item: dict[str, Any] = {}
            if rest == "":
                nxt = _next_meaningful(lines, i + 1)
                if nxt < len(lines) and (_indent_of(lines[nxt]) > key_col or (
                        _indent_of(lines[nxt]) == key_col and (
                        lines[nxt].lstrip(" ") == "-" or lines[nxt].lstrip(" ").startswith("- ")))):
                    item[k], i = _parse_block(lines, nxt, _indent_of(lines[nxt]))
                else:
                    item[k], i = None, i + 1
            elif _RE_BLOC_SCALAIRE.match(rest):
                item[k], i = _read_block_scalar(lines, i + 1, key_col)
            else:
                item[k] = _parse_scalar(rest)
                i += 1
            nxt = _next_meaningful(lines, i)
            if nxt < len(lines) and _indent_of(lines[nxt]) == key_col:
                c_nxt = lines[nxt].lstrip(" ")
                if not (c_nxt == "-" or c_nxt.startswith("- ")):
                    suite, i = _parse_mapping(lines, nxt, key_col)
                    item.update(suite)
            out.append(item)
            continue
        out.append(_parse_scalar(apres_nc))
        i += 1
    return out, i


def _parse_mapping(lines: list[str], i: int, map_indent: int) -> tuple[dict[str, Any], int]:
    out: dict[str, Any] = {}
    while i < len(lines):
        i = _next_meaningful(lines, i)
        if i >= len(lines) or _indent_of(lines[i]) != map_indent:
            break
        contenu = lines[i].lstrip(" ")
        if contenu == "-" or contenu.startswith("- "):
            break
        kv = _split_key_val(contenu)
        if kv is None:
            i += 1
            continue
        k = _unquote(kv[0])
        rest = _strip_comment(kv[1])
        if rest == "":
            nxt = _next_meaningful(lines, i + 1)
            if nxt < len(lines) and (
                    _indent_of(lines[nxt]) > map_indent
                    or (_indent_of(lines[nxt]) == map_indent and (
                        lines[nxt].lstrip(" ") == "-" or lines[nxt].lstrip(" ").startswith("- ")))):
                val, i = _parse_block(lines, nxt, _indent_of(lines[nxt]))
            else:
                val, i = None, i + 1
        elif _RE_BLOC_SCALAIRE.match(rest):
            val, i = _read_block_scalar(lines, i + 1, map_indent)
        else:
            val = _parse_scalar(rest)
            i += 1
        out[k] = val
    return out, i


def _parse_block(lines: list[str], i: int, expected_indent: int) -> tuple[Any, int]:
    i = _next_meaningful(lines, i)
    if i >= len(lines) or _indent_of(lines[i]) < expected_indent:
        return None, i
    ind = _indent_of(lines[i])
    contenu = lines[i].lstrip(" ")
    if contenu == "-" or contenu.startswith("- "):
        return _parse_sequence(lines, i, ind)
    return _parse_mapping(lines, i, ind)


def _parse_yaml_workflow(texte: str) -> dict[str, Any]:
    """Parseur YAML minimal (stdlib pure) pour les workflows GitHub Actions."""
    lines = texte.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    doc, _ = _parse_block(lines, 0, 0)
    return doc if isinstance(doc, dict) else {}


def _charger_workflows(racine: Path) -> dict[str, dict[str, Any]]:
    wf_dir = racine / ".github" / "workflows"
    if not wf_dir.is_dir():
        return {}
    fichiers = sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml")))
    return {p.relative_to(racine).as_posix(): _parse_yaml_workflow(p.read_text(encoding="utf-8"))
            for p in fichiers}


def _famille_os(runner: str) -> str | None:
    r = runner.strip().lower()
    if "ubuntu" in r or "linux" in r:
        return "linux"
    if "windows" in r:
        return "windows"
    if "macos" in r:
        return "macos"
    return None


def _oses_du_job(job: dict[str, Any]) -> tuple[set[str], bool]:
    """(familles OS couvertes par le job, True si pilote par une matrice OS)."""
    runs_on = job.get("runs-on")
    if isinstance(runs_on, list):
        runners = [str(x) for x in runs_on]
    elif runs_on is not None:
        runners = [str(runs_on)]
    else:
        runners = []
    strategy = job.get("strategy")
    matrix = strategy.get("matrix") if isinstance(strategy, dict) else None
    oses: set[str] = set()
    est_matrice = False
    for runner in runners:
        m = _RE_MATRIX_REF.search(runner)
        if m and isinstance(matrix, dict):
            cle = m.group(1)
            candidats: list[str] = []
            axe = matrix.get(cle)
            if isinstance(axe, list):
                candidats.extend(str(x) for x in axe)
            incl = matrix.get("include")
            if isinstance(incl, list):
                for entree in incl:
                    if isinstance(entree, dict) and cle in entree:
                        candidats.append(str(entree[cle]))
            excl = matrix.get("exclude")
            exclus: set[str] = set()
            if isinstance(excl, list):
                for entree in excl:
                    if isinstance(entree, dict) and cle in entree:
                        autres = {k: v for k, v in entree.items() if k != cle}
                        if not autres or all(
                                isinstance(matrix.get(k), list) and len(matrix[k]) <= 1 for k in autres):
                            exclus.add(str(entree[cle]))
            if candidats:
                est_matrice = True
            for c in candidats:
                if c not in exclus:
                    fam = _famille_os(c)
                    if fam:
                        oses.add(fam)
        else:
            fam = _famille_os(runner)
            if fam:
                oses.add(fam)
    return oses, est_matrice


def _declenche_sur_tag_v(doc: dict[str, Any]) -> bool:
    on_val = doc.get("on")
    if not isinstance(on_val, dict):
        return False
    push = on_val.get("push")
    if not isinstance(push, dict):
        return False
    tags = push.get("tags")
    if isinstance(tags, str):
        tags = [tags]
    if not isinstance(tags, list):
        return False
    return any(isinstance(t, str) and (t == "*" or t.startswith("v")) for t in tags)


def _dependances_transitives(jobs: dict[str, Any], nom_job: str) -> set[str]:
    vus: set[str] = set()
    pile = [nom_job]
    while pile:
        courant = pile.pop()
        job = jobs.get(courant)
        if not isinstance(job, dict):
            continue
        needs = job.get("needs")
        parents = [needs] if isinstance(needs, str) else (list(needs) if isinstance(needs, list) else [])
        for p in parents:
            if isinstance(p, str) and p not in vus:
                vus.add(p)
                pile.append(p)
    return vus


def _est_job_publication_pypi(job_id: str, job: dict[str, Any]) -> bool:
    if str(job.get("if", "")).strip().lower() == "false":
        return False
    jid = job_id.lower()
    env = job.get("environment")
    env_name = (env.get("name") if isinstance(env, dict) else env) or ""
    env_low = str(env_name).strip().lower()
    if "testpypi" in jid or env_low == "testpypi":
        return False
    if env_low == "pypi" or jid in ("publish", "publish-pypi", "pypi", "release-pypi"):
        return True
    for step in (job.get("steps") or []):
        if not isinstance(step, dict):
            continue
        uses = str(step.get("uses") or "").lower()
        w = step.get("with") if isinstance(step.get("with"), dict) else {}
        repo_url = str(w.get("repository-url") or "").lower()
        if "gh-action-pypi-publish" in uses and "test.pypi.org" not in repo_url:
            return True
        run_cmd = str(step.get("run") or "").lower()
        if ("twine upload" in run_cmd or "uv publish" in run_cmd) and "testpypi" not in run_cmd and "test.pypi.org" not in run_cmd:
            return True
    return False


def _prouver_pypi_3_os(workflows: dict[str, dict[str, Any]]) -> str | None:
    """Verifie qu'un workflow declenche sur tag v* exige un job matrice 3 OS avant publication PyPI."""
    if not workflows:
        return "aucun workflow dans .github/workflows"
    attendus = {"linux", "windows", "macos"}
    raisons: list[str] = []
    for wf_nom, doc in sorted(workflows.items()):
        jobs = doc.get("jobs")
        if not isinstance(jobs, dict) or not jobs:
            continue
        pubs = [(jid, j) for jid, j in jobs.items()
                if isinstance(j, dict) and _est_job_publication_pypi(jid, j)]
        if not pubs:
            continue
        sur_tag = _declenche_sur_tag_v(doc)
        meilleurs_os: set[str] = set()
        jobs_3os: list[str] = []
        for jid, j in jobs.items():
            if not isinstance(j, dict) or _est_job_publication_pypi(jid, j):
                continue
            oses, est_mat = _oses_du_job(j)
            if not est_mat:
                continue
            if len(oses & attendus) > len(meilleurs_os):
                meilleurs_os = oses & attendus
            if attendus <= oses:
                jobs_3os.append(jid)
        depend_3os = False
        for pub_id, _ in pubs:
            deps = _dependances_transitives(jobs, pub_id)
            if any(j3 in deps for j3 in jobs_3os):
                depend_3os = True
                break
        if sur_tag and jobs_3os and depend_3os:
            return None
        if not sur_tag:
            raisons.append("%s : non declenche sur tag v*" % wf_nom)
        elif not jobs_3os:
            manq = sorted(attendus - meilleurs_os)
            raisons.append("%s : job matrice incomplet (OS manquant : %s)" % (wf_nom, ", ".join(manq)))
        elif not depend_3os:
            raisons.append("%s : le job de publication ne depend pas (needs) de %s" % (wf_nom, ", ".join(jobs_3os)))
    if raisons:
        return " ; ".join(raisons)
    return "aucun workflow declenche sur tag v* avec job de publication dependant d'une preuve matrice 3 OS"


def _step_lance_docker_compose(step: dict[str, Any]) -> bool:
    if step.get("continue-on-error") is True:
        return False
    if str(step.get("if", "")).strip().lower() == "false":
        return False
    run_txt = str(step.get("run") or "")
    for ligne in run_txt.splitlines():
        s = ligne.strip()
        if not s or s.startswith("#"):
            continue
        if _RE_DOCKER_COMPOSE.search(s):
            return True
    return False


def _prouver_docker_linux_macos(workflows: dict[str, dict[str, Any]]) -> str | None:
    """Verifie qu'un job Linux et un job macOS executent docker compose en CI."""
    if not workflows:
        return "aucun workflow dans .github/workflows"
    oses_couvertes: set[str] = set()
    for _wf_nom, doc in sorted(workflows.items()):
        jobs = doc.get("jobs")
        if not isinstance(jobs, dict):
            continue
        for j in jobs.values():
            if not isinstance(j, dict) or str(j.get("if", "")).strip().lower() == "false":
                continue
            steps = j.get("steps") or []
            if any(isinstance(st, dict) and _step_lance_docker_compose(st) for st in steps):
                oses, _ = _oses_du_job(j)
                oses_couvertes |= (oses & {"linux", "macos"})
    manquants = [o for o in ("linux", "macos") if o not in oses_couvertes]
    if not manquants:
        return None
    return "aucun job %s executant docker compose" % " et ".join(manquants)


class AffirmationCI(NamedTuple):
    """Entree de liste blanche : affirmation README reconnue par motif et son oracle CI."""
    nom: str
    motif: re.Pattern[str]
    exigence: str
    verifier_ci: Callable[[dict[str, dict[str, Any]]], str | None]


_OS_3_MOTIF = (
    r"(?:linux[^\n.!?;]{0,30}windows[^\n.!?;]{0,30}mac\s*os"
    r"|windows[^\n.!?;]{0,30}linux[^\n.!?;]{0,30}mac\s*os"
    r"|3\s*os)"
)

_MOTIF_PYPI_3_OS = re.compile(
    r"(?:(?:pypi|install(?:ation)?\s+proof|proven\s+to\s+install|preuve\s+d['’]installation|"
    r"prueba\s+de\s+instalaci[oó]n|installationsnachweis|prova\s+de\s+instala[cç][aã]o|"
    r"安装验证|インストール検証|إثبات\s+التثبيت)[^\n.!?;]{0,140}" + _OS_3_MOTIF
    + r"|" + _OS_3_MOTIF
    + r"[^\n.!?;]{0,140}(?:pypi|安装验证|インストール検証|install(?:ation)?\s+proof|preuve\s+d['’]installation))",
    re.I,
)

_MOTIF_DOCKER_LINUX_MACOS = re.compile(
    r"(?:\bdocker(?:\s+compose)?\b[^\n.!?;]{0,100}\blinux\b[^\n.!?;]{0,30}\bmac\s*os\b"
    r"|\blinux\b[^\n.!?;]{0,30}\bmac\s*os\b[^\n.!?;]{0,100}\bdocker(?:\s+compose)?\b)",
    re.I,
)

# Table explicite (liste blanche) : seule une affirmation listee ici et prouvee par la CI est admise.
AFFIRMATIONS_CI: tuple[AffirmationCI, ...] = (
    AffirmationCI(
        nom="PyPI seulement apres preuve d'installation 3 OS (Linux, Windows, macOS)",
        motif=_MOTIF_PYPI_3_OS,
        exigence="workflow declenche sur tag v* avec job matrice 3 OS requis (needs) par le job de publication PyPI",
        verifier_ci=_prouver_pypi_3_os,
    ),
    AffirmationCI(
        nom="Docker sur Linux/macOS",
        motif=_MOTIF_DOCKER_LINUX_MACOS,
        exigence="job CI Linux et macOS executant docker compose",
        verifier_ci=_prouver_docker_linux_macos,
    ),
)


def _paragraphes_hors_code(texte: str) -> list[str]:
    sans_code = _RE_CODE.sub("", texte)
    return [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", sans_code) if p.strip()]


def verifier_affirmations_ci(racine, textes: dict[Path, str] | None = None) -> list[Ecart]:
    """Regle 7 : chaque affirmation de `AFFIRMATIONS_CI` presente dans un README doit etre prouvee par la CI."""
    racine = Path(racine)
    if textes is None:
        textes = {p: p.read_text(encoding="utf-8") for p in P.fichiers(racine)}
    workflows = _charger_workflows(racine)
    ecarts: list[Ecart] = []
    paragraphes = {p: _paragraphes_hors_code(t) for p, t in textes.items()}
    for aff in AFFIRMATIONS_CI:
        manque: str | None = None
        calcule = False
        for p, paras in paragraphes.items():
            if not any(aff.motif.search(par) for par in paras):
                continue
            if not calcule:
                manque = aff.verifier_ci(workflows)
                calcule = True
            if manque:
                ecarts.append(Ecart(7, p.relative_to(racine).as_posix(),
                                    "affirmation %r non prouvee par la CI : %s (attendu : %s)"
                                    % (aff.nom, manque, aff.exigence)))
    return ecarts


_RE_DATE_MESURE = re.compile(
    r"\b20\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b"
    r"|\b20\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\b"
)
_RE_SOURCE_MENTION = re.compile(r"\(\s*source\s*:\s*([^)\n]+(?:\([^)\n]*\)[^)\n]*)*)\)", re.I)
_RE_PROOF_INLINE = re.compile(r"\b(?:proof|preuve)\s*:\s*([^\n|;]+)", re.I)
_RE_SECTION_AFFIRMANTE = re.compile(
    r"\b(?:status|statut|etat|requirement|requirements|exigence|exigences|prerequisite|prerequisites|prerequis|capabilit(?:y|ies)|capacite|capacites)\b",
    re.I,
)
_RE_COL_PROOF = re.compile(r"^(?:proof|preuve|preuves|evidence)$", re.I)
_RE_COL_AFFIRMANTE = re.compile(
    r"\b(?:proof|preuve|preuves|evidence|requirement|requirements|exigence|exigences|"
    r"prerequisite|prerequisites|prerequis|status|statut|declared|declare|maturity|maturite|capability|capacite)\b",
    re.I,
)
_RE_SEP_TABLE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*(?::?-{2,}:?\s*)?\|?\s*$")
_RE_LIEN_MD = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_RE_REF_NR = re.compile(r"(?<![\w/.-])(tests/[\w./-]+\.py(?:::[A-Za-z_][\w.]*(?:::[A-Za-z_][\w.]*)?)?)")
_RE_REF_WF = re.compile(r"(?<![\w/.-])(\.github/workflows/[\w.-]+\.ya?ml(?:(?:#|::|:)[\w.-]+)?)")
_RE_REF_WF_COURT = re.compile(r"\bworkflow\s*:\s*([\w.-]+\.ya?ml(?:(?:#|::|:)[\w.-]+)?)", re.I)
_RE_REF_MESURE = re.compile(r"(?<![\w/.-])((?:tools|scripts|bench|benchmarks)/[\w./-]+\.(?:py|sh|ps1))")
_MARQUEURS_NON_DECLARATIFS = ("🟡", "⏸", "🔬")


def _sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def _split_cellules_table(ligne: str) -> list[str]:
    s = ligne.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def _extraire_refs_preuve(texte_preuve: str) -> list[tuple[str, str]]:
    """Extrait les references candidates (type, valeur) depuis un texte de preuve."""
    nettoye = _RE_LIEN_MD.sub(lambda m: " " + m.group(1) + " ", texte_preuve)
    nettoye = nettoye.replace("`", " ").replace("\\", "/")
    refs: list[tuple[str, str]] = []
    vus: set[tuple[str, str]] = set()
    for kind, motif, prefixe in (
        ("nr", _RE_REF_NR, ""),
        ("wf", _RE_REF_WF, ""),
        ("wf", _RE_REF_WF_COURT, ".github/workflows/"),
        ("mesure", _RE_REF_MESURE, ""),
    ):
        for val in motif.findall(nettoye):
            item = (kind, prefixe + val)
            if item not in vus:
                vus.add(item)
                refs.append(item)
    return refs


def _verifier_symbole_python(chemin: Path, symboles: list[str]) -> str | None:
    try:
        arbre = ast.parse(chemin.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        return "illisible (%s)" % exc
    corps: list[ast.stmt] = arbre.body
    for part in symboles:
        cible = next(
            (n for n in corps
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == part),
            None,
        )
        if cible is None:
            return "symbole %r introuvable dans %s" % ("::".join(symboles), chemin.as_posix())
        corps = getattr(cible, "body", [])
    return None


def _verifier_ref_unique(
    racine_res: Path,
    kind: str,
    val: str,
    contexte_ligne: str,
    workflows: dict[str, dict[str, Any]],
) -> str | None:
    if kind == "nr":
        parties = val.split("::")
        rel_path, symboles = parties[0], [p for p in parties[1:] if p]
        cible = (racine_res / rel_path).resolve()
        if not cible.is_relative_to(racine_res) or not cible.is_file():
            return "fichier de test NR introuvable : %s" % rel_path
        if symboles:
            err = _verifier_symbole_python(cible, symboles)
            if err:
                return err
        return None

    if kind == "wf":
        m = re.match(r"^([^#:]+)(?:(?:#|::|:)(.+))?$", val)
        wf_rel = m.group(1) if m else val
        job_id = m.group(2) if m else None
        cible = (racine_res / wf_rel).resolve()
        if not cible.is_relative_to(racine_res) or not cible.is_file():
            return "workflow introuvable : %s" % wf_rel
        doc = workflows.get(wf_rel)
        if doc is None:
            doc = _parse_yaml_workflow(cible.read_text(encoding="utf-8"))
        jobs = doc.get("jobs") if isinstance(doc, dict) else None
        if not isinstance(jobs, dict) or not jobs:
            return "aucun job dans %s" % wf_rel
        if job_id and job_id not in jobs:
            return "job %r introuvable dans %s" % (job_id, wf_rel)
        return None

    # kind == "mesure"
    cible = (racine_res / val).resolve()
    if not cible.is_relative_to(racine_res) or not cible.is_file():
        return "script de mesure introuvable : %s" % val
    if not _RE_DATE_MESURE.search(contexte_ligne):
        return "script de mesure sans date (attendu AAAA-MM-JJ) : %s" % val
    return None


def _verifier_ligne_inventaire(
    racine_res: Path,
    ligne_brute: str,
    texte_preuve: str | None,
    a_colonne_proof: bool,
    workflows: dict[str, dict[str, Any]],
) -> str | None:
    """Retourne un motif d'ecart si une ligne affirmante manque de preuve verifiable, sinon None."""
    if "❌" in ligne_brute:
        return "ligne marquee ❌ (ecart sans preuve)"
    est_non_declaratif = any(m in ligne_brute for m in _MARQUEURS_NON_DECLARATIFS) and "✅" not in ligne_brute

    if texte_preuve is None:
        sources = _RE_SOURCE_MENTION.findall(ligne_brute) + _RE_PROOF_INLINE.findall(ligne_brute)
        texte_preuve = " ".join(sources).strip()

    refs = _extraire_refs_preuve(texte_preuve)
    if est_non_declaratif and not refs:
        return None
    if not refs:
        if a_colonne_proof and not texte_preuve.strip():
            return "colonne Proof vide"
        if not a_colonne_proof and not texte_preuve.strip():
            return "ligne sans colonne Proof ni mention (source: ...)"
        return "preuve non reconnue %r (attendu test NR, job workflow ou script de mesure date)" % texte_preuve.strip()

    contexte = texte_preuve + " " + ligne_brute
    for kind, val in refs:
        err = _verifier_ref_unique(racine_res, kind, val, contexte, workflows)
        if err:
            return err
    return None


def _items_inventaire_readme(texte: str) -> list[tuple[str, str | None, bool, str]]:
    """Extrait (ligne_brute, texte_preuve_ou_None, a_colonne_proof, etiquette) des sections affirmantes."""
    items: list[tuple[str, str | None, bool, str]] = []
    lignes = texte.splitlines()
    i = 0
    section = ""
    en_code = False
    code_statut = False
    courant_statut: list[str] | None = None

    def _flush_statut() -> None:
        nonlocal courant_statut
        if courant_statut is not None:
            bloc = " ".join(courant_statut)
            items.append((bloc, None, False, bloc[:60]))
            courant_statut = None

    while i < len(lignes):
        ligne = lignes[i]
        strip = ligne.strip()

        if strip.startswith("```"):
            if not en_code:
                en_code = True
                code_statut = bool(_RE_SECTION_AFFIRMANTE.search(_sans_accents(section)))
                courant_statut = None
            else:
                _flush_statut()
                en_code = False
                code_statut = False
            i += 1
            continue

        if en_code:
            if code_statut:
                a_marqueur = "✅" in ligne or "❌" in ligne or any(m in ligne for m in _MARQUEURS_NON_DECLARATIFS)
                if a_marqueur and ligne.startswith(" "):
                    _flush_statut()
                    courant_statut = [strip]
                elif courant_statut is not None and ligne.startswith(" " * 20) and strip:
                    courant_statut.append(strip)
                elif not ligne.startswith(" "):
                    _flush_statut()
            i += 1
            continue

        m_titre = re.match(r"^#{1,6}\s+(.*)$", strip)
        if m_titre:
            section = m_titre.group(1)
            i += 1
            continue

        # Table Markdown (header + separateur + lignes)
        if "|" in strip and i + 1 < len(lignes) and _RE_SEP_TABLE.match(lignes[i + 1]):
            headers = _split_cellules_table(ligne)
            headers_norm = [_sans_accents(h) for h in headers]
            proof_idx = next((idx for idx, h in enumerate(headers_norm) if _RE_COL_PROOF.match(h)), None)
            table_affirmante = (
                proof_idx is not None
                or any(_RE_COL_AFFIRMANTE.search(h) for h in headers_norm)
                or bool(_RE_SECTION_AFFIRMANTE.search(_sans_accents(section)))
            )
            j = i + 2
            lignes_table: list[str] = []
            while j < len(lignes) and "|" in lignes[j] and lignes[j].strip().startswith("|"):
                lignes_table.append(lignes[j])
                j += 1
            if not table_affirmante:
                table_affirmante = any("✅" in r or "❌" in r for r in lignes_table)
            if table_affirmante:
                for row in lignes_table:
                    cells = _split_cellules_table(row)
                    if not any(cells):
                        continue
                    preuve_cell = cells[proof_idx] if (proof_idx is not None and proof_idx < len(cells)) else None
                    etiquette = cells[0] or row.strip()[:60]
                    items.append((row, preuve_cell, proof_idx is not None, etiquette))
            i = j
            continue

        # Liste a puces dans une section affirmante portant un marqueur
        if re.match(r"^(?:[-*]|\d+\.)\s+", strip) and _RE_SECTION_AFFIRMANTE.search(_sans_accents(section)):
            if "✅" in strip or "❌" in strip or any(m in strip for m in _MARQUEURS_NON_DECLARATIFS):
                items.append((strip, None, False, strip[:60]))

        i += 1

    return items


def verifier_inventaire_preuves(racine, textes: dict[Path, str] | None = None) -> list[Ecart]:
    """Regle 8 : toute ligne affirmante (Statut, Requirements) porte une preuve verifiable (liste blanche)."""
    racine_res = Path(racine).resolve()
    if textes is None:
        textes = {p: p.read_text(encoding="utf-8") for p in P.fichiers(racine_res)}
    workflows = _charger_workflows(racine_res)
    ecarts: list[Ecart] = []
    for p, texte in textes.items():
        rel_p = p.resolve().relative_to(racine_res).as_posix()
        for ligne_brute, texte_preuve, a_col_proof, etiquette in _items_inventaire_readme(texte):
            err = _verifier_ligne_inventaire(racine_res, ligne_brute, texte_preuve, a_col_proof, workflows)
            if err:
                ecarts.append(Ecart(8, rel_p, "inventaire preuve (%s) : %s" % (etiquette, err)))
    return ecarts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="conformite des README publics en tous points")
    ap.add_argument("--racine", default=str(_ICI.parent))
    ap.add_argument("--version", default=None, help="release : version que tous les README doivent annoncer")
    a = ap.parse_args(argv)
    ecarts = verifier(a.racine, a.version)
    for e in ecarts:
        print(e)
    n = len(P.fichiers(Path(a.racine)))
    # 15/12 (job_7f4818fd05df : « CONFORME, 0 ecart » avec la regle 8 eteinte, qui en trouvait) : une regle eteinte
    # par choix se DIT ; ses ecarts sortent en observation, non bloquants. NR test_readme_inventaire_observation_nr.
    reserve = ""
    if not INVENTAIRE_ACTIF:
        obs = [e for e in verifier(a.racine, a.version, inventaire=True) if e.point == 8]
        for e in obs:
            print("[observation] %s" % (e,))
        reserve = " -- regle 8 (inventaire des preuves) INACTIVE : %d ecart(s) en observation" % len(obs)
    print("%s : %d fichier(s), %d ecart(s)%s" % ("CONFORME" if not ecarts else "NON CONFORME", n, len(ecarts),
                                                  reserve))
    return 1 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main())
