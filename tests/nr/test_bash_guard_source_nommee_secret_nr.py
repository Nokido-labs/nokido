"""NR 19/11 : un SCRIPT SOURCE suivi dans le depot dont le nom contient « secret » n'est pas un secret.

Mesure du 19/11 : la regle generique de LAYER 1 de `tools/bash_guard.py`
(verbe de lecture + `_secret`/`_token`/…) bloquait

    git -C <depot> grep -n -E "<motif>" -- scripts/precommit_secret_scan.py

avec « BLOCKED - fuite de secret, lecture d'un fichier de secrets (.env /
.git config / .mcp.json / cle) ». Le nom du script contient le MOT « secret » ;
le fichier n'en contient aucun : c'est du code versionne, lu par git. Un garde
qui refuse de lire le code qui cherche les secrets finit par rendre ce code
illisible.

Contrat SERRE — aucun autre cas ne bouge, aucun contournement des passthroughs :

  * VALEURS (`.env*`, `.git/config`, `.mcp.json`, `*.pem`, `*.key`, `id_rsa*`,
    `*.kdbx`, `*.token`, `credentials*`, `settings.local.json`) : bloque
    TOUJOURS, meme sous scripts/tools/app/tests ;
  * SOURCE (`.py`/`.md`/`.ts` sous `scripts/`, `tools/`, `app/`, `tests/` dont
    le nom contient « secret ») : passe ;
  * un `_secret`/`_token` hors de ces dossiers (`docs/`, un `.txt`, un chemin
    absolu) reste bloque : l'exception est etroite, pas un trou.

Test d'EFFET : le hook est lance TEL QU'IL EST INVOQUE (JSON sur stdin, code de
sortie et stderr lus) — importer `bash_guard` ne marche pas, c'est un hook qui
sort au niveau module. Hermetique : aucun acces au working tree, au reseau ni a
une base. Voir tests/nr/test_bash_guard_substitution_nr.py.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_HOOK = _ROOT / "tools" / "bash_guard.py"

AUTORISE = 0
BLOQUE = 2


def juge(commande: str) -> tuple[int, str]:
    """(code de sortie, stderr) du hook pour cette commande. 0 = passe, 2 = bloque."""
    p = subprocess.run(
        [sys.executable, str(_HOOK)],
        input=json.dumps({"tool_input": {"command": commande}}),
        capture_output=True,
        text=True,
        errors="replace",  # anti-regression incident 47 Go : jamais de mode texte nu
        timeout=60,
    )
    return p.returncode, p.stderr


@pytest.mark.parametrize(
    "commande",
    [
        # forme conforme, mais fichier NON suivi par git : la forme seule ne prouve pas une source
        'git grep -n "x" -- tools/zz_inexistant_secret_notes.md',
        # chemin absolu qui se TERMINE comme une source du depot : ce n'est pas le fichier du depot
        'git grep -n "x" -- C:/ailleurs/app/forge_secrets.py',
        # remontee hors du depot
        'git grep -n "x" -- tools/../../ailleurs/mon_secret.py',
    ],
)
def test_la_forme_du_chemin_ne_suffit_pas(commande):
    """Revue du 19/11 : l'exemption exige un fichier SUIVI par git dans ce depot, pas un chemin qui y ressemble.
    Forme `git grep` : c'est elle que l'exemption laisse passer (un `type` est bloque par une autre regle)."""
    code, err = juge(commande)
    assert code == BLOQUE and "fuite de secret" in err, err


def test_source_suivie_en_chemin_relatif_pointe_passe():
    """`./scripts/...` designe le meme fichier suivi que `scripts/...`."""
    code, err = juge('git grep -n "x" -- ./scripts/precommit_secret_scan.py')
    assert code == AUTORISE, err


pytestmark = [
    pytest.mark.skipif(not _HOOK.exists(), reason="bash_guard.py absent"),
    # Timeout 120 s (audit stabilite CI) : sous-processus python dans le hook.
    pytest.mark.timeout(120),
]


# --- le faux positif : la source nommee « secret » --------------------------
@pytest.mark.parametrize(
    "commande",
    [
        "git grep x -- scripts/precommit_secret_scan.py",
        'git -C "C:/d/Nokido" grep -n -E "secret" -- scripts/precommit_secret_scan.py',
    ],
)
def test_un_script_source_nomme_secret_passe(commande: str):
    """La cible est un SCRIPT suivi par git, pas une valeur : la regle ne le voit pas."""
    rc, err = juge(commande)
    assert rc == AUTORISE, f"{commande!r} doit passer (rc={rc}) :\n{err}"


def test_la_regle_de_secrets_ne_voit_pas_un_script_source_nomme_secret():
    """`cat` n'est pas un passthrough : le routage generique peut le bloquer, mais
    jamais avec le message de la regle « fuite de secret » (le faux positif)."""
    # chemin REEL et suivi (scripts/), pas un chemin qui ressemble a une source : l'exemption exige un fichier suivi
    rc, err = juge("cat scripts/precommit_secret_scan.py")
    assert "fuite de secret" not in err, f"faux positif de la regle de secrets : {err}"


# --- les valeurs restent bloquees par LA meme regle -------------------------
@pytest.mark.parametrize(
    "commande",
    [
        "git grep x -- .env",
        "type .mcp.json",
        "cat id_rsa",
        "git grep x -- settings.local.json",
        # Famille `.env*` : un nom de VALEUR qui commence par `.env` suivi d'un
        # séparateur non-frontière (`_`) doit rester bloqué sous scripts/.
        "git grep x -- scripts/.env_secret.py",
        "git grep x -- tools/.env_secret.py",
    ],
)
def test_une_valeur_secrete_reste_bloquee(commande: str):
    rc, err = juge(commande)
    assert rc == BLOQUE, f"{commande!r} doit rester bloque"
    assert "fuite de secret" in err, (
        f"{commande!r} n'est pas bloque par la regle de lecture de secrets : {err}"
    )


def test_git_show_du_blob_de_config_reste_bloque():
    """`.git/config` est une valeur : sa lecture par le blob git reste couverte."""
    rc, err = juge("git show HEAD:.git/config")
    assert rc == BLOQUE, "git show HEAD:.git/config doit rester bloque"


# --- l'exception est etroite ------------------------------------------------
def test_un_secret_hors_des_dossiers_source_reste_bloque():
    """`docs/` n'est pas un dossier source autorise : l'exception ne s'y applique pas."""
    rc, err = juge("cat docs/precommit_secret_scan.md")
    assert rc == BLOQUE, "hors scripts|tools|app|tests, l'ancien comportement reste"
    assert "fuite de secret" in err, err
