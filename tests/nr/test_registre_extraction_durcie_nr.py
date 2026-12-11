import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import forge_intent_verifier as fiv

_RE_MACHINE_VIDE = re.compile(r"$^")

def test_collage_chatgpt_jamais_demande_et_piste_actionnable():
    vus = {}
    collage = (
        "## Pistes\n"
        "C'est précisément ce que l'audit doit établir.\n"
        "Il faudrait indexer la table rag_fts avec un trigger SQLite.\n"
    )
    fiv._extraire_collage_chatgpt(
        vus,
        collage,
        commentaire_owner="Fais-le maintenant",
        quand="2026-11-22T00:00:00Z",
        re_machine=_RE_MACHINE_VIDE,
        surface="claude",
        session="s1",
    )
    natures = {v["nature"] for v in vus.values()}
    textes = [v["texte"] for v in vus.values()]
    assert "demande" not in natures
    assert all("audit doit établir" not in t for t in textes)
    assert any("rag_fts" in t for t in textes)

def test_bruits_shell_et_questions_pures_exclus():
    vus = {}
    bloc = (
        "== RAM live + le llama tourne-t-il toujours ==\n"
        "$ ps aux | grep llama\n"
        "PS> Get-Process\n"
        ">>> print(1)\n"
        "Est-ce que le llama tourne toujours ?\n"
        "Il faut optimiser le cache RAM du daemon.\n"
        "Mets à jour le schéma de la base SQLite.\n"
    )
    fiv._accumuler(vus, bloc, "2026-11-22T00:00:00Z", _RE_MACHINE_VIDE, surface="claude", session="s2")
    textes = [v["texte"] for v in vus.values()]
    assert len(textes) == 2
    assert any("optimiser le cache RAM" in t for t in textes)
    assert any("Mets à jour le schéma" in t for t in textes)


def test_demande_a_l_infinitif_reste_une_demande():
    """22/11 : la livraison AGY (c1b35501a) avait reecrit ce cas en « Il faut … » pour coller a _RE_IMPERATIF ;
    l'owner ecrit souvent ses demandes a l'infinitif : le CODE doit les reconnaitre, le test d'origine revient."""
    vus = {}
    bloc = ("Optimiser le cache RAM du daemon.\n"
            "Mettre à jour le schéma de la base SQLite.\n"
            "== RAM live ==\n")
    fiv._accumuler(vus, bloc, "2026-11-22T00:00:00Z", _RE_MACHINE_VIDE, surface="claude", session="s3")
    textes = [v["texte"] for v in vus.values()]
    assert len(textes) == 2, textes
    assert any("Optimiser le cache RAM" in t for t in textes)

def test_passe_bruitee_reevaluee_et_non_suivie(monkeypatch, tmp_path):
    class FakeBlackboard:
        @staticmethod
        def read_zone(zone, limit=20000):
            if zone == fiv.ZONE_DEMANDES:
                return {
                    "facts": [
                        {
                            "key": fiv.cle_demande("Optimiser le cache RAM du daemon"),
                            "value": "[PASSE BRUITEE 22/11 a refaire] « Optimiser le cache RAM du daemon »",
                        }
                    ]
                }
            return {"facts": []}

    import nokido_agent.app as app_pkg
    monkeypatch.setattr(app_pkg, "forge_swarm_blackboard", FakeBlackboard, raising=False)
    suivis = fiv._suivis_ssot()
    assert suivis == []

    res = [
        {
            "texte": "Optimiser le cache RAM du daemon",
            "nature": "demande",
            "verdict": "ABSENT",
            "occurrences": 1,
            "vu_le": 1700000000,
            "revu_le": 1700000000,
            "surfaces": ["claude"],
        }
    ]
    orph = fiv.demandes_sans_suivi(res, suivis)
    assert len(orph) == 1
