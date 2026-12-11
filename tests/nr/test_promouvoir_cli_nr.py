"""NR 05/12 : promouvoir un candidat est un geste de l'ORGANE (doctrine 30/11), mais forge_watch_agent n'offrait aucun
point d'entree pour le faire (le bac n'ecrit pas docs/veilles ; trusted_script n'avait que --job, --adopter,
--revalider, --redigerer-ingeres). `--promouvoir <candidat>` appelle promouvoir_candidat en surface organe, jury compris."""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "app" / "forge_watch_agent.py").read_text(encoding="utf-8")
MAIN = SRC[SRC.index('if __name__ == "__main__":'):]


def test_point_d_entree_promouvoir():
    assert '"--promouvoir"' in MAIN
    assert re.search(r"promouvoir_candidat\(\s*_a\.promouvoir\s*,\s*surface=SURFACE_ORGANE_VEILLE", MAIN)


def test_cible_de_fiche_versionnee_par_l_organe():
    """05/12 (revue ChatGPT) : repromouvoir un candidat dont la fiche existe deja (contenu different) = refus
    d'ecrasement ; l'organe choisit une cible versionnee (--fiche), TRACEE au journal, jamais un ecrasement."""
    assert '"--fiche"' in MAIN and re.search(r"fiche=_a\.fiche\s+or\s+None", MAIN)
    debut = SRC.index("def promouvoir_candidat(")
    corps = SRC[debut:SRC.index("\ndef ", debut + 10)]  # fonction ENTIERE (elle contient des def imbriques)
    assert "fiche: Optional[str] = None" in corps
    assert re.search(r"nom = Path\(str\(fiche or tete\.get\(\"fiche\"\)", corps)
    assert 'trace["fiche_surchargee"]' in corps
