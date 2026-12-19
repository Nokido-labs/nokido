# -*- coding: utf-8 -*-
"""NR 17/12 : tout appel de spawn_as_sandbox_jobbed passe un environnement EXPLICITE (`environ=`).

Vecu 17/12 : la livraison AGY (8b542b59f) fait lever la primitive sans `environ`, mais ne touche aucun appelant --
le lanceur runAs et le pont auraient leve EnvironManquantError au lancement de chaque service de bac. Cliquet : chaque
site d'appel hors definition, dans tout app/ et tools/ (git grep), porte `environ=`."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIMITIVE = "spawn_as_sandbox_jobbed("


def _sites():
    # safe.directory : sous un compte de bac, le depot appartient a l'owner (« dubious ownership » sinon).
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "grep", "-l", PRIMITIVE, "--", "app", "tools"],
                       capture_output=True, text=True, errors="replace", timeout=60)
    assert r.returncode in (0, 1), f"git grep illisible : {r.stderr.strip()}"
    sites = []
    for rel in r.stdout.split():
        texte = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        debut = 0
        while True:
            i = texte.find(PRIMITIVE, debut)
            if i < 0:
                break
            debut = i + len(PRIMITIVE)
            ligne = texte[texte.rfind("\n", 0, i) + 1:i]
            if ligne.lstrip().startswith("def "):
                continue
            prof, j = 1, debut
            while prof and j < len(texte):
                prof += {"(": 1, ")": -1}.get(texte[j], 0)
                j += 1
            sites.append((rel, texte.count("\n", 0, i) + 1, texte[debut:j]))
    return sites


def test_au_moins_un_appelant_recense():
    assert _sites(), "aucun appel recense : cliquet sans objet (grep vide ou renomme)"


def test_la_primitive_refuse_un_appel_sans_environ():
    import pytest

    from nokido_agent.app import forge_sandbox_exec as S

    with pytest.raises(S.EnvironManquantError):
        S.spawn_as_sandbox_jobbed("cmd /c echo x")


def test_chaque_appel_passe_environ():
    manquants = [f"{rel}:{ligne}" for rel, ligne, args in _sites() if "environ=" not in args]
    assert not manquants, f"appels sans environnement explicite : {manquants}"
