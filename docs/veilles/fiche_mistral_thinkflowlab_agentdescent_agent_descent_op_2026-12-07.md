## PATTERNS
- Une descente de gradient projetée sans modification, appliquée à un réseau à deux couches de largeur polynomiale, apprend avec moins d'échantillons que les méthodes à noyau (NTK).
- L'analyse couple deux dynamiques : celle d'un réseau de largeur finie sur la perte empirique et celle d'un réseau de largeur infinie sur la perte de population. Elle borne la croissance de l'erreur de couplage en la comparant à celle du signal.
- Avec des pas assez petits, la descente discrète reste proche du flot continu, sur le principe de la borne d'erreur de la méthode d'Euler.
- L'optimisation non lisse passe par une itération de gradient à plusieurs points, avec une convergence linéaire sur les objectifs « max-of-smooth ».
- L'optimisation d'ordre zéro (évaluations de fonction seules) reçoit des garanties de convergence en haute probabilité.

## NOKIDO_EXISTING
- [OBSERVED] Le broker Mistral appelle uniquement l'API de chat et ne contient aucune optimisation numérique (source: tools/forge_broker_mistral.py:18) (code: C1 @7afd49c0ab06)
- [OBSERVED] La présence de la clé Mistral au coffre est testée par un booléen, sans exposer sa valeur (source: tools/forge_task_executor.py:8975) (code: C2 @7afd49c0ab06)
- [OBSERVED] La CI locale sélectionne les tests impactés avec testmon comme moteur, puis par fichiers si testmon est absent (source: tools/ci_local.py:4539) (code: C3 @7afd49c0ab06)
- [UNKNOWN] Le jeton d'un agent n'est frappé que si le registre agent_identities.json lui accorde un ring (source: tools/forge_vault_mint_agent_token.py:49) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## EVIDENCE
- [DECLARED] Avec n=O(d^3.1) échantillons, un réseau entraîné par flot de gradient projeté converge en temps poly(d) vers une erreur qu'aucune méthode à noyau n'atteint avec n≪d^4 échantillons (preuve: E1)
- [DECLARED] Le résultat repose sur un couplage entre la dynamique empirique en largeur finie et la dynamique de population en largeur infinie (preuve: E13)
- [DECLARED] Une descente de gradient projetée avec un pas polynomialement petit et un nombre polynomial d'itérations converge vers une erreur faible (preuve: E13)
- [DECLARED] Une itération de gradient multipoint converge linéairement quand l'objectif est lui-même max-of-smooth (preuve: E46)
- [DECLARED] La méthode aléatoire d'ordre zéro à deux requêtes trouve une solution ε-sous-optimale avec probabilité au moins 1-δ, au prix d'une dépendance logarithmique additive en la confiance (preuve: E47)
- [DECLARED] Le passage à l'activation ReLU et une complexité d'échantillonnage inférieure à d^3 restent des questions ouvertes (preuve: E36)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucun : la veille wj_eb47745288 contient de la théorie d'optimisation de réseaux de neurones, qui ne se transpose ni à l'orchestration, ni au broker Mistral, ni à la CI de Nokido.

## NR
- Aucun test de non-régression à ajouter : aucun code Nokido n'est modifié.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : les sources de wj_eb47745288 (arXiv 2306.16361, 2111.15645, 2604.23613) traitent de convergence du gradient et d'optimisation d'ordre zéro. Aucune ne s'applique aux brokers, au coffre ou à la CI de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact d'optimisation par descente d'agent (agent descent) implémenté dans Mistral ThinkFlowLab ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour exécuter ce flux d'optimisation en local-first ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de l'approche en termes de stabilité et de dérive de politique ?
- [NON_COUVERTE] Quels sont les coûts de calcul, d'inférence et d'utilisation en tokens induits par cette méthode ?
- [NON_COUVERTE] Comment cette architecture se compare-t-elle aux boucles d'évolution et de rétroaction par RL standard ?
- [NON_COUVERTE] Quels cas d'usage industriels concrets peuvent exploiter cette descente d'agent dans un environnement souverain ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 3/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T00:56:16.014120+00:00

> Couverture de la matiere : COMPLETE -- 5/32 fragments cites, 32/32 montres en entier au modele ; non cites : E6, E10, E11, E12, E14, E15, E16, E17, E18, E19, E20, E21, E22, E26, E27, E28, E29, E30, E31, E32, E33, E37, E40, E41, E43, E44, E45
