"""NR — Greffe G5 : bisection d'ordre pytest + cliquet de mutation des gardes.

Deux contrats :
  1. `tools/forge_bisect.isoler_paire` : depuis un ordre qui echoue, rend la paire
     EXACTE pollueur/victime (O(log N) appels), ou une erreur explicite.
  2. `tools/forge_mutation_test.executer` : neutraliser la branche de blocage d'une
     garde doit faire ECHOUER au moins un test ; un mutant survivant est NOMME.

Tout est jouable sans service : ordre synthetique, garde jouet en tmp_path.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.forge_bisect import isoler_paire  # noqa: E402
from tools.forge_mutation_test import executer as muter  # noqa: E402


def _pollueur_victime(pollueur: str, victime: str):
    """Echoue si `victime` tourne apres `pollueur` (etat global modifie puis lu)."""
    def echoue(seq):
        etat = False
        for t in seq:
            if t == pollueur:
                etat = True
            if t == victime and etat:
                return True
        return False
    return echoue


# ---------------------------------------------------------------- bisection

def test_paire_exacte_pollueur_victime_en_log_n():
    ordre = [f"t{i:03d}" for i in range(256)]
    echoue = _pollueur_victime("t017", "t200")
    r = isoler_paire(ordre, echoue)
    assert "erreur" not in r, r
    assert r["pollueur"] == "t017"
    assert r["victime"] == "t200"
    # 2 * log2(N) + garde-fous : pas une recherche lineaire
    assert r["appels"] <= 2 * math.ceil(math.log2(len(ordre))) + 4


def test_victime_qui_echoue_seule_n_est_pas_une_pollution():
    ordre = ["a", "b", "c", "d"]
    r = isoler_paire(ordre, lambda seq: "c" in seq)
    assert "erreur" in r
    assert "seul" in r["erreur"]


def test_ordre_sain_refuse_sans_verdict():
    r = isoler_paire(["a", "b"], lambda seq: False)
    assert "erreur" in r


# ------------------------------------------------------- cliquet de mutation

_GARDE = (
    "def autoriser(x):\n"
    "    if not x.startswith('OK'):\n"
    "        return False\n"
    "    return True\n"
)
_TEST_QUI_MORD = (
    "from garde import autoriser\n"
    "def test_bloque():\n"
    "    assert autoriser('ATTAQUE') is False\n"
    "def test_laisse_passer():\n"
    "    assert autoriser('OK1') is True\n"
)
_TEST_MOLLE = (
    "from garde import autoriser\n"
    "def test_laisse_passer():\n"
    "    assert autoriser('OK1') is True\n"
)


@pytest.fixture
def garde_jouet(tmp_path):
    (tmp_path / "garde.py").write_text(_GARDE, encoding="utf-8", newline="\n")
    return tmp_path


def test_inverser_la_condition_de_blocage_est_tue(garde_jouet):
    (garde_jouet / "test_garde.py").write_text(_TEST_QUI_MORD, encoding="utf-8")
    r = muter(str(garde_jouet / "garde.py"),
              str(garde_jouet / "test_garde.py"), max_mutants=10, timeout=120)
    assert "erreur" not in r, r
    assert r["tues"] >= 1
    # la mutation de `not` (blocage inverse) doit etre tuee par test_bloque
    assert not any(s["genre"] == "negation" for s in r["survivants"])


def test_suite_molle_laisse_survivre_et_le_mutant_est_nomme(garde_jouet):
    (garde_jouet / "test_garde.py").write_text(_TEST_MOLLE, encoding="utf-8")
    r = muter(str(garde_jouet / "garde.py"),
              str(garde_jouet / "test_garde.py"), max_mutants=10, timeout=120)
    assert "erreur" not in r, r
    assert r["survivants"], "une garde sans test de blocage doit laisser survivre un mutant"
    assert all({"genre", "ligne"} <= set(s) for s in r["survivants"])


def test_restauration_octet_pour_octet_apres_mutations(garde_jouet):
    cible = garde_jouet / "garde.py"
    avant = cible.read_bytes()
    (garde_jouet / "test_garde.py").write_text(_TEST_QUI_MORD, encoding="utf-8")
    muter(str(cible), str(garde_jouet / "test_garde.py"), max_mutants=10, timeout=120)
    assert cible.read_bytes() == avant
