"""NR 04/12 (owner : « les commandes ne sont pas numérotées au tray, je ne peux pas les identifier ; pour des
suppressions groupées il faudrait qu'elles soient sélectionnables ») : libellé = numéro d'ordre + id court + la
COMMANDE elle-même (jamais la seule raison) ; retrait groupé = un marquage par id sélectionné, échecs comptés."""
import importlib.util
import sys
import types
from pathlib import Path

# pystray n'existe que dans l'interpreteur du tray : les fonctions testees sont PURES, un faux module suffit.
_faux = types.ModuleType("pystray")
_faux.MenuItem = lambda *a, **k: (a, k)
_faux.Menu = type("Menu", (), {"SEPARATOR": None, "__init__": lambda self, *a: None})
_faux.Icon = object
sys.modules.setdefault("pystray", _faux)
try:
    import PIL  # noqa: F401
except ImportError:
    _pil = types.ModuleType("PIL")
    for _n in ("Image", "ImageDraw", "ImageFont"):
        setattr(_pil, _n, types.ModuleType("PIL." + _n))
        sys.modules["PIL." + _n] = getattr(_pil, _n)
    sys.modules["PIL"] = _pil

RACINE = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("nokido_tray_nr", RACINE / "tools" / "nokido_tray.py")
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)


def test_libelle_numerote_avec_id_court_et_commande():
    c = {"id": "cmd-1b9d3d689bfe", "texte": "docker desktop stop", "raison": "longue raison", "demandeur": "CLAUDE"}
    lib = T.libelle_commande(3, c)
    assert lib.startswith("3. ") and "1b9d" in lib and "docker desktop stop" in lib, lib


def test_libelle_tronque_une_commande_longue():
    c = {"id": "cmd-aaaa0000", "texte": "x" * 200}
    assert len(T.libelle_commande(12, c)) <= 80


def test_retrait_groupe_marque_chaque_selection_et_compte_les_echecs():
    vus = []

    def marquer(cid):
        vus.append(cid)
        return cid != "cmd-b"

    ok, ko = T.retirer_selection(["cmd-a", "cmd-b", "cmd-c"], marquer)
    assert vus == ["cmd-a", "cmd-b", "cmd-c"] and (ok, ko) == (2, 1)
