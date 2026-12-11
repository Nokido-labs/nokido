## PATTERNS
- Contrôleur de réconciliation : une boucle ramène en continu l'état courant d'un système vers un état désiré décrit de façon déclarative.
- Risque de blocage : à cause de la concurrence, de l'asynchronisme et des pannes, un contrôleur peut ne jamais atteindre l'état désiré, voire ne plus progresser du tout.
- La réconciliation est une propriété de vivacité (« finira par se produire »), pas une propriété de sûreté (« rien de mauvais n'arrive ») : la vérifier demande d'autres outils.
- Spécification unique et générale : la « réconciliation finalement stable », écrite comme une propriété de vivacité concise en logique temporelle.
- Le contrôleur est écrit en Rust, et la preuve qu'il respecte cette spécification est faite dans le même framework, appliqué à des contrôleurs Kubernetes réels.

## NOKIDO_EXISTING
- [OBSERVED] Une fonction de planification de réconciliation existe dans le portier de fusion (source: tools/forge_merge_gate.py:255) (code: C1 @eff4ed995d2b)
- [OBSERVED] Une fonction de message de réconciliation lui est associée (source: tools/forge_merge_gate.py:262) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Un contrôleur ramène en continu l'état courant d'un système vers un état désiré, selon une description déclarative (preuve: E1)
- [DECLARED] Des bugs liés à la concurrence, à l'asynchronisme et aux pannes empêchent des contrôleurs d'atteindre l'état désiré, et après certaines pannes ils ne progressent plus (preuve: E1)
- [DECLARED] La plupart des travaux de vérification formelle ont porté sur la sûreté, alors que la réconciliation n'est pas une propriété de sûreté (preuve: E1)
- [DECLARED] Anvil permet d'écrire des contrôleurs en Rust et de vérifier qu'ils respectent la réconciliation finalement stable, exprimée en logique temporelle de vivacité (preuve: E1)
- [DECLARED] Anvil a servi à vérifier trois contrôleurs Kubernetes, pour ZooKeeper, RabbitMQ et FluentBit (preuve: E1)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La source cible des contrôleurs Kubernetes écrits en Rust et vérifiés formellement. Rien dans le contexte fourni ne montre de boucle de contrôle Nokido comparable à la réconciliation d'un état déclaratif.

## NR
- Aucun test de non-régression : pas de changement de code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_4d7aef80c6 (Anvil, OSDI 2024) porte sur la vérification formelle, en Rust, de la vivacité de contrôleurs Kubernetes. Dans le périmètre fourni, la « réconciliation » de Nokido (tools/forge_merge_gate.py:255) est celle du portier de fusion, pas un contrôleur d'état déclaratif. Aucune amélioration n'est transposable sans en inventer une.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de réconciliation déclenché par niveau (level-triggered) formalisé par Anvil dans OSDI 2024 ?
- [PARTIELLE] Quelles sont les conditions formelles de vérification appliquées au contrôleur Kubernetes par Anvil ? (affirmations: 4)
- [NON_COUVERTE] Quelles sont les limites de scalabilité et de performance du modèle de vérification d'Anvil en environnement de production Kubernetes ?
- [NON_COUVERTE] Quels sont les coûts en ressources de calcul et de stockage induits par la vérification formelle d'Anvil sur les boucles de contrôle ?
- [NON_COUVERTE] Comment Anvil se compare-t-il aux approches traditionnelles de test et de validation des opérateurs Kubernetes en termes de couverture de fautes ?
- [NON_COUVERTE] Quelles sont les modalités concrètes d'application d'Anvil pour un contrôleur Kubernetes existant en 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 2/4, hors sujet 2 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T03:47:56.139547+00:00

> Couverture de la matiere : COMPLETE -- 1/1 fragments cites, 1/1 montres en entier au modele
