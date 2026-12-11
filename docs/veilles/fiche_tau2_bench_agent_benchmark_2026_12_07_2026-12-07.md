## PATTERNS
- Un benchmark agent-outil-utilisateur simulé, où chaque domaine définit une politique, des outils côté agent et des tâches, plus en option des outils pour le simulateur d'utilisateur.
- Des jeux de tâches gelés et des données épinglées, pour que deux runs puissent être vérifiés et comparés.
- Des juges lancés après le run qui évaluent la qualité sans toucher à la récompense de la tâche.
- Les versions sont cloisonnées : quand les entrées changent, les scores ne sont plus comparables et vont dans un classement séparé.
- La CLI prévoit un mode `dry-run` qui affiche le plan sans aucun appel, et un smoke test réduit à quelques tâches.
- L'accès aux modèles est indépendant du fournisseur grâce à LiteLLM.

## NOKIDO_EXISTING
- [OBSERVED] `ModelBenchmarker` mesure un modèle sur un seul prompt fixe et calcule le score comme qualité × 0.6 + vitesse × 0.4. (source: app/forge_agents.py:1042) (code: C1 @eff4ed995d2b)
- [OBSERVED] `ModelBenchmark` ne garde que le débit en tokens/s, la latence du premier token, un score de qualité et la disponibilité. (source: app/forge_agents.py:1034) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] τ-bench simule des agents de service client sur plusieurs domaines ; chaque domaine fixe une politique, des outils côté agent, des tâches et, en option, des outils pour le simulateur d'utilisateur. (preuve: E6)
- [DECLARED] Les benchmarks publiés reposent sur des jeux de tâches gelés et des données épinglées, pour que les runs puissent être vérifiés et comparés. (preuve: E1)
- [DECLARED] Les juges de `tau2 judges` notent après le run le naturel, la fidélité vocale, l'usage des outils et des critères propres à chaque langue, sans modifier la récompense de la tâche. (preuve: E1)
- [DECLARED] Les clés API passent par LiteLLM, ce qui permet d'utiliser n'importe quel fournisseur pris en charge. (preuve: E10)
- [DECLARED] L'option `dry-run` affiche le plan sans faire d'appel, et ajouter `domain retail num-tasks 2` donne un smoke test de 12 appels. (preuve: E3, E4)
- [DECLARED] L'installation passe par `uv` et exige Python `>=3.12, <3.14`. (preuve: E6)
## GAPS
- [UNKNOWN] Nokido n'a pas de benchmark agent-outil-utilisateur avec un simulateur d'utilisateur et une politique de domaine. (recherche: tau2; user_simulator; evaluation_criteria dans app/,tools/) (3 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs tau2; user_simulator; evaluation_criteria)
- [UNKNOWN] Nokido n'a pas de manifeste de jeu de tâches gelé et épinglé qui rende les runs comparables. (recherche: reward_basis; frozen_tasks; benchmark_manifest dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Nokido n'a pas de juge post-run séparé de la récompense pour noter l'usage des outils de ses agents. (recherche: tau2 judges; tool_use_judge dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Installer tau2-bench dans un dossier sandbox isolé avec `uv sync` (core uniquement, sans les extras voice et knowledge), sous Python 3.12.
- Configurer `.env` pour que LiteLLM pointe vers un modèle local (Ollama) déjà sondé par `ModelBenchmarker`.
- Lancer d'abord `tau2 run domain retail ... num-tasks 2 dry-run`, puis le run réel sur 2 tâches avec `num-trials 1`.
- Mesures attendues : la récompense par tâche (lue avec `tau2 view`), le nombre d'appels et la durée.
- Critère de sortie : le run se termine et produit `data/simulations/`. Sinon, retour à A_ECARTER.

## NR
- L'expérience ne modifie ni `app/forge_agents.py` ni `app/forge_roles_legacy.py`, et `ModelBenchmark` garde exactement ses champs.
- Le cache HumanEval (`humaneval.jsonl`) et le cache SWE-bench gardent le même chemin et le même comportement.
- La CI de référence passe sans `--impacte` ; l'expérience n'ajoute aucune dépendance au venv principal.
- Les clés API restent dans le `.env` de la sandbox et ne sont ni commitées ni lues via `_gs`.

## DECISION
valeur: EXPERIENCE
- Veille wj_b8915d5fbd : Nokido mesure la vitesse et la qualité sur un prompt fixe (ModelBenchmarker), HumanEval et SWE-bench, mais ne mesure ni la conformité à une politique ni l'usage des outils face à un utilisateur simulé. Un smoke test tau2 retail sur 2 tâches, avec un modèle local via LiteLLM, coûte peu et suffit pour trancher.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes architecturaux fondamentaux de tau2-bench pour évaluer les agents conversationnels ? (affirmations: 1)
- [PARTIELLE] Quelles sont les conditions d'exécution et les prérequis d'infrastructure pour déployer tau2-bench ? (affirmations: 4, 6)
- [NON_COUVERTE] Quelles sont les limites actuelles du benchmark face aux comportements stochastiques des LLM ?
- [NON_COUVERTE] Quels sont les coûts computationnels et temporels associés à l'exécution complète d'une suite tau2-bench ?
- [NON_COUVERTE] Comment tau2-bench se compare-t-il aux autres frameworks d'évaluation d'agents (SWE-bench, GAIA) ?
- [NON_COUVERTE] Quels cas d'usage industriels spécifiques justifient l'intégration de tau2-bench dans un pipeline CI/CD ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/4, hors sujet 2 ; lacunes 1/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T01:06:07.798956+00:00

> Couverture de la matiere : COMPLETE -- 5/28 fragments cites, 28/28 montres en entier au modele ; non cites : E2, E5, E7, E8, E9, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28
