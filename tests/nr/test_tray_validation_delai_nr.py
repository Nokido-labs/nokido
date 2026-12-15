"""NR 14/12 (choix owner « délai puis NON, et le dire ») : une instance de tray a pris deux ordres a_valider (21:25,
21:42) sans fenêtre visible ; MessageBoxW, sans délai, les a retenus jusqu'à la relance du tray. La fenêtre expire
désormais à l'échéance de l'ordre (bornée à [30 s, 600 s]) ; l'expiration vaut NON et une notification le dit.
Fonctions extraites par AST (convention des NR du tray, pystray non requis) ; user32 simulé (aucune fenêtre).
"""
from __future__ import annotations

import ast
import os
import time
import types
from pathlib import Path

_SRC = (Path(__file__).resolve().parents[2] / "tools" / "nokido_tray.py").read_text(encoding="utf-8")
_ARBRE = ast.parse(_SRC)


def _constante(nom: str):
    n = next(n for n in _ARBRE.body if isinstance(n, ast.Assign)
             and any(isinstance(c, ast.Name) and c.id == nom for c in n.targets))
    return ast.literal_eval(n.value)


def _fonction_du_tray(nom: str, globales: dict):
    noeud = next(n for n in _ARBRE.body if isinstance(n, ast.FunctionDef) and n.name == nom)
    module = compile(ast.Module(body=[noeud], type_ignores=[]), "nokido_tray.py", "exec")
    code = next(c for c in module.co_consts if isinstance(c, types.CodeType) and c.co_name == nom)
    globales.setdefault("__builtins__", __builtins__)
    # FunctionType ne porte pas les valeurs par defaut (evaluees par l'instruction def) : les transmettre.
    defauts = tuple(ast.literal_eval(d) for d in noeud.args.defaults) or None
    return types.FunctionType(code, globales, nom, defauts)


def _espace():
    g = {"os": os, "time": time, "vues": [],
         "VALIDATION_DELAI_MIN_S": _constante("VALIDATION_DELAI_MIN_S"),
         "VALIDATION_DELAI_MAX_S": 600.0,  # defaut de NOKIDO_TRAY_VALIDATION_S
         "MB_TIMEDOUT": _constante("MB_TIMEDOUT")}
    g["_notify"] = lambda m, *a, **k: g["vues"].append(m)
    for nom in ("_delai_validation_s", "_boite_oui_non", "_valider_par_fenetre"):
        g[nom] = _fonction_du_tray(nom, g)
    return g


class _User32:
    def __init__(self, rep, avec_delai=True):
        self.rep, self.appels, self.styles = rep, [], []
        if avec_delai:
            self.MessageBoxTimeoutW = self._avec_delai

    def _avec_delai(self, hwnd, texte, titre, styles, langue, ms):
        self.appels.append(("timeout", ms))
        self.styles.append(styles)
        return self.rep

    def MessageBoxW(self, hwnd, texte, titre, styles):  # noqa: N802 - nom de l'API Windows
        self.appels.append(("sans_delai", None))
        self.styles.append(styles)
        return self.rep


MB_DEFBUTTON2 = 0x100


def test_non_est_le_bouton_par_defaut_avec_et_sans_delai():
    # 14/12 : ordre-6a4eaac25701 et ordre-ecaa11af67c0 decides Oui en ~9 s alors que l'owner ne devait PAS cliquer.
    # La fenetre passe au premier plan (MB_SETFOREGROUND) avec Oui par defaut : une touche Entree tapee ailleurs
    # vaut Oui. Le bouton par defaut doit etre Non.
    g = _espace()
    for u in (_User32(7), _User32(7, avec_delai=False)):
        g["_boite_oui_non"]({"id": "o"}, "t", user32=u)
        assert u.styles and all(s & MB_DEFBUTTON2 for s in u.styles), [hex(s) for s in u.styles]


def test_toute_fenetre_oui_non_du_tray_a_non_par_defaut():
    # couvre aussi la 2e fenetre du consentement OAuth (droits eleves ring 1), appelee via ctypes directement
    import re
    lignes = [l for l in _SRC.splitlines() if re.search(r"0x4 \|", l) and not l.lstrip().startswith("#")]
    assert lignes, "aucune fenetre Oui/Non trouvee : le motif du NR a derive"
    # borne exacte : « 0x100 » est aussi le prefixe de 0x10000 (MB_SETFOREGROUND), faux vert du 1er jet
    sans = [l.strip() for l in lignes if not re.search(r"\b0x100\b", l)]
    assert not sans, sans


def test_constantes_du_tray():
    assert _constante("MB_TIMEDOUT") == 32000 and _constante("VALIDATION_DELAI_MIN_S") == 30.0


def test_delai_suit_l_echeance_et_reste_borne():
    g, t = _espace(), 1000.0
    assert g["_delai_validation_s"]({"echeance": t + 120}, t) == 120
    assert g["_delai_validation_s"]({"echeance": t - 5}, t) == 30.0
    assert g["_delai_validation_s"]({"echeance": t + 99999}, t) == 600.0
    assert g["_delai_validation_s"]({}, t) == 600.0


def test_expiration_vaut_non_et_marque_l_ordre():
    # 14/12 : la boite MARQUE l'expiration (delai en s) et se tait ; l'appelant emet UN seul toast (il disait
    # « EXPIREE » puis l'appelant « refuse » : deux toasts contradictoires).
    g = _espace()
    u = _User32(32000)
    ordre = {"id": "ordre-nr", "action": "restart-hub"}
    assert g["_boite_oui_non"](ordre, "texte", user32=u) is False
    assert u.appels and u.appels[0][0] == "timeout" and u.appels[0][1] > 0
    assert ordre.get("_expire") and int(ordre["_expire"]) > 0, ordre
    assert g["vues"] == [], g["vues"]


def test_ordre_a_valider_expire_un_seul_toast_qui_le_dit():
    g = _espace()
    g["lancer_panneau"] = lambda *a, **k: g["vues"].append("LANCE")

    def _expire(o):
        o["_expire"] = 116
        return False
    g["_valider_par_fenetre"] = _expire
    g["DECISIONS_TRAY"], g["ACTIONS_PANNEAU"] = (), ("restart-hub",)
    g["_state"] = {"hub_up": True}
    ordre = {"id": "ordre-av", "action": "restart-hub", "a_valider": True, "demandeur": "X"}
    g["_mcp"] = lambda outil, args=None: {"etat": "ORDRE", "ordre": ordre}
    _fonction_du_tray("_prendre_ordre", g)()
    assert len(g["vues"]) == 1 and "EXPIR" in g["vues"][0] and "LANCE" not in g["vues"], g["vues"]


def test_seul_oui_rend_vrai():
    g = _espace()
    assert g["_boite_oui_non"]({"id": "o"}, "t", user32=_User32(6)) is True
    assert g["_boite_oui_non"]({"id": "o"}, "t", user32=_User32(7)) is False


def test_sans_api_a_delai_repli_dit():
    g = _espace()
    u = _User32(6, avec_delai=False)
    assert g["_boite_oui_non"]({"id": "o2"}, "t", user32=u) is True
    assert u.appels == [("sans_delai", None)]
    assert any("sans délai" in v for v in g["vues"]), g["vues"]


def test_valider_par_fenetre_passe_par_la_boite_a_delai():
    g = _espace()
    vus = []
    g["_boite_oui_non"] = lambda ordre, texte, user32=None: vus.append(ordre["id"]) or True
    assert g["_valider_par_fenetre"]({"id": "ordre-cable", "action": "restart-hub"}) is True
    assert vus == ["ordre-cable"]
