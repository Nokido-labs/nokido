## PATTERNS
- **Archive ouverte plutôt que chaîne gloutonne.** Les agents produits sont conservés dans une archive arborescente. Un parent peut y être tiré même s'il a un score faible, ce qui permet de garder des « tremplins » utiles plus tard.
- **Auto-modification du scaffold sans toucher aux poids du modèle.** Le système modifie les outils, le workflow, la gestion du contexte et la validation des patchs, tandis que le modèle de fondation reste figé.
- **Sélection par retour empirique.** Chaque descendant est évalué sur un benchmark externe avant d'être retenu, et les descendants retenus deviennent les parents des générations suivantes.
- **Gains structurels plutôt que réglage de paramètres.** Les améliorations portent sur l'édition fine, l'édition par remplacement exact, la relance sur patch vide et le classement de plusieurs patchs candidats, pas sur des hyperparamètres.
- **Sûreté intégrée à la boucle.** Le système tourne en sandbox avec des limites de ressources, garde une lignée auditable qui permet le rollback, et reste sous supervision humaine.
- Veille wj_c6157eeeca : Darwin Gödel Machine (Sakana AI / UBC) et son analyse secondaire MetaAI.

## NOKIDO_EXISTING
- [OBSERVED] `EvolutionaryRouter` choisit l'agent d'un fichier selon une fiabilité bayésienne calculée sur l'historique `experience_memory.jsonl`, en retenant le maximum. C'est une sélection gloutonne, sans tirage d'un parent dans une archive. (source: tools/evolutionary_engine.py:1057) (code: C1 @c2801f6670da)
- [OBSERVED] `run_evolutionary` enchaîne N générations. Avec Cerberus, il rassemble des candidats depuis `shadow_mutation/forks`, triés par date de modification et limités à `population`. (source: tools/evolutionary_engine.py:1869) (code: C2 @c2801f6670da)
- [UNKNOWN] Une classe `Provenance` existe dans la colonne de traçabilité (corps non montré). (source: app/forge_trace_spine.py:89) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Un `StateManager` existe pour l'état de la forge (corps non montré). (source: app/forge_state_manager.py:279) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] La sélection `--impacte` utilise testmon quand il est disponible. Sans `--impacte`, la CI de référence reste complète. (source: tools/ci_local.py:4539) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] DGM conserve une archive d'agents de code générés, y tire des agents qui se modifient eux-mêmes, et explore ainsi plusieurs chemins en parallèle. (preuve: E16, E25)
- [DECLARED] Après 80 itérations, DGM fait passer l'agent de 20.0% à 50.0% sur SWE-bench et de 14.2% à 30.7% sur le Polyglot complet. (preuve: E18)
- [DECLARED] DGM dépasse les variantes privées soit d'auto-amélioration, soit d'exploration ouverte. La lignée du meilleur agent passe par des nœuds moins performants et contient deux baisses de performance. (preuve: E17 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les changements découverts incluent la lecture par plages de lignes, l'édition par remplacement de sous-chaîne unique, la détection des patchs vides ou limités aux tests avec relance, et la génération de plusieurs patchs ensuite classés. (preuve: E13)
- [DECLARED] Les agents tournaient en sandbox isolée avec des limites de ressources et de temps, et la lignée complète des changements et des évaluations restait auditable, ce qui permet le rollback. (preuve: E20)
- [DECLARED] Un run DGM sur SWE-bench dure environ 2 semaines et coûte cher en API. (preuve: E19 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Pas de tirage de parent dans une archive pondérée par score et nouveauté : le routeur retient un argmax. (recherche: sample_parent; select_parent_archive dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas d'arbre de lignée parent→enfant par variante évaluée, avec les diffs de chaque génération. (recherche: lineage_archive; parent_id dans app/,tools/) -- recherche tronquee (62 occurrences > 40 dans app/,tools/ @c2801f6670da : 2728 fichier(s), motifs lineage_archive; parent_id)
- [UNKNOWN] Pas de rejet ni de relance d'une mutation dont le patch est vide ou ne touche que les tests. (recherche: is_empty_patch; test_only_patch dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter un mode `--archive` qui remplace l'argmax de `EvolutionaryRouter.get_best_agent` par un tirage pondéré : `score_ema × 1/(1 + nb_enfants)`.
- Comparer ce mode au mode glouton actuel sur le même jeu de cibles figé, avec 5 générations, 3 workers et la même graine.
- Mesurer `ok_count` par génération (sortie de `run_evolutionary`) et le meilleur score final, sur 3 runs par mode.
- Journaliser `parent_id` et `child_id` dans `experience_memory.jsonl` pour reconstruire l'arbre.
- Critère de succès : meilleur score final supérieur ou égal au glouton, sur au moins 2 runs sur 3, à budget d'appels égal.

## NR
- Sans historique JSONL, `get_best_agent` doit toujours renvoyer le premier agent avec une probabilité de 0.5.
- Le mode glouton reste celui par défaut. Sans `--archive`, le comportement de `run_evolutionary` doit rester identique.
- Les lignes JSONL qui ne contiennent pas `parent_id` doivent continuer à être lues sans erreur.
- La CI de référence tourne en suite complète, sans `--impacte` ; la sélection testmon ne sert qu'à l'itération.

## DECISION
valeur: EXPERIENCE
- Nokido a déjà une boucle évolutive et un routeur bayésien. Il lui manque l'archive ouverte avec lignée, que DGM présente comme essentielle (wj_c6157eeeca). Le gain reste à mesurer localement avant toute adoption.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de la boucle d'auto-amélioration continue de la Darwin Godel Machine (Sakana AI) sur SWE-bench Polyglot ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions algorithmiques et matérielles requises pour maintenir la stabilité de l'archive évolutive sans dérive comportementale ?
- [NON_COUVERTE] Quelles sont les limites actuelles de la génération de code open-ended face à des dépendances complexes multi-langages ?
- [PARTIELLE] Quel est le coût en tokens et en temps de calcul par cycle d'évolution pour un agent de cette architecture ? (affirmations: 6)
- [NON_COUVERTE] Comment les performances de cet agent auto-améliorable se comparent-elles aux approches basées sur le reinforcement learning traditionnel (ex: STaR, PPO) ?
- [NON_COUVERTE] Quelle est l'application pratique concrète de cette machine évolutive pour le déploiement d'un système souverain local-first ?

> Manifeste : modele claude-opus-5-5 ; code @c2801f6670da ; preuves 4/4 ; code 2/5, hors sujet 0 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T06:48:56.790597+00:00

> Couverture de la matiere : SAMPLED -- 7/25 fragments cites, 25/25 montres en entier au modele ; 50 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E14, E15, E21, E22, E23, E24
