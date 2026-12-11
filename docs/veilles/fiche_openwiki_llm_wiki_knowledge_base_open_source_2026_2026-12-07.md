## PATTERNS
- Ingestion atomique : l'empreinte d'un document n'est enregistrée qu'une fois la conversion, l'indexation et la compilation toutes réussies. En cas d'échec partiel, rien n'est enregistré et le document sera retraité.
- Deux couches distinctes : les sources brutes converties restent stables et ne bougent pas, et les pages générées vivent dans une couche séparée, réorganisable.
- Recherche à deux vitesses : une recherche rapide sur les pages Markdown courtes, et un index arborescent réservé aux documents longs, déclenché au-delà d'un seuil de pages configurable.
- Périmètre de recherche restreint par défaut : les répertoires bruts, d'état et de sources sont exclus pour que les réponses s'appuient sur le contenu curé.
- Cycle Ingest / Query / Lint : la base de connaissances est retravaillée à chaque ingestion, chaque réponse cite ses pages, et un lint vérifie régulièrement l'état de la base.
- Exécution locale possible : modèle local via Ollama (un réglage par usage) et stockage en Markdown accompagné de métadonnées SQLite.

## NOKIDO_EXISTING
- [OBSERVED] La base RAG d'autorité est résolue par forge_db_path, avec un repli sur RAG/embeddings.db (source: tools/forge_knowledge_pack_export.py:81) (code: C1 @7afd49c0ab06)
- [OBSERVED] Les sources RAG sont adressées soit par chemin exact, soit par fragment `rel#chunk<N>`, avec une borne de requête calculée (source: tools/forge_post_commit.py:269) (code: C2 @7afd49c0ab06)
- [UNKNOWN] Les embeddings sont stockés en blobs puis décodés à la lecture (source: app/forge_rag_engine.py:78) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] L'alignement du wiki confronte les scripts déclarés au code (source: tools/forge_wiki_align.py:57) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Les modules sans en-tête machine sont détectés pour le wiki (source: tools/forge_wiki_modules.py:72) (code: C6 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)

## EVIDENCE
- [DECLARED] OpenWiki n'enregistre l'empreinte d'un document qu'après la réussite de la conversion, de l'indexation et de la compilation par LLM (preuve: E19)
- [DECLARED] OpenWiki confie les PDF de 30 pages ou plus à PageIndex et conserve la traçabilité du texte intégral page par page (preuve: E2, E3, E5, E17)
- [DECLARED] Le seuil pageindex_threshold vaut 30 par défaut dans .openwiki/config.yaml (preuve: E17)
- [DECLARED] OpenWiki range le contenu source converti et stable dans wiki/sources/ et les pages de catégorie dans wiki/categories/ (preuve: E11, E15, E16)
- [DECLARED] llm-wiki applique Ingest comme une passe de refactorisation, Query avec citation des pages et Lint comme contrôle de santé (preuve: E38)
- [DECLARED] KnowWeave déduplique après l'étape Extract, dans une ingestion en six étapes (preuve: E86)
## GAPS
- [UNKNOWN] Aucun registre d'empreintes de sources validé seulement après une ingestion complète, de la conversion à l'index (recherche: register_doc_hash; ingest_commit; source_hash_registry dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune indexation arborescente des documents longs au-delà d'un seuil de pages (recherche: pageindex; pageindex_threshold; tree_index dans app/,tools/) (2 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @7afd49c0ab06 : 2729 fichier(s), motifs pageindex; pageindex_threshold; tree_index)
- [UNKNOWN] Aucun lint de santé du corpus RAG : orphelins, fragments sans source, doublons (recherche: rag_lint; lint_corpus; orphan_chunks dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter dans l'ingestion RAG une table `source_hash(rel, sha, ts)` qui n'est écrite qu'après la réussite de l'insertion de tous les fragments `rel#chunk<N>` dans la base renvoyée par `base_rag()`.
- Injecter une erreur au milieu de l'insertion des fragments, puis vérifier que l'empreinte est absente et que l'ingestion suivante retraite le document.
- Mesure : nombre de fragments orphelins après l'injection d'erreurs, avant et après le correctif. La cible est 0.
- Périmètre : une copie temporaire d'embeddings.db, sans toucher la base d'autorité.

## NR
- Test : une ingestion interrompue ne laisse aucune ligne `source_hash` pour la source concernée.
- Test : une ingestion complète écrit exactement une empreinte, et une seconde ingestion d'un contenu identique est ignorée.
- Test : `_params_source` garde le même comportement (chemin exact et bornes `#chunk`).
- Test : `base_rag()` revient toujours sur RAG/embeddings.db quand forge_db_path est indisponible.

## DECISION
valeur: EXPERIENCE
- Veille wj_89c38146c0 (brouillon sha 75b49996473d) : le motif à tester d'abord est l'enregistrement de l'empreinte après une ingestion complète, avec le lint de santé du corpus en second.
- L'indexation arborescente des documents longs (PageIndex) passe après : le coût et le bénéfice sont inconnus tant que le volume de PDF longs dans le corpus Nokido n'est pas mesuré.
- Le reste n'est pas retenu pour Nokido : interfaces Obsidian/Next.js, RBAC KnowWeave, PostgreSQL/pgvector et LiteLLM.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme d'indexation et de mise à jour sémantique en temps réel des bases de connaissances LLM open-source en 2026 ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour exécuter un wiki LLM souverain en local-first ?
- [NON_COUVERTE] Quelles sont les limites actuelles des modèles open-source en termes de hallucination et de dérive contextuelle sur de grands volumes documentaires ?
- [NON_COUVERTE] Quels sont les coûts de calcul, de stockage et de maintenance par million de tokens pour une telle infrastructure ?
- [NON_COUVERTE] Comment les solutions open-source se comparent-elles aux wikis propriétaires hébergés dans le cloud (sécurité, latence, souveraineté) ?
- [NON_COUVERTE] Quels cas d'usage industriels concrets tirent profit d'une base de connaissances wiki gérée par LLM local ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 2/6, hors sujet 1 ; lacunes 1/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:57:07.020140+00:00

> Couverture de la matiere : PARTIAL -- 10/137 fragments cites, 78/137 montres en entier au modele ; non cites : E1, E4, E6, E7, E8, E9, E10, E12, E13, E14, E18, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49 ; tronques : E79 ; NON montres au modele : E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95, E96, E97, E98, E99, E100, E101, E102, E103, E104, E105, E106, E107, E108, E109, E110, E111, E112, E113, E114, E115, E116, E117, E118, E119
