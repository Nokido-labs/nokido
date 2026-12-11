## PATTERNS
- Génération automatique de tâches : l'agent explore son environnement et produit lui-même des tâches d'entraînement variées, au lieu d'un jeu de données construit à la main.
- Exploration guidée par l'expérience : un pool d'expériences résumées est réutilisé d'une tâche à l'autre pour orienter les exécutions suivantes.
- Attribution du crédit étape par étape : les trajectoires longues sont analysées pour mesurer la contribution causale de chaque étape intermédiaire.
- Architecture en services découplés (sandbox d'environnement, LLM, gestion d'expérience) reliés par un flux de données, avec un gestionnaire de contexte multi-tours.
- Ablation par mécanisme : chaque mécanisme ajouté au modèle de base est mesuré séparément, puis la combinaison complète.

## NOKIDO_EXISTING
- [UNKNOWN] Le budget de sortie de chaque rôle du débat anti-régression est déclaré par le rôle ; un protocole à balises doit financer la dernière balise, sinon le rejet fail-closed coupe la sortie (source: tools/forge_m2m_debate_antiregression.py:59) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=PARTIALLY_SUPPORTED)
- [OBSERVED] Le domaine offensif est filtré et ne remonte jamais à la réintégration (source: tools/forge_capability_consolidation.py:93) (code: C3 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] AgentEvolver repose sur trois mécanismes d'auto-évolution : génération autonome de tâches, réutilisation d'expérience résumée entre tâches, attribution causale des étapes intermédiaires (preuve: E3)
- [DECLARED] L'architecture est un flux de données orienté services qui intègre sandbox d'environnement, LLM et gestion d'expérience en services modulaires (preuve: E4)
- [DECLARED] Sur AppWorld en avg@8, le modèle 7B passe de 1.8 (Qwen2.5-7B) à 23.2 avec Questioning et à 32.4 avec la configuration complète (preuve: E5)
- [DECLARED] L'installation exige conda et le toolkit CUDA (preuve: E7)
- [DECLARED] La gestion d'expérience passe par ReMe, étape d'installation optionnelle (preuve: E9)
- [DECLARED] Le mécanisme d'attribution est implémenté par un Advantage Processor avec ADCA-GRPO pour l'attribution fine du crédit (preuve: E16)
## GAPS
- [UNKNOWN] Aucun pool d'expérience résumée réinjecté d'une exécution forge à la suivante (recherche: experience_pool; summarize_experience dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune génération autonome de tâches ou de cas de test synthétiques pour la boucle anti-régression (recherche: generate_synthetic_tasks; self_questioning dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune attribution du crédit étape par étape sur les trajectoires d'agent (recherche: credit_assignment; step_attribution dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Périmètre : réutilisation d'expérience seule, sans entraînement de poids (pas de CUDA ni d'entraînement RL).
- Matière : extraire les rejets fail-closed des exécutions forge passées et résumer chacun en une note courte (cause, correctif).
- Mécanisme : injecter les k=3 notes les plus proches, retrouvées par RAG, dans le prompt de l'exécution suivante.
- Comparaison A/B sur 20 exécutions identiques, avec et sans injection.
- Métriques : taux de rejet, tokens consommés, nombre de tours avant acceptation.
- Seuil d'adoption : au moins 20 % de rejets en moins, sans hausse de plus de 10 % des tokens.

## NR
- Le budget de tokens par rôle (`_tokens`) reste inchangé et la dernière balise reste financée.
- Le filtre `est_offensif` exclut toujours les notes d'expérience du domaine offensif.
- Les états à trois valeurs (`non_verifie`, `LENT`) ne sont jamais réduits à ok/ko par l'injection.
- Une note d'expérience absente ou illisible donne une exécution sans injection, jamais un échec.
- Les tests existants de `forge_m2m_debate_antiregression` passent sans modification.

## DECISION
valeur: EXPERIENCE
- Veille wj_038d576f25 (AgentEvolver) : seul le motif d'exploration guidée par l'expérience peut être transposé à Nokido sans GPU.
- La génération de tâches et l'attribution par ADCA-GRPO exigent un entraînement RL (conda, CUDA) : elles sont hors périmètre pour l'instant.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'autoréplication et de mutation du code mis en œuvre par AgentEvolver pour modifier son propre comportement ? (affirmations: 1)
- [PARTIELLE] Quelles sont les conditions d'exécution et de sandboxing requises pour garantir la sécurité et la stabilité du système lors des boucles d'évolution autonome ? (affirmations: 2)
- [NON_COUVERTE] Quelles sont les limites actuelles d'AgentEvolver en matière de dérive algorithmique, de régression fonctionnelle et de résistance aux boucles infinies ?
- [NON_COUVERTE] Quel est le coût en ressources de calcul (tokens, cycles CPU/GPU) et en temps d'inférence induit par l'évaluation continue des mutants générés ?
- [NON_COUVERTE] Comment AgentEvolver se compare-t-il aux architectures de agents auto-correctifs traditionnels (type Reflexion ou ADaPT) en termes de performance et d'autonomie ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels concrets (DevOps, RAG, sécurité) où le déploiement d'un agent self-evolving souverain et local-first apporte un retour sur investissement mesurable ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/5, hors sujet 3 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:57:25.970129+00:00

> Couverture de la matiere : COMPLETE -- 6/19 fragments cites, 19/19 montres en entier au modele ; non cites : E1, E2, E6, E8, E10, E11, E12, E13, E14, E15, E17, E18, E19
