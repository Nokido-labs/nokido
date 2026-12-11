"""NR 24/11 -- `config/sujets_prives.txt` redevient un verrou de PUBLICATION seul ; l'exposition est explicite.

Choix owner 24/11 : un sujet non publiable sur GitHub ne bloque plus les executants, pairs et outils locaux/cloud ;
seules les lignes prefixees `exposition chemin <glob>` / `exposition mot <regex>` declenchent les 6 lecteurs
d'exposition, et restent AUSSI bloquees en publication (`sujets_prives` / `_verifier_sujets_prives`).

Hermetique : listes factices en `tmp_path`, jamais la vraie liste, aucun reseau.
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app.forge_git_egress as EG_APP  # noqa: E402
import forge_dist_publish as DIST  # noqa: E402
import forge_docker_supervisor as FDS  # noqa: E402
import forge_git_egress as EG_DIRECT  # noqa: E402
import forge_gordon as GORDON  # noqa: E402
import forge_web_fallback as WEB  # noqa: E402
from nokido_agent.app import forge_git_egress as EG_PKG  # noqa: E402
from nokido_agent.app import forge_sovereign_membrane as MEMBRANE  # noqa: E402

pytestmark = pytest.mark.timeout(120)

LISTE_PUB_SEULE = (
    "# liste factice publication seule\n"
    "chemin pub_prive/**\n"
    "mot motpub_factice\n"
    "caviarder gen.md\n"
    "retirer ret_factice\n"
)

LISTE_AVEC_EXPOSITION = (
    LISTE_PUB_SEULE
    + "exposition chemin exp_secret/**\n"
    + "exposition mot secret_expose_x\n"
)


@pytest.fixture(scope="module")
def executeur():
    spec = importlib.util.spec_from_file_location("sujets_pub_seule_exec_nr", ROOT / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["sujets_pub_seule_exec_nr"] = m
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def pair_mcp():
    spec = importlib.util.spec_from_file_location("sujets_pub_seule_pair_nr", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["sujets_pub_seule_pair_nr"] = m
    spec.loader.exec_module(m)
    return m


def _poser_liste(monkeypatch, tmp_path: Path, contenu: str, nom: str = "sujets_factices.txt") -> Path:
    f = tmp_path / nom
    f.write_text(contenu, encoding="utf-8")
    for mod in (EG_PKG, EG_APP, EG_DIRECT):
        monkeypatch.setattr(mod, "SUJETS_PRIVES", f)
    monkeypatch.setattr(MEMBRANE, "_ring_registre", lambda _nom: None)
    MEMBRANE._CACHE_SUJETS.update(cle=None, valeur=None)
    return f


class _PareFeuOk:
    def pre_flight(self, texte, provider=None):
        return SimpleNamespace(ok=True, safe_task=texte, reason="")


def _patch_pare_feu(monkeypatch):
    for nom in ("nokido_agent.app.forge_semantic_firewall", "forge_semantic_firewall"):
        try:
            monkeypatch.setattr(importlib.import_module(nom), "SemanticFirewall", _PareFeuOk)
        except Exception:  # noqa: BLE001
            pass


def test_sujets_exposition_ignore_lignes_publication_et_sujets_prives_les_cumule(tmp_path):
    f = tmp_path / "sujets.txt"
    f.write_text(LISTE_AVEC_EXPOSITION, encoding="utf-8")

    exp = EG_PKG.sujets_exposition(f)
    assert exp == {"chemins": ["exp_secret/**"], "mots": ["secret_expose_x"], "erreurs": []}

    pub = EG_PKG.sujets_prives(f)
    assert pub["chemins"] == ["pub_prive/**", "exp_secret/**"]
    assert pub["mots"] == ["motpub_factice", "secret_expose_x"]
    assert pub["caviarder"] == ["gen.md"]
    assert pub["retirer"] == ["ret_factice"]
    assert pub["erreurs"] == []


@pytest.mark.parametrize(
    "ligne",
    [
        "exposition",
        "exposition chemin",
        "exposition mot",
        "exposition mot [",
        "exposition autre valeur",
        "expostion mot secret_typo",
    ],
)
def test_ligne_exposition_invalide_signalee_en_publication_et_exposition(tmp_path, ligne):
    f = tmp_path / "invalide.txt"
    f.write_text(ligne + "\n", encoding="utf-8")
    assert EG_PKG.sujets_prives(f)["erreurs"]
    assert EG_PKG.sujets_exposition(f)["erreurs"]


def test_mot_publication_seule_ne_declenche_plus_exposition(monkeypatch, tmp_path, executeur, pair_mcp):
    _poser_liste(monkeypatch, tmp_path, LISTE_PUB_SEULE)
    _patch_pare_feu(monkeypatch)

    assert executeur._declencheur_sujet_prive("corrige motpub_factice dans pub_prive/doc.md") is None
    assert executeur._consigne_sujet_prive("travaille sur motpub_factice") is False

    assert MEMBRANE.refus_sujet_prive("corrige motpub_factice dans pub_prive/doc.md", "OPENCODE_FICTIF") is None
    assert (
        MEMBRANE.filtrer_sortie_agent("contenu motpub_factice", "OPENCODE_FICTIF", {"path": "pub_prive/doc.md"})
        == "contenu motpub_factice"
    )

    assert WEB.sujet_prive("recherche motpub_factice") is False
    assert GORDON._sujets_defaut() == {"chemins": [], "mots": [], "erreurs": []}
    assert pair_mcp._sujets() == {"chemins": [], "mots": [], "erreurs": []}
    FDS._filtrer_sortie_gateway("semgrep_scan", {"code": "motpub_factice"})


def test_ligne_exposition_declenche_les_lecteurs_exposition(monkeypatch, tmp_path, executeur, pair_mcp):
    _poser_liste(monkeypatch, tmp_path, LISTE_AVEC_EXPOSITION)
    _patch_pare_feu(monkeypatch)

    decl_mot = executeur._declencheur_sujet_prive("corrige secret_expose_x")
    assert decl_mot is not None and "secret_expose_x" not in decl_mot
    assert executeur._declencheur_sujet_prive("ouvre exp_secret/note.md") is not None
    assert executeur._declencheur_sujet_prive("corrige motpub_factice") is None

    refus = MEMBRANE.refus_sujet_prive("corrige secret_expose_x", "OPENCODE_FICTIF")
    assert refus and "[SUJET PRIVE]" in refus and "secret_expose_x" not in refus
    assert MEMBRANE.refus_sujet_prive("corrige motpub_factice", "OPENCODE_FICTIF") is None
    filtre_texte = MEMBRANE.filtrer_sortie_agent("valeur secret_expose_x ici", "OPENCODE_FICTIF", {})
    assert "secret_expose_x" not in filtre_texte
    filtre_chemin = MEMBRANE.filtrer_sortie_agent("secret", "OPENCODE_FICTIF", {"path": "exp_secret/a.md"})
    assert "[SUJET PRIVE]" in filtre_chemin

    assert WEB.sujet_prive("recherche secret_expose_x") is True
    assert WEB.sujet_prive("recherche motpub_factice") is False

    verdict_gordon = GORDON.demander("question sur secret_expose_x", firewall=_PareFeuOk())
    assert verdict_gordon["verdict"] == "REFUS_SUJET_PRIVE"

    with pytest.raises(FDS.DockerSupervisorError, match="REFUS_SUJET_PRIVE"):
        FDS._filtrer_sortie_gateway("semgrep_scan", {"code": "secret_expose_x"})

    assert pair_mcp._sujets() == {"chemins": ["exp_secret/**"], "mots": ["secret_expose_x"], "erreurs": []}


def test_publication_refuse_mot_ordinaire_et_mot_exposition(monkeypatch, tmp_path):
    _poser_liste(monkeypatch, tmp_path, LISTE_AVEC_EXPOSITION)

    manifeste = EG_PKG.load_manifest()
    pub = manifeste["profiles"]["public"]
    assert "pub_prive/**" in pub["blocked_paths"] and "exp_secret/**" in pub["blocked_paths"]
    assert "motpub_factice" in pub["mots_prives"] and "secret_expose_x" in pub["mots_prives"]

    arbre_propre = tmp_path / "dist_propre"
    arbre_propre.mkdir()
    (arbre_propre / "ok.txt").write_text("contenu public banal\n", encoding="utf-8")
    DIST._verifier_sujets_prives(arbre_propre)

    arbre_pub = tmp_path / "dist_pub"
    arbre_pub.mkdir()
    (arbre_pub / "a.txt").write_text("contient motpub_factice\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="sujet prive"):
        DIST._verifier_sujets_prives(arbre_pub)

    arbre_exp = tmp_path / "dist_exp"
    arbre_exp.mkdir()
    (arbre_exp / "b.txt").write_text("contient secret_expose_x\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="sujet prive"):
        DIST._verifier_sujets_prives(arbre_exp)


def test_lecteurs_exposition_fail_closed_si_liste_invalide(monkeypatch, tmp_path, executeur, pair_mcp):
    _poser_liste(monkeypatch, tmp_path, "exposition mot [\n", nom="corrompue.txt")
    _patch_pare_feu(monkeypatch)

    assert executeur._declencheur_sujet_prive("tache ordinaire") is not None
    refus = MEMBRANE.refus_sujet_prive("tache ordinaire", "OPENCODE_FICTIF")
    assert refus and "[SUJET PRIVE]" in refus
    assert WEB.sujet_prive("requete ordinaire") is True
    assert GORDON.demander("question ordinaire", firewall=_PareFeuOk())["verdict"] == "REFUS_SUJET_PRIVE"
    with pytest.raises(FDS.DockerSupervisorError, match="REFUS_SORTIE"):
        FDS._filtrer_sortie_gateway("arxiv_search", {"query": "banal"})
    sp, motif = pair_mcp._sujets_ou_refus()
    assert sp is None and motif and "fail-closed" in motif
