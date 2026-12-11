## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- Stratégie d'apprentissage avec taux d'apprentissage initial croissant, puis décroissant.
- Utilisation de pipeline et expert parallélisme pour améliorer l'efficacité de l'entraînement.
- Optimisation des communications et des algorithmes de routage pour réduire les surcharges.
- Extension de la longueur du contexte via YaRN pour améliorer les performances.
- Évaluations sur des benchmarks standard pour comparer les performances.

## NOKIDO_EXISTING
- [OBSERVED] `tools/forge_moelle_llm.py:32` : `_racine_donnees` définit la racine des données en essayant d'importer `nokido_agent.app.forge_db_path.racine_donnees` ou en utilisant la racine du code comme repli. (code: C1 @150bbbf3df2d)
- [OBSERVED] `tools/forge_moelle_llm.py:71` : `requete_fts` construit une requête FTS en quotant les mots et en ajoutant des sources en phrases. (code: C2 @150bbbf3df2d)
- [OBSERVED] `app/forge_tool_efficiency.py:60` : `metrics_token_usage` calcule des statistiques sur l'utilisation des tokens pour différents fournisseurs et modèles. (code: C3 @150bbbf3df2d)
- [OBSERVED] `app/forge_tool_efficiency.py:50` : `_conn` établit une connexion à la base de données. (code: C4 @150bbbf3df2d)
- [OBSERVED] `tools/forge_broker_deepseek.py:18` : `DeepSeekBroker` est une classe de broker pour l'agent DeepSeek. (code: C5 @150bbbf3df2d)
- [OBSERVED] `tools/forge_self_patcher.py:94` : `_dire_identite` enregistre l'identité du patcher dans le journal. (code: C6 @150bbbf3df2d)
- [OBSERVED] `tools/forge_cli_route.py:133` : `_save` enregistre un état dans un fichier JSON. (code: C7 @150bbbf3df2d)

## EVIDENCE
- [DECLARED] Stratégie d'apprentissage avec taux d'apprentissage croissant puis décroissant (preuve: E1)
- [DECLARED] Utilisation de pipeline et expert parallélisme pour l'entraînement (preuve: E1)
- [DECLARED] Optimisation des communications et algorithmes de routage (preuve: E1)
- [DECLARED] Extension de la longueur du contexte via YaRN (preuve: E2)
- [DECLARED] Évaluations sur des benchmarks standard (preuve: E3,E5,E6)
- [DECLARED] Amélioration des performances en mathématiques et en code grâce à l'inclusion de données SFT (preuve: E5)
- [DECLARED] Comparaison avec d'autres modèles sur des benchmarks (preuve: E3,E5,E6)
## GAPS
- [UNKNOWN] Absence de détails sur la mise en œuvre précise de la stratégie d'apprentissage. -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Manque d'informations sur les performances et les comparaisons avec d'autres modèles sur des benchmarks spécifiques. -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Pas de détails sur l'optimisation des communications et des algorithmes de routage. -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Absence d'informations sur les résultats d'évaluation détaillés pour les benchmarks mathématiques et de code. -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Implémenter une stratégie d'apprentissage similaire avec un taux d'apprentissage initial croissant puis décroissant.
- Explorer l'utilisation de pipeline et expert parallélisme pour améliorer l'efficacité de l'entraînement.
- Optimiser les communications et les algorithmes de routage pour réduire les surcharges.
- Étudier l'extension de la longueur du contexte via YaRN pour améliorer les performances.
- Effectuer des évaluations sur des benchmarks standard pour comparer les performances.

## NR
wj_fed729a10b

## DECISION
valeur: NOUVEAU

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 3 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les principaux changements architecturaux apportés à DeepSeek MoE pour améliorer l'efficacité des jeton en 2025 et au-delà ? (affirmations: 3, 4)
- [NON_COUVERTE] Quelles conditions doivent être remplies pour que ces mises à jour soient efficaces et quels sont les facteurs limitants ?
- [NON_COUVERTE] Comment ces mises à jour affectent-elles le coût global du modèle DeepSeek MoE ?
- [PARTIELLE] Quelles sont les comparaisons avec d'autres architectures similaires en termes d'efficacité des jetons ? (affirmations: 5, 7)
- [NON_COUVERTE] Quelles applications spécifiques peuvent tirer parti de ces mises à jour architecturales ?
- [NON_COUVERTE] Y a-t-il des cas d'utilisation où ces mises à jour pourraient ne pas être optimales ?
- [NON_COUVERTE] Quelles sont les limites techniques ou les défis à surmonter pour implémenter ces mises à jour ?
- [PARTIELLE] Comment ces mises à jour influencent-elles la capacité du modèle à gérer des tâches complexes ? (affirmations: 4, 6)

