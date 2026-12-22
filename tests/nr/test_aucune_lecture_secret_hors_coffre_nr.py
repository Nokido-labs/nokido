"""NR cliquet (famille) : aucun module ne lit un SECRET dans Nokido.env en contournant le coffre.

Owner 18/12 « on a le vault, pourquoi passer encore par .env ? ». Mesure : `get_secret` ne sert plus
de secret depuis Nokido.env depuis le 13/11 (LAFORGE_DOTENV_MODE=ferme) ; le residu, ce sont les
modules qui lisent le fichier EUX-MEMES (recensement job_6a69d623d734) : appel d'un lecteur dotenv
avec un nom secret, ou analyse ligne a ligne « NOM_SECRET= » (gemini_poll_daemon.call_groq_fallback).
Un secret se lit par `forge_secrets.get_secret`. Exceptions NOMMEES, avec raison.
"""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRET = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)", re.I)
# Un CHEMIN vers un secret n'est pas un secret (revue 18/12 : PRIVATE_KEY_PATH de brain_worker retire a tort).
CHEMIN = re.compile(r"_(PATH|FILE|DIR)=?$", re.I)


import pytest  # noqa: E402

# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _nom_secret(nom: str) -> bool:
    return bool(SECRET.search(nom)) and not CHEMIN.search(nom)
LECTEURS = {"_dotenv", "dotenv_values", "_env_from_nokido", "_read_env_file", "read_env", "_lire_env", "_env_get"}
EXCLUS = {"__pycache__", "_attic", "legacy", "node_modules"}
AUTORISES = {
    "app/forge_secrets.py": "le coffre lui-meme (sonde dotenv fermee aux secrets, mode observe)",
    "tools/forge_migrate_kaggle_vault.py": "outil de MIGRATION Nokido.env -> coffre",
}


def _violations():
    out = []
    for top in ("app", "tools"):
        for p in (ROOT / top).rglob("*.py"):
            if EXCLUS & set(p.parts):
                continue
            rel = p.relative_to(ROOT).as_posix()
            if rel in AUTORISES:
                continue
            src = p.read_text(encoding="utf-8", errors="replace")
            if "env" not in src.lower():
                continue
            try:
                arbre = ast.parse(src)
            except SyntaxError:
                continue
            for n in ast.walk(arbre):
                if isinstance(n, ast.Call):
                    nom = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                    arg = n.args[0].value if (n.args and isinstance(n.args[0], ast.Constant)
                                              and isinstance(n.args[0].value, str)) else None
                    if arg is None:
                        continue
                    if nom in LECTEURS and _nom_secret(arg):
                        out.append(f"{rel}:{n.lineno} {nom}({arg!r})")
                    # Analyse de ligne de Nokido.env : .startswith("NOM_SECRET=") (revue AGY 18/12 : une simple
                    # constante "NOM=" visait aussi des arguments de ligne de commande, ex. forge_install_acceptance).
                    elif nom == "startswith" and re.fullmatch(r"[A-Z][A-Z0-9_]*=", arg) and _nom_secret(arg):
                        out.append(f"{rel}:{n.lineno} analyse de ligne {arg!r}")
    return out


def test_aucune_lecture_de_secret_hors_coffre():
    v = _violations()
    assert not v, "secret lu dans Nokido.env hors coffre (passer par forge_secrets.get_secret) :\n" + "\n".join(v)


def test_exceptions_vivantes():
    for rel in AUTORISES:
        assert (ROOT / rel).exists(), f"exception morte : {rel}"
