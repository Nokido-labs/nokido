"""NR 23/12/2026 : le hub ne coupe plus en silence un argument qui sera ecrit ou execute.

Mesure : governed_edit(content=29 500 car.) a ecrit 16 000 octets pile et repondu ok, « relecture disque identique »
(job_37daa4614fa8). sanitize_string coupait AVANT l'outil, qui verifiait donc fidelement un texte deja ampute."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import hub_middleware as H  # noqa: E402

LONG = "ligne sans motif\n" * 1500


@pytest.mark.parametrize("champ", ["content", "blocks", "code"])
def test_argument_ecrit_ou_execute_trop_long_refuse_et_nomme(champ):
    assert len(LONG) > H.MAX_STRING_LEN
    ok, motif = H.sanitize_string(LONG, champ, research_mode=True)
    assert ok is False
    assert champ in motif and str(len(LONG)) in motif and str(H.MAX_STRING_LEN) in motif


@pytest.mark.parametrize("champ", ["content", "blocks", "code"])
def test_a_la_borne_le_texte_passe_entier(champ):
    texte = "a" * H.MAX_STRING_LEN
    assert H.sanitize_string(texte, champ, research_mode=True) == (True, texte)


def test_par_le_point_d_entree_de_l_appel_mcp():
    ok, propre, erreurs = H.validate_arguments({"path": "config/x.txt", "content": LONG}, "governed_edit")
    assert ok is False and erreurs
    assert len(propre.get("content", "")) in (0, len(LONG)), "jamais une version amputee transmise a l'outil"


def test_un_champ_de_simple_lecture_garde_la_borne():
    ok, valeur = H.sanitize_string(LONG, "query", research_mode=True)
    assert ok is True and len(valeur) == H.MAX_STRING_LEN
