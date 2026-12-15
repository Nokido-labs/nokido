# Chantier certif_incrementale (ouvert au tray le 15/12, ordre-cedf964599d6)

Branche `chantier/certif_incrementale`, worktree `nokido_worktrees/certif_incrementale`. Intégration dans `alpha` par
`forge_merge_gate.py reconcilier` seulement.

Référence : `docs/ci/SPEC_CI_ACCELEREE_2026-12-12.md` rev5. Lot 0a SORTI le 15/12 (CI verte job_c75a91256dc8 sur
23c70e225, SUITE_COMPLETE, 26 862 exécutés, 0 échec).

## Suite, dans l'ordre de la spec
1. Lot 4 : empreintes d'entrée par test, en OMBRE (calculées et écrites dans la preuve, aucune décision) :
   C5 chaîne d'outils (interpréteur, pytest, plugins), C7 version du générateur et des règles CI, C4 inventaire installé
   comparé au lock. Chaque empreinte : NR positif ET négatif.
2. Lot 5 : 30 runs neufs pour mesurer la stabilité des empreintes avant toute promotion.
3. Lot 6 : promotion (une reprise de verdict ne vaut que si TOUTES les empreintes concordent).

Réserves de la CI du 15/12 à traiter : gates `workflows` et `mutation-ratchet` sans suppléant ; 2 routes UI non jugées.
