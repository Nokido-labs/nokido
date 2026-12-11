# -*- coding: utf-8 -*-
"""NR 05/12 soir (job_85948bb1d78e) : `fichier.py:<ligne>` n'etait resolu que DANS une fonction ou une classe ; une ligne
de niveau module (constante, affectation, import) -> INTROUVABLE « aucune definition 2 » -> jury du code sans preuve
(11 rouges de test_digestion_organe_proprietaire_nr, et toute vraie fiche citant une constante). Et la raison disait
« JUGE_INDISPONIBLE : secours lexical » alors qu'aucun juge n'avait ete appele faute de preuve : UNKNOWN n'est pas NO,
mais une citation non resolue n'est pas un juge muet."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

SRC = "import os\nSEUIL = 3\n\ndef f():\n    return SEUIL\n"


def _racine(tmp_path):
    (tmp_path / "m.py").write_text(SRC, encoding="utf-8")
    return tmp_path


def test_ligne_de_niveau_module_resolue(tmp_path):
    r = W._resoudre_citation(_racine(tmp_path), "m.py", "2")
    assert r["statut"] == "RESOLU", r
    assert (r["debut"], r["fin"]) == (2, 2) and "SEUIL = 3" in r["texte"]


def test_ligne_dans_une_fonction_rend_la_fonction(tmp_path):
    r = W._resoudre_citation(_racine(tmp_path), "m.py", "5")
    assert r["statut"] == "RESOLU" and (r["debut"], r["fin"]) == (4, 5)


def test_ligne_vide_ou_au_dela_de_la_fin_introuvable_et_dite(tmp_path):
    racine = _racine(tmp_path)
    assert "ligne 3" in W._resoudre_citation(racine, "m.py", "3")["raison"]
    r = W._resoudre_citation(racine, "m.py", "99")
    assert r["statut"] == "INTROUVABLE" and "99" in r["raison"] and "5 ligne" in r["raison"]


def test_raison_sans_preuve_ne_parle_pas_de_juge_muet():
    jc = {"verdicts": [{"n": 1, "verdict": "NOT_SUPPORTED", "voie": "deterministe"}],
          "manifeste": [{"id": "C1", "citation": "m.py:9", "statut": "INTROUVABLE", "raison": "ligne 9 au-dela"}]}
    raison = W._raison_jury_code(jc)
    assert raison.startswith("AUCUNE_PREUVE_DE_CODE") and "C1" in raison and "INTROUVABLE" in raison
    assert "secours" not in raison
