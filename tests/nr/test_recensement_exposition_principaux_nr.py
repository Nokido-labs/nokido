# -*- coding: utf-8 -*-
"""NR 17/12 (SEC-COF-016/022, famille) : le recensement des principaux couvre AUSSI les services NSSM et les entrees
exposees sans runAs.

Vecu 17/12 : le recensement ne lisait que les `runAs` de services.toml ; le registre declarait 33 services NSSM, dont
NokidoRSSWatcher sous le compte OWNER (aussi declare au superviseur sous sandbox-online) ; et une entree `ingress:*`
sans `runAs` tourne sous SYSTEM (commentaire services.toml du pont GitHub) sauf si son lanceur MEDIE."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

TOML = '''
[[service]]
name = "PontMedie"
intention = "ingress:mcp_chatgpt"
args = ["tools/forge_bridge_launch.py", "--port", "8791"]

[[service]]
name = "EntreeNue"
intention = "ingress:flux"
args = ["app/forge_flux.py"]

[[service]]
name = "EntreeBac"
intention = "ingress:rss"
runAs = "sandbox-online"
args = ["app/forge_rss_watcher.py"]

[[service]]
name = "Interne"
args = ["app/forge_interne.py"]
'''


@pytest.fixture(name="lanceur")
def _lanceur():
    """Module forge_runas_launcher charge par son chemin (il tourne comme script)."""
    spec = importlib.util.spec_from_file_location("nr_runas_expo", ROOT / "tools/forge_runas_launcher.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_entree_exposee_sans_runas_ni_mediateur_signalee(lanceur):
    """Ingress sans runAs = SYSTEM : signale, sauf lanceur mediateur ; une entree sous bac ou interne ne l'est pas."""
    r = lanceur.recenser_exposition_principaux(texte_toml=TOML, nssm=[])
    assert [e["service"] for e in r["ingress_sous_systeme"]] == ["EntreeNue"]


def test_nssm_sous_compte_owner_et_double_lancement(lanceur):
    """NSSM sous un compte ni LocalSystem ni LaForge* = signale ; nom aussi au superviseur = double lancement."""
    nssm = [{"nom": "EntreeBac", "compte": ".\\Owner"}, {"nom": "NokidoGraph", "compte": "LocalSystem"},
            {"nom": "NokidoSbx", "compte": ".\\LaForgeSbxOnline"}]
    r = lanceur.recenser_exposition_principaux(texte_toml=TOML, nssm=nssm)
    assert [e["nom"] for e in r["nssm_sous_compte_humain"]] == ["EntreeBac"]
    assert [e["nom"] for e in r["nssm_double_lancement"]] == ["EntreeBac"]


def test_nssm_desactive_hors_recensement_illisible_garde(lanceur):
    """Service NSSM desactive (Start=4) : compte a part, pas signale ; demarrage ILLISIBLE : reste signale."""
    nssm = [{"nom": "EntreeBac", "compte": ".\\Owner", "demarrage": "desactive"},
            {"nom": "Autre", "compte": ".\\Owner", "demarrage": "ILLISIBLE"}]
    r = lanceur.recenser_exposition_principaux(texte_toml=TOML, nssm=nssm)
    assert r["nssm_desactives"] == 1
    assert [e["nom"] for e in r["nssm_sous_compte_humain"]] == ["Autre"]
    assert r["nssm_double_lancement"] == []


def test_registre_illisible_dit_illisible(lanceur):
    """Registre illisible : ILLISIBLE, jamais « aucun service NSSM » (UNKNOWN != NO)."""
    def refus():
        raise PermissionError("registre")
    r = lanceur.recenser_exposition_principaux(texte_toml=TOML, lire_nssm=refus)
    assert r["nssm"] == "ILLISIBLE" and r["nssm_sous_compte_humain"] is None


def test_lecteur_nssm_reel_rend_une_liste_ou_leve(lanceur):
    """Appel REEL du lecteur de registre : liste de {nom, compte} (Windows) ; hors Windows, liste vide."""
    lus = lanceur.lire_services_nssm()
    assert isinstance(lus, list) and all({"nom", "compte", "demarrage"} <= set(e) for e in lus)
