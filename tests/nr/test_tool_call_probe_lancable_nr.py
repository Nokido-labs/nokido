# -*- coding: utf-8 -*-
"""NR -- 24/11 : `tools/forge_tool_call_probe.py` ne se lancait ni en job ni en trusted_script
(« No module named 'nokido_agent' ») : son amorcage n'ajoutait que app/ et tools/, pas la racine. La passerelle
OpenAI (:7777) refusait alors tout modele a nod avec OUTILS_NON_PROUVES, faute de releve. Le script doit se
lancer depuis un autre dossier, environnement sans PYTHONPATH, comme le fait un job."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_nvidia_nim_est_une_surface_mesurable():
    """24/11 : nod (requetes ~16 400 jetons) ne tient pas dans Groq gratuit ; NIM (gratuit, grand contexte, cle au
    coffre) est au routeur mais hors des surfaces de la sonde -> jamais prouve, jamais servi par la passerelle."""
    sys.path.insert(0, str(ROOT / "tools"))
    import forge_tool_call_probe as P

    noms = {s[0]: s for s in P.SURFACES}
    assert "nvidia" in noms
    assert noms["nvidia"][1] == "NVIDIA_API_KEY"
    assert noms["nvidia"][2].startswith("https://integrate.api.nvidia.com/v1")


def test_la_sonde_se_lance_hors_du_depot(tmp_path):
    """`--help` depuis un dossier etranger, sans PYTHONPATH : rc 0 et l'aide d'argparse, pas un ImportError."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}
    env["PYTHONNOUSERSITE"] = "1"
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "forge_tool_call_probe.py"), "--help"],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    assert "--modeles" in r.stdout
