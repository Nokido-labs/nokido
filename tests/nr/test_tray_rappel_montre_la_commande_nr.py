# -*- coding: utf-8 -*-
"""NR 06/12 (owner : « elles venaient toutes du tray, c'est donc toi qui les as mises ! ») : le rappel des commandes
en attente n'affichait que `raison` ; un depot sans raison apparaissait VIDE -- trois commandes de l'agent (mkdir,
mv des veilles, gps) restees 34 h sans que l'agent les reconnaisse quand l'owner en a colle la sortie. Le rappel
montre la COMMANDE (texte), et la raison si elle existe."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("hook_tray_nr", ROOT / "tools" / "hook_tray_en_attente.py")
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)


def test_le_rappel_montre_la_commande_meme_sans_raison():
    r = H.rappel([{"id": "cmd-82198f134ead", "texte": "mv E:\\nokido_veille_* E:\\sauvegarde", "raison": "",
                   "depose_a": 0}], maintenant=60)
    assert "mv E:\\nokido_veille_*" in r, r


def test_le_rappel_garde_la_raison():
    r = H.rappel([{"id": "cmd-x", "texte": "mkdir E:\\a", "raison": "sauvegarde avant purge", "depose_a": 0}],
                 maintenant=60)
    assert "mkdir E:\\a" in r and "sauvegarde avant purge" in r, r
