"""NR 20/11 (revue du lot 2a, 0985b9465) : la cle Mammouth se lit au coffre par un module QUI EXISTE.

Le lot 2a importait `app.forge_vault` (inexistant) : ImportError avale -> « cle absente » -> la lecture serveur du solde
rendait TOUJOURS None en production ; les NR passaient une cle factice et ne pouvaient pas le voir.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_free_tier_census as C  # noqa: E402

FAUSSE_CLE = "sk-test-" + "z" * 24


def test_la_fonction_du_coffre_se_resout_sur_forge_secrets():
    f = C._fonction_coffre()
    assert callable(f) and f.__module__.endswith("forge_secrets")


def test_sans_cle_fournie_la_lecture_passe_par_le_coffre(tmp_path, monkeypatch):
    import urllib.request

    def interdit(*a, **k):
        raise AssertionError("aucun reseau en NR")

    monkeypatch.setattr(urllib.request, "urlopen", interdit)
    demandes = []
    monkeypatch.setattr(C, "_fonction_coffre",
                        lambda: (lambda nom: demandes.append(nom) or FAUSSE_CLE))
    vus = {}

    def lecteur(url, en_tetes):
        vus["auth"] = en_tetes.get("Authorization", "")
        return 200, json.dumps({"info": {"spend": 0.5}})

    assert C.lire_depense_serveur_mammouth(lecteur=lecteur, chemin=tmp_path / "etat.json", maintenant=1.0) == 0.5
    assert demandes == ["MAMMOUTH_API_TOKEN"] and vus["auth"].endswith("z" * 24)
