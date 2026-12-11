"""NR G5 (audit Option 4, decision owner 01/12) : l'ECHO inter-modeles n'est pas une insistance.

Collage owner 01/12 : confronter la reponse d'un modele a un autre recopie le meme bloc dans 2 ou 3 historiques ; la
dedup exacte (`_norme`) laisse passer la moindre retouche et le vérificateur croit a une demande repetee. Attendu :
quasi-doublons (MinHash) de surfaces DIFFERENTES fusionnes, occurrences = max (pas la somme), surfaces unies ;
meme surface ou demandes distinctes : jamais fusionnees.
"""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE.parent, RACINE, RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
_spec = importlib.util.spec_from_file_location("intent_verifier_nr_echos", RACINE / "tools" / "forge_intent_verifier.py")
iv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(iv)


def _e(texte, surface, occ=1):
    return {"texte": texte, "occurrences": occ, "surfaces": [surface], "nature": "demande", "vu_le": None, "revu_le": None}


A = "Il faut brancher le digest de la veille sur le corps avant de lancer la prochaine campagne de recherche"
B = "il faut brancher le digest de la veille sur le corps avant de lancer la prochaine campagne de recherche web"


def test_echo_inter_modeles_fusionne_sans_gonfler():
    res = iv._fusionner([_e(A, "conv_claude", 2)], [_e(B, "conv_chatgpt", 1)])
    assert len(res) == 1, res
    assert res[0]["occurrences"] == 2, "un echo inter-modeles ne doit pas compter comme une insistance"
    assert set(res[0]["surfaces"]) == {"conv_claude", "conv_chatgpt"}
    assert res[0].get("echos") == 1


def test_meme_surface_jamais_fusionnee_par_similarite():
    assert len(iv._fusionner([_e(A, "conv_claude")], [_e(B, "conv_claude")])) == 2


def test_demandes_distinctes_restent_distinctes():
    autre = "Il faut couper le reconciliateur avant de lancer la prochaine campagne de recherche"
    assert len(iv._fusionner([_e(A, "conv_claude")], [_e(autre, "conv_chatgpt")])) == 2
