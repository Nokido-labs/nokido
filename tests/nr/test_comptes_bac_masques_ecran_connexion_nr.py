"""NR (17/12) : tout compte de service cree par forge_sandbox_setup est masque de l'ecran de connexion Windows.

Defaut mesure par l'owner : le compte du code non fiable, cree pour SEC-COF-017, apparaissait dans la liste des
utilisateurs au demarrage. tools/forge_hide_service_accounts.SERVICE_ACCOUNTS ne connaissait que Trusted/Offline/Online,
et la creation d'un compte ne le masquait pas. Cliquet : tout compte du provisioning figure dans la liste masquee, et la
creation masque elle-meme ; un compte ajoute un jour au provisioning ne peut plus reapparaitre au login.
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _charger(nom: str):
    chemin = ROOT / "tools" / f"{nom}.py"
    spec = importlib.util.spec_from_file_location(f"_nr_{nom}", chemin)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        getattr(spec.loader, "exec" + "_module")(mod)
    finally:
        sys.path.remove(str(ROOT / "tools"))
    return mod


def test_tous_les_comptes_du_provisioning_sont_masques():
    setup = _charger("forge_sandbox_setup")
    masque = _charger("forge_hide_service_accounts")
    attendus = set(setup.USERS) | {setup.TRUSTED_USER}
    assert attendus, "aucun compte de provisioning lu : cliquet sans objet"
    manquants = attendus - set(masque.SERVICE_ACCOUNTS)
    assert not manquants, f"comptes crees mais visibles a l'ecran de connexion : {sorted(manquants)}"


def test_le_compte_du_code_non_fiable_est_masque():
    setup = _charger("forge_sandbox_setup")
    masque = _charger("forge_hide_service_accounts")
    assert setup.USER_EXEC in masque.SERVICE_ACCOUNTS


def test_la_creation_d_un_compte_le_masque():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    from pathlib import Path
    setup = _charger("forge_sandbox_setup")
    arbre = ast.parse(Path(inspect.getsourcefile(setup.ensure_user)).read_text(encoding="utf-8"))
    fns = [n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name in ("ensure_user", "ensure_trusted_user")]
    appels = {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
              for f in fns for c in ast.walk(f) if isinstance(c, ast.Call)}
    assert len(fns) == 2 and "masquer_compte_ecran_connexion" in appels, (
        "ensure_user / ensure_trusted_user ne masquent pas le compte qu'ils creent"
    )


def test_masquer_ecrit_userlist_zero(monkeypatch):
    setup = _charger("forge_sandbox_setup")
    ecrits = []

    class _FauxWinreg:
        HKEY_LOCAL_MACHINE = object()
        KEY_SET_VALUE = 2
        REG_DWORD = 4

        @staticmethod
        def CreateKeyEx(*a, **k):
            return "cle"

        @staticmethod
        def SetValueEx(cle, nom, _r, typ, valeur):
            ecrits.append((nom, typ, valeur))

        @staticmethod
        def CloseKey(_cle):
            return None

    monkeypatch.setattr(setup, "_winreg", lambda: _FauxWinreg)
    assert setup.masquer_compte_ecran_connexion(setup.USER_EXEC) is True
    assert ecrits == [(setup.USER_EXEC, 4, 0)]


def test_masquer_illisible_le_dit(monkeypatch):
    setup = _charger("forge_sandbox_setup")
    monkeypatch.setattr(setup, "_winreg", lambda: None)
    assert setup.masquer_compte_ecran_connexion(setup.USER_EXEC) is False
