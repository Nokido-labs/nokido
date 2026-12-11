"""NR 18/11 (job_ee24225d, AGY) : CONTEXTE_NON_SERVI a tort MALGRE a500e1899. La voie AGY absolutise la consigne
(forge_task_executor.py:4773) : la ligne machine `[LIVRABLE_CONTRAT] {json}` recevait des antislashs Windows ->
`JSONDecodeError Invalid \\escape` -> contrat lu VIDE -> livrable plus exclu (mesure job_8d1ae956365e sur
ee24225d et e2697413). Une ligne destinee a l'EXECUTEUR n'est jamais reecrite pour l'agent.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

WT = r"C:\Users\x\nokido_worktrees\taches\antigravity_ee24225d135b"
CONTRAT = "[LIVRABLE_CONTRAT] " + json.dumps({"livrable": {"type": "fichier", "chemins": ["docs/rapports/x.md"]}})


def test_la_ligne_contrat_reste_intacte_et_lisible():
    d = T._absolutiser_chemins("PRODUIRE : docs/rapports/x.md\nlire app/forge_a.py\n" + CONTRAT, WT)
    assert CONTRAT in d.splitlines()
    assert T._chemins_livrables(d) == {"docs/rapports/x.md"}


def test_les_autres_chemins_restent_absolutises():
    d = T._absolutiser_chemins("lire app/forge_a.py\n" + CONTRAT, WT)
    assert WT + "\\app\\forge_a.py" in d
