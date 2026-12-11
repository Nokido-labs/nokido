"""NR 04/12 : `forge_machine_vault.py set --key N8N_MCP_TOKEN` lance par l'owner depuis la racine du projet
(cwd sans le depot Nokido au sys.path) refusait TOUTE cle : _est_nom_reserve rendait True faute de pouvoir importer
`nokido_agent` (« inimportable = reserve »). Le module retrouve la racine de son depot avant de conclure ;
l'abstention prudente reste pour un import reellement casse.
"""
import subprocess
import sys
from pathlib import Path

from nokido_agent.app import forge_machine_vault as V

MODULE = Path(V.__file__).resolve()
CODE = (
    "import runpy, sys\n"
    "sys.path[:] = [p for p in sys.path if 'Nokido' not in p]\n"
    "g = runpy.run_path(r'%s', run_name='essai_nr')\n"
    "print('RESERVE', g['_est_nom_reserve']('N8N_MCP_TOKEN'))\n" % MODULE
)


def test_nom_ordinaire_non_reserve_hors_racine(tmp_path):
    p = subprocess.run([sys.executable, "-c", CODE], cwd=tmp_path, capture_output=True, text=True,
                       errors="replace", timeout=120)
    assert "RESERVE False" in p.stdout, (p.stdout[-400:], p.stderr[-800:])
