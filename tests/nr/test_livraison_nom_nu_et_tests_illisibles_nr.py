"""NR 19/11 (job_9db8becd) : faux echecs de la verification de livraison.
(a) un NOM NU (sans dossier) est present s'il est le nom de base d'un fichier livre par les commits de la tache ;
(b) un verdict tests_verts ILLISIBLE n'est ni `failed` ni compte au coupe-circuit (UNKNOWN != NO)."""
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture()
def ex(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("forge_task_executor_nr_nom_nu", RACINE / "tools" / "forge_task_executor.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    depot = tmp_path / "depot"
    depot.mkdir()
    monkeypatch.setattr(mod, "ROOT", depot)
    monkeypatch.setattr(mod, "_racine_worktrees_taches", lambda: tmp_path / "taches")
    return mod


def test_nom_nu_present_dans_le_diff(ex, tmp_path, monkeypatch):
    wd = tmp_path / "wd"
    wd.mkdir()
    monkeypatch.setattr(ex, "_noms_de_base_livres", lambda w, a: {"supervisor.ts"})
    assert ex._ref_declare_absent("supervisor.ts", str(wd), ("a" * 40, 0)) is None


def test_nom_nu_introuvable_absent(ex, tmp_path, monkeypatch):
    wd = tmp_path / "wd"
    wd.mkdir()
    monkeypatch.setattr(ex, "_noms_de_base_livres", lambda w, a: {"autre.ts"})
    assert "absent" in ex._ref_declare_absent("supervisor.ts", str(wd), ("a" * 40, 0))


def test_chemin_existe_nom_nu(ex, tmp_path):
    assert ex._chemin_existe(Path("supervisor.ts"), str(tmp_path), {"supervisor.ts"})
    assert not ex._chemin_existe(Path("supervisor.ts"), str(tmp_path), {"x.ts"})


def test_tests_verts_illisible_pas_failed(ex, tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "_effet_observe", lambda w, a: "[effet observe] commits produits : 1 (aaa..bbb) ; fichiers non commites : 0")
    monkeypatch.setattr(ex, "_verdict_contrat", lambda c, d, w, e: "%s rejeu illisible, ni vert ni rouge : x" % ex._MARQUE_ILLISIBLE)
    monkeypatch.setattr(ex, "_contrat_livrable", lambda d: {"type": "tests_verts", "chemins": ["t.py"]})
    for nom in ("_artefact_declare_absent", "_artefact_non_produit", "_non_livre", "_contenu_livre", "_contenu_recopie",
                "_red_non_observe", "_rapport_invente", "_rapport_creux", "_intent_rendu"):
        monkeypatch.setattr(ex, nom, lambda *a, **k: None)
    monkeypatch.setattr(ex, "garde_livraison_contexte", lambda *a, **k: (True, ""))
    # 21/11 : la garde « NR apportes » (consigne F du 20/11) est posterieure a ce test ; sur un workdir factice (pas un
    # depot git) elle rend ILLISIBLE -> refus VOULU. Elle est neutralisee ici (aucun NR apporte) pour tester l'intention
    # propre du test : un contrat tests_verts ILLISIBLE n'est pas un echec. Rouge preexistant prouve sur 1c334a65d.
    monkeypatch.setattr(ex, "_nr_apportes", lambda *a, **k: [])
    ok, effet, _r = ex._juger_livraison(True, "ok", str(tmp_path), ("a" * 40, 0), desc="d")
    assert ok is True
    assert ex._MARQUE_ILLISIBLE in effet
    assert ex.verdict_automatique(ok, effet, "ok", None) is None
