"""NR 08/12 (owner : « j'utilise Ditto, on pourrait simplifier ») : une commande deposee arrive PURE au presse-papier
(donc dans l'historique Ditto), en syntaxe PowerShell. Vecu : l'owner a colle `cmd-293622980c2a : cd /d "..."` dans
PowerShell 7 -- id colle devant la commande, et `cd /d` est du cmd.exe."""
from __future__ import annotations

import asyncio
import ast
import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nokido_agent.app import forge_ordres_bureau as ob  # noqa: E402

def _faux_modules() -> dict:
    """pystray n'existe que dans l'interpreteur du tray. Les faux ne vivent que le temps du chargement
    (test_tray_notification_apostrophe_nr : aucun faux module ne reste dans sys.modules)."""
    faux = types.ModuleType("pystray")
    faux.MenuItem = lambda *a, **k: (a, k)
    faux.Menu = type("Menu", (), {"SEPARATOR": None, "__init__": lambda self, *a: None})
    faux.Icon = object
    modules = {"pystray": faux}
    try:
        import PIL  # noqa: F401
    except ImportError:
        modules["PIL"] = types.ModuleType("PIL")
        for n in ("Image", "ImageDraw", "ImageFont"):
            modules["PIL." + n] = types.ModuleType("PIL." + n)
            setattr(modules["PIL"], n, modules["PIL." + n])
    return modules


def _charger(nom: str, fichier: str):
    spec = importlib.util.spec_from_file_location(nom, ROOT / "tools" / fichier)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


with pytest.MonkeyPatch.context() as _mp:
    for _nom, _mod in _faux_modules().items():
        if _nom not in sys.modules:
            _mp.setitem(sys.modules, _nom, _mod)
    T = _charger("nokido_tray_pp_nr", "nokido_tray.py")
H = _charger("hook_tray_pp_nr", "hook_tray_en_attente.py")


@pytest.fixture()
def copies(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, "JOURNAL", tmp_path / "ordres.jsonl")
    monkeypatch.setattr(ob, "COMMANDES", tmp_path / "commandes_owner.jsonl")
    vus: list = []
    monkeypatch.setattr(T, "_presse_papier", lambda t: vus.append(t) or True)
    monkeypatch.setattr(T, "_notify", lambda *a, **k: None)
    monkeypatch.setattr(T, "PAUSE_ENTRE_COPIES_S", 0.0, raising=False)
    monkeypatch.setitem(T._state, "demarrage", 0.0)
    monkeypatch.setitem(T._state, "copiees", set())
    monkeypatch.setitem(T._state, "commandes", [])
    return vus


def _deposer(texte: str) -> dict:
    return asyncio.run(ob.demander_ordre("CLAUDE", "commande-deposer", "motif", texte=texte))


def _relever_et_copier():
    T._state["commandes"] = ob.commandes_en_attente()
    T._copier_nouvelles_commandes()


def test_le_presse_papier_recoit_la_commande_pure_sans_id(copies):
    assert _deposer("cmd-293622980c2a : Get-Process  # note")["etat"] == ob.DEPOSE
    _relever_et_copier()
    assert copies == ["Get-Process"]


def test_une_copie_par_commande_dans_l_ordre_de_depot_et_une_seule_fois(copies):
    _deposer("git status")
    _deposer("git diff")
    _relever_et_copier()
    _relever_et_copier()
    assert copies == ["git status", "git diff"]


def test_presse_papier_occupe_la_copie_est_retentee_dans_l_ordre(copies, monkeypatch):
    _deposer("git status")
    _deposer("git diff")
    monkeypatch.setattr(T, "_presse_papier", lambda t: False)
    _relever_et_copier()
    monkeypatch.setattr(T, "_presse_papier", lambda t: copies.append(t) or True)
    _relever_et_copier()
    assert copies == ["git status", "git diff"]


def test_une_commande_anterieure_au_demarrage_du_tray_n_est_pas_recopiee(copies):
    _deposer("git status")
    T._state["demarrage"] = 4e9
    _relever_et_copier()
    assert copies == []


@pytest.mark.parametrize("texte", [
    'cd /d "C:\\x"',
    'cmd-293622980c2a : cd /d "C:\\x"',
    "set NOKIDO=1",
    'git status; set X=1',
    'notepad "%USERPROFILE%\\a.txt"',
])
def test_les_formes_cmd_exe_sont_refusees_avec_un_message(copies, texte):
    r = _deposer(texte)
    assert r["etat"] == ob.REFUSE and "PowerShell" in r["raison"], r
    assert ob.commandes_en_attente() == []


@pytest.mark.parametrize("texte", [
    "git status && git diff",
    'git log --format="%an%x09%h"',
    "Set-Location C:\\x",
    '$env:NOKIDO="1"',
])
def test_les_formes_powershell_sont_acceptees(copies, texte):
    assert _deposer(texte)["etat"] == ob.DEPOSE
    assert ob.commandes_en_attente()[-1]["texte"] == texte


def test_un_texte_caviarde_est_refuse_au_depot(copies):
    r = _deposer('& "C:/[BASE64_SUSPECT_1].exe" x.py')
    assert r["etat"] == ob.REFUSE and "caviard" in r["raison"], r
    assert ob.commandes_en_attente() == []


def test_le_tray_ne_copie_pas_un_texte_caviarde_du_journal(copies):
    T._state["commandes"] = [{"id": "cmd-a", "texte": "[PATH_WIN_1]\\x.py", "depose_a": 1.0}]  # caviardage-ok
    T._copier_nouvelles_commandes()
    assert copies == []


def test_la_boucle_du_tray_declenche_la_copie():
    arbre = ast.parse((ROOT / "tools" / "nokido_tray.py").read_text(encoding="utf-8"))
    boucle = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "_poll_loop")
    appels = [ast.unparse(n.func) for n in ast.walk(boucle) if isinstance(n, ast.Call)]
    assert "_copier_nouvelles_commandes" in appels, appels


def test_le_menu_montre_la_commande_avant_l_id():
    lib = T.libelle_commande(3, {"id": "cmd-1b9d3d689bfe", "texte": "docker desktop stop"})
    assert lib.startswith("3. docker desktop stop") and lib.endswith("[1b9d]"), lib


def test_le_rappel_du_hook_ne_colle_jamais_l_id_devant_la_commande():
    r = H.rappel([{"id": "cmd-293622980c2a", "texte": "git status", "depose_a": 0}], maintenant=60)
    ligne = next(x for x in r.splitlines() if "git status" in x)
    assert ligne.strip() == "git status", r
    assert "cmd-293622980c2a" in r
