## PATTERNS
- La matrice de contradictions TRIZ croise un paramètre qu'on améliore avec un paramètre qui se dégrade. Ce croisement fait apparaître une contradiction technique, et la matrice indique alors le principe inventif à appliquer.
- Le système LT (espace-temps, Bartini-Kuznetsov) réécrit les paramètres sous forme de grandeurs physiques. On multiplie les deux grandeurs en conflit pour obtenir une nouvelle grandeur, qui oriente vers l'idéal final.
- On peut fusionner deux outils de résolution qui reposent sur le même principe dialectique. L'objectif est de réduire la part subjective de l'inventeur.
- Les outils de résolution par contradiction aboutissent souvent à une solution optimale plutôt qu'idéale.

## NOKIDO_EXISTING
- [OBSERVED] Nokido arbitre déjà explicitement un compromis sur l'emplacement du tmp sandbox. Le point unique de décision est piloté par la variable d'environnement LAFORGE_SANDBOX_TMP, et la valeur par défaut est conservée (source: app/forge_sandbox_exec.py:38) (code: C1 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] La matrice de contradictions comporte 39 paramètres d'ingénierie et 40 principes (preuve: E1)
- [DECLARED] Croiser un paramètre qui s'améliore avec un paramètre qui se dégrade produit une contradiction technique, que l'on surmonte en appliquant le principe TRIZ adéquat (preuve: E1, E2)
- [DECLARED] 18 des 39 paramètres TRIZ s'expriment comme grandeurs LT de base. Les 21 autres paramètres et les 40 principes sont des expressions d'état composées (preuve: E1)
- [DECLARED] Utiliser simultanément la matrice TRIZ et le système LT produit une synergie pour trouver plus efficacement l'idéal final (preuve: E1, E2)
- [DECLARED] En pratique, les deux outils donnent souvent des solutions optimales et non idéales. Les causes avancées sont la subjectivité de l'inventeur et des lois de la nature non identifiées dans la table LT (preuve: E4, E5)
- [DECLARED] L'intégration des deux outils donne une matrice de contradictions LT présentée comme exempte des défauts de chacun (preuve: E4, E5)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille décrit une méthode d'invention en ingénierie physique, sans algorithme, sans format de données et sans mécanisme logiciel transposable dans Nokido.

## NR
- Aucun test de non-régression à créer : la fiche n'entraîne aucune modification du code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_04422e9c24 (deux articles FME Transactions 2020 et 2021 sur TRIZ et le système LT) ne contient que des propositions méthodologiques déclarées. Elle n'apporte ni mécanisme, ni outil, ni mesure applicable aux organes de Nokido.
- Les arbitrages de compromis que Nokido pratique déjà, par exemple pour le tmp sandbox, sont documentés au cas par cas. Rien dans la source ne justifie de les formaliser en matrice.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de formulation de l'Idéal Final Result (IFR) selon l'ARIZ d'Altshuller ?
- [NON_COUVERTE] Quelles sont les conditions d'activation et d'utilisation des ressources système (substance-field) dans la matrice des contradictions ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de la résolution de problèmes complexes par l'algorithme ARIZ ?
- [NON_COUVERTE] Quels sont les coûts cognitifs, temporels et opérationnels induits par l'application rigoureuse de la méthodologie TRIZ/ARIZ par rapport aux méthodes empiriques ?
- [NON_COUVERTE] Comment les outils classiques de l'ARIZ se comparent-ils aux approches génératives modernes en ingénierie inventive ?
- [NON_COUVERTE] Quel est le protocole d'application concrète pour intégrer l'IFR et la matrice des contradictions dans un pipeline de R&D souverain ou local-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/5, hors sujet 4 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T04:51:26.972680+00:00

> Couverture de la matiere : COMPLETE -- 4/8 fragments cites, 8/8 montres en entier au modele ; non cites : E3, E6, E7, E8
