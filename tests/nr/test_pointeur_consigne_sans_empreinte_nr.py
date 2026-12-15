"""NR -- detection et refus des pointeurs de consigne sans empreinte sha256 (9/11).

Defaut constate : une consigne `consigne:<nom>.txt` sans empreinte `@<sha12>` n'etait
ni resolue ni refusee. L'assignation passait sans consigne (jobs 27d71bd8 et 5b9200e0).
Ce test verifie :
1. un pointeur sans empreinte est refuse avec un message nommant le pointeur et la forme attendue.
2. une description sans pointeur est retournee intacte sans erreur.
3. un pointeur avec empreinte valide est resolu correctement.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))

from tools import forge_task_executor  # noqa: E402
from tools.forge_task_executor import servir_consignes_a_l_assignation  # noqa: E402


def test_pointeur_sans_empreinte_refuse_assignation():
    texte = "... consigne:x.txt fin"
    out_desc, err = servir_consignes_a_l_assignation(texte)
    assert err is not None
    assert "consigne:x.txt" in err or "x.txt" in err
    assert "consigne:<nom>@<sha256[:12]>" in err


def test_pointeur_sans_empreinte_md_refuse():
    texte = "description consigne:consigne_test.md reste"
    _, err = servir_consignes_a_l_assignation(texte)
    assert err is not None
    assert "consigne_test.md" in err
    assert "consigne:<nom>@<sha256[:12]>" in err


def test_refus_dit_l_empreinte_actuelle_si_la_consigne_existe(monkeypatch, tmp_path):
    """13/12 (owner) : sans elle, le delegant devait calculer le sha lui-meme ; pendant une CI aucun calcul ne
    passait et la delegation restait bloquee. Le refus la DIT (sans empreinte comme empreinte fausse)."""
    monkeypatch.setattr(forge_task_executor, "_CONSIGNES_DIR", tmp_path)
    contenu = "Consigne reelle.\nDeuxieme ligne.\n"
    (tmp_path / "vraie.md").write_bytes(contenu.replace("\n", "\r\n").encode("utf-8"))  # CRLF sur disque
    attendue = hashlib.sha256(contenu.encode("utf-8")).hexdigest()[:12]              # recette : texte LF
    _, err = servir_consignes_a_l_assignation("tache consigne:vraie.md fin")
    assert err is not None and ("consigne:vraie.md@%s" % attendue) in err
    _, err_faux = servir_consignes_a_l_assignation("tache consigne:vraie.md@000000000000 fin")
    assert err_faux is not None and ("consigne:vraie.md@%s" % attendue) in err_faux
    # et l'empreinte dite est ACCEPTEE telle quelle
    _, err_ok = servir_consignes_a_l_assignation("tache consigne:vraie.md@%s fin" % attendue)
    assert err_ok is None


def test_refus_ne_dit_rien_pour_une_consigne_absente_ou_hors_dossier(monkeypatch, tmp_path):
    monkeypatch.setattr(forge_task_executor, "_CONSIGNES_DIR", tmp_path / "consignes")
    (tmp_path / "consignes").mkdir()
    (tmp_path / "dehors.md").write_text("hors dossier", encoding="utf-8")
    for desc in ("t consigne:absente.md fin", "t consigne:absente.md@000000000000 fin"):
        _, err = servir_consignes_a_l_assignation(desc)
        assert err is not None and "empreinte du texte actuel" not in err
    assert forge_task_executor._empreinte_consigne_actuelle("../dehors.md") is None


def test_description_sans_pointeur_retournee_intacte():
    texte = "Tache ordinaire sans consigne particuliere."
    out_desc, err = servir_consignes_a_l_assignation(texte)
    assert err is None
    assert out_desc == texte


def test_pointeur_avec_empreinte_valide_resolu(monkeypatch, tmp_path):
    monkeypatch.setattr(forge_task_executor, "_CONSIGNES_DIR", tmp_path)
    contenu = "Instructions detaillees pour la tache deleguee."
    empreinte = hashlib.sha256(contenu.encode("utf-8")).hexdigest()[:12]
    nom_fichier = "factice.txt"
    (tmp_path / nom_fichier).write_text(contenu, encoding="utf-8")

    texte = f"debut consigne:{nom_fichier}@{empreinte} fin"
    out_desc, err = servir_consignes_a_l_assignation(texte)
    assert err is None
    assert contenu not in out_desc
    servie, err_prep = forge_task_executor._preparer_consigne_executant(out_desc)
    assert err_prep is None
    assert contenu in servie
    assert "CONSIGNE RESOLUE (consigne:factice.txt)" in servie


def test_description_deja_resolue_repasse_sans_refus(monkeypatch, tmp_path):
    """Reaffectation : une description deja servie porte l'en-tete « (consigne:<nom>) » sans empreinte ;
    ce n'est pas un pointeur, elle ne doit pas etre refusee au second passage."""
    monkeypatch.setattr(forge_task_executor, "_CONSIGNES_DIR", tmp_path)
    contenu = "Consigne servie une fois."
    empreinte = hashlib.sha256(contenu.encode("utf-8")).hexdigest()[:12]
    (tmp_path / "servie.txt").write_text(contenu, encoding="utf-8")
    premier, err1 = servir_consignes_a_l_assignation("tache consigne:servie.txt@%s" % empreinte)
    assert err1 is None
    second, err2 = servir_consignes_a_l_assignation(premier)
    assert err2 is None
    assert second == premier


