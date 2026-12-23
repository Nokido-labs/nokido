"""NR MEM-EGRESS-004 (18/12) : un fichier d'identifiants lisible par un groupe large ou un compte de bac est OUVERT ;
DACL illisible = ILLISIBLE (jamais FERME) ; seulement owner/SYSTEM/Administrateurs = FERME."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_identifiants_profil_garde as G  # noqa: E402

OWNER = ("S-1-5-21-1-2-3-1001", "user", 0x1F01FF)
SYSTEME = ("S-1-5-18", "Système", 0x1F01FF)


def test_ferme_si_owner_systeme_seuls():
    assert G.verdict_fichier("x", lambda c: [OWNER, SYSTEME])[0] == "FERME"


def test_ouvert_si_tout_le_monde_lit():
    v = G.verdict_fichier("x", lambda c: [OWNER, ("S-1-1-0", "Tout le monde", 0x1200A9)])
    assert v[0] == "OUVERT" and "Tout le monde" in v[1]


def test_ouvert_si_compte_de_bac_lit():
    v = G.verdict_fichier("x", lambda c: [OWNER, ("S-1-5-21-1-2-3-1050", "LaForgeSbxOffline", 0x1200A9)])
    assert v[0] == "OUVERT"


def test_deny_lecture_meme_sid_ferme():
    bac = ("S-1-5-21-1-2-3-1060", "CodexSandboxUsers", 0x1200A9)
    assert G.verdict_fichier("x", lambda c: [bac + ("D",), bac, OWNER])[0] == "FERME"


def test_deny_d_un_autre_sid_n_annule_pas():
    bac = ("S-1-5-21-1-2-3-1060", "CodexSandboxUsers", 0x1200A9)
    autre = ("S-1-5-21-1-2-3-1070", "LaForgeSbxExec", 0x1200A9, "D")
    assert G.verdict_fichier("x", lambda c: [autre, bac, OWNER])[0] == "OUVERT"


def test_traverse_seul_n_ouvre_pas():
    assert G.verdict_fichier("x", lambda c: [OWNER, ("S-1-5-32-545", "Utilisateurs", 0x20)])[0] == "FERME"


def test_dacl_illisible_jamais_ferme():
    def refus(c):
        raise PermissionError("acces refuse")
    assert G.verdict_fichier("x", refus) == ("ILLISIBLE", "PermissionError")


def test_verifier_ignore_les_absents(tmp_path):
    (tmp_path / ".gitconfig").write_text("[user]\n")
    res = G.verifier(str(tmp_path), lambda c: [OWNER])
    assert list(res) == [".gitconfig"] and res[".gitconfig"][0] == "FERME"
