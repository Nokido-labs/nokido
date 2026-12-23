"""NR (16/12, A30-5) -- les images des fichiers docker-compose sont epinglees par digest (0807dc9fb), mais
`.github/dependabot.yml` ne declarait que l'ecosysteme `docker` (Dockerfile) : aucun digest compose n'etait surveille,
ils auraient vieilli sans PR. L'ecosysteme dedie s'appelle `docker-compose` (table officielle GitHub, v2/v3, mises a
jour de version seulement). Chaque fichier compose SUIVI par git doit avoir son entree, dans son repertoire."""
from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]


def _compose_suivis() -> set[str]:
    sortie = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(RACINE), "ls-files",
         "*docker-compose*.yml", "*docker-compose*.yaml", "*compose.yml", "*compose.yaml"],
        capture_output=True, text=True, errors="replace", check=True).stdout
    reps = set()
    for ligne in sortie.splitlines():
        parent = Path(ligne.strip()).parent.as_posix()
        reps.add("/" if parent in ("", ".") else "/" + parent)
    return reps


def _entrees(eco: str) -> dict[str, dict]:
    conf = yaml.safe_load((RACINE / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    return {u["directory"]: u for u in conf.get("updates", []) if u.get("package-ecosystem") == eco}


def test_chaque_compose_suivi_est_surveille():
    reps = _compose_suivis()
    assert reps, "aucun fichier compose suivi : ILLISIBLE, pas « rien a surveiller »"
    couverts = set(_entrees("docker-compose"))
    manquants = sorted(reps - couverts)
    assert not manquants, "compose non surveille(s) par Dependabot : %s" % manquants


def test_entrees_compose_groupees_et_temporisees():
    for rep, u in _entrees("docker-compose").items():
        assert u.get("groups"), "entree docker-compose %s sans groupement (une PR par image)" % rep
        assert (u.get("cooldown") or {}).get("default-days", 0) >= 3, "entree %s sans cooldown" % rep
