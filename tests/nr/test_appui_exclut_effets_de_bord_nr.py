"""21/11 (fiche de reprise, ecart 3) : le generateur de tests d'appui (tools/forge_generer_appui.py) SONDE l'import en
sous-processus -- ce qui EXECUTE le script : un script a effets de bord au chargement (telechargement, ecriture de
fichier, appel reseau) passait la sonde et recevait un appui qui rejouait ces effets a chaque test (download_phi35,
create_sample_network_vsdx...). Detection STATIQUE (AST) avant toute sonde : un tel script n'est jamais importe ni
appuye ; il est range dans les non importables avec un motif EFFETS_DE_BORD. Le garde `__main__` est exempte.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_generer_appui as G  # noqa: E402

CAS = {
    "tools/script_telecharge.py": "import urllib.request\nurllib.request.urlretrieve('http://x', 'y')\n",
    "tools/script_ecrit.py": "with open('f.txt', 'w') as f:\n    f.write('x')\n",
    "tools/script_affecte.py": "import subprocess\nR = subprocess.run(['echo'])\n",
    "tools/script_garde_main.py": "def main():\n    return 0\n\nif __name__ == '__main__':\n    main()\n",
    "tools/module_propre.py": ("import logging\nimport re\nX = re.compile('a')\nLOG = logging.getLogger(__name__)\n"
                               "try:\n    import json\nexcept ImportError:\n    json = None\n"),
}
A_EFFET = {"tools/script_telecharge.py", "tools/script_ecrit.py", "tools/script_affecte.py"}


def _racine(tmp_path):
    for rel, src in CAS.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(src, encoding="utf-8")
    return tmp_path


def test_detection_statique_des_effets_au_chargement(tmp_path):
    """Les trois scripts a effet sont nommes, les deux modules propres non."""
    r = _racine(tmp_path)
    for rel in CAS:
        motif = G.effets_de_bord_au_chargement(rel, r)
        if rel in A_EFFET:
            assert motif and motif.startswith("EFFETS_DE_BORD"), (rel, motif)
        else:
            assert motif is None, (rel, motif)


def test_generer_ne_sonde_jamais_un_script_a_effet(tmp_path):
    """La sonde (qui executerait le script) n'est jamais appelee sur un script a effet."""
    r = _racine(tmp_path)
    sondes = []

    def sonde(rel, racine):
        sondes.append(rel)
        return True, ""

    rap = G.generer(sorted(A_EFFET), racine=r, sonde=sonde, appliquer=False)
    assert not sondes
    assert set(rap["non_importables"]) == A_EFFET
    assert all(m.startswith("EFFETS_DE_BORD") for m in rap["non_importables"].values())


def test_fichier_illisible_laisse_la_sonde_decider(tmp_path):
    """Absent ou illisible : aucune preuve d'effet, la sonde garde son role (elle echouera sur un fichier absent)."""
    assert G.effets_de_bord_au_chargement("tools/absent.py", tmp_path) is None
