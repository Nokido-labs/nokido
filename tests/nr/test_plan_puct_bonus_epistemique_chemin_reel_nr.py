# -*- coding: utf-8 -*-
"""NR : le bonus epistemique du PUCT s'ACTIVE par le chemin reel, sans que le test ajoute app/ au sys.path.

Revue du 22/11 (livraison c91f3de21) : `plan_puct` importe `forge_active_inference` (dans app/), mais
forge_roadmap_keeper ne met que ROOT sur le sys.path (l. 37-38 : la garde teste app/ et insere ROOT). Le NR du
delegue ajoutait lui-meme app/ : vert, alors qu'en production le drapeau allume rendait `epistemic_etat == "erreur"`
et un bonus 0. Ici : sous-processus, seul tools/ sur le chemin, comme le lancement reel du keeper.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

_CODE = r"""
import json, os, sys
sys.path[:] = [p for p in sys.path if not p.rstrip('/\\').endswith(('app', 'tools'))]
sys.path.insert(0, os.path.join(sys.argv[1], 'tools'))
os.environ['PUCT_USE_EPISTEMIC'] = '1'
import forge_roadmap_keeper as k
items = [{"cle": "A", "etat": "OUVERT", "priorite": "P1", "classe": "M:lit", "surprise": 0.1},
         {"cle": "B", "etat": "OUVERT", "priorite": "P1", "classe": "M:lit", "surprise": 2.5}]
ctx = {"maintenant": "2026-11-22", "go_owner": [], "ressources_occupees": [], "quotas": {}, "en_cours": {},
       "ram_libre_gb": 16.0, "pression_ram": 0.1}
r = k.plan_puct(items, ["X", "Y"], resultats=[], visites={"A": 1, "B": 1}, duel=False, contexte=ctx)
print(json.dumps({"etat": r["epistemic_etat"], "erreurs": r["epistemic_erreurs"],
                  "bonus": sorted(a["bonus_epistemique"] for a in r["attributions"])}))
"""


def test_bonus_actif_par_le_chemin_reel():
    p = subprocess.run([sys.executable, "-c", _CODE, str(ROOT)], cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    r = json.loads(p.stdout.strip().splitlines()[-1])
    assert r["etat"] == "actif", r
    assert r["erreurs"] == []
    assert r["bonus"][0] > 0.0
