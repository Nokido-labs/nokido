## PATTERNS
- Chaque fait (arête entité → relation → entité) porte une fenêtre de validité bi-temporelle. Un fait contredit est invalidé, jamais supprimé, ce qui permet d'interroger l'état présent ou un état passé.
- Chaque entité ou fait dérivé reste relié aux épisodes bruts qui l'ont produit.
- Le graphe s'enrichit au fil de l'ingestion, sans tout recalculer en lot.
- La recherche combine embeddings, BM25 et parcours de graphe, puis reclasse les résultats par distance dans le graphe.
- L'ontologie peut être fixée à l'avance (modèles Pydantic) ou émerger des données.
- Le moteur peut tourner entièrement en local : LLM via un endpoint compatible OpenAI (Ollama) et base de graphe embarquée, à condition de couper la télémétrie.

## NOKIDO_EXISTING
- [OBSERVED] Le concierge de connaissance classe les requêtes par nature : relation (« lié à / appelé par »), historique (« qui a fait quoi quand »), dérive. Aucune de ces catégories n'exprime la validité d'un fait dans le temps (source: app/forge_knowledge_concierge.py:36) (code: C1 @7afd49c0ab06)
- [OBSERVED] Chaque source de connaissance est décrite par un libellé, un contenu, une dimension vectorielle et une primitive d'accès, sans champ temporel (source: app/forge_knowledge_concierge.py:49) (code: C2 @7afd49c0ab06)
- [UNKNOWN] La route de proprioception expose le graphe d'imports et d'appels issu de l'index AST, et la réponse nomme sa source (source: app/web_hub/wired_routes.py:490) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] La vue graphe de l'essaim relie les agents aux tâches de tasks.db. Si cette base est illisible, elle l'indique dans la page au lieu de répondre en 5xx (source: app/web_hub/wired_routes.py:434) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Graphiti attribue à chaque fait une fenêtre de validité ; quand l'information change, l'ancien fait est invalidé plutôt que supprimé, et l'on peut interroger ce qui était vrai à n'importe quel moment (preuve: E6)
- [DECLARED] Chaque fait dérivé remonte jusqu'aux épisodes, c'est-à-dire aux données brutes ingérées (preuve: E2)
- [DECLARED] La recherche hybride combine embeddings sémantiques, mots-clés BM25 et parcours de graphe, sans dépendre d'un résumé produit par un LLM (preuve: E6)
- [DECLARED] Comparé à GraphRAG, Graphiti revendique un suivi bi-temporel explicite avec invalidation automatique des faits contredits (preuve: E7)
- [DECLARED] Les serveurs locaux comme Ollama peuvent servir le LLM via OpenAIGenericClient sur un endpoint compatible OpenAI (preuve: E55)
- [DECLARED] La télémétrie est active par défaut et se désactive avec GRAPHITI_TELEMETRY_ENABLED=false (preuve: E70)
## GAPS
- [UNKNOWN] Fenêtre de validité bi-temporelle sur les faits du graphe de connaissance (recherche: valid_at; invalid_at; expired_at dans app/,tools/) -- lacune contredite (PARTIALLY_SUPPORTED : jury unanime : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Invalidation automatique d'un fait contredit par un fait plus récent (recherche: invalidate_edges; resolve_edge_contradictions dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Lien de provenance entre un fait et l'épisode source qui l'a produit (recherche: EpisodicNode; episode_uuid dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Requête de l'état des connaissances à une date donnée (recherche: as_of; point_in_time dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)

## MINIMAL_EXPERIMENT
- Dans un bac à sable isolé, installer graphiti-core[falkordblite] avec GRAPHITI_TELEMETRY_ENABLED=false et un LLM local servi par Ollama. Point non vérifié : la version de Python de Nokido, alors que l'option embarquée exige Python 3.12+.
- Ingérer 20 épisodes tirés d'un historique Nokido existant, dont au moins 3 paires de faits qui se contredisent.
- Mesurer : taux de faits contredits effectivement invalidés, exactitude des requêtes « vrai à la date T » sur les 3 paires, latence de recherche, taux d'échec d'extraction JSON du modèle local.
- Seuil de passage : 3 paires sur 3 invalidées correctement, et taux d'échec d'extraction mesuré et publié. Sinon, conclure à l'échec du modèle local.
- Alternative sans dépendance externe : ajouter des colonnes valid_at/invalid_at sur une copie du stock de faits, puis comparer les deux approches.

## NR
- La CI de référence complète reste certifiante : aucune sélection testmon hors du mode `--impacte` (tools/ci_local.py:4539).
- test_ui_pages_rendent doit continuer à passer sans tasks.db (cas cité dans app/web_hub/wired_routes.py:434).
- Le contrat de graph_proprio reste inchangé : clé `source` présente, `?source=graph` conservé.
- Aucun appel réseau sortant ajouté au vivant : télémétrie coupée, LLM local uniquement.
- La catégorie existante Kind.HISTORY n'est pas redéfinie ; tout ajout temporel passe par un champ distinct.

## DECISION
valeur: EXPERIENCE
- Source : veille wj_b72307a29b (getzep/graphiti).
- Motif : le contexte fourni ne montre dans Nokido ni validité temporelle des faits, ni invalidation sur contradiction, ni provenance vers l'épisode source ; c'est un manque réel. L'expérience ci-dessus doit d'abord prouver que ce modèle tient en local.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel mécanisme sous-jacent permet à Graphiti de gérer la bi-temporalité dans un knowledge graph pour agents ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions d'intégrité et de mise à jour requises pour synchroniser les dimensions temporelles des entités et des relations ?
- [NON_COUVERTE] Quelles sont les limites de scalabilité et de performance de Graphiti lors de requêtes temporelles complexes à grande échelle ?
- [NON_COUVERTE] Quels sont les coûts de calcul, de stockage et d'inférence induits par l'architecture bi-temporelle de Graphiti ?
- [PARTIELLE] Comment Graphiti se compare-t-il aux approches RAG traditionnelles et aux graphes de connaissances statiques en termes de latence et de pertinence ? (affirmations: 3, 4)
- [PARTIELLE] Quels cas d'usage opérationnels en environnement souverain ou local-first bénéficient directement de l'intégration de Graphiti ? (affirmations: 5, 6)

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 2/5, hors sujet 1 ; lacunes 0/4 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T01:03:56.787487+00:00

> Couverture de la matiere : COMPLETE -- 5/76 fragments cites, 76/76 montres en entier au modele ; non cites : E1, E3, E4, E5, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43
