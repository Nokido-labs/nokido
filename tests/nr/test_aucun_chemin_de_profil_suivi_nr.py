"""NR — fuite du 12/12 (SPEC constitution EXG-C13) : `app/build_cython/Users/<owner>/...` etait SUIVI, donc publie ;
le chemin d'un fichier genere portait le profil de l'owner. Aucun fichier suivi ne doit porter un chemin de profil
Windows, ni une sortie de build Cython. Le test lit l'index git reel (comportement), pas une liste ecrite a la main."""
import re
import subprocess
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
PROFIL = re.compile(r"(^|/)(Users|Documents and Settings)/[^/]+/", re.IGNORECASE)


def _suivis():
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(RACINE), "ls-files", "-z"],
                       capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[:300]
    return [p for p in r.stdout.decode("utf-8", "replace").split("\0") if p]


def test_aucun_fichier_suivi_ne_porte_un_chemin_de_profil():
    fautifs = [p for p in _suivis() if PROFIL.search(p)]
    assert not fautifs, "chemin de profil suivi (fuite si publie) : %s" % fautifs[:10]


def test_aucune_sortie_de_build_cython_suivie():
    fautifs = [p for p in _suivis() if p.startswith("app/build_cython/")]
    assert not fautifs, fautifs[:10]


def test_gitignore_sans_octet_nul():
    """12/12 : une regle « sandbox/ » ecrite en UTF-16 trainait dans .gitignore -- git ne l'a jamais appliquee.
    Un .gitignore a octets NUL contient des regles qui ont l'air actives et ne le sont pas."""
    assert b"\x00" not in (RACINE / ".gitignore").read_bytes()


def test_le_motif_reconnait_bien_un_chemin_de_profil():
    """Negatif du detecteur : il mord sur la forme payee et pas sur un chemin ordinaire."""
    assert PROFIL.search("app/build_cython/Users/quelqu_un/Script/app/x.c")
    assert not PROFIL.search("docs/users_guide.md") and not PROFIL.search("app/forge_users.py")
