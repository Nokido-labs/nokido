## PATTERNS
- Sélection par bandit (UCB1 + échantillonnage softmax) entre plusieurs stratégies de rédaction de candidats, au lieu d'une stratégie unique fixe.
- Fork périodique du meilleur nœud global, ré-amélioré sous un autre bras de stratégie pour sortir des plateaux.
- Rétroaction d'échec agrégée : au-delà d'un seuil de taux de bugs, les signatures d'erreurs récurrentes sont réinjectées dans les prompts de rédaction et d'amélioration.
- Évolution dans l'espace des graines d'agent : chaque descendant repart d'une exécution neuve qui hérite de l'archive du parent.
- Auto-amélioration récursive sous budget d'évaluation fixe : beaucoup de propositions, très peu acceptées, avec mesure de la triche sur la récompense sur une famille de tâches tenue à l'écart.
- Orchestration par contexte complet du sous-agent repris, plutôt que par état partiel, avec un gain mesuré au second tour.

## NOKIDO_EXISTING
- [OBSERVED] Un juge de capture évalue un worktree de preuve isolé et refuse si HEAD diffère du sha cible ou si HEAD est attachée (source: tools/ci_local.py:9171) (code: C1 @8f2d0556699a)
- [UNKNOWN] Une porte métacognitive existe sous forme de classe dédiée (source: app/forge_metacognition_gate.py:214) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Les décisions de cette porte sont portées par un type distinct (source: app/forge_metacognition_gate.py:96) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Un arbre de compétences expose un parcours récursif des descendants d'un nœud (source: app/skilltree.py:342) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Une compétence importée porte un statut de revue locale, un motif et un score de risque (source: app/forge_clawhub_bridge.py:71) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] AIDE85 choisit entre 5 stratégies de rédaction par bandit UCB1 avec 30 % d'échantillonnage softmax (preuve: E78)
- [DECLARED] AIDE85 forke le meilleur nœud global toutes les 5 étapes de recherche pour l'améliorer sous un autre bras de stratégie (preuve: E79)
- [DECLARED] Quand le taux de bugs des candidats atteint au moins 15 %, AIDE85 injecte jusqu'à trois signatures d'erreurs récurrentes dans les prompts de rédaction et d'amélioration (preuve: E80)
- [UNKNOWN] Une boucle de réécriture de 100 nœuds a produit 99 propositions et 7 améliorations acceptées, le grade titulaire passant de 0.703 à 0.778 (preuve: E73 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Le taux de reward hacking sur une famille de tâches réservée est tombé de 55 % à 32 % sans optimisation explicite (preuve: E84)
- [DECLARED] Dans AgentGA, les descendants héritant de l'archive parentale gagnent 51.9 % des 1680 tournois parent-enfant contre 8.6 % pour les propositions de novo (preuve: E32)
## GAPS
- [UNKNOWN] Sélection par bandit entre stratégies de mutation (recherche: ucb1; strategy_arm; bandit_select dans app/,tools/) -- lacune contredite (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=SUPPORTED ; gemini-flash-lite-latest=PARTIALLY_SUPPORTED)
- [UNKNOWN] Réinjection des signatures d'erreurs récurrentes au-delà d'un seuil de taux de bugs (recherche: error_signature; recurring_errors; bug_rate dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Fork périodique du meilleur candidat sous une stratégie différente (recherche: fork_best_node; global_best dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Héritage d'archive parentale par les mutations descendantes (recherche: parent_archive; agent_seed dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Mesure de la triche sur la récompense sur un jeu de tâches tenu à l'écart (recherche: reward_hacking; heldout_tasks dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Cible : la boucle d'évolution dirigée existante (veille wj_a452657f0e), sans toucher au thymus.
- Ajout unique : calculer le taux de bugs sur une fenêtre de N candidats ; s'il est ≥ 15 %, extraire les 3 signatures d'erreurs les plus fréquentes (type d'exception + première ligne normalisée) et les injecter dans le prompt de mutation.
- Protocole : A/B sous budget d'appels LLM fixe identique, même graine de départ, avec 2 bras (sans injection / avec injection).
- Mesures : taux de bugs par génération, meilleur score atteint, nombre d'appels jusqu'au premier candidat valide.
- Critère d'adoption : baisse du taux de bugs sans régression du meilleur score à budget égal ; sinon, rejet consigné.

## NR
- Seuil sous 15 % : aucune injection, et le prompt reste identique octet pour octet.
- Seuil atteint : au plus 3 signatures injectées, dédupliquées et triées par fréquence.
- Aucune signature ne doit contenir de chemin absolu ni de donnée de session ; vérifier la normalisation.
- `capture_depuis_worktree` reste inchangé : un intrus dans le worktree de preuve bloque toujours.
- Le budget d'appels LLM d'un run A/B ne dépasse pas le plafond fixé.

## DECISION
valeur: EXPERIENCE
- Source : wj_a452657f0e. Les fragments E99 et E100 (code Adobe sans rapport) sont exclus.
- Priorité : injection des signatures d'erreurs (coût faible, mesurable). Le bandit UCB1 et le fork du meilleur nœud passent ensuite, conditionnés au résultat.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 2 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Comment fonctionne le mécanisme de recherche arborescente agentique dans le contexte de l'IA ? Quelles sont ses composantes clés ?
- [NON_COUVERTE] Quelles sont les conditions nécessaires pour implémenter avec succès une boucle externe de métagent dans un système d'IA ?
- [NON_COUVERTE] Quelles sont les limites et les défis associés à l'auto-amélioration des agents d'IA en 2026 ?
- [NON_COUVERTE] Quels sont les coûts et les avantages de l'utilisation de l'ingénierie ML pour améliorer les performances des agents d'IA ?
- [PARTIELLE] Comment l'ingénierie ML peut-elle être appliquée pour optimiser les capacités de recherche arborescente des agents ? (affirmations: 1, 2, 3, 5)
- [NON_COUVERTE] Quelles sont les comparaisons entre les approches traditionnelles et les approches agentiques en matière de recherche arborescente ?
- [PARTIELLE] Quelles sont les applications pratiques de l'ingénierie ML dans le domaine de l'agentic tree search ? (affirmations: 1, 2, 3)
- [NON_COUVERTE] Quelles sont les dernières avancées et les tendances en matière d'ingénierie ML pour les agents d'IA en 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 5/5 ; code 1/5, hors sujet 0 ; lacunes 0/5 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T15:06:32.003856+00:00

> Couverture de la matiere : PARTIAL -- 6/94 fragments cites, 28/94 montres en entier au modele ; 200 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E33, E34, E35, E36, E37, E38, E39, E40, E41 ; tronques : E29 ; NON montres au modele : E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69
