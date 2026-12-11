"""NR 20/11 (revue du lot 1 livre par AGY, 053307f71) : la depense serveur deja AU seuil doit refuser AVANT toute
estimation. Le retour anticipe « catalogue sans prix : plafond en jetons respecte » echappait au seuil de 1,80 $."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_free_tier_census as C  # noqa: E402


def test_depense_au_seuil_refuse_meme_catalogue_sans_prix():
    ok, raison, _ = C.verifier_appel_mammouth(C.MAMMOUTH_MODELE_DEFAUT, 10, 1, {"modeles": {}},
                                              etat={"depense_usd": 1.85})
    assert ok is False and "seuil" in raison


def test_catalogue_sans_prix_sous_le_seuil_inchange():
    ok, _raison, _ = C.verifier_appel_mammouth(C.MAMMOUTH_MODELE_DEFAUT, 10, 1, {"modeles": {}}, etat={})
    assert ok is True
