"""NR -- `<script>.py --help` sur un script SANS analyseur d'arguments l'EXECUTE.

Faute du 2026-11-19 : un agent a lance `tools/forge_kaggle_embed_export.py --help`
« pour voir la forme d'appel ». Ce script n'analyse PAS ses arguments : tout son corps
est au niveau module. `--help` l'a donc EXECUTE (export reel sur une base vivante).

Ce que le hook PreToolUse doit desormais refuser :
- un `.py` existant, SANS aucun analyseur (`argparse`, `click`, `typer`, `getopt`,
  `sys.argv`), lance avec un argument EXPLORATOIRE (`--help`, `-h`, `--version`,
  `--dry-run`) : REFUS, avec le message qui dit d'aller lire la tete du fichier ;
- un script AVEC analyseur : passe ;
- aucun argument exploratoire : passe ;
- fichier absent ou illisible : passe (illisible n'est pas coupable).
"""

from __future__ import annotations

import io
import json
import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (RACINE, os.path.join(RACINE, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

gate = pytest.importorskip("hook_capability_gate")

CORPS_SANS_ANALYSEUR = "import csv\n\nprint('export reel')\n"
# Les tests livres par AGY le 19/11 nommaient `CORPS_SANS_ARGPARSE`, qui n'existait pas : ils echouaient tous en
# NameError, y compris ceux qui devaient passer -- leur « rouge » ne prouvait rien. Le nom est defini ici.
CORPS_SANS_ARGPARSE = CORPS_SANS_ANALYSEUR
CORPS_ARGPARSE = "import argparse\n\np = argparse.ArgumentParser()\np.parse_args()\n"
CORPS_SYS_ARGV = "import sys\n\nif '--help' in sys.argv:\n    print('aide')\n"


def _ecrire(tmp_path, nom, corps):
    chemin = tmp_path / nom
    chemin.write_text(corps, encoding="utf-8")
    return str(chemin)


def _passer_par_main(evenement, capsys):
    """Passe par le point d'entree REEL du hook et rend (autorise, sortie)."""
    stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps(evenement))
    try:
        rc = gate.main()
    finally:
        sys.stdin = stdin
    assert rc == 0, "un hook PreToolUse ne doit jamais sortir non nul"
    cap = capsys.readouterr()
    sortie = cap.out + cap.err
    refuse = False
    for ligne in cap.out.splitlines():
        ligne = ligne.strip()
        if not ligne.startswith("{"):
            continue
        try:
            charge = json.loads(ligne)
        except ValueError:
            continue
        if (charge.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny":
            refuse = True
    return (not refuse), sortie


def hook_allowed(evenement, capsys):
    autorise, sortie = _passer_par_main(evenement, capsys)
    return autorise, sortie


def _appel(script, args, action="trusted_script"):
    entree = {"action": action, "path": script, "script_args": args}
    return {"tool_name": "mcp__nokido__run", "tool_input": entree}


# 1. Sans analyseur + argument exploratoire -> REFUS.
def test_script_sans_analyseur_avec_help_est_refuse(tmp_path, capsys):
    script = _ecrire(tmp_path, "export_reel.py", CORPS_SANS_ANALYSEUR)
    autorise, sortie = hook_allowed(_appel(script, "--help"), capsys)
    assert not autorise, "`--help` EXECUTE un script qui n'analyse pas ses arguments"
    assert "--help" in sortie
    assert "n'analyse pas ses arguments" in sortie
    assert "get_file_skeleton" in sortie or "limit=40" in sortie


@pytest.mark.parametrize("argument", ["-h", "--version", "--dry-run"])
def test_tous_les_arguments_exploratoires_sont_refuses(tmp_path, capsys, argument):
    script = _ecrire(tmp_path, "export_%s.py" % argument.strip("-"), CORPS_SANS_ANALYSEUR)
    autorise, sortie = hook_allowed(_appel(script, argument), capsys)
    assert not autorise
    assert argument in sortie


# 2. Avec analyseur + --help -> PASSE.
@pytest.mark.parametrize("corps", [CORPS_ARGPARSE, CORPS_SYS_ARGV])
def test_script_avec_analyseur_passe(tmp_path, capsys, corps):
    script = _ecrire(tmp_path, "propre.py", corps)
    autorise, _sortie = hook_allowed(_appel(script, "--help"), capsys)
    assert autorise


# 3. Sans analyseur, argument non exploratoire -> PASSE.
def test_script_sans_analyseur_sans_argument_exploratoire_passe(tmp_path, capsys):
    script = _ecrire(tmp_path, "export_reel.py", CORPS_SANS_ANALYSEUR)
    autorise, _sortie = hook_allowed(_appel(script, "--sortie rapport.csv --mode complet"), capsys)
    assert autorise


# 4. Fichier absent (ou illisible) -> PASSE : illisible n'est pas coupable.
def test_fichier_absent_passe(tmp_path, capsys):
    fantome = str(tmp_path / "n_existe_pas.py")
    autorise, _sortie = hook_allowed(_appel(fantome, "--help"), capsys)
    assert autorise


# La regle lit les champs `script` / `code` aussi, pas seulement `path`.
def test_la_forme_run_job_script_est_couverte(tmp_path, capsys):
    script = _ecrire(tmp_path, "export_reel.py", CORPS_SANS_ANALYSEUR)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {
            "action": "run_job",
            "script": script,
            "script_args": ["--help"],
        },
    }
    autorise, sortie = hook_allowed(evenement, capsys)
    assert not autorise
    assert "n'analyse pas ses arguments" in sortie


# La fonction de verdict est PURE : le NR peut l'interroger sans passer par main().
def test_analyseur_au_dela_de_8_ko_n_est_pas_un_faux_positif(tmp_path):
    """07/12 : forge_log_retention importe argparse DANS main (l. 2437) ; le garde ne lisait que 8 Ko de tete et
    bloquait `--once --dry-run` comme si le script l'executait. Le fichier se lit en entier (borne 1 Mo)."""
    corps = "X = 1\n" + ("# remplissage\n" * 900) + "def main():\n    import argparse\n    argparse.ArgumentParser()\n"
    script = _ecrire(tmp_path, "retention_like.py", corps)
    bloque, _ = gate.verdict_script_sans_analyseur(
        "run", {"action": "run_job", "script": script, "script_args": "--once --dry-run"})
    assert bloque is False


def test_le_verdict_est_une_fonction_pure(tmp_path):
    script = _ecrire(tmp_path, "export_reel.py", CORPS_SANS_ANALYSEUR)
    bloque, message = gate.verdict_script_sans_analyseur(
        "run", {"action": "trusted_script", "path": script, "script_args": "--help"}
    )
    assert bloque
    assert "--help" in message
    assert gate.verdict_script_sans_analyseur("run", {"action": "trusted_script", "path": script}) == (False, "")


# Un script avec analyseur ne doit jamais etre refuse, meme cite dans `code`.
def test_la_forme_code_avec_analyseur_passe(tmp_path, capsys):
    script = _ecrire(tmp_path, "propre.py", CORPS_ARGPARSE)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {"action": "run_job", "code": 'python "%s" --help' % script},
    }
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert autorise


