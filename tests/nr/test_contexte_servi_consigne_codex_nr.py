"""NR 23/11 : la recette servait 0 document a Codex (CONTEXTE_NON_SERVI x3) alors que la garde en trouvait.

Cause racine : un document cite par NOM NU (`notes_nr.md`) etait resolu par `servir_documents_cites` sur le seul
worktree d'execution (`wd`), alors que `garde_livraison_contexte` le resout sur ROOT. Le worktree allege (fichiers
prives retires) ne l'a pas -> 0 servi, 0 refuse, silence ; la garde, elle, le voit -> refus a tort.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def _monde(tmp_path, monkeypatch):
    depot = tmp_path / "depot"
    (depot / "docs").mkdir(parents=True)
    (depot / "docs" / "notes_nr.md").write_text("contenu cite par nom nu", encoding="utf-8")
    wt = tmp_path / "wt"
    wt.mkdir()  # worktree allege : le document n'y est pas
    monkeypatch.setattr(T, "ROOT", depot)
    return depot, wt


def test_nom_nu_present_dans_root_absent_du_worktree_est_servi(tmp_path, monkeypatch):
    depot, wt = _monde(tmp_path, monkeypatch)
    desc = "Lire notes_nr.md puis conclure."
    servie, manif = T.servir_documents_cites(
        desc, workdir=wt, racines_autorisees=[depot, wt], ledger_db=tmp_path / "l.db", agent="CODEX")
    assert len(manif.get("entrees") or []) >= 1
    assert "[CONTEXTE SERVI par Nokido]" in servie
    ok, motif = T.garde_livraison_contexte(desc, servie, "rendu", None)
    assert ok, motif


def test_consigne_a_dix_references_mixtes_servie_et_acceptee_par_la_garde(tmp_path, monkeypatch):
    """Copie fidele de la consigne d'audit (~10 references : noms nus ET chemins relatifs), worktree allege."""
    depot = tmp_path / "depot"
    refs_rel = ["docs/a1.md", "docs/a2.md", "tests/nr/a3.md", "docs/sous/a4.txt", "config/a5.json"]
    refs_nu = ["n6.md", "n7.md", "n8.md", "n9.md", "n10.md"]
    for r in refs_rel:
        (depot / r).parent.mkdir(parents=True, exist_ok=True)
        (depot / r).write_text("doc %s" % r, encoding="utf-8")
    (depot / "docs").mkdir(exist_ok=True)
    for n in refs_nu:
        (depot / "docs" / n).write_text("doc %s" % n, encoding="utf-8")
    wt = tmp_path / "wt"
    wt.mkdir()
    monkeypatch.setattr(T, "ROOT", depot)
    desc = "Auditer : " + " ; ".join(refs_rel + refs_nu) + " ."
    servie, manif = T.servir_documents_cites(
        desc, workdir=wt, racines_autorisees=[depot, wt], ledger_db=tmp_path / "l.db", agent="CODEX")
    assert len(manif.get("entrees") or []) >= 1
    ok, motif = T.garde_livraison_contexte(desc, servie, "rendu", None)
    assert ok, motif


def test_garde_refuse_toujours_sans_contexte_servi(tmp_path, monkeypatch):
    depot, wt = _monde(tmp_path, monkeypatch)
    desc = "Lire notes_nr.md puis conclure."
    ok, motif = T.garde_livraison_contexte(desc, desc, "rendu", None)
    assert not ok and motif == "CONTEXTE_NON_SERVI"
