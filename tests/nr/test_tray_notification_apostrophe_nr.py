# -*- coding: utf-8 -*-
"""NR - notification tray : le message n'entre jamais dans le script PowerShell.

Revue du 13/11 (job_5dea2fb56c89) : doubler l'apostrophe ASCII ne suffisait pas, U+2018, U+2019, U+201A et
U+201B ferment aussi une chaine PowerShell entre apostrophes, et la suite du message s'executait. Le script est
desormais CONSTANT et lit le message dans une variable d'environnement : plus rien a echapper.
"""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# pystray/PIL : le VRAI module d'abord ; un faux seulement s'il est absent, et retire aussitot
# le tray importe. Laisse dans sys.modules, un faux PIL empoisonnait tous les tests suivants du
# meme worker (pre-vol du 13/11 : 11 rouges, « module 'PIL.Image' has no attribute 'new' »).
_FAUX = []
for _mod in ("pystray", "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont"):
    if _mod in sys.modules:
        continue
    try:
        __import__(_mod)
    except Exception:  # muet-ok : module absent ou inutilisable ici, on le simule le temps de l'import
        sys.modules[_mod] = types.ModuleType(_mod)
        _FAUX.append(_mod)

try:
    T = pytest.importorskip("nokido_tray")
finally:
    for _mod in _FAUX:
        sys.modules.pop(_mod, None)


def test_aucun_faux_module_ne_reste_dans_sys_modules():
    for nom in ("pystray", "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont"):
        mod = sys.modules.get(nom)
        assert mod is None or getattr(mod, "__file__", None) or getattr(mod, "__path__", None), (
            f"{nom} est un faux module laisse dans sys.modules : il empoisonne les tests suivants")


_HOSTILES = (
    "x');Write-Output INJECTE;('",              # apostrophe ASCII
    "x’);Write-Output INJECTE;(‘",    # apostrophes typographiques (charge reproduite par la revue)
    "x‚);Write-Output INJECTE;(‛",
    "$(Write-Output INJECTE) `\" ; & echo",
)


def _capturer(monkeypatch):
    capture = {}

    class _P:
        def poll(self):
            return None

    def fake_popen(cmd, **kw):
        capture["cmd"], capture["env"] = cmd, kw.get("env") or {}
        return _P()

    monkeypatch.setattr(T.subprocess, "Popen", fake_popen)
    return capture


@pytest.mark.parametrize("msg", _HOSTILES)
def test_le_message_n_entre_jamais_dans_le_script(monkeypatch, msg):
    capture = _capturer(monkeypatch)
    T._notify(msg)
    assert "INJECTE" not in " ".join(capture["cmd"]), "le message a ete insere dans la ligne de commande PowerShell"
    assert capture["cmd"][-1] == T._SCRIPT_NOTIFICATION, "le script doit rester CONSTANT"
    assert capture["env"].get(T._VAR_NOTIFICATION) == T._texte_notification(msg)


def test_le_script_lit_le_message_dans_l_environnement():
    assert "$env:" + T._VAR_NOTIFICATION in T._SCRIPT_NOTIFICATION
    assert "{" not in T._SCRIPT_NOTIFICATION, "aucun gabarit a remplir : le script ne porte aucune donnee"


def test_les_apostrophes_sont_transmises_telles_quelles():
    msg = "confirmé par l'owner ’ ‘"
    assert T._texte_notification(msg) == msg


def test_caracteres_de_controle_remplaces():
    assert T._texte_notification("ligne1\nligne2\rfin\ttab\x00nul") == "ligne1 ligne2 fin tab nul"


def test_message_borne_a_240():
    assert len(T._texte_notification("x" * 500)) == 240


def test_l_environnement_parent_est_conserve(monkeypatch):
    monkeypatch.setenv("NOKIDO_TEMOIN_ENV", "ok")
    capture = _capturer(monkeypatch)
    T._notify("bonjour")
    assert capture["env"].get("NOKIDO_TEMOIN_ENV") == "ok"