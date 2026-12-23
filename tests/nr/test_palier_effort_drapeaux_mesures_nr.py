"""NR -- les drapeaux d'effort de forge_palier_effort suivent l'aide REELLE des binaires.

Mesure 18/12 (owner, commande tray cmd-009ebbd895a4, C:/tmp/sonde_aide_effort_cli_2026-12-18.py, sortie
`--help` de chaque binaire sous le compte owner) :
  claude 2.1.352   --effort <level>
  agy 1.6.0        --effort none|low|medium|high|xhigh|max
  codex 0.178.0    -c model_reasoning_effort
  vibe 3.1.5       --thinking off|low|medium|high|xhigh|max
  opencode v2.4.2  --model provider/model#variant
  copilot 1.0.128  --reasoning-effort none|minimal|low|medium|high|xhigh|max
  mammouth 1.17.11.2  run --variant <niveau>
  gemini 0.51.0    aucun drapeau d'effort dans l'aide -> None (UNKNOWN, pas d'invention)
Avant : vibe et opencode a None (« non relue le 23/10 »), copilot/mammouth/gemini absents.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_palier_effort as pe  # noqa: E402

ATTENDU = {
    "claude": "--effort",
    "agy": "--effort",
    "codex": "-c model_reasoning_effort",
    "vibe": "--thinking",
    "opencode": "#variant",
    "copilot": "--reasoning-effort",
    "mammouth": "--variant",
    "gemini": None,
}


def test_drapeaux_conformes_a_l_aide_mesuree():
    ecarts = {cli: (pe.DRAPEAUX_LUS.get(cli, {}).get("drapeau", "ABSENT"), attendu)
              for cli, attendu in ATTENDU.items()
              if pe.DRAPEAUX_LUS.get(cli, {}).get("drapeau", "ABSENT") != attendu}
    assert not ecarts, "DRAPEAUX_LUS diverge de l'aide mesuree le 18/12 (lu, attendu) : %s" % ecarts


def test_niveaux_agy_et_vibe_complets():
    assert "none" in pe.DRAPEAUX_LUS["agy"]["niveaux_aide"]
    assert set(pe.DRAPEAUX_LUS["vibe"]["niveaux_aide"]) >= {"off", "low", "medium", "high", "xhigh", "max"}
    assert set(pe.DRAPEAUX_LUS["copilot"]["niveaux_aide"]) >= {"none", "minimal", "low", "medium", "high", "xhigh", "max"}


def test_aucune_surface_ajoutee_sans_cablage():
    """Ajouter un drapeau MESURE n'ouvre pas une surface : copilot/mammouth/gemini restent hors SURFACES tant que
    leur lancement n'ecrit pas l'effort (admission SURF-ADM, decision owner 17/12)."""
    for cli in ("copilot", "mammouth", "gemini"):
        assert cli not in pe.SURFACES
