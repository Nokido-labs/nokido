"""NR 21/11 (lot 2 gardes) : CONTEXTE_NON_SERVI a tort sur les voies AGY, Codex, Vibe et Claude.

Seules OpenCode et Mammouth resolvaient `consigne:<nom>@<sha12>` avant `servir_documents_cites` : les quatre autres
servaient le texte COURT du pointeur, ne trouvaient aucun document, et `garde_livraison_contexte` refusait des
livraisons valides. Chaque voie doit resoudre le pointeur AVANT de servir. Temoin : un document reellement refuse au
service (hors racines) fait toujours refuser la garde.
"""
import hashlib
import inspect
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402

VOIES = ["_delegate_to_agy", "_delegate_to_codex", "_delegate_to_vibe", "_delegate_to_claude"]
DOC = "docs/contexte_pointeur_nr.md"


def _monde(tmp_path, monkeypatch, corps_consigne):
    d = tmp_path / "depot"
    (d / "docs").mkdir(parents=True)
    (d / DOC).write_text("contenu du document cite", encoding="utf-8")
    cons = tmp_path / "consignes"
    cons.mkdir()
    (cons / "c_nr.md").write_text(corps_consigne, encoding="utf-8")
    sha = hashlib.sha256(corps_consigne.encode("utf-8")).hexdigest()[:12]
    monkeypatch.setattr(T, "ROOT", d)
    monkeypatch.setattr(T, "_CONSIGNES_DIR", cons)
    return d, "taille: S. consigne:c_nr.md@%s" % sha


def _preparer(desc, d, tmp_path):
    """Sequence de preparation commune aux voies, apres correctif : resoudre, puis servir."""
    desc = T._resoudre_pointeurs_consigne(desc)
    return T.servir_documents_cites(desc, workdir=d, racines_autorisees=[d], ledger_db=tmp_path / "ledger.db")


def test_pointeur_resolu_document_servi_garde_passe(tmp_path, monkeypatch):
    d, court = _monde(tmp_path, monkeypatch, "Lire %s puis conclure." % DOC)
    # avant correctif : le texte court ne cite rien -> rien de servi
    assert "[CONTEXTE SERVI par Nokido]" not in T.servir_documents_cites(
        court, workdir=d, racines_autorisees=[d], ledger_db=tmp_path / "l0.db")[0]
    servie, manif = _preparer(court, d, tmp_path)
    assert "[CONTEXTE SERVI par Nokido]" in servie
    desc_jugee = T._resoudre_pointeurs_consigne(court)
    assert T.garde_livraison_contexte(desc_jugee, servie, "rendu", None) == (True, "")


def test_document_reellement_refuse_garde_refuse_toujours(tmp_path, monkeypatch):
    dehors = tmp_path / "dehors.md"
    dehors.write_text("hors racines", encoding="utf-8")
    d, court = _monde(tmp_path, monkeypatch, "Lire %s puis conclure." % dehors.as_posix())
    servie, manif = _preparer(court, d, tmp_path)
    assert "[CONTEXTE SERVI par Nokido]" not in servie
    assert manif.get("refuses")
    assert T.garde_livraison_contexte(T._resoudre_pointeurs_consigne(court), servie, "rendu", None) == (
        False, "CONTEXTE_NON_SERVI")


@pytest.mark.parametrize("voie", VOIES)
def test_la_voie_resout_avant_de_servir(voie):
    src = "".join(inspect.getsource(getattr(T, n)) for n in (voie, voie + "_corps")
                  if hasattr(T, n))   # 20/12 : voie enveloppee (948841519), corps dans _corps
    # Depuis le lot CI 1b la voie passe par `_preparer_consigne_executant` (qui resout puis verifie l'empreinte).
    i_res = src.find("_preparer_consigne_executant(")
    if i_res == -1:
        i_res = src.find("_resoudre_pointeurs_consigne(")
    i_serv = src.find("servir_documents_cites(")
    assert i_res != -1, "%s ne resout pas les pointeurs de consigne" % voie
    assert i_res < i_serv, "%s resout apres le service des documents" % voie
    assert "_consigner_manifeste_contexte(" in src, "%s ne consigne pas le manifeste" % voie


def test_manifeste_consigne_par_tache():
    T._consigner_manifeste_contexte("job_nr_manifeste", {"entrees": [{"uri": "a.md"}], "refuses": ["b.md"]})
    assert T._MANIFESTE_CONTEXTE_TACHE["job_nr_manifeste"] == {"servis": ["a.md"], "refuses": ["b.md"]}
