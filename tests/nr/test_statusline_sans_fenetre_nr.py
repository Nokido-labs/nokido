# -*- coding: utf-8 -*-
"""La statusline ne doit jamais ouvrir de fenetre console chez l'owner (mesure 20/12).

Sortie de C:/tmp/fenetres_owner_20.ps1 collee par l'owner a 01 h 53 : en session 1 (bureau visible), un
`powershell.exe` toutes les 1 a 7 s, parent `nokido_statusline.py`, ligne
`powershell -NoProfile -WindowStyle Hidden ... caveman-statusline.ps1`. `-WindowStyle Hidden` ne cache la
fenetre qu'APRES le demarrage de PowerShell : la console est d'abord creee, visible, puis masquee -- les
« fenetres PowerShell 5.1 vides qui popent en permanence ». Le remede est au lancement : CREATE_NO_WINDOW.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

CREATE_NO_WINDOW = 0x08000000


def test_chainage_caveman_sans_console(tmp_path, monkeypatch):
    import nokido_statusline as sl

    script = tmp_path / "plugins" / "cache" / "caveman" / "x" / "caveman-statusline.ps1"
    script.parent.mkdir(parents=True)
    script.write_text("Write-Output ok", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_PLUGINS_DIR", str(tmp_path))
    vus = []

    def faux_run(cmd, **kw):
        vus.append(kw)
        return subprocess.CompletedProcess(cmd, 0, stdout="ligne caveman", stderr="")

    monkeypatch.setattr(subprocess, "run", faux_run)
    assert sl._statusline_amont() == "ligne caveman"
    assert vus, "le chainage n'a pas lance PowerShell : le test ne mesure rien"
    assert vus[0].get("creationflags", 0) & CREATE_NO_WINDOW, (
        "PowerShell lance sans CREATE_NO_WINDOW : une console s'ouvre a chaque rafraichissement de la statusline")


def test_cliquet_tout_lancement_powershell_de_la_statusline_sans_console():
    """Toute invocation de powershell/pwsh dans la statusline porte creationflags (cliquet de famille)."""
    import ast

    src = (ROOT / "tools" / "nokido_statusline.py").read_text(encoding="utf-8")
    fautifs = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in ("run", "Popen", "check_output", "call"):
            texte = ast.get_source_segment(src, n) or ""
            if ("powershell" in texte.lower() or "pwsh" in texte.lower()) and not any(
                    k.arg == "creationflags" for k in n.keywords):
                fautifs.append(n.lineno)
    assert not fautifs, "lancement PowerShell sans creationflags aux lignes %s" % fautifs
