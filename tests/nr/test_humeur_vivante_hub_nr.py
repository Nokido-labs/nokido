"""23/11 owner : horloge de /forge/network figee et decalee (« decalage d'heure UTC vs heure machine »). Mesure :
/api/network/mood rendait ts = demarrage du hub ; le hub importait `init_db` de forge_system_mood, nom ABSENT ->
ImportError avalee en debug -> `start_mood_daemon` jamais appele (_daemon_started False) : l'humeur ne vivait pas.
Contrat : tout nom que le hub importe de forge_system_mood existe ; l'humeur se recalcule (ts avance)."""
# pylint: disable=wrong-import-position,import-error
import ast
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_system_mood as M  # noqa: E402


def test_le_hub_n_importe_que_des_noms_existants_de_l_humeur():
    arbre = ast.parse((ROOT / "tools" / "nokido_hub.py").read_text(encoding="utf-8"))
    noms = [a.name for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom)
            and (n.module or "").endswith("forge_system_mood") for a in n.names]
    assert noms, "le hub n'importe plus forge_system_mood : demarrage de l'humeur introuvable"
    absents = [n for n in noms if not hasattr(M, n)]
    assert not absents, "noms importes absents de forge_system_mood : %s" % absents


def test_l_humeur_se_recalcule():
    avant = M.get_mood().ts
    time.sleep(1.1)
    M.update_mood()
    assert M.get_mood().ts != avant
