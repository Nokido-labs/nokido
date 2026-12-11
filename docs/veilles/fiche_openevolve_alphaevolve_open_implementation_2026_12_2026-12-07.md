## PATTERNS
- Évolution de programmes par LLM : le LLM propose des mutations de code, un évaluateur fournit un score, et la boucle garde les meilleurs candidats.
- Qualité-diversité de type MAP-Elites : l'archive conserve des programmes variés, rangés selon des dimensions de caractéristiques, et pas seulement le meilleur score.
- Populations en îlots avec migration périodique, pour éviter une convergence prématurée.
- Rétroaction par artefacts : les erreurs et la sortie de l'évaluateur sont injectées dans le prompt de la génération suivante.
- Zone mutable bornée par des marqueurs dans le code, avec un ensemble de modèles pondérés derrière une API compatible OpenAI ou des CLI d'agents.
- Reproductibilité par graines sur tous les composants.

## NOKIDO_EXISTING
- [OBSERVED] Une sélection de tests impactés via testmon existe, ce qui donne un évaluateur rapide utilisable comme score de mutation (source: tools/ci_local.py:4539) (code: C1 @2c5c2364f1db)
- [UNKNOWN] Une sonde détecte la présence d'un module optionnel par import protégé (source: tools/ci_local.py:4531) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Un journal horodaté en append existe pour les phases d'un processus, réutilisable pour tracer des générations (source: tools/nokido_hub.py:39) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=PARTIALLY_SUPPORTED)
- [UNKNOWN] L'écriture de fin est idempotente : le premier verdict gagne (source: tools/nokido_hub.py:80) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)

## EVIDENCE
- [DECLARED] OpenEvolve est une implémentation open source d'AlphaEvolve qui mute des programmes par LLM et les fait évoluer avec MAP-Elites et des populations en îlots (preuve: E1)
- [DECLARED] Les îlots sont des populations séparées avec migration périodique, destinées à prévenir la convergence prématurée (preuve: E8)
- [DECLARED] Les erreurs et la sortie de l'évaluateur alimentent le prompt de la génération suivante (preuve: E8)
- [DECLARED] Le code à faire évoluer est délimité par les commentaires EVOLVE-BLOCK-START et EVOLVE-BLOCK-END (preuve: E8)
- [DECLARED] Les ensembles de LLM combinent des modèles pondérés, issus de toute API compatible OpenAI ou des CLI Claude Code, GitHub Copilot et Codex (preuve: E8)
- [DECLARED] Une exécution prend un programme initial, un évaluateur et un fichier de configuration, et le fournisseur se change via api_base dans config.yaml (preuve: E7)
## GAPS
- [UNKNOWN] Archive qualité-diversité indexée par dimensions de caractéristiques (recherche: map_elites; feature_dimensions dans app/,tools/) -- lacune non jugee (DESACCORD : jury en desaccord : claude-sonnet-5-5=CONTRADICTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=PARTIALLY_SUPPORTED)
- [UNKNOWN] Populations en îlots avec migration périodique (recherche: island_migration; migration_interval dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Réinjection des artefacts d'évaluation dans le prompt de mutation suivant (recherche: evaluator_artifacts; artifact_feedback dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)
- [UNKNOWN] Marquage de zone mutable dans le code source (recherche: EVOLVE-BLOCK-START; evolve_block dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=SUPPORTED)

## MINIMAL_EXPERIMENT
- Installer openevolve dans un venv isolé, en dehors des dépôts suivis par git.
- Cible : une fonction pure de Nokido, copiée dans un `initial_program.py` avec ses marqueurs EVOLVE-BLOCK.
- Évaluateur : les tests unitaires de cette fonction donnent le taux de réussite, et le temps d'exécution sert de score secondaire.
- `api_base` pointé vers un LLM local, en local-first, avec 50 itérations et une graine fixe.
- Mesure : comparer le meilleur score atteint et le coût total à la boucle d'évolution dirigée existante, à budget égal.

## NR
- Une seconde exécution avec la même graine et la même config produit le même meilleur programme, ce qui valide la reproductibilité déclarée.
- Le programme évolué passe l'intégralité de la suite d'origine, pas seulement la sélection testmon.
- Aucun fichier du dépôt n'est modifié hors du venv et du dossier d'expérience.
- Aucun appel ne part vers une API distante quand `api_base` pointe vers le LLM local.

## DECISION
valeur: EXPERIENCE
- Veille wj_a3d98346e9 : MAP-Elites, les îlots et la rétroaction par artefacts sont des mécanismes absents du contexte observé. Le banc minimal ci-dessus doit les évaluer avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme algorithmique exact de l'implémentation open-source d'AlphaEvolve par OpenEvolve ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour exécuter localement cette architecture ?
- [NON_COUVERTE] Quelles sont les limites actuelles en termes de passage à l'échelle et de complexité des tâches traitées ?
- [NON_COUVERTE] Quel est le coût estimé en tokens, en calcul et en ressources énergétiques par cycle d'évolution ?
- [NON_COUVERTE] Comment cette implémentation se compare-t-elle aux autres moteurs de recherche guidée par LLM et aux approches traditionnelles ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels concrets et les applications directes en DevOps et sécurité ?

> Manifeste : modele claude-opus-5-5 ; code @2c5c2364f1db ; preuves 6/6 ; code 1/4, hors sujet 0 ; lacunes 0/4 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T17:18:39.927271+00:00

> Couverture de la matiere : COMPLETE -- 3/11 fragments cites, 11/11 montres en entier au modele ; non cites : E2, E3, E4, E5, E6, E9, E10, E11
