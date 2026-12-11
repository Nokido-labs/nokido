# -*- coding: utf-8 -*-
"""NR 06/12 ~00 h (canari du rattrapage, fiche NixOS wj_bfd16b12ae promue) : une fiche de 1 103 caracteres, sans
aucune preuve tiree de la VEILLE, affirmait « [OBSERVED] Nokido n'a pas de mecanisme de restauration » sur un seul
fichier -- fausse moelle (Nokido a git, make_snapshot, worktrees), et la veille passait `completed`.
(5) une fiche doit s'appuyer sur la matiere de la veille : au moins une affirmation d'EVIDENCE citee par preuve E<n>
    ou par source externe ; sinon elle ne digere rien.
(6) une ABSENCE ne s'observe pas sur un extrait (constitution : UNKNOWN != NO) : affirmee OBSERVED/TEST_VERIFIED =
    refus ; elle se qualifie UNKNOWN."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

_NIXOS = """## NOKIDO_EXISTING
Nokido n'implemente pas de restauration (source: app/forge_watch_agent.py:10)

## EVIDENCE
- [OBSERVED] Nokido n'a pas de mecanisme de restauration du systeme (source: app/forge_watch_agent.py:10-20)

## GAPS
- [UNKNOWN] Absence de restauration.

## DECISION
valeur: NOUVEAU
"""


def test_fiche_nixos_est_refusee():
    m = W._controles_promotion(_NIXOS, ROOT)
    assert any(x.startswith("(5)") for x in m), m
    assert any(x.startswith("(6)") for x in m), m


def test_a_ecarter_avec_lacunes_suffixees_par_le_jury_refuse():
    """06/12 ~01 h 15 (NixOS re-analysee, promue A_ECARTER avec 3 lacunes) : le jury suffixe chaque lacune « -- lacune
    non instrumentee : aucune recherche declaree » ; le mot « aucune » la faisait passer pour un neant -> controle (4)
    neutralise sur TOUTE fiche passee par le jury."""
    corps = ("## NOKIDO_EXISTING\n- app/forge_watch_agent.py:10 x\n\n## EVIDENCE\n- [DECLARED] x (preuve: E1)\n\n"
             "## GAPS\n- [UNKNOWN] Absence de pipeline multi-phases -- lacune non instrumentee : aucune recherche "
             "declaree\n\n## DECISION\nvaleur: A_ECARTER\n")
    assert any(x.startswith("(4)") for x in W._controles_promotion(corps, ROOT))
    neant = corps.replace("Absence de pipeline multi-phases", "aucune lacune identifiee")
    assert not any(x.startswith("(4)") for x in W._controles_promotion(neant, ROOT))


def test_fiche_qui_digere_la_veille_passe():
    corps = _NIXOS.replace(
        "- [OBSERVED] Nokido n'a pas de mecanisme de restauration du systeme (source: app/forge_watch_agent.py:10-20)",
        "- [DECLARED] NixOS garde chaque generation et revient a la precedente (preuve: E2)\n"
        "- [UNKNOWN] aucun retour arriere systeme reperé dans l'extrait lu (source: app/forge_watch_agent.py:10-20)")
    m = W._controles_promotion(corps, ROOT)
    assert not [x for x in m if x[:3] in ("(5)", "(6)")], m
