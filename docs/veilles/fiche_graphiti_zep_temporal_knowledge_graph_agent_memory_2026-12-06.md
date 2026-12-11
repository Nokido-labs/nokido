## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- [DECLARED] Utilisation d'un graphe de connaissances bi-temporel pour la gestion dynamique de la mémoire des agents (preuve: E3)
- [DECLARED] Structuration de la mémoire en trois paliers : épisodes, entités sémantiques et communautés (preuve: E2)
- [DECLARED] Invalidation temporelle des relations contradictoires via l'analyse LLM des nouveaux faits (preuve: E5)
- [DECLARED] Indexation bidirectionnelle entre les entités sémantiques et les épisodes sources pour traçabilité (preuve: E3)
- [DECLARED] Reranking par distance dans le graphe et fréquence des mentions d'entités (preuve: E6)
## NOKIDO_EXISTING
- [OBSERVED] Classification des types de connaissances par Kind dans le concierge (source: app/forge_knowledge_concierge.py:36) (code: C1 @c99d88dda258)
- [OBSERVED] Définition des sources de connaissances avec labels et dimensions (source: app/forge_knowledge_concierge.py:49) (code: C2 @c99d88dda258)
- [OBSERVED] Normalisation L2 et composition TEM combinant contenu et structure (source: app/forge_tem_factorize.py:44) (code: C3 @c99d88dda258)
- [OBSERVED] Décodage de blobs d'embeddings JSON ou binaires (source: tools/forge_knowledge_pack.py:43) (code: C4 @c99d88dda258)

## EVIDENCE
- [DECLARED] Zep introduit un moteur de graphe de connaissances temporel nommé Graphiti pour la synthèse dynamique (preuve: E1)
- [DECLARED] Le graphe comprend trois niveaux hiérarchiques : sous-graphe d'épisodes, d'entités sémantiques et de communautés (preuve: E2)
- [DECLARED] Chaque message intègre un horodatage de référence pour l'extraction de dates relatives ou absolues (preuve: E3)
- [DECLARED] Le système gère quatre horodatages pour suivre la création, l'expiration et la validité temporelle des faits (preuve: E5)
- [DECLARED] Les contradictions temporelles entraînent l'invalidation des arêtes existantes par mise à jour de leur borne de fin (preuve: E5)
- [DECLARED] Le reranking exploite la distance nodale depuis un centroïde et la fréquence des mentions (preuve: E6)
## GAPS
- [UNKNOWN] absence de gestion bi-temporelle et d'invalidation automatique des arêtes (recherche: bi_temporal dans app/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] absence de sous-graphe hiérarchique à trois niveaux épisodes-entités-communautés (recherche: Graphiti dans app/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] absence de reranking basé sur la distance topologique dans le graphe de connaissances (recherche: node_distance dans app/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)

## MINIMAL_EXPERIMENT
- [UNKNOWN] Implémenter un prototype minimal d'invalidation temporelle des arêtes sur un ensemble de faits test (preuve: E5 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
## NR
- [UNKNOWN] Maintenir la stricte orthogonalité avec les mécanismes de stockage vectoriel actuels sans régression de latence (preuve: E1 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
## DECISION
valeur: NOUVEAU

> Veille : `wj_a4a6f8ec9b` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 0 non couvertes, 6 illisibles.

- [ILLISIBLE] Quel mécanisme sous-jacent permet à Graphiti (Zep) d'indexer et de maintenir la bi-temporalité des faits dans un graphe de connaissances ?
- [ILLISIBLE] Quelles sont les conditions de validité temporelle et d'éviction appliquées aux nœuds et aux arêtes lors de l'ingestion de nouvelles données ?
- [ILLISIBLE] Quelles sont les limites de scalabilité et de performance de Graphiti lors des requêtes de parcours temporel complexe à grande échelle ?
- [ILLISIBLE] Quels sont les coûts induits en termes de latence d'inférence et de calcul vectoriel pour la mise à jour dynamique du graphe par rapport à une mémoire RAG vectorielle classique ?
- [ILLISIBLE] Comment Graphiti se compare-t-il aux autres architectures de mémoire agentique (ex: MemGPT, Zep standard) en termes de fidélité factuelle et de fraîcheur contextuelle ?
- [ILLISIBLE] Quel est le cas d'usage applicatif optimal en production pour le déploiement d'un agent doté d'une mémoire bi-temporelle Graphiti ?

> Couverture de la matiere : 5/25 fragments cites, 7/25 montres en entier au modele ; non cites : E4, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E23, E24, E25, E26, E27 ; tronques : E8 ; NON montres au modele : E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E23, E24, E25, E26, E27
