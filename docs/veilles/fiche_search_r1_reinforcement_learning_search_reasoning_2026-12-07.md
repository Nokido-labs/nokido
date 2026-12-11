## PATTERNS
- Une boucle de raisonnement entrelace des appels au moteur de recherche dans la génération, et elle est apprise par renforcement plutôt que décrite dans le prompt.
- Une récompense par règle, calculée sur le résultat final et comparée à la vérité terrain, suffit à faire apparaître l'appel d'outil sur des modèles de base de 3B.
- Le serveur de recherche est découplé du pipeline d'entraînement : il tourne comme un service local ou distant, appelé par API.
- Le moteur de recherche est interchangeable : BM25 local, retriever dense avec index plat ou ANN, moteur en ligne, reranker neuronal.
- Le corpus suit un format normalisé : JSONL avec un passage par ligne, sous les clés `id` et `contents`.
- La pile d'entraînement repose sur le GPU : faiss-gpu, CUDA, vLLM, flash-attention, PPO/GRPO avec veRL.

## NOKIDO_EXISTING
- [OBSERVED] La recherche web passe par un serveur SearXNG externe, adressé par la variable `SEARXNG_URL` et séparé de l'agent (source: app/forge_research_agent.py:164) (code: C1 @eff4ed995d2b)
- [OBSERVED] Quand la recherche renvoie zéro résultat et que des moteurs sont muets, le cas est traité comme une erreur, ce qui déclenche le repli académique (source: app/forge_research_agent.py:164) (code: C1 @eff4ed995d2b)
- [OBSERVED] Un point d'entrée d'agent de recherche existe (source: app/forge_research_agent.py:366) (code: C2 @eff4ed995d2b)
- [UNKNOWN] La collecte arXiv tente d'abord le texte complet en `/html/`, puis se replie sur le résumé `/abs/` (source: app/forge_chain_executor.py:68) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] L'accès au RAG passe par le contexte applicatif (source: app/forge_agents_reasoning.py:31) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Des sources académiques sont branchées en recherche : OpenAlex (source: app/forge_watch_agent.py:5608) et arXiv (source: app/forge_watch_agent.py:5669) (code: C5,C6 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## EVIDENCE
- [DECLARED] Search-R1 est un framework d'apprentissage par renforcement qui entraîne des LLM à entrelacer raisonnement et appels à un moteur de recherche (preuve: E1)
- [DECLARED] Avec une récompense de résultat fondée sur des règles, des modèles de base de 3B (Qwen2.5-3b-base, Llama3.2-3b-base) développent seuls le raisonnement et l'appel au moteur de recherche (preuve: E2)
- [DECLARED] Le framework prend en charge PPO, GRPO et reinforce, ainsi que des retrievers locaux sparse ou dense et des moteurs en ligne (preuve: E2, E21)
- [DECLARED] Le principe de conception consiste à lancer le serveur de recherche, local ou distant, séparément du pipeline d'entraînement RL (preuve: E20)
- [DECLARED] Le corpus recommandé est un fichier JSONL dont chaque ligne contient une clé "id" et une clé "contents" (preuve: E19)
- [DECLARED] L'environnement du retriever installe pytorch-cuda 12.1 et faiss-gpu 1.8.0 pour garantir un rollout RL efficace (preuve: E10, E11)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. Le seul apport propre à Search-R1 est l'entraînement des poids par RL, avec une pile CUDA et faiss-gpu, ce qui sort du périmètre d'orchestration et d'inférence de Nokido. Le motif utilisable à l'inférence, un serveur de recherche découplé appelé par l'agent, existe déjà via `_search` et SearXNG.

## NR
- Aucun nouveau test NR n'est requis, car aucun code n'est modifié.
- Le comportement existant reste couvert : un zéro accompagné de moteurs muets reste une erreur dans `_search` (app/forge_research_agent.py:164).

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA pour la veille wj_0b957b77e1 (Search-R1). Le cœur de la veille est un entraînement RL de modèles sur GPU CUDA, hors du périmètre de Nokido. Le motif applicable à l'inférence, une recherche servie hors de l'agent, est déjà en place.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts du reinforcement learning appliqués au raisonnement de recherche (Search-R1) ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles et algorithmiques requises pour stabiliser l'entraînement de Search-R1 ?
- [NON_COUVERTE] Quelles sont les limites fondamentales de Search-R1 en matière de généralisation hors distribution (OOD) ?
- [NON_COUVERTE] Quels sont les coûts computationnels et en tokens induits par l'inférence et l'apprentissage de Search-R1 par rapport aux LLM standards ?
- [NON_COUVERTE] Comment Search-R1 se compare-t-il aux architectures de type Monte Carlo Tree Search (MCTS) et aux méthodes de recherche guidées par verificateurs externes ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels validés et les retours de déploiement en production pour Search-R1 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 3/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:09:28.435529+00:00

> Couverture de la matiere : COMPLETE -- 7/23 fragments cites, 23/23 montres en entier au modele ; non cites : E3, E4, E5, E6, E7, E8, E9, E12, E13, E14, E15, E16, E17, E18, E22, E23
