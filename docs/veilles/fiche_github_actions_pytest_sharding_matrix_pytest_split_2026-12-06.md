## PATTERNS
- Migrer progressivement de unittest vers pytest : pytest exécute les deux styles de tests dans une même suite.
- Classer les migrations par type (assert, fixture, import, skip, expected failure) pour en graduer la difficulté.
- Isoler les migrations « pures » en écartant les commits mêlés à d'autres changements, et ceux qui touchent plus de 5 fichiers de test.
- Se servir d'un jeu de données avant/après comme référence pour juger une migration faite par un LLM.
- L'automatisation GitHub Actions rend plus difficile la maintenance des workflows et le suivi des changements des Actions tierces.

## NOKIDO_EXISTING
- [OBSERVED] Par défaut, la suite pure désactive le cacheprovider pytest ; avec --testmon, elle le redirige sous sandbox/ci (source: tools/ci_local.py:4557) (code: C1 @12ad51f11b97)
- [OBSERVED] Chaque référence mobile à une Action GitHub est remplacée par son SHA, et le tag reste en commentaire (source: tools/forge_ci_pin_actions.py:67) (code: C2 @12ad51f11b97)
- [OBSERVED] Le point d'entrée liste les lignes `uses:` encore mobiles après l'épinglage (source: tools/forge_ci_pin_actions.py:88) (code: C3 @12ad51f11b97)

## EVIDENCE
- [DECLARED] TestMigrationsInPy réunit 923 migrations réelles de unittest vers pytest, faites par des développeurs (preuve: E1)
- [DECLARED] Comme pytest exécute aussi les tests unittest, une suite peut garder les deux frameworks et migrer progressivement (preuve: E19)
- [DECLARED] Un commit compte comme migration s'il relève d'au moins un des cinq types : assert, fixture, import, skip ou expected failure (preuve: E22, E23)
- [DECLARED] Remplacer setUp/tearDown par des fixtures pytest est plus difficile, faute de correspondance directe (preuve: E25)
- [DECLARED] GPT-4o accélère la migration, mais commet de petites erreurs à corriger, surtout sur les fixtures (preuve: E27)
- [DECLARED] Le suivi des changements des Actions tierces revient souvent comme difficulté dans les workflows GitHub Actions (preuve: E13)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : la matière ne parle ni de sharding pytest ni de matrice GitHub Actions, qui étaient le sujet visé par la veille.
- Nokido tourne déjà sous pytest (testmon, cacheprovider), donc l'outillage de migration depuis unittest ne lui apporte rien.

## NR
- Aucun nouveau test de non-régression : aucun changement de code n'est proposé.
- Les protections existantes du cacheprovider et de l'épinglage des Actions restent en place.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA pour la veille wj_14f7b19d25 : les sources portent sur un jeu de données de migration unittest→pytest et sur une thèse descriptive sur GitHub Actions. Aucune ne traite de sharding ou de matrice, et l'épinglage des Actions tierces est déjà couvert.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 0 partielles, 7 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de répartition des tests par matrice de sharding GitHub Actions combinée avec pytest-split et xdist en 2026 ?
- [NON_COUVERTE] Quelles sont les conditions optimales pour exploiter le work-stealing dans xdist afin d'éliminer les temps morts sur les shards hétérogènes ?
- [NON_COUVERTE] Comment l'utilisation conjointe du cache uv et des artefacts de durées (durations) impacte-t-elle la stabilité et la reproductibilité des mesures de temps d'exécution ?
- [NON_COUVERTE] Quelles sont les limites de scalabilité de la matrice pytest-split par rapport à la surcharge de démarrage (overhead) des environnements virtuels gérés par uv ?
- [NON_COUVERTE] Quel est le coût en temps de calcul et en bande passante de la génération et de la mise à jour des fichiers de durées dans un pipeline CI/CD à haute fréquence ?
- [NON_COUVERTE] Comment comparer l'efficacité de pytest-split basé sur les durées historiques versus un sharding purement dynamique par work-stealing xdist sans données préalables ?
- [NON_COUVERTE] Quelle est la configuration optimale (YAML et arguments CLI) pour intégrer ces outils dans un dépôt local-first soumis à des contraintes strictes de budget de tokens et de temps de build ?

> Manifeste : modele claude-opus-5-5 ; code @12ad51f11b97 ; preuves 6/6 ; code 3/4, hors sujet 1 ; lacunes 0/1 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T22:04:57.802466+00:00

> Couverture de la matiere : SAMPLED -- 7/30 fragments cites, 30/30 montres en entier au modele ; 20 ecarte(s) par le tri au budget ; non cites : E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E14, E15, E16, E17, E18, E20, E21, E24, E26, E28, E29, E30

Completee par [[fiche_github_actions_pytest_sharding_matrix_pytest_split_2026-12-06__wj_5548501e8c]] (veille wj_5548501e8c, meme sujet).
