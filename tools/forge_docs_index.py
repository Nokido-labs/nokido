# -*- coding: utf-8 -*-
"""forge_docs_index.py — génère docs/INDEX.md (index des documents par domaine et statut).

POURQUOI : un agent froid doit pouvoir trouver les documents SSoT, datés et archivés
sans balayer docs/. Le statut est déduit du nom : AUDIT_*, HANDOFF_*, ETUDE_* et
archive/ = daté ou archive ; RULES_*, CLAUDE_*, ARCHITECTURE, DECISIONS = SSoT.

Usage :
    LAFORGE_PYTHON tools/forge_docs_index.py           # écrit docs/INDEX.md
    LAFORGE_PYTHON tools/forge_docs_index.py --check  # rc=1 si le fichier commité diverge
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

__FORGE_COLOR__ = "Qualite/Build/Spec"

ROOT = Path(__file__).resolve().parent.parent
SORTIE = "docs/INDEX.md"

SSOT_PREFIXES = ("RULES_", "CLAUDE_")
SSOT_NOMS = {"ARCHITECTURE.md", "DECISIONS.md", "ARCHITECTURE", "DECISIONS"}
DATE_PREFIXES = ("AUDIT_", "HANDOFF_", "ETUDE_", "audit_", "handoff_", "etude_")


def classer(chemin: Path, rel: str) -> str:
    nom = chemin.name
    if "archive" in Path(rel).parts:
        return "archive"
    if nom in SSOT_NOMS or nom.startswith(SSOT_PREFIXES):
        return "ssot"
    if nom.startswith(DATE_PREFIXES):
        return "date"
    return "autre"


def _docs_suivis():
    """10/12 : l'index ne liste que les docs SUIVIS par git. Avant, `rglob` sur disque lisait aussi les docs non suivis
    de l'arbre de travail : l'index commite le 08/12 (3b9c3b8a1) portait 1251 liens irresolubles dans un clone propre,
    et `--check` dependait de l'etat de l'arbre (rouge au rejeu certifiant, vert ou rouge en local selon le disque).
    None si git est illisible (clone sans .git, archive) : repli sur le disque, comportement d'avant."""
    import subprocess
    try:
        cp = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "ls-files", "-z", "--", "docs"],
                            capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if cp.returncode != 0:
        return None
    return {s for s in cp.stdout.decode("utf-8", "replace").split("\0") if s}


def generer() -> str:
    docs = ROOT / "docs"
    suivis = _docs_suivis()
    ssot, dates, archives, autres = [], [], [], []
    for p in sorted(docs.rglob("*.md")):
        if p.name == "INDEX.md":
            continue
        if suivis is not None and p.relative_to(ROOT).as_posix() not in suivis:
            continue
        rel = p.relative_to(ROOT).as_posix()
        cat = classer(p, rel)
        # 26/11 : INDEX.md vit DANS docs/ -- un lien « docs/X.md » y pointait docs/docs/X.md (tous casses).
        entree = "- [%s](%s)" % (p.name, p.relative_to(ROOT / "docs").as_posix())
        if cat == "ssot":
            ssot.append(entree)
        elif cat == "date":
            dates.append(entree)
        elif cat == "archive":
            archives.append(entree)
        else:
            autres.append(entree)

    lignes = ["# Index des documents", "", "Généré par `tools/forge_docs_index.py`.", ""]
    lignes.append("## SSoT")
    lignes.append("")
    lignes.extend(ssot or ["_(aucun)_"])
    lignes.append("")
    lignes.append("## Datés")
    lignes.append("")
    lignes.extend(dates or ["_(aucun)_"])
    lignes.append("")
    lignes.append("## Archive")
    lignes.append("")
    lignes.extend(archives or ["_(aucun)_"])
    lignes.append("")
    lignes.append("## Autres")
    lignes.append("")
    lignes.extend(autres or ["_(aucun)_"])
    lignes.append("")
    return "\n".join(lignes)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="rc=1 si le fichier commité diverge de la génération")
    a = ap.parse_args(argv)

    contenu = generer()
    chemin = ROOT / SORTIE
    if a.check:
        existant = chemin.read_text(encoding="utf-8") if chemin.is_file() else ""
        if existant != contenu:
            print("[docs_index] DIVERGENCE : %s" % SORTIE)
            return 1
        print("[docs_index] OK : %s" % SORTIE)
        return 0
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(contenu, encoding="utf-8")
    print("[docs_index] écrit : %s" % SORTIE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
