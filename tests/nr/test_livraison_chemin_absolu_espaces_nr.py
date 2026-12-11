"""NR : un pointer_ref contenant un chemin absolu avec espaces (ex. « Script python IA »)
ne doit pas etre decoupe sur les espaces par le controle de livraison."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.forge_task_executor import _artefact_declare_absent, _morceaux_ref


def test_chemin_absolu_avec_espaces_sous_worktree_trouve(tmp_path: Path) -> None:
    wt = tmp_path / "Script python IA" / "nokido_worktrees" / "taches" / "antigravity_eb35ae61aa00"
    cible = wt / "docs" / "rapports" / "debat_obsidian_retour_agy_20261119.md"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text("# Retour AGY\n", encoding="utf-8")

    assert _morceaux_ref(str(cible)) == [str(cible)]

    reponse = json.dumps({"intent": "OK_DONE", "pointer_ref": str(cible)})
    assert _artefact_declare_absent(reponse, str(wt)) is None


def test_chemin_absolu_avec_espaces_absent_refuse_et_cite_en_entier(tmp_path: Path) -> None:
    """Borne corrigee le 19/11 par l'integrateur : un chemin absolu qui EXISTE hors du worktree reste accepte (des
    livrables legitimes vivent sous C:/tmp ; le refuser creerait de nouveaux faux echecs). Ce qui doit etre refuse,
    c'est le chemin absolu ABSENT -- et le refus doit le citer EN ENTIER, pas sa queue apres le dernier espace."""
    wt = tmp_path / "Script python IA" / "nokido_worktrees" / "taches" / "antigravity_eb35ae61aa00"
    wt.mkdir(parents=True, exist_ok=True)

    absent = tmp_path / "hors depot" / "Script python IA" / "jamais_ecrit.md"

    reponse = json.dumps({"intent": "OK_DONE", "pointer_ref": str(absent)})
    motif = _artefact_declare_absent(reponse, str(wt))
    assert motif is not None
    # Le motif borne sa longueur d'affichage : on exige qu'il cite le chemin DEPUIS SON DEBUT (lecteur compris), ce qui
    # prouve qu'il n'a pas ete coupe a un espace. Avant le correctif, il commencait par « IA\\... » (apres « python »).
    # Le motif reprend le chemin tel qu'ecrit dans le JSON rendu (barres obliques doublees) : on normalise avant de comparer.
    cite = motif.split(" : ", 1)[-1].lstrip().replace("\\\\", "\\")
    assert cite.startswith(str(absent)[:24]), motif
    assert not cite.startswith("IA"), motif


def test_chemin_absolu_existant_hors_worktree_reste_accepte(tmp_path: Path, monkeypatch) -> None:
    """Hors du worktree MAIS dans le depot : accepte. Hors depot ET hors worktree : jamais lu (anti-evasion,
    test_juge_artefact_workdir_nr.py::test_evasion_hors_workdir_et_depot_jamais_lue). 09/12 : ce test ne passait que si
    TEMP vivait DANS le depot (compte bac) ; un faux depot = tmp_path le rend hermetique, ou que tourne pytest."""
    import tools.forge_task_executor as E
    monkeypatch.setattr(E, "ROOT", tmp_path)
    wt = tmp_path / "Script python IA" / "nokido_worktrees" / "taches" / "antigravity_eb35ae61aa00"
    wt.mkdir(parents=True, exist_ok=True)
    hors = tmp_path / "hors depot" / "Script python IA" / "livrable.md"
    hors.parent.mkdir(parents=True, exist_ok=True)
    hors.write_text("livrable hors worktree\n", encoding="utf-8")

    reponse = json.dumps({"intent": "OK_DONE", "pointer_ref": str(hors)})
    assert _artefact_declare_absent(reponse, str(wt)) is None
