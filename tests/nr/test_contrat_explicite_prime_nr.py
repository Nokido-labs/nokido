"""21/11 (lot A de l'essaim, job_b625541a) : `task assign contrat={type: commit}` n'a JAMAIS pose son marqueur --
`_poser_contrat_livrable` sautait le contrat explicite des que la consigne (deja resolue) CITAIT un marqueur
`[LIVRABLE_CONTRAT] {"livrable": {"type": "aucun"}}`, et le juge (premier marqueur fait foi) a juge un correctif de
code au contrat `aucun` : [RIEN PRODUIT], travail laisse non committe. Un texte cite ne remplace jamais le contrat
EXPLICITE de l'appelant : il est pose en tete (apres la premiere ligne), et la citation est signalee.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app import forge_mcp_registry as R  # noqa: E402
import forge_task_executor as T  # noqa: E402

CITE = ("Taille M. consigne resolue -- juge.\n--- CONSIGNE RESOLUE ---\nMESURE : la sonde portait "
        "`[LIVRABLE_CONTRAT] {\"livrable\": {\"type\": \"aucun\", \"chemins\": []}}` et a ete reaffectee.")
EXPLICITE = {"type": "commit", "chemins": ["tools/forge_task_executor.py"]}


def test_contrat_explicite_prime_sur_un_marqueur_cite():
    """Le juge lit le contrat explicite, jamais celui que la consigne cite."""
    desc, avert = R._poser_contrat_livrable(CITE, {"contrat": EXPLICITE}, "code")
    c = T._contrat_livrable(desc)
    assert c == {"type": "commit", "chemins": ["tools/forge_task_executor.py"]}
    assert desc.splitlines()[0] == "Taille M. consigne resolue -- juge."
    assert avert and "cite" in avert


def test_sans_citation_le_contrat_est_pose_une_seule_fois():
    """Cas ordinaire : un seul marqueur, celui de l'appelant, sans avertissement."""
    desc, avert = R._poser_contrat_livrable("Taille S. faire X.", {"contrat": EXPLICITE}, "code")
    assert desc.count("[LIVRABLE_CONTRAT]") == 1 and avert is None
    assert T._contrat_livrable(desc)["type"] == "commit"
