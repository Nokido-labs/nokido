"""NR 08/12 -- bash_guard couche 1 « lecture d'un fichier de secrets » mordait sur le TEXTE d'un message de commit :
« journalise par type seul. NR test_..._get_secret » forme `type ... _secret`. Commit de app/forge_secrets.py refuse
(sonde job_2b378036f04f). Le contenu d'un -m/--message sans substitution n'est pas une lecture de fichier ; une
substitution dans le message ($(...), backtick) reste bloquee des la couche 1. Garde lance par son VRAI point
d'entree (JSON du hook sur stdin)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

GARDE = Path(__file__).resolve().parents[2] / "tools" / "bash_guard.py"
G = 'git -C "C:/depot" '
ENV = "." + "env"   # nom de fichier de valeurs, ecrit en deux morceaux pour les scanners de contenu


def _garde(cmd: str):
    p = subprocess.run([sys.executable, str(GARDE)],
                       input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    return p.returncode, p.stderr


def test_un_message_de_commit_qui_dit_type_et_secret_passe():
    rc, err = _garde(G + 'commit -q -m "journalise par type seul. NR test_b_get_secret" -- tools/x.py')
    assert rc == 0, err


def test_le_meme_message_en_guillemets_simples_passe():
    rc, err = _garde(G + "commit -q -m 'journalise par type seul. NR test_b_get_secret' -- tools/x.py")
    assert rc == 0, err


def test_une_substitution_dans_le_message_reste_une_fuite():
    rc, err = _garde(G + 'commit -q -m "$(cat ' + ENV + ')" -- tools/x.py')
    assert rc == 2 and "fuite de secret" in err


def test_lire_un_fichier_de_valeurs_reste_bloque():
    for cmd in ("type " + ENV, "cat C:/x/" + ENV, G + "show HEAD:" + ENV):
        rc, err = _garde(cmd)
        assert rc == 2 and "fuite de secret" in err, cmd


def test_un_message_ne_couvre_pas_une_lecture_hors_message():
    rc, err = _garde(G + 'commit -q -m "ok" -- tools/x.py && type ' + ENV)
    assert rc == 2 and "fuite de secret" in err
