"""NR 24/11 : aucun fichier de formel/ PUBLIABLE (non bloque par chemin au profil public) ne contient un mot de
config/sujets_prives.txt -- sinon forge_dist_publish refuse toute publication et le build Lean public casse
(import racine vers un module retire). Verdicts seuls : la valeur privee n'est jamais affichee."""
import fnmatch
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _egress():
    from app import forge_git_egress as eg
    return eg


def _bloques(eg):
    m = eg.load_manifest()
    prof = (m.get("profiles") or m.get("profils") or {}).get("public") or m.get("public") or {}
    return prof.get("blocked_paths") or m.get("blocked_paths") or []


def _est_bloque(rel, motifs):
    return any(fnmatch.fnmatch(rel, g) or rel.startswith(g.rstrip("*").rstrip("/") + "/") for g in motifs)


def test_racine_formel_ne_cite_aucun_sujet_prive():
    eg = _egress()
    mots = eg.sujets_prives().get("mots") or []
    if not mots:
        pytest.skip("liste des sujets prives absente (dist) : rien a proteger")
    motifs = _bloques(eg)
    fautifs = []
    for p in sorted((ROOT / "formel").rglob("*")):
        if not p.is_file() or ".lake" in p.parts:
            continue
        rel = p.relative_to(ROOT).as_posix()
        if _est_bloque(rel, motifs):
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if any(re.search(m, txt, re.I) for m in mots):
            fautifs.append(rel)
    assert not fautifs, "fichier(s) publiable(s) de formel/ citant un sujet prive : %s" % fautifs


def test_lakefile_construit_les_sous_modules_sans_import_racine():
    txt = (ROOT / "formel" / "lakefile.toml").read_text(encoding="utf-8")
    assert re.search(r'globs\s*=\s*\[[^\]]*"Formel\.\+"', txt), "sous-modules non construits sans import racine"
