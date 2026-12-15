"""NR constat pair ChatGPT 12/12 (rapport_polyglotte_20261212, approuve ordre-41033817f0e5).

`HybridCortex.stream_prism` importait `publish` depuis `forge_event_stream`, qui n'exporte AUCUNE fonction
module-level `publish` (seulement la methode asynchrone `EventStream.publish(Event)`). L'ImportError etait avalee
(`except Exception: pass`) : le flux « transient.stream » n'a jamais ete publie, sans aucun consommateur, et la
methode pretendait le contraire. Contrat : tout `from nokido_agent.app.X import Y` du module resout un nom
REELLEMENT defini dans X ; le coupe-circuit de securite reste intact.
"""
import ast
import asyncio
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORTEX = ROOT / "app" / "forge_hybrid_cortex.py"


def _noms_module(chemin: Path) -> set:
    arbre = ast.parse(chemin.read_text(encoding="utf-8"))
    noms = set()
    for n in arbre.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            noms.add(n.name)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            cibles = n.targets if isinstance(n, ast.Assign) else [n.target]
            noms.update(c.id for c in cibles if isinstance(c, ast.Name))
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            noms.update((a.asname or a.name).split(".")[0] for a in n.names)
    return noms


def test_imports_internes_resolvent_un_nom_reel():
    manquants = []
    for n in ast.walk(ast.parse(CORTEX.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("nokido_agent.app."):
            cible = ROOT / "app" / (n.module.split(".")[-1] + ".py")
            if not cible.exists():
                continue
            definis = _noms_module(cible)
            manquants += [f"{n.module}.{a.name} (l.{n.lineno})" for a in n.names if a.name not in definis]
    assert not manquants, f"import d'un nom inexistant, avale en silence : {manquants}"


def _cortex():
    import importlib.util
    spec = importlib.util.spec_from_file_location("cortex_nr", CORTEX)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_coupe_circuit_intact_et_flux_sain_passe():
    mod = _cortex()
    cortex = mod.HybridCortex.__new__(mod.HybridCortex)
    menace = next(iter(mod._SECURITY_THREATS))
    assert asyncio.run(cortex.stream_prism(f"avant {menace} apres")) is False
    assert asyncio.run(cortex.stream_prism("texte ordinaire")) is True


def test_fork2_garde_son_intention_et_avoue_son_etat():
    """Owner 12/12 : l'intention (Shadow Stream) est GARDEE, pas retiree ; tant qu'elle n'est pas cablee, l'etat
    est NON_CABLE et chaque chunk non republie est COMPTE -- jamais un « ok » ni un silence."""
    mod = _cortex()
    cortex = mod.HybridCortex.__new__(mod.HybridCortex)
    avant = mod.etat_fork2()["non_publies"]
    asyncio.run(cortex.stream_prism("a"))
    asyncio.run(cortex.stream_prism("b"))
    etat = mod.etat_fork2()
    assert etat["etat"] == "NON_CABLE"
    assert etat["non_publies"] == avant + 2
