"""NR 20/11 (contre-expertise externe, MESUREE) : forge_amygdala.publish emet `reward_salience` / `threat_salience`,
mais aucun module ne les lit ET ils etaient ABSENTS du catalogue de couplage : orphelins invisibles (un signal non
declare n'apparait dans aucun bilan). Declares ici avec `consumers=[]` assume : forge_signal_coupling les montre comme
orphelins tant que le chantier PPR saillance (decision owner 20/11) ne leur a pas donne de lecteur."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_signal_coupling as SC  # noqa: E402


def test_hormones_de_saillance_declarees_au_couplage():
    for nom in ("reward_salience", "threat_salience"):
        assert nom in SC.SIGNAUX, f"{nom} emise par forge_amygdala mais absente du catalogue de couplage"
        assert SC.SIGNAUX[nom]["kind"] == "hormone"


def test_hormones_emises_par_l_amygdale_toutes_declarees():
    src = (ROOT / "app" / "forge_amygdala.py").read_text(encoding="utf-8")
    for nom in ("reward_salience", "threat_salience"):
        if nom in src:
            assert nom in SC.SIGNAUX
