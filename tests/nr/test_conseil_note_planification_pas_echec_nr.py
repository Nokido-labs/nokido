"""NR 21/11 -- la note du conseiller sur un fichier cite pas encore cree n'est pas un verdict d'echec.

Mesure : S2-bis (job_63c769cd, done) et lot P Claude OAuth (job_075f9630) portaient dans leur rendu « fichiers absents :
..._nr.py (absent) » pour des NR que la tache devait CREER (TDD) ; lu comme un echec du delegue (par l'owner et par moi).
La note est une information de PLANIFICATION : elle le dit, sans le mot « absent ».
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as TE  # noqa: E402


def test_fichier_a_creer_note_en_planification_sans_absent(monkeypatch):
    monkeypatch.setattr(TE, "_conseil_actif", lambda: True)
    monkeypatch.setattr(TE, "_appeler_conseiller", lambda *a, **k: {"avis": "", "fournisseur": None, "escalade": []})
    monkeypatch.setattr(TE, "_journaliser_conseil", lambda *a, **k: None)
    conseil: dict = {}
    TE._conseil_plan("Ecrire tests/nr/test_nouveau_zz_inexistant_nr.py puis le code.", "agy", conseil)
    notes = " | ".join(conseil.get("notes") or [])
    assert "test_nouveau_zz_inexistant_nr.py" in notes, conseil
    assert "absent" not in notes.lower(), notes
    assert "inexistant avant la tache" in notes and notes.startswith("planification"), notes
