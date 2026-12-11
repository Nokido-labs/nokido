"""Soumission GOUVERNEE d'un noyau take-home a paradigm (POST /vliw/submissions) -- geste PUBLIC, jamais automatique.

Decision owner 30/11 (« cabler la soumission API ») ; NR tests/nr/test_paradigm_soumission_nr.py.
Pourquoi un module neuf : `forge_bench_takehome` est le juge LOCAL (il mesure, il ne publie rien) et les outils de forme
officielle (C:/tmp/takehome_soumission_*) preparent le fichier ; aucun organe n'envoie a paradigm. Ici seulement :
  1. `confirmer` doit etre le sha12 EXACT du fichier : l'owner nomme ce qu'il publie, a chaque envoi ;
  2. scan des chemins/identites prives (lignes identiques au modele officiel exemptees) : une fuite bloque l'envoi ;
  3. GET /vliw/cooldown avant tout POST (une soumission par minute) ;
  4. cle lue au coffre DPAPI (`PARADIGM_API_KEY`), jamais ecrite dans le resultat ni dans le journal.
Usage : forge_paradigm_soumission.py --fichier <perf_takehome.py> --confirmer <sha12>   |   --cooldown-seul
"""
from __future__ import annotations

__FORGE_COLOR__ = "Locomoteur/Orchestration"

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://www.paradigm.xyz/puzzles/api/v1"
JOURNAL = ROOT / "sandbox" / "paradigm_soumissions.jsonl"
MODELE = ROOT / "sandbox" / "workspace" / "bench" / "original_performance_takehome" / "perf_takehome.py"
_PRIVE = re.compile(r"(?i)[a-z]:\\\\|[a-z]:/|[a-z]:\\|user|nokido|laforge|worktree|antigravity|job_[0-9a-f]{6}")


def _cle() -> str:
    for p in (str(ROOT), str(ROOT.parent)):   # lance en script : la racine du depot n'est pas dans sys.path
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        from nokido_agent.app.forge_secrets import get_secret
    except ImportError:
        from app.forge_secrets import get_secret
    return get_secret("PARADIGM_API_KEY") or ""


def _lignes_officielles() -> set:
    """Lignes du modele officiel : identiques mot pour mot, elles ne sont jamais une fuite."""
    try:
        return {l.strip() for l in MODELE.read_text(encoding="utf-8").splitlines() if l.strip()}
    except OSError:  # muet-ok : modele absent = aucune exemption (plus strict, jamais moins)
        return set()


# Cloudflare devant paradigm rend 403 « error code: 1010 » a la signature `Python-urllib/3.x` (mesure 30/11,
# job_2db2a11cc0b8 : sans UA 403, UA generique 200). UA generique, sans nom de projet ni identite.
_UA = "Mozilla/5.0 (compatible; takehome-client/1.0)"


def _http(methode: str, url: str, entetes: dict, corps: str | None = None) -> tuple:
    h = {"User-Agent": _UA, "Accept": "application/json"}
    h.update(entetes)
    req = urllib.request.Request(url, data=corps.encode("utf-8") if corps is not None else None, method=methode,
                                 headers=h)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        brut = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(brut or "{}")
        except ValueError:
            # garder la preuve : un 403 muet a cache la cause (Cloudflare 1010) pendant une session
            return e.code, {"erreur": "reponse non JSON", "extrait": " ".join(brut[:300].split()),
                            "server": e.headers.get("Server") if e.headers else None}


def scan_prive(code: str) -> list:
    officielles = _lignes_officielles()
    return [(i + 1, l[:120]) for i, l in enumerate(code.splitlines())
            if _PRIVE.search(l) and l.strip() not in officielles]


def _journaliser(entree: dict) -> None:
    try:
        JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        with JOURNAL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
    except OSError as e:
        print("journal non ecrit (%s) : la soumission reste dite sur la sortie" % type(e).__name__, file=sys.stderr)


def cooldown(cle: str | None = None) -> tuple:
    cle = cle if cle is not None else _cle()
    return _http("GET", BASE + "/vliw/cooldown", {"Authorization": "Bearer " + cle})


def soumettre(fichier, confirmer: str) -> dict:
    p = Path(fichier)
    brut = p.read_bytes()
    sha = hashlib.sha256(brut).hexdigest()[:12]
    base = {"quand": time.strftime("%Y-%m-%dT%H:%M:%S"), "fichier": p.name, "sha12": sha}
    if str(confirmer or "").strip().lower() != sha:
        return dict(base, etat="CONFIRMATION_REQUISE",
                    motif="confirmer doit etre le sha12 exact du fichier (%s) : geste owner explicite" % sha)
    code = brut.decode("utf-8")
    suspects = scan_prive(code)
    if suspects:
        r = dict(base, etat="PRIVE_DETECTE", lignes=suspects[:10])
        _journaliser(r)
        return r
    cle = _cle()
    if not cle:
        return dict(base, etat="CLE_ABSENTE", motif="PARADIGM_API_KEY introuvable au coffre")
    st, cd = cooldown(cle)
    if st != 200 or not cd.get("canSubmit"):
        r = dict(base, etat="COOLDOWN", http=st, prochain=str(cd.get("nextSubmissionAt")))
        _journaliser(r)
        return r
    st, rep = _http("POST", BASE + "/vliw/submissions",
                    {"Authorization": "Bearer " + cle, "Content-Type": "application/json"},
                    json.dumps({"code": code}))
    r = dict(base, etat="ENVOYE" if st in (200, 201, 202) else "REFUSE_PAR_PARADIGM", http=st, reponse=rep)
    _journaliser(r)
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fichier", type=Path)
    ap.add_argument("--confirmer", default="")
    ap.add_argument("--cooldown-seul", action="store_true", dest="cooldown_seul")
    a = ap.parse_args(argv)
    if a.cooldown_seul:
        st, cd = cooldown()
        print(json.dumps({"http": st, "cooldown": cd}, ensure_ascii=False))
        return 0
    if not a.fichier:
        ap.error("--fichier requis")
    r = soumettre(a.fichier, a.confirmer)
    print(json.dumps(r, ensure_ascii=False)[:2000])
    return 0 if r["etat"] == "ENVOYE" else 1


if __name__ == "__main__":
    sys.exit(main())