def test_pytest_sur_fichier_sans_argparse_passe(tmp_path, capsys):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {"action": "run_job", "code": 'pytest "%s" -h' % script},
    }
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert autorise


def test_python_m_pytest_sur_fichier_sans_argparse_passe(tmp_path, capsys):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {"action": "run_job", "code": 'python -m pytest "%s" --help' % script},
    }
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert autorise


def test_ruff_check_sur_fichier_sans_argparse_passe(tmp_path, capsys):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {"action": "run_job", "code": 'ruff check "%s" --help' % script},
    }
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert autorise


def test_python_sur_fichier_sans_argparse_bloque(tmp_path, capsys):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {"action": "run_job", "code": 'python "%s" --help' % script},
    }
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert not autorise


def test_python_chemin_avec_espaces_sur_fichier_sans_argparse_bloque(tmp_path, capsys):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {
        "tool_name": "mcp__nokido__run",
        "tool_input": {
            "action": "run_job",
            "code": '"C:/chemin avec espaces/python.exe" "%s" --help' % script,
        },
    }
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert not autorise


# Revue du 19/11 a l'integration : le correctif ne regardait que le PREMIER jeton. Les formes courantes ou
# l'interpreteur n'est pas en tete (operateur d'appel PowerShell, `cmd /c`, variable d'environnement en prefixe)
# lancent bel et bien le script : elles doivent rester bloquees.
import pytest  # noqa: E402


@pytest.mark.parametrize("gabarit", [
    '& "C:/chemin avec espaces/python.exe" "%s" --help',
    'cmd /c python "%s" --help',
    'PYTHONNOUSERSITE=1 python "%s" --help',
    'python -u -X utf8 "%s" --help',
])
def test_un_prefixe_devant_l_interpreteur_ne_desarme_pas_le_garde(tmp_path, capsys, gabarit):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {"tool_name": "mcp__nokido__run", "tool_input": {"action": "run_job", "code": gabarit % script}}
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert not autorise, gabarit


def test_un_prefixe_devant_pytest_reste_permis(tmp_path, capsys):
    script = _ecrire(tmp_path, "nu.py", CORPS_SANS_ARGPARSE)
    evenement = {"tool_name": "mcp__nokido__run",
                 "tool_input": {"action": "run_job", "code": 'PYTHONNOUSERSITE=1 pytest "%s" -h' % script}}
    autorise, _sortie = hook_allowed(evenement, capsys)
    assert autorise