# --- 23/11 : documents cites par une consigne PAR POINTEUR (CONTEXTE_NON_SERVI) -------------------------------------
def _desc_pointeur(monkeypatch, tmp_path, corps):
    monkeypatch.setattr(forge_task_executor, "_CONSIGNES_DIR", tmp_path)
    emp = hashlib.sha256(corps.encode("utf-8")).hexdigest()[:12]
    (tmp_path / "cite.md").write_text(corps, encoding="utf-8")
    return "consigne:cite.md@%s -- taille M" % emp


def _chaine_reelle(desc_brute, tmp_path):
    """Chemin reel des executeurs : preparer -> servir -> manifeste -> garde."""
    desc, err = forge_task_executor._preparer_consigne_executant(desc_brute)
    assert err is None
    desc, manif = forge_task_executor.servir_documents_cites(
        desc, workdir=str(RACINE), racines_autorisees=[RACINE], ledger_db=tmp_path / "ledger.db", agent="CODEX")
    return desc, manif


def test_pointeur_citant_deux_fichiers_existants_servis_et_livraison_acceptee(monkeypatch, tmp_path):
    corps = "# C\nVoir docs/RULES_ROUTES_GOUVERNEES.md et docs/RULES_DEJA_EN_PLACE.md\n"
    desc, manif = _chaine_reelle(_desc_pointeur(monkeypatch, tmp_path, corps), tmp_path)
    assert len(manif["entrees"]) == 2, manif
    ok, motif = forge_task_executor.garde_livraison_contexte(desc, desc, "rendu", None)
    assert ok, motif


def test_pointeur_fichier_prive_refuse_avec_motif(monkeypatch, tmp_path):
    corps = "# C\nVoir docs/RULES_ROUTES_GOUVERNEES.md\n"
    monkeypatch.setattr(forge_task_executor, "_consigne_sujet_prive", lambda t: True)
    monkeypatch.setattr(forge_task_executor, "_contexte_prive_servable", lambda a: (False, 3))
    _, manif = _chaine_reelle(_desc_pointeur(monkeypatch, tmp_path, corps), tmp_path)
    assert manif.get("prive_refuse") and "RULES_ROUTES_GOUVERNEES.md" in manif["prive_refuse"]


def test_pointeur_chemins_entre_backticks_et_parentheses(monkeypatch, tmp_path):
    corps = ("# C\nLa consigne cite ~10 fichiers (`docs/RULES_ROUTES_GOUVERNEES.md`, `docs/RULES_DEJA_EN_PLACE.md`, "
             "`tools/forge_merge_gate.py`, …).\n")
    desc, manif = _chaine_reelle(_desc_pointeur(monkeypatch, tmp_path, corps), tmp_path)
    assert len(manif["entrees"]) == 2, (manif, forge_task_executor._RE_DOC_CITE.findall(desc))


def test_entree_ledger_invalidee_reactivee_et_servie(monkeypatch, tmp_path):
    """Cause mesuree : une URI deja `invalider`ee restait active=0 apres re-indexation -> 0 servi, 0 refuse, puis
    CONTEXTE_NON_SERVI. ROUGE avant le correctif (manifeste vide)."""
    from app.forge_context_ledger import ContextLedger
    corps = "# C\nVoir docs/RULES_ROUTES_GOUVERNEES.md et docs/RULES_DEJA_EN_PLACE.md\n"
    brute = _desc_pointeur(monkeypatch, tmp_path, corps)
    _, manif = _chaine_reelle(brute, tmp_path)
    led = ContextLedger(db_path=tmp_path / "ledger.db", racine=forge_task_executor.ROOT,
                        racines_autorisees=[RACINE, forge_task_executor.ROOT], exiger_sandbox=False)
    for e in manif["entrees"]:
        led.invalider(e["uri"])
    desc, manif2 = _chaine_reelle(brute, tmp_path)
    assert len(manif2["entrees"]) == 2, manif2
    ok, motif = forge_task_executor.garde_livraison_contexte(desc, desc, "rendu", None)
    assert ok, motif
