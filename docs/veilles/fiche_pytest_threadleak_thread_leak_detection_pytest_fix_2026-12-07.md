## PATTERNS
- Un corpus de migrations réelles de unittest vers pytest, faites par des développeurs puis vérifiées à la main, sert de vérité terrain (wj_57cd280e87).
- Les commits de migration sont détectés dans l'historique git avec PyDriller ; les commits qui modifient plus de 5 fichiers de tests sont écartés comme bruit.
- La migration se range en cinq types : assertions, fixtures, imports, skips et échecs attendus.
- Les `setUp` de unittest sont décomposés en fixtures pytest, que pytest injecte d'après la signature de la fonction de test.
- Un LLM peut migrer des tests à l'aide de ce corpus, avec des corrections manuelles sur les fixtures.
- Le titre de la veille annonce la détection de fuites de threads (threadleak), mais aucun fragment ne traite ce sujet.

## NOKIDO_EXISTING
- [OBSERVED] La suite pure de Nokido tourne déjà sous pytest, avec des options de cache qui dépendent de testmon (source: tools/ci_local.py:4557) (code: C1 @eff4ed995d2b)
- [UNKNOWN] La disponibilité d'un module optionnel est testée par import, sans lever d'exception (source: tools/ci_local.py:4531) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] 27 % des 100 projets Python les plus populaires ont migré ou migraient vers pytest (preuve: E2, E3, E17)
- [DECLARED] TestMigrationsInPy contient 923 migrations réelles de unittest vers pytest (preuve: E1, E3, E19)
- [DECLARED] L'outil de détection de migration analyse l'historique des versions avec PyDriller (preuve: E4, E22)
- [DECLARED] Cinq types de migration sont identifiés : assertions, fixtures, imports, skips et échecs attendus (preuve: E5, E22)
- [DECLARED] Les commits qui modifient plus de 5 fichiers de tests sont filtrés pour éviter le bruit (preuve: E6, E23)
- [DECLARED] GPT-4o a migré des tests de unittest vers pytest avec ce dataset, au prix de corrections mineures sur les fixtures (preuve: E32)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune : Nokido utilise déjà pytest, aucune migration depuis unittest n'est à évaluer.
- Le sujet annoncé (fuites de threads) est absent de la matière, donc aucune hypothèse n'est testable à partir de cette veille.

## NR
- Aucun test NR à créer : la veille n'apporte aucun changement de code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_57cd280e87 décrit un dataset de migrations unittest→pytest, et Nokido est déjà sous pytest (tools/ci_local.py:4557).
- Le titre (`pytest_threadleak`) ne correspond pas au contenu ingéré. Une nouvelle veille ciblée sur la détection de fuites de threads serait à relancer séparément.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme interne exact utilisé par pytest-threadleak pour détecter les fuites de threads entre les exécutions de tests ?
- [NON_COUVERTE] Quelles sont les conditions préalables et les configurations requises pour activer et intégrer la fixture pytest-threadleak dans une suite de tests existante ?
- [NON_COUVERTE] Quelles sont les limites opérationnelles de pytest-threadleak (faux positifs, faux négatifs, compatibilité avec les threads daemons ou les pools de threads tiers) ?
- [NON_COUVERTE] Quel est l'impact de l'activation de la détection de fuites sur la surcharge CPU et l'augmentation de la durée totale d'exécution (coûts) ?
- [NON_COUVERTE] Comment pytest-threadleak se compare-t-il aux autres solutions de détection de fuites de threads en Python (ex: tests natifs, monkeypatching, gestionnaires de contexte personnalisés) ?
- [NON_COUVERTE] Comment appliquer concrètement pytest-threadleak pour isoler et corriger une fuite de thread récurrente dans un projet asynchrone ou multithreadé en production ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/4, hors sujet 2 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T02:11:42.523982+00:00

> Couverture de la matiere : PARTIAL -- 11/45 fragments cites, 39/45 montres en entier au modele ; non cites : E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E18, E20, E21, E24, E25, E26, E27, E28, E29, E30, E31, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45 ; tronques : E40 ; NON montres au modele : E41, E42, E43, E44, E45
