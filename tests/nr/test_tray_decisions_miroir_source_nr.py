"""NR 13/12 : le tray tenait un miroir ecrit a la main des ordres a DECISION (`DECISIONS_TRAY`). Il avait derive :
gordon-consulter, oauth-client-admin et negociation-pare-feu absents -> le tray prenait l'ordre et ne renvoyait
jamais le Oui de l'owner au hub (logs/ordres_bureau.jsonl : ordre-474d3cac03cb `pris`, aucune decision).

Contrat : le miroir LITTERAL du tray couvre a lui seul toutes les decisions de la source (repli si l'import de la
source echoue). Le tray importe pystray : on lit son source par AST, sans l'importer."""
import ast
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ob = importlib.import_module("nokido_agent.app.forge_ordres_bureau")


def _miroir_litteral():
    arbre = ast.parse((ROOT / "tools" / "nokido_tray.py").read_text(encoding="utf-8"))
    for n in arbre.body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "DECISIONS_TRAY" for t in n.targets):
            return set(ast.literal_eval(n.value))
    raise AssertionError("DECISIONS_TRAY litteral introuvable dans tools/nokido_tray.py")


def test_le_miroir_litteral_couvre_toute_la_source():
    manque = set(ob.DECISIONS) - _miroir_litteral()
    assert not manque, "decisions absentes du miroir du tray (Oui jamais renvoye) : %s" % sorted(manque)
