# -*- coding: utf-8 -*-
"""forge_llms_txt.py — génère llms.txt et llms-full.txt pour l'orientation d'un agent froid.

POURQUOI : un agent qui clone le dépôt doit trouver en une lecture courte (llms.txt) le
titre, un résumé de 3 lignes et les liens vers les points d'entrée (AGENTS.md,
RULES_SHARED.md, MIRROR.md, README.md, docs/wiki/Home.md, docs/GLOSSAIRE.md,
docs/INDEX.md). llms-full.txt concatène README + wiki Home + AGENTS.md pour un contexte
complet, avec en-têtes de section et un plafond annoncé si le contenu est coupé.

Source du résumé : bloc <!-- AGENT-BOOT:BEGIN -->…<!-- AGENT-BOOT:END --> en tête de
README.md.

Usage :
    LAFORGE_PYTHON tools/forge_llms_txt.py           # écrit llms.txt et llms-full.txt
    LAFORGE_PYTHON tools/forge_llms_txt.py --check   # rc=1 si les fichiers commités divergent
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

__FORGE_COLOR__ = "Qualite/Build/Spec"

ROOT = Path(__file__).resolve().parent.parent
FICHIERS = ("llms.txt", "llms-full.txt")
MARQUEUR_BEGIN = "<!-- AGENT-BOOT:BEGIN -->"
MARQUEUR_END = "<!-- AGENT-BOOT:END -->"
PLAFOND = 120_000


def extraire_resume(texte: str) -> str:
    debut = texte.find(MARQUEUR_BEGIN)
    fin = texte.find(MARQUEUR_END)
    if debut == -1 or fin == -1 or fin < debut:
        return ""
    bloc = texte[debut + len(MARQUEUR_BEGIN):fin].strip()
    lignes = [l.strip() for l in bloc.splitlines() if l.strip()]
    return "\n".join(lignes[:3])


def generer() -> dict[str, str]:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    resume = extraire_resume(readme)
    titre = "Nokido"
    m = re.search(r"^#\s+(.+)$", readme, re.MULTILINE)
    if m:
        titre = m.group(1).strip()

    liens = [
        ("AGENTS.md", "AGENTS.md"),
        ("RULES_SHARED.md", "RULES_SHARED.md"),
        ("MIRROR.md", "MIRROR.md"),
        ("README.md", "README.md"),
        ("docs/wiki/Home.md", "docs/wiki/Home.md"),
        ("docs/GLOSSAIRE.md", "docs/GLOSSAIRE.md"),
        ("docs/INDEX.md", "docs/INDEX.md"),
    ]
    lignes_llms = ["# " + titre, ""]
    if resume:
        lignes_llms.append(resume)
        lignes_llms.append("")
    lignes_llms.append("## Points d'entrée")
    lignes_llms.append("")
    for nom, chemin in liens:
        # 23/12 : la copie publiee renvoyait vers docs/INDEX.md, ecarte de la publication
        if (ROOT / chemin).is_file():
            lignes_llms.append("- [%s](%s)" % (nom, chemin))
    lignes_llms.append("")
    llms = "\n".join(lignes_llms)

    # llms-full : concaténation README + wiki Home + AGENTS.md
    parties = []
    for chemin, entete in (
        ("README.md", "README.md"),
        ("docs/wiki/Home.md", "docs/wiki/Home.md"),
        ("AGENTS.md", "AGENTS.md"),
    ):
        p = ROOT / chemin
        if not p.is_file():
            continue
        contenu = p.read_text(encoding="utf-8")
        parties.append("# " + entete + "\n\n" + contenu)
    full = "\n\n---\n\n".join(parties)
    if len(full) > PLAFOND:
        full = full[:PLAFOND] + "\n\n> [contenu coupé : plafond %d caractères atteint]\n" % PLAFOND

    return {"llms.txt": llms, "llms-full.txt": full}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="rc=1 si les fichiers commités divergent de la génération")
    a = ap.parse_args(argv)

    contenus = generer()
    if a.check:
        rc = 0
        for nom, contenu in contenus.items():
            chemin = ROOT / nom
            existant = ""
            if chemin.is_file():
                existant = chemin.read_text(encoding="utf-8")
            if existant != contenu:
                print("[llms] DIVERGENCE : %s" % nom)
                rc = 1
            else:
                print("[llms] OK : %s" % nom)
        return rc
    for nom, contenu in contenus.items():
        (ROOT / nom).write_text(contenu, encoding="utf-8")
        print("[llms] écrit : %s" % nom)
    return 0


if __name__ == "__main__":
    sys.exit(main())
