"""NR (08/12) : /tui -- app/Nokido.py servie par textual-serve ne doit RIEN ecrire d'autre que le protocole sur stdout.

Mesure job_070ca32c6ddd : les premiers octets de stdout etaient « [*] Cache Python purge (dossier: app) » puis
« secrets absents du coffre ». textual_serve/app_service.py lit le canal par readexactly(1) (type D/M/P) puis
readexactly(4) (taille) : un espace pris pour un type, « [*] » pour une taille, et la session se termine aussitot
(« Session ended » dans Chrome, websocket pourtant ouvert). Le driver web ecrit sur sys.__stdout__ ; les messages de
demarrage doivent aller sur stderr. Deuxieme defaut sur le meme chemin : le journal de session (logs/nokido_*.log)
levait PermissionError sous un compte sans droit d'ecriture sur logs/, a l'import.

app/Nokido.py est GELE (owner 01/10) ; correctif = exception datee, choix owner 08/12 « Reparer malgre le gel ».
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_TYPES = (b"D", b"M", b"P")
# Interpreteur du service NokidoTuiBridge (env sans pytest) : l'app est lancee avec LUI, pas avec celui de pytest.
_PY_SERVICE = Path(sys.executable).resolve().parent / "envs" / "nokido_services" / "python.exe"  # pas home() : compte bac
_PY_APP = str(_PY_SERVICE) if _PY_SERVICE.exists() else sys.executable


def _lancer_sous_driver_web(delai_s: float = 30.0) -> tuple[bytes, str]:
    env = dict(os.environ, TEXTUAL_DRIVER="textual.drivers.web_driver:WebDriver", TEXTUAL_FPS="60",
               TEXTUAL_COLOR_SYSTEM="truecolor", TERM_PROGRAM="textual", COLUMNS="120", ROWS="40",
               PYTHONIOENCODING="utf-8")
    p = subprocess.Popen([_PY_APP, str(ROOT / "app" / "Nokido.py")], cwd=str(ROOT), env=env,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    fin = time.time() + delai_s
    while time.time() < fin and p.poll() is None:
        time.sleep(0.5)
    p.kill()
    out, err = p.communicate(timeout=30)
    return out, err.decode("utf-8", "replace")


def _que_du_protocole(out: bytes) -> bool:
    """Le canal ne porte que des paquets type(1)+taille(4)+charge, apres l'eventuelle banniere __GANGLION__."""
    i = len(b"__GANGLION__\n") if out.startswith(b"__GANGLION__\n") else 0
    while i < len(out):
        if out[i:i + 1] not in _TYPES or i + 5 > len(out):
            return False
        i += 5 + int.from_bytes(out[i + 1:i + 5], "big")
    return True


def test_stdout_ne_porte_que_le_protocole_textual_serve():
    out, err = _lancer_sous_driver_web()
    assert _que_du_protocole(out), "texte hors protocole sur stdout : %r\nstderr: %s" % (out[:160], err[-400:])
    # Seul le journal de SESSION est vise (logs\nokido_<ts>.log) ; un %TEMP% non inscriptible du compte bac est hors sujet.
    assert not re.search(r"Permission denied: '[^']*[\\/]logs[\\/]+nokido_\d{8}_\d{6}\.log", err), (
        "journal de session non replie :\n" + err[-600:])
