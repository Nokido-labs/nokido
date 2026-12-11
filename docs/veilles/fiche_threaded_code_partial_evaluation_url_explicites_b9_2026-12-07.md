## PATTERNS
- Le threaded code factorise chaque séquence répétée dans une sous-routine. Le programme de haut niveau devient une simple liste d'adresses, parcourue par une petite boucle d'interprétation.
- Les modèles de threading (direct, indirect, sous-routine, token, Huffman) offrent chacun un compromis différent entre compacité et vitesse de dispatch, et aucun n'est le meilleur dans tous les cas.
- Le dispatch par table indexée (token, bytecode) donne un code plus dense. Son surcoût de décodage pèse lourd sur les opérations simples et peu sur les opérations composées.
- Les machines virtuelles Forth reposent sur trois primitives : next, nest, unnest.
- L'évaluation partielle précalcule les entrées statiques pour produire un programme résiduel plus rapide au comportement identique.
- Selon la première projection de Futamura, spécialiser un interpréteur sur un source donné revient à compiler ce source.

## NOKIDO_EXISTING
- [OBSERVED] `_decode_embedding_blob` choisit son décodage selon le format du blob : JSON si le premier octet est `[`, float32 brut sinon (source: app/forge_rag_engine.py:78) (code: C1 @eff4ed995d2b)
- [OBSERVED] `_db_connect` ouvre en SQLite brut avec WAL et `synchronous=NORMAL`, sans passer par `get_db`, pour éviter le surcoût par appel sur le chemin RAG chaud (source: app/forge_rag_engine.py:105) (code: C2 @eff4ed995d2b)
- [OBSERVED] `diag_partial_route` importe paresseusement son rendu et renvoie un fragment HTML HTMX (source: app/web_hub/app.py:909) (code: C3 @eff4ed995d2b)
- [OBSERVED] `organs_partial_route` renvoie la seule section des organes en fragment HTMX (source: app/web_hub/app.py:927) (code: C4 @eff4ed995d2b)
- [OBSERVED] `_urls_du_job` extrait les URLs tracées par une veille depuis `refined_json` et rend `[]` si la trace est illisible (source: app/forge_autonomous_loops.py:2682) (code: C5 @eff4ed995d2b)
- [UNKNOWN] `_boot_probe` horodate les phases de démarrage dans un journal en ajout (source: tools/nokido_hub.py:39) (code: C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)

## EVIDENCE
- [DECLARED] Le threaded code est une mise en forme du code compilé qui minimise l'usage mémoire en plaçant chaque bout de code commun dans une sous-routine (preuve: E4)
- [DECLARED] Les systèmes à threaded code remplacent la liste d'appels de fonctions par une liste de jetons d'exécution, c'est-à-dire des adresses sans opcode d'appel (preuve: E5)
- [DECLARED] Aucune variante de l'interpréteur ou du sélecteur n'est la meilleure dans toutes les situations (preuve: E6)
- [DECLARED] Pour des opérations simples, le coût de décision de ce qu'il faut exécuter dépasse le coût d'exécution, donc ces interpréteurs sont souvent bien plus lents que le code machine (preuve: E15)
- [DECLARED] Selon les tests d'Ertl, le threading par sous-routine est plus rapide que le threading direct dans 15 cas de test sur 25 (preuve: E13)
- [DECLARED] PyPy (RPython) et Truffle (GraalVM) sont des compilateurs JIT qui implémentent la première projection de Futamura (preuve: E24)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_ba3eb401c1 porte sur des techniques de bas niveau : représentation du code compilé, interpréteurs et VM, spécialisation de programmes. Nokido est en Python et n'implémente ni VM ni interpréteur de bytecode. Aucun organe cité ne présente de goulot de dispatch qu'un threading ou une évaluation partielle pourrait résoudre.

## NR
- Aucun test de non-régression : la décision n'entraîne aucune modification de code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_ba3eb401c1 (Threaded_code, Partial_evaluation) est encyclopédique. Elle n'apporte aucun motif transposable aux organes de Nokido (RAG SQLite, hub HTMX, boucles de veille).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de l'évaluation partielle appliquée au threaded code ?
- [NON_COUVERTE] Quelles sont les conditions de déclenchement et d'arrêt de l'optimisation pour l'artefact b96cb8396 ?
- [PARTIELLE] Quelles sont les limites structurelles de cette approche sur le threaded code ? (affirmations: 3)
- [NON_COUVERTE] Quel est le coût en cycles CPU et en empreinte mémoire de cette évaluation partielle ?
- [NON_COUVERTE] Comment cette méthode se compare-t-elle aux techniques d'optimisation JIT traditionnelles ?
- [NON_COUVERTE] Quels cas d'usage réels justifient l'application de ce mécanisme dans un environnement local-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 5/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T04:15:33.713632+00:00

> Couverture de la matiere : COMPLETE -- 6/24 fragments cites, 24/24 montres en entier au modele ; non cites : E1, E2, E3, E7, E8, E9, E10, E11, E12, E14, E16, E17, E18, E19, E20, E21, E22, E23
