## PATTERNS
- Deux axes pour classer l'auto-amélioration : l'objet amélioré (comportement en déploiement, poids, évaluateur, recherche) et le degré de fermeture de la boucle (humain dans la boucle → boucle entièrement fermée).
- Hiérarchie de vérification : les signaux vont du vérificateur formel, le plus fort, à l'auto-évaluation intrinsèque, la plus faible. La force réellement démontrée d'une boucle suit son rang dans cette hiérarchie.
- Une boucle ne vaut pas mieux que son évaluateur. Elle n'améliore que si son signal remplace de façon fiable le jugement humain.
- Pannes typiques quand la boucle s'appuie sur un signal faible : boucle qui se confirme elle-même, effondrement du modèle, perte de diversité.
- Deux décisions à séparer : « qu'est-ce qui compte comme mieux », qui se vérifie, et « sur quoi travailler », qu'on choisit avant et qui reste mal mesuré.
- Le raffinement borné ancré sur un signal externe marche. L'auto-amélioration récursive ouverte reste limitée par l'ancrage, le calcul et ces effondrements.

## NOKIDO_EXISTING
- [OBSERVED] `ControleurAB` choisit entre « elargir » et « approfondir » par échantillonnage Beta. `retour` reçoit un simple booléen `progres` qui ne dit ni d'où vient le signal ni quelle est sa force (source: app/forge_autonomous_loops.py:891) (code: C1 @b802591a77ef)
- [OBSERVED] `pat_self_improvement` relie les diagnostics `self_care`, efficacité de régulation et `gap_direction` à leurs consommateurs, en local et sans LLM (source: app/forge_autonomous_loops.py:4125) (code: C2 @b802591a77ef)
- [OBSERVED] Le contrôleur de mutation a une porte et un frein (source: app/forge_mutation_controller.py:75) (code: C3 @b802591a77ef)
- [UNKNOWN] Pose du frein de mutation (source: app/forge_mutation_controller.py:81) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] `_bail_precontrole` prend un bail de priorité sans jamais lever d'exception : si la régulation est injoignable, il le signale (source: tools/ci_local.py:5368) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] `SNNMonitor` expose un état de surveillance (source: app/forge_snn_monitor.py:95) (code: C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)

## EVIDENCE
- [UNKNOWN] Le survey classe 1 250 articles arXiv (2024–2026) selon l'objet amélioré et le degré de fermeture de la boucle (preuve: E1, E3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les signaux d'évaluation forment une hiérarchie, du vérificateur formel (le plus fort) à l'auto-évaluation intrinsèque (la plus faible), et la force démontrée de l'auto-amélioration suit cette hiérarchie (preuve: E1)
- [DECLARED] Les boucles qui se confirment elles-mêmes, l'effondrement du modèle et la perte de diversité viennent des violations de cette hiérarchie (preuve: E1)
- [DECLARED] Le plafond d'une boucle d'auto-amélioration est exactement la qualité du signal qui remplace le jugement humain (preuve: E4)
- [DECLARED] Les boucles d'inférence améliorent les sorties de façon fiable quand elles s'ancrent sur des signaux externes (preuve: E5, E6)
- [DECLARED] L'auto-amélioration n'est réelle que dans la mesure où elle est vérifiée (preuve: E5)
## GAPS
- [UNKNOWN] Aucun rang de vérification (formel / test / juge / intrinsèque) n'est attaché au signal `progres` reçu par `ControleurAB.retour` (recherche: niveau_verification; verification_hierarchy dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun détecteur de boucle auto-confirmante, où l'évaluateur et le producteur sont le même organe (recherche: boucle_auto_confirmante; self_confirming dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune mesure de perte de diversité sur les bras ou les mutations retenus (recherche: diversity_collapse; effondrement_diversite dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter à `ControleurAB.retour` un paramètre optionnel `niveau` (formel, test, juge, intrinsèque). Un signal intrinsèque ne met à jour que la moitié des statistiques, ou rien en mode strict.
- Rejouer les journaux `autonomous_loop_audit` disponibles, avec et sans pondération, et comparer la part de retours positifs qui proviennent de signaux intrinsèques.
- Critère : si plus de 30 % des positifs actuels sont intrinsèques, le choix de bras repose sur un signal faible, et la pondération est confirmée.
- Les GAPS n'ont pas été vérifiés : la recherche de code Nokido (`chercher_code`) a été refusée faute de permission. Il faut relancer ces recherches avant d'implémenter.

## NR
- Test NR : `retour(bras, True)` sans paramètre `niveau` garde exactement le comportement actuel (stats +1).
- Test NR : `retour(bras, True, niveau="intrinseque")` en mode strict laisse `etat()` inchangé.
- Test NR : un `niveau` inconnu lève `ValueError`, comme un bras inconnu.

## DECISION
valeur: EXPERIENCE
- Veille wj_6396740a49 : seul le survey arXiv 2607.07663 (E1–E6) est exploitable. E7 (calibration industrielle) et E8 (bilan W3C 2019) sont hors sujet pour Nokido.
- Écart à combler : pondérer le signal de progrès de `ControleurAB` selon sa force de vérification, puis mesurer l'effet avant toute généralisation.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes exacts d'auto-régulation algorithmique déployés dans les boucles de rétroaction des machines autonomes en production ?
- [PARTIELLE] Quelles sont les conditions environnementales et opérationnelles requises pour garantir la stabilité de ces boucles de contrôle sans intervention humaine ? (affirmations: 4, 5)
- [PARTIELLE] Quelles sont les limites fondamentales et les modes de défaillance connus (edge cases, emballement thermique ou décisionnel) de ces systèmes ? (affirmations: 2, 3)
- [NON_COUVERTE] Quels sont les coûts induits (ressources de calcul locales, latence, consommation énergétique, maintenance) par l'exécution continue de ces boucles ?
- [NON_COUVERTE] Comment ces boucles autonomes se comparent-elles aux architectures de supervision traditionnelles (humain-dans-la-boucle, seuils statiques) en termes de résilience ?
- [NON_COUVERTE] Quels sont les cas d'application industrielle concrets où cette autonomie locale est opérationnelle et vérifiable en production ?

> Manifeste : modele claude-opus-5-5 ; code @b802591a77ef ; preuves 5/5 ; code 3/6, hors sujet 0 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T21:58:53.853813+00:00

> Couverture de la matiere : SAMPLED -- 5/8 fragments cites, 8/8 montres en entier au modele ; 107 ecarte(s) par le tri au budget ; non cites : E2, E7, E8
