"""NR — chemins de profil dans le CONTENU suivi (SPEC constitution EXG-C13, owner 12/12).

`app/forge_tools_dynamic/registry.json` (suivi, publie) portait le chemin absolu du profil de l'owner, ecrit par
`forge_tool_forger._registry_add`. Deux garanties :
- le registre et son ecrivain : zero chemin absolu (strict) ;
- l'ensemble du depot : CLIQUET sur le nombre de fichiers suivis dont le contenu porte le profil de la machine.
  Le nom est DERIVE de la racine du depot a l'execution, jamais ecrit ici (le test ne doit pas fuir ce qu'il garde).
  Le plafond ne monte jamais : un fichier nettoye le fait baisser, on abaisse alors la constante."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))

#: Mesure du 12/12 (job_3d0dbb9d84a8). Ne se releve JAMAIS.
PLAFOND_FICHIERS_PROFIL = 278

ABSOLU = re.compile(r"^([A-Za-z]:|/|\\)")


def test_registre_outils_dynamiques_sans_chemin_absolu():
    reg = json.loads((RACINE / "app/forge_tools_dynamic/registry.json").read_text(encoding="utf-8"))
    fautifs = {k: v.get("path") for k, v in reg.items() if isinstance(v, dict) and ABSOLU.match(str(v.get("path", "")))}
    assert not fautifs, "chemin absolu dans le registre publie : %s" % sorted(fautifs)


def test_ecrivain_du_registre_rend_un_chemin_relatif(tmp_path):
    import forge_tool_forger as tf
    dedans = tf.ROOT / "app" / "forge_tools_dynamic" / "tool_exemple.py"
    assert tf._chemin_publiable(dedans) == "app/forge_tools_dynamic/tool_exemple.py"
    # 13/12 : tmp_path n'est PAS forcement hors du depot (compte des jobs : TEMP sous sandbox/workspace/tmp) ->
    # rouge selon l'environnement. Chemin hors racine construit, jamais deduit du TEMP.
    dehors = Path(tf.ROOT.resolve().anchor) / "_hors_racine_nokido_nr" / "ailleurs" / "tool_x.py"
    assert not str(dehors.resolve()).lower().startswith(str(tf.ROOT.resolve()).lower())
    assert tf._chemin_publiable(dehors) == "tool_x.py"


def _nom_de_profil():
    parts = [p for p in RACINE.resolve().parts]
    bas = [p.lower() for p in parts]
    return parts[bas.index("users") + 1] if "users" in bas else None


def test_cliquet_profil_de_la_machine_dans_le_contenu_suivi():
    nom = _nom_de_profil()
    if not nom:
        pytest.skip("racine hors d'un profil Windows (runner) : rien a mesurer")
    motif = r"[A-Za-z]:(\\\\|\\|/)Users(\\\\|\\|/)" + re.escape(nom) + r"(\\\\|\\|/)"
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(RACINE), "grep", "-I", "-l", "-i", "-E", motif],
                       capture_output=True, text=True, errors="replace")
    assert r.returncode in (0, 1), "git grep illisible (rc=%d) : %s" % (r.returncode, r.stderr[:200])
    n = len(r.stdout.splitlines())
    assert n <= PLAFOND_FICHIERS_PROFIL, (
        "%d fichiers suivis portent le profil de la machine (plafond %d) : retirer le chemin absolu "
        "(chemin relatif, %%USERPROFILE%%, Path.home())" % (n, PLAFOND_FICHIERS_PROFIL))
