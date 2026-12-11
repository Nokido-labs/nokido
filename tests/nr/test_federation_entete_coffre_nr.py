"""NR 04/12 : la federation MCP (forge_mcp_federation) appelle un serveur distant AUTHENTIFIE sans que le jeton vive
dans la config versionnee. Cas : MCP d'instance n8n (owner « doit y avoir mieux » que la copie de base), jeton au
coffre N8N_MCP_TOKEN, lu a l'appel.

Contrat :
- `headers_secrets` : gabarit « Bearer {CLE} » resolu par le coffre au moment de l'appel ;
- secret absent -> ILLISIBLE AVANT toute connexion (jamais d'appel sans authentification) ;
- la valeur du secret n'apparait jamais dans le resultat, meme en erreur ;
- CLI --outils / --call presentes (point d'entree reel).
"""
import asyncio
import subprocess
import sys
from pathlib import Path

from nokido_agent.app import forge_mcp_federation as F

SPEC = {"transport": "http", "url": "http://127.0.0.1:9/mcp-server/http",
        "headers": {"X-Client": "nokido"}, "headers_secrets": {"Authorization": "Bearer {N8N_MCP_TOKEN}"}}


def test_entete_resolu_depuis_le_coffre(monkeypatch):
    monkeypatch.setattr(F, "_lire_secret", lambda cle: "abc123" if cle == "N8N_MCP_TOKEN" else None)
    entetes, valeurs = F._resoudre_entetes(SPEC)
    assert entetes == {"X-Client": "nokido", "Authorization": "Bearer abc123"}
    assert valeurs == ["abc123"]


def test_secret_absent_illisible_sans_connexion(monkeypatch):
    monkeypatch.setattr(F, "_lire_secret", lambda cle: None)
    r = asyncio.run(F.call("n8n", SPEC, "search_workflows", {}))
    assert r["ok"] is False and r["etat"] == "ILLISIBLE" and "N8N_MCP_TOKEN" in r["error"]


def test_secret_jamais_dans_l_erreur(monkeypatch):
    monkeypatch.setattr(F, "_lire_secret", lambda cle: "SECRETXYZ987")
    r = asyncio.run(F.call("n8n", SPEC, "search_workflows", {}))  # port 9 ferme : erreur reseau
    assert r["ok"] is False
    assert "SECRETXYZ987" not in repr(r)


def test_coffre_joignable_hors_racine(tmp_path):
    """Mesure 04/12 : `trusted_script app/forge_mcp_federation.py --outils n8n` -> ModuleNotFoundError nokido_agent
    dans _lire_secret (racine du depot absente du sys.path). Le module retrouve sa racine."""
    module = Path(F.__file__).resolve()
    code = ("import runpy, sys\n"
            "sys.path[:] = [p for p in sys.path if 'Nokido' not in p]\n"
            "g = runpy.run_path(r'%s', run_name='essai_nr')\n"
            "print('SECRET', repr(g['_lire_secret']('NR_CLE_INEXISTANTE_04DEC')))\n" % module)
    p = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True,
                       errors="replace", timeout=120)
    assert "SECRET None" in p.stdout, (p.stdout[-300:], p.stderr[-600:])


def test_cli_expose_outils_et_call(tmp_path):
    racine = Path(F.__file__).resolve().parents[1]
    p = subprocess.run([sys.executable, str(racine / "app" / "forge_mcp_federation.py"), "--help"],
                       cwd=tmp_path, capture_output=True, text=True, errors="replace", timeout=60)
    assert p.returncode == 0, p.stderr[-500:]
    assert "--call" in p.stdout and "--outils" in p.stdout
