## PATTERNS
- Un LLM lit les traces d'exécution complètes (erreurs, profils, raisonnements), cherche pourquoi un candidat échoue et propose une correction ciblée. Cela remplace la réduction à un score unique.
- Le parent est choisi sur une frontière de Pareto : on garde les candidats qui dominent sur des sous-ensembles de tâches différents, au lieu d'un seul meilleur global.
- La boucle enchaîne sélection, exécution sur un minibatch, réflexion, mutation nourrie des leçons des ancêtres, puis admission si le candidat progresse.
- Deux candidats Pareto-optimaux complémentaires peuvent être fusionnés (« system-aware merge »).
- L'évaluateur renvoie, en plus du score, un retour de diagnostic (ASI) qui sert de gradient textuel à la réflexion.
- Le budget d'évaluation reste faible et la méthode fonctionne avec peu d'exemples, sans accès aux poids.

## NOKIDO_EXISTING
- [OBSERVED] Le panel produit N candidats indépendants sur la même base et des axes distincts, tous jugés. Le meilleur admis est retenu et les autres sont archivés avec le statut ARCHIVE (source: tools/forge_takehome_evolution.py:490) (code: C1 @7afd49c0ab06)
- [OBSERVED] La sélection garde une seule ligne du registre, celle au plus petit nombre de cycles parmi les verdicts exacts, et ne retient jamais un score faux (source: tools/forge_takehome_evolution.py:64) (code: C2 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] GEPA utilise des LLM qui lisent les traces d'exécution complètes pour diagnostiquer pourquoi un candidat a échoué et proposer des corrections ciblées (preuve: E1)
- [DECLARED] Chaque itération choisit un candidat sur la frontière de Pareto, l'exécute sur un minibatch en capturant les traces, réfléchit, mute à partir des leçons accumulées des ancêtres, puis l'ajoute au pool s'il progresse en mettant à jour le front (preuve: E9)
- [DECLARED] GEPA sait fusionner deux candidats Pareto-optimaux qui excellent sur des tâches différentes (preuve: E9)
- [DECLARED] Les journaux de l'évaluateur (sortie, erreur) sont réinjectés dans la réflexion comme information latérale exploitable (preuve: E7, E9)
- [UNKNOWN] GEPA demande 100 à 500 évaluations, contre 5 000 à 25 000 et plus pour GRPO (preuve: E2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] L'interface d'adaptateur se limite à implémenter `evaluate` et `make_reflective_dataset` (preuve: E10)
## GAPS
- [UNKNOWN] Aucune sélection Pareto par sous-ensemble de tâches à la place d'un meilleur unique en cycles (recherche: pareto_front; frontiere_pareto; non_domine dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Aucun jeu réflexif construit à partir des traces d'échec du parent et réinjecté dans le prompt de mutation (recherche: make_reflective_dataset; reflective_dataset; trace_reflexive dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune fusion de deux candidats complémentaires (recherche: system_aware_merge; merge_pareto dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- En sandbox, hors git, sur la base du take-home : enregistrer pour chaque candidat du panel le résultat par cas de test, en plus du total de cycles.
- Variante A (actuelle) : le parent est le résultat de `meilleur_prouve`. Variante B : le parent est tiré de l'ensemble non dominé, et le prompt reçoit les traces d'échec du parent (cause, verdict PANNE ou inexact).
- Même budget pour A et B : K itérations, même fournisseur, même graine.
- Mesure : nombre de cycles du meilleur verdict exact après K itérations, et nombre d'appels à l'évaluateur.
- Critère : B adopté seulement s'il gagne en cycles à budget égal ou inférieur, sans aucun verdict faux admis.

## NR
- `meilleur_prouve` renvoie toujours None si le registre est invalide et n'admet jamais de verdict inexact.
- Le panel refuse toujours de démarrer (ValueError) s'il compte moins de `min_modeles` fournisseurs distincts.
- Les candidats dominés restent archivés avec le statut ARCHIVE et ne sont jamais supprimés.
- Le nombre d'appels d'évaluation par itération ne dépasse pas celui de la variante A.

## DECISION
valeur: EXPERIENCE
Le panel actuel garde un seul meilleur en cycles. L'apport testable de wj_60369912e9 est la frontière de Pareto par sous-ensemble de tests avec réflexion sur les traces, à valider par l'expérience A/B ci-dessus avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 1/6 couvertes, 0 partielles, 5 non couvertes, 0 illisibles.

- [COUVERTE] Quel est le mécanisme exact de l'évolution de prompts réflexifs par optimisation Pareto dans Gepa ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions d'optimalité requises pour converger vers un front de Pareto valide ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de la récursion des prompts dans ce système ?
- [NON_COUVERTE] Quels sont les coûts computationnels en tokens et en temps d'inférence par génération de politique ?
- [NON_COUVERTE] Comment Gepa se compare-t-il aux méthodes d'optimisation de prompts par gradient ou par recherche aléatoire ?
- [NON_COUVERTE] Quelles sont les modalités d'application de ce mécanisme dans un pipeline d'IA souverain et local-first ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 5/5 ; code 2/5, hors sujet 3 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T01:00:34.848202+00:00

> Couverture de la matiere : COMPLETE -- 5/29 fragments cites, 29/29 montres en entier au modele ; non cites : E3, E4, E5, E6, E8, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29
