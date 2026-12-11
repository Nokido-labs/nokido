"""NR 02/12 : chaque entrée de .github/dependabot.yml porte un délai (cooldown) d'au moins 7 jours.

Constat zizmor 1.33.1 `dependabot-cooldown` (7 Medium, job_663dfb887bb2) : sans délai, une version
fraîchement publiée -- donc pas encore éprouvée, vecteur classique d'attaque de chaîne d'approvisionnement --
est proposée dès sa sortie. Choix owner 01/12 « corriger + câbler gate ».
"""
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]
DEPENDABOT = RACINE / ".github" / "dependabot.yml"


def test_chaque_ecosysteme_porte_un_cooldown_de_7_jours_au_moins():
    conf = yaml.safe_load(DEPENDABOT.read_text(encoding="utf-8"))
    entrees = conf.get("updates") or []
    assert entrees, "dependabot.yml sans entrée `updates` : ILLISIBLE, pas sain"
    fautifs = [
        f"{e.get('package-ecosystem')}:{e.get('directory')}"
        for e in entrees
        if int((e.get("cooldown") or {}).get("default-days", 0)) < 7
    ]
    assert not fautifs, f"entrées Dependabot sans cooldown >= 7 jours : {fautifs}"
