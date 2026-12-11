"""NR : une empreinte annoncée pour une consigne CRLF doit être reproductible."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "app"), str(ROOT)]

import forge_task_executor as E  # noqa: E402
import hook_capability_gate as G  # noqa: E402


def test_recette_du_garde_resout_une_consigne_crlf(tmp_path, monkeypatch):
    desc = "x" * (G._CONSIGNE_LONGUE_MAX + 1)
    mur, message = G.verdict_consigne_longue("laforge__task", {"action": "assign", "description": desc})
    assert mur
    assert "UTF-8" in message and "LF" in message and "sha256" in message

    brut = "ligne 1\r\nligne 2\r\n".encode("utf-8")
    texte = brut.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    empreinte = hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]
    (tmp_path / "consigne_crlf.md").write_bytes(brut)
    monkeypatch.setattr(E, "_CONSIGNES_DIR", tmp_path)

    # 22/11 : l'assignation ne fait plus que VALIDER le pointeur ; le texte est resolu au lancement.
    _, erreur = E.servir_consignes_a_l_assignation("Tache. consigne:consigne_crlf.md@%s" % empreinte)
    assert erreur is None
    resolue, erreur = E._preparer_consigne_executant("Tache. consigne:consigne_crlf.md@%s" % empreinte)
    assert erreur is None
    assert "ligne 1\nligne 2\n" in resolue
