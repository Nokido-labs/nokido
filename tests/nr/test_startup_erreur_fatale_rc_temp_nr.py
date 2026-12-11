# -*- coding: utf-8 -*-
"""NR -- app/forge_startup.py : une « Erreur fatale » sort en code NON NUL, et le journal d'etapes suit TEMP.

Defauts notes le 07/12 (reparation /tui) : `lf_steps.txt` ecrit en dur sous ~/AppData/Local/Temp (un compte
restreint sans ce dossier plante avant meme de demarrer, et TEMP redirige est ignore) ; et le `except Exception`
final imprime « Erreur fatale » puis sort en rc=0, ce qui fait lire un plantage comme un succes au superviseur.
Contrat lu sur le source (le lancer demanderait un terminal Textual).
"""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "app" / "forge_startup.py"


def _arbre():
    return ast.parse(SRC.read_text(encoding="utf-8"))


def test_erreur_fatale_sort_en_code_non_nul():
    trouve = False
    for n in ast.walk(_arbre()):
        if isinstance(n, ast.ExceptHandler) and any(
            isinstance(c, ast.Constant) and isinstance(c.value, str) and "Erreur fatale" in c.value
            for c in ast.walk(n)
        ):
            trouve = True
            sorties = [c for c in ast.walk(n) if isinstance(c, ast.Call)
                       and ast.unparse(c.func) in ("sys.exit", "SystemExit", "_sys.exit")]
            sorties += [c for c in ast.walk(n) if isinstance(c, ast.Raise)]
            assert sorties, "« Erreur fatale » doit sortir en code non nul (sys.exit(1))"
            for c in sorties:
                if isinstance(c, ast.Call) and c.args:
                    assert not (isinstance(c.args[0], ast.Constant) and c.args[0].value in (0, None))
    assert trouve, "branche « Erreur fatale » introuvable"


def test_journal_d_etapes_suit_temp():
    texte = SRC.read_text(encoding="utf-8")
    ligne = [l for l in texte.splitlines() if "lf_steps.txt" in l]
    assert ligne, "journal lf_steps.txt introuvable"
    assert all('"AppData"' not in l for l in ligne), "chemin TEMP code en dur"
    assert "gettempdir" in texte
