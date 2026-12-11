"""NR 08/12 -- migrate_secrets_to_wcm sait copier un nom du COFFRE MACHINE vers le WCM du compte courant, sans jamais
afficher une valeur (ni entiere, ni prefixe).

Remede « secrets reserves lisibles par le bac » (owner 08/12, choix « Copies WCM, puis fermer ») : les lecteurs
legitimes hors SYSTEM (user : post-commit, supervisor_ctl, lanceur, web hub ; LaForgeTrusted : supervisor_ctl,
forge_ui_campaign -- job_1f95cb2127da) doivent avoir leur copie dans LEUR magasin personnel avant que les 6 noms
sortent de RESERVES_EN_TRANSITION. L'outil ne migrait que depuis un .env, et son --dry-run affichait `value[:6]`.
"""
from __future__ import annotations

import importlib
import inspect

M = importlib.import_module("nokido_agent.tools.migrate_secrets_to_wcm")


class _FauxKeyring:
    def __init__(self, depart=None):
        self.store = dict(depart or {})

    def get_password(self, service, key):
        return self.store.get((service, key))

    def set_password(self, service, key, value):
        self.store[(service, key)] = value


VALEURS = {"NOM_A": "valeur-tres-secrete-a-ne-jamais-voir", "NOM_B": "autre-valeur-secrete-b"}


def _migrer(noms, kr, **kw):
    lignes = []
    res = M.migrer_depuis_coffre_machine(noms, lire=VALEURS.get, kr=kr, ecrire=lignes.append, **kw)
    return res, "\n".join(lignes)


def test_copie_et_verifie_sans_afficher_de_valeur():
    kr = _FauxKeyring()
    res, sortie = _migrer(["NOM_A", "NOM_B"], kr)
    assert res == {"NOM_A": "MIGRE", "NOM_B": "MIGRE"}
    assert kr.store[(M.forge_secrets.SERVICE, "NOM_A")] == VALEURS["NOM_A"]
    assert not any(v[:6] in sortie for v in VALEURS.values())


def test_absent_du_coffre_n_ecrit_rien_et_le_dit():
    kr = _FauxKeyring()
    res, _ = _migrer(["INCONNU"], kr)
    assert res == {"INCONNU": "ABSENT_DU_COFFRE"} and not kr.store


def test_valeur_differente_n_est_pas_ecrasee_sans_force():
    kr = _FauxKeyring({(M.forge_secrets.SERVICE, "NOM_A"): "ancienne"})
    res, _ = _migrer(["NOM_A"], kr)
    assert res == {"NOM_A": "DIFFERENT_NON_ECRASE"}
    assert kr.store[(M.forge_secrets.SERVICE, "NOM_A")] == "ancienne"


def test_dry_run_n_ecrit_rien():
    kr = _FauxKeyring()
    res, _ = _migrer(["NOM_A"], kr, dry_run=True)
    assert res == {"NOM_A": "A_MIGRER"} and not kr.store


def test_le_vrai_keyring_est_celui_que_lit_get_secret():
    """Paye le 08/12 (trusted_script) : l'outil appelait forge_secrets._get_keyring, disparu -- AttributeError sur le
    vrai chemin, invisible aux tests qui injectent un faux keyring."""
    import inspect as _i
    assert "_get_keyring" not in _i.getsource(M)
    assert "get_password(SERVICE" in _i.getsource(M.forge_secrets._wcm)
    import pytest as _pt
    _pt.importorskip("keyring")   # mesure 08/12 job_53daa7d088e5 : ABSENT de laforge_py314 (sujet a part)
    kr = M._keyring_reel()
    assert callable(getattr(kr, "get_password", None)) and callable(getattr(kr, "set_password", None))


def test_le_dry_run_env_n_affiche_plus_de_prefixe():
    assert "value[:" not in inspect.getsource(M.main)
