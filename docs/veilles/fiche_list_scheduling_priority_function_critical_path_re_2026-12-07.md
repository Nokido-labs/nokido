## PATTERNS
- Ordonnancement par liste sur DAG : priorités dérivées du chemin critique, complexité faible, résultats proches de l'optimum (wj_cdcd320ca6).
- Sur des processeurs hétérogènes, un chemin critique calculé sur des temps moyennés est faux dans la plupart des cas ; un calcul exact par classe de processeurs (CEFT, programmation dynamique) le corrige.
- Arbitrage connu entre placer tout le chemin critique sur un seul processeur (CPOP) et mapper chaque tâche individuellement (HEFT, CEFT-CPOP).
- Le gain dépend de la charge : il est fort quand l'hétérogénéité est élevée, et il disparaît quand la communication domine (CCR > 1).
- Le slack est un compromis robustesse/makespan : un slack minimal donne un makespan court mais un ordonnancement fragile.
- L'allocation par défaut des orchestrateurs de conteneurs se fait en bin-packing First-Fit selon la disponibilité et la demande.

## NOKIDO_EXISTING
- [UNKNOWN] Vue des modèles Ollama chargés avec appelant, raison et échéance, et un compteur des chargements sans intention déclarée (source: app/forge_resource_manager.py:2527) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [OBSERVED] La sélection de tests `--impacte` utilise testmon comme moteur, avec repli heuristique par fichiers ; elle n'existe jamais sans `--impacte` (source: tools/ci_local.py:4539) (code: C2 @f532eab637ee)
- [UNKNOWN] Une classe ResourceManager est définie dans le calibrateur de ressources de test (source: tools/forge_test_resource_calibrator.py:363) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Un profil de calibration _CalibratorProfile est défini (source: tools/forge_test_resource_calibrator.py:73) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Un flux d'événements EventStream est défini (source: app/forge_event_stream.py:191) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)

## EVIDENCE
- [UNKNOWN] Les approches fondées sur la moyenne des temps d'exécution échouent à identifier le bon chemin critique dans 83,99 % des cas expérimentaux (preuve: E4 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] CEFT trouve le chemin critique par programmation dynamique en temps P²e, où P est le nombre de classes de processeurs et e le nombre d'arêtes (preuve: E7, E8)
- [DECLARED] Sans duplication de tâches, chercher un chemin critique sur une architecture hétérogène équivaut au PBQP, qui est NP-complet (preuve: E15 -- PARTIALLY_SUPPORTED)
- [UNKNOWN] Selon le modèle de charge, CEFT-CPOP produit des makespans plus petits que CPOP dans 15,9 %, 75,94 %, 90,29 % et 89,69 % des expériences (preuve: E55 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] HEFT fournit le slack le plus faible : il est moins robuste mais plus efficace en longueur d'ordonnancement (preuve: E42, E43 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-flash-lite-latest=CONTRADICTED ; reparation rejetee (DESACCORD))
- [DECLARED] Par défaut, Kubernetes planifie les conteneurs en utilisant l'algorithme de bin-packing, allouant les ressources selon la disponibilité et la demande en mode First-Fit. (preuve: E63 -- REPAREE)
## GAPS
- [UNKNOWN] Aucun calcul de chemin critique ni de rang ascendant sur un DAG de tâches avec coûts hétérogènes (recherche: critical_path; upward_rank; heft dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-flash-lite-latest=CONTRADICTED)
- [UNKNOWN] Aucune priorisation des tests ou des jobs selon une durée mesurée par classe de ressource, comme CPU, GPU ou un fournisseur LLM (recherche: makespan; schedule_length_ratio; ceft dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Entrée : les durées par test déjà mesurées dans `sandbox/ci/.testmondata`, réparties par classe de worker (CPU seul, GPU).
- Construire un DAG des dépendances de fixtures de session, puis calculer le rang ascendant avec la moyenne d'un côté et le coût exact par classe de l'autre (CEFT simplifié, P petit).
- Comparer le makespan simulé entre l'ordre actuel, HEFT-moyenne et le chemin critique par classe, sur 10 exécutions CI.
- Critère de succès : un makespan réduit d'au moins 10 % sans test perdu. Sinon, conclure A_ECARTER.
- Exécution hors ligne, en script isolé sous `sandbox/`, sans toucher à `tools/ci_local.py`.

## NR
- La CI de référence sans `--impacte` doit rester complète et certifiante, sans réordonnancement par défaut.
- `list_loaded_models_with_intent` reste inchangé et le compteur `unintended_loads` reste monotone.
- Aucune dépendance externe ajoutée, de type solveur PBQP ou OR-tools, pendant l'expérience.
- Un test NR vérifie que l'ensemble des tests exécutés est identique, avant et après tout tri par priorité.

## DECISION
valeur: EXPERIENCE
- Delta potentiel : priorisation par chemin critique hétérogène pour la CI locale et les jobs multi-ressources. Il n'est pas prouvé à l'échelle de Nokido, où les DAG sont petits et HEFT reste compétitif sur les petits graphes (wj_cdcd320ca6).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme mathématique exact de la fonction de priorité basée sur le chemin critique dans le list scheduling sous contrainte de ressources ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions d'optimalité et les hypothèses de charge de travail requises pour l'application de cette heuristique ?
- [PARTIELLE] Quelles sont les limites théoriques et empiriques de cette approche face à l'explosion combinatoire des dépendances de tâches ? (affirmations: 2)
- [NON_COUVERTE] Quel est le coût calculatoire (complexité temporelle et spatiale) de la mise à jour dynamique du chemin critique en cours d'ordonnancement ?
- [NON_COUVERTE] Comment cette fonction de priorité se compare-t-elle aux approches par programmation par contraintes (CP) et par apprentissage par renforcement (RL) ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels concrets (ex: compilation, robotique, HPC) où cette méthode surpasse les stratégies gloutonnes standard ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 2/2 ; code 1/5, hors sujet 0 ; lacunes 0/2 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T17:10:40.968129+00:00

> Couverture de la matiere : PARTIAL -- 8/64 fragments cites, 33/64 montres en entier au modele ; non cites : E1, E2, E3, E5, E6, E9, E10, E11, E12, E13, E14, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E44, E45, E46 ; tronques : E34 ; NON montres au modele : E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64
