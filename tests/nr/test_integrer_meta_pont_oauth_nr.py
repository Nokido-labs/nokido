"""23/11 : premier usage REEL de `run action=integrer` (porte de merge voie hub, 194d61e75) depuis Claude Code par le
pont OAuth -> « REFUS : argument(s) hors liste blanche : _br_agent, _br_ts ». Le pont injecte ses metadonnees
`_br_*` dans chaque appel ; le NR livre ne passait pas par le pont. Contrat : les seules cles `_br_*` sont tolerees,
toute autre cle inconnue reste refusee."""
# pylint: disable=wrong-import-position,import-error
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from forge_mcp_registry import ToolRegistry  # noqa: E402

_BASE = {"action": "integrer", "mode": "reconcilier", "sha": "b73cab1a3",
         "fichiers": ["docs/veilles/x.md"], "tests": ["tests/nr/test_x_nr.py"], "sujet": "docs: x"}


def test_metadonnees_du_pont_oauth_tolerees():
    val, err = ToolRegistry._valider_args_integrer(dict(_BASE, _br_agent="OAUTH_x", _br_ts=1.0), "OAUTH_x", 1, ROOT)
    assert err is None and val is not None, err


def test_booleens_en_chaine_exacte_acceptes():
    # 23/11 : 2e refus au 1er usage reel -- « apply doit etre un booleen » : le schema MCP en cache du client ne
    # declare pas `apply`, la valeur arrive en CHAINE "true". Seules "true"/"false" exactes sont acceptees.
    val, err = ToolRegistry._valider_args_integrer(dict(_BASE, apply="true"), "OAUTH_x", 1, ROOT)
    assert err is None and val["apply"] is True, err
    val, err = ToolRegistry._valider_args_integrer(dict(_BASE, apply="oui"), "OAUTH_x", 1, ROOT)
    assert val is None and "booleen" in (err or ""), err
    val, err = ToolRegistry._valider_args_integrer(dict(_BASE, allow_critical="true"), "OAUTH_x", 1, ROOT)
    # 25/11 (choix owner « elicitation ») : chaine acceptee comme booleen ; ring 1 n'est plus refuse a la validation,
    # l'owner confirme ensuite par elicitation (NR test_integrer_critique_elicitation_nr).
    assert err is None and val["allow_critical"] is True, err


def test_listes_recues_en_chaine_json_acceptees():
    # 23/11 : 3e refus au 1er usage reel -- « tests obligatoire et non vide » : `tests`/`fichiers` arrivent en CHAINE
    # JSON (schema en cache du client). Une chaine qui se decode en liste de chaines est acceptee ; le reste refuse.
    import json
    args = dict(_BASE, tests=json.dumps(_BASE["tests"]), fichiers=json.dumps(_BASE["fichiers"]))
    val, err = ToolRegistry._valider_args_integrer(args, "OAUTH_x", 1, ROOT)
    assert err is None and val["tests"] == _BASE["tests"] and val["fichiers"] == _BASE["fichiers"], err
    val, err = ToolRegistry._valider_args_integrer(dict(_BASE, tests='{"a": 1}'), "OAUTH_x", 1, ROOT)
    assert val is None, "un objet JSON n'est pas une liste"


def test_sortie_ecrite_dans_le_depot_pas_le_temp_du_hub(tmp_path):
    # 23/11 : 4e echec au 1er usage reel -- « aucune sortie JSON de forge_merge_gate (rc=1) » : le hub (LocalSystem)
    # creait la sortie dans SON temp systeme, ou le processus lance sous le compte OWNER n'ecrit pas. La sortie vit
    # sous <depot>/sandbox/workspace, lisible et ecrivable par les deux comptes.
    d = ToolRegistry._dossier_sortie_integrer(tmp_path)
    assert d.is_dir() and d.resolve().is_relative_to((tmp_path / "sandbox" / "workspace").resolve()), d


def test_cle_inconnue_toujours_refusee():
    val, err = ToolRegistry._valider_args_integrer(dict(_BASE, commande="calc.exe"), "OAUTH_x", 1, ROOT)
    assert val is None and "hors liste blanche" in (err or ""), err
