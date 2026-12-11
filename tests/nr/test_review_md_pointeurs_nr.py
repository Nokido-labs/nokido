"""NR : REVIEW.md reste court et chacun de ses pointeurs mene a une section qui existe.

Forme d'un pointeur : `chemin.md` › `debut du titre`.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POINTEUR = re.compile(r"`([^`\n]+\.md)` › `([^`\n]+)`")
STUB = "# Tache deleguee par Nokido"


def _source(rel):
    texte = (ROOT / rel).read_text(encoding="utf-8")
    if texte.startswith(STUB):
        # worktree delegue : le fichier d'agent sur disque est un contexte allege, la source est versionnee
        texte = subprocess.run(
            ["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
            encoding="utf-8", check=True, timeout=30,
        ).stdout
    return texte


def _titres(texte):
    titres, bloc = [], False
    for ligne in texte.splitlines():
        if ligne.startswith("```"):
            bloc = not bloc
        elif not bloc and re.match(r"#{1,6} ", ligne):
            titres.append(ligne.lstrip("#").strip())
    return titres


def _casses(texte):
    casses = []
    for rel, titre in POINTEUR.findall(texte):
        if not (ROOT / rel).is_file() or not any(t.startswith(titre) for t in _titres(_source(rel))):
            casses.append((rel, titre))
    return casses


def _review():
    return (ROOT / "REVIEW.md").read_text(encoding="utf-8")


def test_chaque_pointeur_mene_a_une_section():
    assert POINTEUR.findall(_review()), "aucun pointeur lu : le garde serait muet"
    assert _casses(_review()) == []


def test_aucun_chevron_hors_pointeur_reconnu():
    texte = _review()
    assert texte.count("›") == len(POINTEUR.findall(texte)), "pointeur mal forme, donc non verifie"


def test_un_pointeur_invente_est_vu():
    faux = "`RULES_SHARED.md` › `Section qui n'existe pas` et `absent.md` › `X`"
    assert len(_casses(faux)) == 2


def test_priorites_de_revue_couvertes():
    texte = _review()
    for sujet in ("UNKNOWN", "liste noire", "`rc`", "source muette", "balayage",
                  "RAGEngine", "secret", "governed_edit", "NR absent", "rouge"):
        assert sujet in texte, sujet


def test_court():
    assert len(_review().splitlines()) <= 25
