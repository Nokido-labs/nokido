# Veille 9 dépôts : gains potentiels pour Nokido (22/11/2026)

Consigne : `gains_9_depots_agents_cognitifs_20261122.md`. Annexe contre-vérifiée : `sandbox/consignes/gains_9_depots_annexe_analyse_externe_20261122.md`.

## Méthode et limites

- **Corpus.** Les dépôts ont été lus dans `rag_chunks`, par requête SQL bornée sur la plage `source` (`github:<owner>/<repo>/…`) et `LIMIT`. Il n'y a eu ni RAGEngine, ni `%NOKIDO_DATA%\embeddings.db`, ni lecture de la base entière. Aucun paquet n'a été installé et aucun code des dépôts n'a été exécuté.
- **Couverture du corpus.**
  - **ruflo** : il ne contient pas seulement `docs/`. On y trouve aussi `plugins/*` (README, hooks, quelques `src`) et des README `v3/@claude-flow/*`. Le cœur `v3/@claude-flow/*/src` n'a **pas** été lu. Toute affirmation qui porte sur ce code est marquée « code non lu ».
  - **generative_agents** : seul `reverie/` et la fiche-dépôt sont ingérés.
  - **Fichiers LICENSE** : aucun n'est ingéré. Les licences viennent des badges, de `plugin.json`, de `setup.cfg` ou de `CONTRIBUTING.md`, cités au cas par cas.
- **Existant Nokido.**
  - Il a été localisé par `introspect` (domaines PPR, RAG, passerelle LLM, voix, manifeste d'index, A/B), puis par grep sur `app/` et `tools/` du worktree, et par lecture des lignes citées.
  - « Absent » veut dire absent après `introspect` et grep. `introspect` déclare lui-même ne pas avoir consulté `rag_fts` (veille, leçons, conversations). Un absent ici reste donc un UNKNOWN côté leçons.
- **Rectification du « plan conseillé » joint à l'assignation.**
  - `app/forge_graph_ppr.py:42` n'existe pas. Le moteur est `app/forge_graph_ppr.py:25` (`ppr_multi`).
  - `app/forge_rag_engine.py:87` tombe dans `_decode_embedding_blob`, pas dans les vecteurs de recherche. La fusion est à `app/forge_rag_engine.py:2171`.
  - Ces repères ne sont pas repris.
- **Légende des verdicts.**
  - **INTÉGRER** : reprendre le mécanisme tel quel, réécrit dans Nokido.
  - **S'INSPIRER** : reprendre l'idée sous une autre forme.
  - **À MESURER** : un banc doit trancher.
  - **SANS OBJET** : pas pour Nokido aujourd'hui.
- **Légende des coûts.** S ≤ 1 jour, M ≤ 1 semaine, L au-delà.

---

## 1. HippoRAG (OSU-NLP-Group). Licence MIT, déclarée dans `plugins/hipporag/.claude-plugin/plugin.json`.

### 1.1 PPR ensemencé par les faits (récupération multi-sauts)
- **(a) Ce que fait le dépôt.** Source : `github:OSU-NLP-Group/HippoRAG/src/hipporag/HippoRAG.py`, fonctions `graph_search_with_fact_entities` et `run_ppr`.
  - Les nœuds-phrases (sujet et objet des faits retenus) reçoivent le score du fait, divisé par le nombre de passages de l'entité. Seuls les `linking_top_k` premiers (5) sont gardés.
  - Les nœuds-passages reçoivent le score dense min-max × `passage_node_weight = 0.05`.
  - Le PPR est calculé par igraph, en graphe non orienté pondéré, avec `damping = 0.5`.
  - Si la somme des graines est ≤ 0, une `StateConsistencyError` est levée.
- **(b) Existant Nokido.**
  - Moteur PPR canonique multi-graines et pondéré, avec invariant de masse : `app/forge_graph_ppr.py:25`.
  - PPR sur le voisinage des graines dans `rag_graph_edges` (arêtes CO_SOURCE, CO_DOMAIN, SEMANTIC) : `app/forge_graph_rag.py:265`.
  - Traversée par sauts : `app/forge_graph_rag.py:308`.
  - Autres PPR : `app/forge_graph_linker.py:346`, `app/forge_graph_universal.py:325`.
  - Ce qui manque : des **nœuds-entités** (faits OpenIE) et un ensemencement par les scores de la fusion RRF (`app/forge_rag_engine.py:2171`).
- **(c) Gain attendu.** Meilleur rappel@5 sur des questions multi-sauts, du type « quel module appelle X qui écrit Y ». Le README de HippoRAG revendique un gain en « associativity » et en « sense-making ». C'est une revendication du dépôt, **non mesurée sur Nokido**.
- **(d) Obstacle.**
  - L'indexation OpenIE suppose 1 appel LLM par passage. Sur 12 M de chunks, c'est hors budget.
  - Ensemencer sans OpenIE ne coûte rien de plus.
- **(e) Coût.** M pour l'ensemencement seul, L pour ajouter la couche OpenIE.
- **(f) Verdict.** **À MESURER**, d'abord sans OpenIE.

### 1.2 Arêtes de synonymie
- **(a) Ce que fait le dépôt.** `synonymy_edge_sim_threshold = 0.8`, kNN cosinus (`synonymy_edge_topk`), algorithme `cosine_knn_v1` consigné dans le manifeste. Source : `github:OSU-NLP-Group/HippoRAG/src/hipporag/utils/config_utils.py`.
- **(b) Existant Nokido.** Les arêtes SEMANTIC « cosine > threshold » (`app/forge_graph_rag.py:11`) portent déjà ce contrat, mais entre chunks et non entre entités.
- **(c) Gain attendu.** Marginal sans nœuds-entités.
- **(d) Obstacle.** Il faut d'abord la couche entités (voir 1.1).
- **(e) Coût.** S.
- **(f) Verdict.** **SANS OBJET** tant que 1.1 n'est pas tranché.

### 1.3 Manifeste d'identité de l'index (fail-closed)
- **(a) Ce que fait le dépôt.**
  - Le README de `github:OSU-NLP-Group/HippoRAG/README.md` (v2.0.0a5) dit : « binds persisted vectors and OpenIE state to the endpoint, deployment, model, normalization… rejected rather than mixed silently ».
  - Le code correspondant est `_validate_or_create_index_manifest` avec `utils/state_utils.py`, `schema_version` 4.
- **(b) Existant Nokido.** **Absent** après introspect et grep.
  - La dimension est codée en dur : `dim = 1024` dans `app/forge_vector_index.py:56`.
  - Le modèle n'est déclaré qu'en prose : « 1024d-bge-m3 » dans `app/forge_knowledge_concierge.py:59`.
  - Aucun contrôle ne refuse un vecteur produit par un autre modèle ou une autre normalisation.
- **(c) Gain attendu.** Robustesse : aucun mélange silencieux de vecteurs, alors que le drain d'embeddings est réputé bloqué (mémoire de reprise du 19/11) et que les backends d'embedding sont multiples.
- **(d) Obstacle.** Il faut dater les vecteurs déjà présents, qui n'ont pas d'identité. Ils sont à marquer `UNKNOWN`, sans les présumer bons.
- **(e) Coût.** S.
- **(f) Verdict.** **INTÉGRER** l'idée, réécrite dans Nokido.

### 1.4 Comptabilité fail-closed : pas de cache sans `usage`
- **(a) Ce que fait le dépôt.** README : « fails closed instead of caching a response whose token cost cannot be accounted for ». Test : `tests/test_bedrock_llm.py`.
- **(b) Existant Nokido.** `app/forge_agent_proxy.py:481` lit `cached_tokens`, et `app/forge_agent_proxy.py:545` marque `ESTIMATED` quand l'usage manque. Le coût inconnu est donc **dit**, mais il n'est pas **refusé**.
- **(c) Gain attendu.** Plus aucune ligne `token_usage` estimée qui passe pour une mesure dans les quotas.
- **(d) Obstacle.** Certains fournisseurs ne rendent jamais `usage`. Il faut une liste blanche nommée.
- **(e) Coût.** S.
- **(f) Verdict.** **S'INSPIRER**.

---

## 2. pymdp (infer-actively). Licence MIT (`setup.cfg`), v1.0.5 (`.release-please-manifest.json`), orientée JAX.

### 2.1 Énergie libre attendue correcte (risque + ambiguïté)
- **(a) Ce que fait le dépôt.**
  - `github:infer-actively/pymdp/pymdp/agent.py` : `infer_states` rend `info["vfe"]`, et `infer_policies` rend `q_pi` et `neg_efe`.
  - Le README parle de « maximize "epistemic value" (i.e. curiosity) ».
- **(b) Existant Nokido, déjà fourni.**
  - **Un wrapper pymdp existe déjà** : `app/forge_active_inference_agent.py:3` (« Wrap pymdp »).
  - Ses matrices A et B sont **aléatoires** (`random_A_array` et `random_B_array`, `app/forge_active_inference_agent.py:101-117`). Le fichier le reconnaît lui-même : « pour vrai deployment, A doit être appris ».
  - La version maison `expected_free_energy` (`app/forge_active_inference.py:426`) vaut `-log p_success + complexité - 0,1·variance`. Le terme épistémique est calculé à part (`epistemic_value`, `:301`) et n'entre pas dans l'EFE.
  - Le PUCT d'attribution est dans `tools/forge_roadmap_keeper.py:1731`, avec `Q` égal à la force mesurée (`:1083`) et une décision d'intégrateur consignée en retour (`tools/forge_merge_gate.py:274`).
- **(c) Gain attendu.** Un seul critère pour l'arbitrage exploration/exploitation : remplacer le bonus `c·√N/(1+n)` du PUCT par la valeur épistémique, c'est-à-dire l'ambiguïté du modèle de chaque répondeur. Mesure : regret cumulé sur les attributions rejouées.
- **(d) Obstacle.**
  - JAX et equinox sont lourds. L'installation est **interdite** ici, et la présence réelle de pymdp n'est pas vérifiée : l'import est gardé par `try` (`_PYMDP_OK`).
  - La formule s'écrit en numpy sans dépendance.
- **(e) Coût.** S pour la formule, M pour l'agent pymdp réel.
- **(f) Verdict.** **S'INSPIRER** pour la formule. **À MESURER** pour l'agent.

### 2.2 Apprentissage de A et B par comptes de Dirichlet
- **(a) Ce que fait le dépôt.** `pymdp/learning.py` : `update_obs_likelihood_dirichlet` et `update_state_transition_dirichlet_f`.
- **(b) Existant Nokido.**
  - Les priors sont appris par moments de type Welford : `app/forge_active_inference.py:328` (`observe`), table `active_inference_priors`, environ 850 lignes en borne de rowid.
  - Le wrapper pymdp n'en profite pas.
- **(c) Gain attendu.** L'agent pymdp passerait de démo à modèle nourri par la production.
- **(d) Obstacle.** Il faut d'abord définir l'espace d'états discret. La proposition P2 de l'annexe (RAM, latence, quota) est une piste **non sourcée** : le dépôt n'en dit rien.
- **(e) Coût.** M.
- **(f) Verdict.** **À MESURER**.

### 2.3 Horizon de politique
- **(a) Ce que fait le dépôt.** `pymdp/control.py` construit une table combinatoire de politiques. La sophisticated inference exige `policy_len = 1` (`planning/si.py`), et le MCTS est borné à `max_depth = 6` (`planning/mcts.py`).
- **(b) Existant Nokido.** Le PUCT Nokido travaille à un pas (attribution gloutonne, `tools/forge_roadmap_keeper.py:1733`).
- **(c) Gain attendu.** Aucun tant qu'on reste à un pas.
- **(d) Obstacle.** Néant.
- **(e) Coût.** —
- **(f) Verdict.** **SANS OBJET**. Rester à un pas.

---

## 3. generative_agents (joonspk-research). Licence ILLISIBLE dans le corpus.

### 3.1 Score de rappel : récence, importance, pertinence
- **(a) Ce que fait le dépôt.** Sources : `reverie/backend_server/persona/cognitive_modules/retrieve.py` et `memory_structures/scratch.py`.
  - Récence = `0.99 ** rang`, une décroissance par **rang** et non par temps.
  - Les trois composantes sont normalisées min-max.
  - Poids `gw = [0.5, 3, 2]` pour (récence, **pertinence**, importance).
- **(b) Existant Nokido.**
  - Récence en temps réel `exp(-λ·Δt)` avec un plancher de 0,1 : `app/forge_rag_engine.py:2245-2250`.
  - Boost `quality_score` : `:2259`.
  - Pertinence par RRF : `:2171`.
  - **Absent** : une importance notée **à l'écriture** (« poignancy »). Les leçons écrites par `anchor_solution` (`app/forge_self_correction.py:583`) n'en portent pas.
- **(c) Gain attendu.** Les leçons graves (perte de données, faux vert) remonteraient avant les leçons triviales à pertinence égale. Mesure : rang moyen des leçons « critiques » sur un banc de requêtes.
- **(d) Obstacle.**
  - Un appel LLM par écriture : il faut le remplacer par une note **déclarée** par l'appelant (gravité), sans LLM.
  - Piège relevé dans le dépôt : le tri par `last_accessed` croissant peut donner la récence maximale au plus ancien. C'est à éviter, pas à copier.
- **(e) Coût.** S.
- **(f) Verdict.** **S'INSPIRER**.

### 3.2 Réflexion déclenchée par l'importance cumulée
- **(a) Ce que fait le dépôt.**
  - `importance_trigger_curr` part de 150 et diminue de la poignancy de chaque événement ; la réflexion se déclenche à ≤ 0, puis le compteur repart à 150.
  - Les points focaux portent sur les N derniers nœuds, puis `generate_insights_and_evidence(n=5)`.
  - Sources : `perceive.py`, `reflect.py`.
- **(b) Existant Nokido.**
  - La consolidation est cadencée par l'**horloge** : `app/forge_circadian.py:17` (NREM-1 à 22 h, NREM-3 à 2 h).
  - La dette épistémique est traitée « pendant le sommeil » (`docs/CLAUDE_EPISTEMIC_DRIVE.md`).
- **(c) Gain attendu.** Une consolidation déclenchée par la charge réelle, par exemple une rafale d'incidents, et non par l'heure. Moins de nuits à vide.
- **(d) Obstacle.** Il faut arbitrer avec le budget métabolique (endocrinien) déjà en place.
- **(e) Coût.** M.
- **(f) Verdict.** **S'INSPIRER**.

### 3.3 Fork de simulation
- **(a) Ce que fait le dépôt.** `ReverieServer(fork_sim_code, sim_code)` duplique un dossier (`reverie.py`). `compress_sim_storage.py` ne fait que compresser pour des démos de rejeu.
- **(b) Existant Nokido.** —
- **(c) Gain attendu.** Aucun.
- **(d) Obstacle.** —
- **(e) Coût.** —
- **(f) Verdict.** **SANS OBJET**.

---

## 4. HiAgent (HiAgent2024). Python 3.8.18, bâti sur AgentBoard. Licence ILLISIBLE.

### 4.1 Mémoire de travail par sous-but
- **(a) Ce que fait le dépôt.** Source : `github:HiAgent2024/HiAgent/agentboard/agents/ours_agent.py`.
  - Le format imposé est « Subgoal: … / Action: … ».
  - `TrajectorySummarizer.generate_summary([trajectory], [subgoal])` remplace les paires action-observation d'un sous-but terminé par un résumé LLM.
  - L'action `retrieve(subgoal_id)` restaure la trace détaillée.
  - Nuance : le résumé est **recalculé à chaque construction du prompt**, pas figé à la clôture.
- **(b) Existant Nokido.**
  - Compaction au transfert, par **seuil de caractères** : 24 000 caractères, les 2 derniers tours gardés intacts (`app/forge_handoff.py:685`).
  - Sous-buts GOAP disponibles : `app/forge_goap.py:113` (`SubGoal`), exécutés par `_execute_subgoal` (`:677`).
  - **Absent** : une compaction alignée sur les sous-buts clos, avec un pointeur vers la trace brute.
- **(c) Gain attendu.**
  - Moins de jetons sur les tâches longues déportées.
  - Pas de coupe au milieu d'un sous-but ouvert.
  - Mesures : jetons par tâche et taux de réussite des tâches de taille L.
- **(d) Obstacle.**
  - Le résumé coûte un appel LLM par sous-but clos : le figer à la clôture, au lieu de faire comme HiAgent.
  - La trace brute doit rester adressable (`trajectories` existe).
- **(e) Coût.** M.
- **(f) Verdict.** **S'INSPIRER**.

---

## 5. tensorzero. Licence Apache-2.0 (`CONTRIBUTING.md`), version Cargo `2026.6.0`.

### 5.1 La passerelle elle-même (Rust, < 1 ms p99)
- **(a) Ce que fait le dépôt.** README : « <1ms p99 latency overhead at 10k+ QPS ». Routing, retries, fallbacks, load balancing.
- **(b) Existant Nokido.**
  - Passerelle : `app/forge_agent_proxy.py`.
  - Liveness des fournisseurs par TTFT : `app/forge_llm_router.py:755`.
  - Routeur appris par arbre de décision : `app/forge_llm_router_dt.py:2`.
  - Quotas et indisponibilités : `tools/forge_task_executor.py:1244`.
- **(c) Gain attendu.** Nul : la latence de passerelle n'est pas le goulot de Nokido.
- **(d) Obstacle.** Service Rust et ClickHouse à déployer, ce qui contredit le principe souverain mono-poste.
- **(e) Coût.** L.
- **(f) Verdict.** **SANS OBJET**.

### 5.2 Feedback par épisode, lié à une variante
- **(a) Ce que fait le dépôt.**
  - `[metrics.task_success] type = "boolean", optimize = "max", level = "episode"` (`ci/check-production-deployment-docker-compose/config/tensorzero.toml`).
  - `candidate_variants = { promptA = 0.9, promptB = 0.1 }`, des tests A/B adaptatifs et séquentiels (README), et une variante `experimental_best_of_n_sampling` avec juge.
- **(b) Existant Nokido.**
  - Le retour existe pour les **exécuteurs** (Q du PUCT, `tools/forge_merge_gate.py:274`) et pour les **fournisseurs** (`provider_scores`).
  - **Absent** après introspect : aucune variante de **prompt** n'est A/B-testée.
  - Les modes d'essaim `single/hedged/quorum/adversarial` (`app/forge_swarm_router.py:186`) choisissent un fanout, pas une variante.
- **(c) Gain attendu.** Mesurer qu'un nouveau gabarit de consigne augmente le taux d'`OK_DONE` intégré, plutôt que de le présumer.
- **(d) Obstacle.**
  - Trafic faible, donc un test séquentiel lent.
  - Il faut un identifiant de variante dans la trace de tâche (`ecrire_trace_tache`, `tools/forge_task_executor.py:431`).
- **(e) Coût.** M.
- **(f) Verdict.** **S'INSPIRER**.

### 5.3 Rejeu d'inférences historiques
- **(a) Ce que fait le dépôt.** README : « Replay historical inferences with new prompts, models, inference strategies ».
- **(b) Existant Nokido.**
  - Les données existent (`agent_messages`, `trajectories`, `shared_prompt_log`).
  - **Absent** : un banc de rejeu. Les bancs actuels (`tools/bancs/`) sont spécialisés.
- **(c) Gain attendu.** Avant de basculer de modèle ou de prompt, connaître l'écart de qualité sur N cas réels. Mesures : écart de verdict et coût en jetons.
- **(d) Obstacle.** Un juge est nécessaire. Le rejeu consomme du quota : il faut le limiter aux fournisseurs locaux ou gratuits.
- **(e) Coût.** M.
- **(f) Verdict.** **À MESURER**.

### 5.4 Évaluations unitaires vs bout en bout, export OTel/Prometheus
- **(a) Ce que fait le dépôt.** README : « inference evaluations (≈ unit tests) / workflow evaluations (≈ integration tests) » ; export OTLP et Prometheus.
- **(b) Existant Nokido.** `tests/nr/`, `tools/forge_sft_eval.py`, `tools/forge_humaneval_runner.py`. Pour la trace, `app/forge_span.py` (grep : mention OTel/langfuse).
- **(c) Gain attendu.** Faible : la distinction est déjà pratiquée.
- **(d) Obstacle.** —
- **(e) Coût.** S.
- **(f) Verdict.** **SANS OBJET**.

---

## 6. ruflo (ruvnet). Licence MIT (`plugins/ruflo-graph-intelligence/.claude-plugin/plugin.json`). Code cœur non lu.

### 6.1 Topologies et consensus d'essaim
- **(a) Ce que fait le dépôt.** README `v3/@claude-flow/swarm/README.md` : 4 topologies (mesh, hierarchical, centralized, hybrid), 5 types de vote (majority, supermajority, unanimous, weighted, queen-override), Raft, Byzantine et Gossip. **Code non lu.**
- **(b) Existant Nokido.**
  - `app/forge_swarm_router.py:180-189` : fanout et `min_voix` selon la gravité.
  - `app/forge_swarm_evidence.py:27` : un désaccord appelle un contradicteur, **pas une majorité**.
  - Délégation, baux et récupération : `tools/forge_task_executor.py:1040`.
- **(c) Gain attendu.** Nul ou négatif. Le vote majoritaire contredit la doctrine Nokido des « preuves concurrentes » (Epistemic Drive : CONTESTED déclenche l'enquête).
- **(d) Obstacle.** TypeScript.
- **(e) Coût.** L.
- **(f) Verdict.** **SANS OBJET**.

### 6.2 Descriptions d'outils « Use when … » et garde CI
- **(a) Ce que fait le dépôt.** ADR-112 et ADR-095 : « 0/285 tools lack "Use when" guidance; CI guard active ».
- **(b) Existant Nokido.** Descriptions dans `app/forge_mcp_registry.py`, par exemple `:3414` pour `graph_ppr` : « identifie les modules les plus reliés à un seed ». Aucune garde de forme n'est connue (non mesuré).
- **(c) Gain attendu.** Meilleur choix d'outil par les CLI et moins d'appels à côté. Mesure : taux d'outil « mal choisi » dans `promcp_tool_metrics`.
- **(d) Obstacle.** Aucun.
- **(e) Coût.** S.
- **(f) Verdict.** **INTÉGRER**.

### 6.3 Mesure honnête de HNSW
- **(a) Ce que fait le dépôt.** Les docs se contredisent :
  - `docs/dream-cycle/2026-07-08-memory-sota.md` annonce « 1.9×–4.7× vs brute force at N=5k–20k ».
  - `docs/reviews/intelligence-system-audit-2026-05-29.md` dit « peak 1.48× at N=20k; slower than brute force below N≈5k » et précise que le recall du banc « is a hardcoded `0.99` constant ».
- **(b) Existant Nokido.** HNSW faiss avec `M=32`, `efConstruction=200`, `efSearch=64` (`app/forge_vector_index.py:90-92`). **Aucun recall mesuré connu** (grep).
- **(c) Gain attendu.** Robustesse : savoir si le chemin rapide perd des voisins.
- **(d) Obstacle.** RAM pendant le banc ; se limiter à un échantillon.
- **(e) Coût.** S.
- **(f) Verdict.** **À MESURER**. La leçon vient de l'audit de ruflo, pas de son code.

### 6.4 PageRank incrémental par delta
- **(a) Ce que fait le dépôt.** `plugins/ruflo-graph-intelligence/src/application/streaming-bridge.ts` : « O(nnz(delta) · log N) per event ».
- **(b) Existant Nokido.** Le PPR est recalculé à chaque requête sur un voisinage borné à 5 000 nœuds (`app/forge_graph_rag.py:265-306`). Il n'y a pas de PPR global persistant.
- **(c) Gain attendu.** Aucun tant que le PPR reste local et borné.
- **(d) Obstacle.** —
- **(e) Coût.** M.
- **(f) Verdict.** **SANS OBJET**.

### 6.5 Garde en trois temps learn → notify → enforce ; agentdb anti-secrets
- **(a) Ce que fait le dépôt.** `plugins/ruflo-protector/README.md` : « in `learn` mode… then only notifies. It never turns on `enforce` ». `plugins/ruflo-agentdb/README.md` : « Refuses a memory write… that holds a private key ».
- **(b) Existant Nokido.** Le mode SHADOW est déjà pratiqué (`forge_retrieval_router`, câblé à `app/forge_rag_engine.py:2229`), et les gardes de hook existent (`tools/hook_capability_gate.py`). L'anti-secret en écriture mémoire n'a pas été vérifié.
- **(c) Gain attendu.** Faible : c'est déjà la doctrine.
- **(d) Obstacle.** —
- **(e) Coût.** S.
- **(f) Verdict.** **S'INSPIRER**, seulement pour l'anti-secret à l'écriture `memory`/`anchor` : à vérifier d'abord.

### 6.6 « dream-cycle »
- **(a) Ce que fait le dépôt.** Selon `docs/dream-cycle/LEDGER.md`, c'est une **routine de recherche nocturne** qui ouvre des issues et des PR, pas une consolidation mémoire. `dream-gist-2026-09-28.md` note que 5 des 12 workers ne peuvent jamais tourner.
- **(b) Existant Nokido.** Veille nocturne et circadien déjà en place.
- **(c) Gain attendu.** Aucun.
- **(d) Obstacle.** —
- **(e) Coût.** —
- **(f) Verdict.** **SANS OBJET**.

---

## 7. EasyEdit (zjunlp). Licence MIT (badge README).

- **(a) Ce que fait le dépôt.**
  - ROME, r-ROME et MEMIT sur GPT, LlaMA, Qwen, Mistral…
  - GRACE : codebook clés/valeurs avec rayon ε, sans toucher aux poids (`easyeditor/models/grace/GRACE.py`).
  - WISE.
  - EasyEdit2 (EMNLP 2025 Demo) : steering de vecteurs d'activation, compatible avec les hooks vLLM (`README_2.md`).
  - Mémoire GPU par défaut sur llama-2-7B : ROME 31 Go, MEMIT 33 Go, GRACE 27 Go, WISE 34 Go (README).
- **(b) Existant Nokido.**
  - Le poste est un Ryzen 8700G en CPU ou iGPU (`tools/forge_lora_trainer.py:10`), avec Qwen2.5-Coder-7B comme base LoRA (`:30`).
  - Mise à jour de connaissance : RAG et leçons (`anchor_solution`).
  - Ollama est utilisé, pas vLLM.
- **(c) Gain attendu.** Faible. Une connaissance qui change souvent se met à jour mieux dans le RAG, de façon traçable et réversible, que dans les poids.
- **(d) Obstacle.**
  - 27 à 34 Go de VRAM pour un 7B : hors machine.
  - L'édition est liée à un checkpoint précis, donc perdue à chaque changement de modèle Ollama.
  - Risque d'effets de bord non mesurables localement.
- **(e) Coût.** L.
- **(f) Verdict.** **SANS OBJET**. Seule l'idée GRACE (un adaptateur clé→valeur hors poids) est notée, et le RAG la couvre déjà.

---

## 8. ai-town (a16z-infra). TypeScript/Convex, licence ILLISIBLE.

- **(a) Ce que fait le dépôt.**
  - `tick()` 60 fois par seconde, regroupés en un *step* par seconde, une mutation Convex par step (`ARCHITECTURE.md`).
  - Mémoire : `MEMORY_OVERFETCH = 10` ; récence `0.99 ** heures` ; `reflectOnMemories` après chaque conversation (`convex/agent/memory.ts`).
  - Conversations : 8 messages au plus, 10 minutes au plus en local, 2 s minimum entre messages (`convex/constants.ts`).
  - `NUM_MEMORIES_TO_SEARCH` est à mettre à 1 « if you see slowness » (README).
  - `detectMismatchedLLMProvider()` contrôle `EMBEDDING_DIMENSION` (`convex/util/llm.ts`).
- **(b) Existant Nokido.** Arène de débat multi-tours déportable (`tools/forge_debate_job.py:1`) et tours critique/correction (`app/forge_agent_proxy.py:4336`).
- **(c) Gain attendu.**
  - Bornes explicites de débat (nombre de messages, durée), à vérifier dans `forge_debate_job`. Mesure : débats sans fin.
  - Le contrôle de dimension d'embedding rejoint le 1.3.
- **(d) Obstacle.** Moteur TypeScript/Convex non réutilisable.
- **(e) Coût.** S pour les bornes.
- **(f) Verdict.** **SANS OBJET** comme banc d'essai. **S'INSPIRER** pour les bornes.

---

## 9. Open-LLM-VTuber. Licence MIT ; les modèles Live2D ont une licence à part.

- **(a) Ce que fait le dépôt.**
  - Interruption vocale sans casque, par VAD Silero : `prob_threshold 0.4`, `required_misses 24`, soit environ 0,8 s (`config_manager/vad.py`).
  - 8 ASR (sherpa-onnx, whisper.cpp, faster-whisper…) et une vingtaine de TTS.
  - « inner thoughts » non prononcés.
  - Prise de parole proactive.
  - `AgentInterface.handle_interrupt(heard_response)` transmet à l'agent ce qui a été **entendu** avant l'interruption.
  - `mcp_servers.json`.
  - La mémoire long terme est « temporarily removed » (README v2.0).
- **(b) Existant Nokido.** **Absent** après introspect (aucun symbole ni littéral pour ASR, TTS ou interruption). Canal owner : `tools/nokido_tray.py` et web_hub, sans voix.
- **(c) Gain attendu.** Un canal mains libres pour l'owner. Gain non mesurable sans besoin exprimé.
- **(d) Obstacle.**
  - RAM et CPU d'un ASR et d'un TTS locaux, en concurrence avec Ollama (dette ouverte : runner Ollama qui fuit 5,59 Go).
  - Pas de demande owner.
- **(e) Coût.** L.
- **(f) Verdict.** **SANS OBJET** aujourd'hui. Idée à garder : `handle_interrupt(heard_response)`. Quand l'owner coupe une réponse longue du tray, l'agent doit savoir ce qui a été lu.

---

## Contre-vérification de l'analyse externe

Sources : chemins `github:` du corpus `rag_chunks`. PARTIEL veut dire « vrai en partie, la partie fausse ou absente est dite ».

| ID | Verdict | Source | Ce qui tient / tombe |
|---|---|---|---|
| H1 | VRAI | `github:OSU-NLP-Group/HippoRAG/README.md` | « improves associativity… significantly fewer resources for offline indexing compared to… GraphRAG, RAPTOR, and LightRAG ». C'est une revendication du dépôt, non mesurée ici. |
| H2 | VRAI | `github:OSU-NLP-Group/HippoRAG/README.md` ; `src/hipporag/HippoRAG.py` (`_validate_or_create_index_manifest`) | v2.0.0a5, liaison à l'identité, rejet en cas de dérive. Le nom de fichier exact `index_manifest.json` n'a pas été relevé verbatim. |
| H3 | VRAI | `github:OSU-NLP-Group/HippoRAG/README.md` ; `tests/test_bedrock_llm.py` | « fails closed instead of caching a response whose token cost cannot be accounted for ». |
| H4 | PARTIEL | `github:OSU-NLP-Group/HippoRAG/README.md` | Serveur MCP (`retrieve`, `rag_qa`, `index`) et `--llm_api_key_env` / `--embedding_api_key_env` : VRAI. `BACKENDS.md` : ILLISIBLE, absent du corpus. |
| H5 | FAUX (non étayé) | `github:OSU-NLP-Group/HippoRAG/README.md` | Le dépôt ne l'écrit pas ; il revendique l'inverse face à GraphRAG. Le coût absolu (1 appel LLM par passage) reste une inférence **non sourcée**. |
| T1 | PARTIEL | `github:tensorzero/tensorzero/crates/Cargo.toml` | `version = "2026.6.0"` : VRAI. Archivage en lecture seule le 12/06/2026 : ILLISIBLE, aucune trace dans le corpus. |
| T2 | PARTIEL | `github:tensorzero/tensorzero/README.md` | « <1ms p99 latency overhead at 10k+ QPS » : VRAI. Validation « centralisée » : seul un test le montre (`clients/openai-node/tests/openai-compatibility.test.ts`). |
| T3 | VRAI | `github:tensorzero/tensorzero/README.md` | DICL, best/mixture-of-N, « adaptive A/B tests », « sequential testing ». |
| T4 | VRAI | `github:tensorzero/tensorzero/README.md` | « Replay historical inferences with new prompts, models… ». |
| T5 | VRAI | `github:tensorzero/tensorzero/README.md` | Évaluations d'inférence et de workflow ; export OTLP et Prometheus. |
| R1 | PARTIEL | `github:ruvnet/ruflo/docs/compare.md` ; `plugins/ruflo-protector/README.md` | « Agent harness for Claude Code and Codex » et mention de 3.79.0. v3.80.0 et le terme « meta-harness » : ILLISIBLE. |
| R2 | PARTIEL | `github:ruvnet/ruflo/v3/@claude-flow/hooks/README.md` ; `docs/dream-cycle/LEDGER.md` | 12 workers dont `audit`, `optimize`, `testgaps` : VRAI. « dream-cycle = consolidation de fond » : FAUX, c'est une routine de recherche nocturne. |
| R3 | VRAI | `github:ruvnet/ruflo/plugins/ruflo-graph-intelligence/src/application/streaming-bridge.ts` | « O(nnz(delta) · log N) per event ». |
| R4 | PARTIEL | `plugins/ruflo-protector/README.md` ; `plugins/ruflo-agentdb/README.md` ; `plugins/ruflo-agntcy/.claude-plugin/plugin.json` ; `docs/federation/README.md` | learn/notify/enforce, anti-secrets, autorisation scopée à l'intention, fédération signée Ed25519 : VRAI. Anti delete/reset : seulement « confirm-first » au CHANGELOG. `require-jcs` : ILLISIBLE. |
| R5 | PARTIEL | ADR-112 et ADR-095 sous `github:ruvnet/ruflo/` | « 0/285 tools lack "Use when" » et garde CI : VRAI. Test « chaque commande CLI citée par un skill existe » : ILLISIBLE. |
| R6 | PARTIEL | `docs/metaharness-user-guide.md` ; `plugins/ruflo-arena/README.md` | L'échelle est **0–100** (cinq dimensions), pas 1–100. Snapshots de dérive et tournois : VRAI. |
| R7 | PARTIEL, à corriger | `docs/dream-cycle/2026-07-08-memory-sota.md` ; `docs/reviews/intelligence-system-audit-2026-05-29.md` | La fourchette 1,9–4,7× est écrite, mais l'audit interne la contredit (pic à 1,48×, plus lent sous N≈5k, recall **constant codé en dur** à 0,99). Le découpage 3,2–4,7× / 1,9× est ILLISIBLE. |
| P1 | VRAI | `github:infer-actively/pymdp/.release-please-manifest.json` ; `README.md` | 1.0.5, « JAX-first ». |
| P2 | ILLISIBLE | — | Proposition d'usage, absente du dépôt. |
| P3 | PARTIEL | `github:infer-actively/pymdp/README.md` ; `docs-mkdocs/development/release-notes.md` | VFE (`calc_vfe`), `neg_efe`, valeur épistémique : VRAI. « -49,9 % sur `spm_MDP_G` » : ILLISIBLE (`spm_MDP_G` n'existe que dans `pymdp/legacy/maths.py`). |
| P4 | PARTIEL | `pymdp/control.py` ; `pymdp/planning/si.py` ; `pymdp/planning/mcts.py` | Table combinatoire : VRAI. « 1–3 pas » : non écrit ; le dépôt contourne par SI (`policy_len = 1`) et MCTS (`max_depth = 6`). |
| A1 | PARTIEL | `github:HiAgent2024/HiAgent/README.md` | AgentBoard, Python 3.8.18, PDDL et SAS : VRAI. 7 commits et ~82 étoiles : ILLISIBLE. |
| A2 | PARTIEL | `github:HiAgent2024/HiAgent/agentboard/agents/ours_agent.py` | Regroupement par sous-but, résumé et `retrieve(subgoal_id)` : VRAI. « Résumé à la clôture » : FAUX, il est recalculé à chaque prompt. |
| E1 | PARTIEL | `github:zjunlp/EasyEdit/README.md` ; `README_2.md` | EasyEdit2 à EMNLP 2025, RePS, STA, vLLM : VRAI. DoLa/DeCo, WISE, UltraEdit et CLMEEval relèvent d'EasyEdit 1.x. « train-free » est exagéré : `steering.py` entraîne des vecteurs, seul le modèle n'est pas réentraîné. |
| E2 | PARTIEL (déduction) | `github:zjunlp/EasyEdit/README.md` | Pas écrit comme une limite, mais les hparams sont propres à chaque modèle (`hparams/ROME/llama-7b.yaml`) et il existe une matrice de compatibilité. |
| I1 | VRAI | `github:a16z-infra/ai-town/ARCHITECTURE.md` ; `README.md` ; `convex/util/llm.ts` | Ticks en step, `NUM_MEMORIES_TO_SEARCH` à 1 « if you see slowness », contrôle de `EMBEDDING_DIMENSION`. Le README ne nomme pas Ollama. |
| G1 | PARTIEL, formule fausse | `reverie/backend_server/persona/cognitive_modules/retrieve.py` ; `reflect.py` ; `memory_structures/scratch.py` | Récence = `0.99**rang`, pas e^{-λΔt}. Poids `[0.5, 3, 2]` avec la **pertinence** la plus lourde. Seuil de réflexion 150 : VRAI. |
| G2 | PARTIEL | `reverie/compress_sim_storage.py` ; `reverie/backend_server/reverie.py` | Le script compresse pour les démos ; le fork est dans `ReverieServer`. |
| G3 | ILLISIBLE | `github:joonspk-research/generative_agents/FICHE_DEPOT.md` | Ni date, ni Django, ni Python 3.9 dans le corpus. La dernière date vue est « Note (May 1, 2023) » (`persona.py`). |
| V1 | VRAI | `github:Open-LLM-VTuber/Open-LLM-VTuber/README.md` | « long-term memory feature is temporarily removed » et « v2.0 — a complete rewrite ». |
| V2 | PARTIEL | `README.md` ; `prompts/utils/think_tag_prompt.txt` ; `agent/agents/agent_interface.py` ; `mcp_servers.json` | Interruption sans casque, inner thoughts, proactivité, interface Agent, MCP, sherpa-onnx, whisper.cpp et MeloTTS : VRAI. « full-duplex » : absent, c'est un barge-in par VAD. |

**Bilan : 31 affirmations.**
- 10 VRAI (H1, H2, H3, T3, T4, T5, R3, P1, I1, V1), 18 PARTIEL, 1 FAUX (H5), 2 ILLISIBLE (P2, G3).
- Les erreurs qui comptent pour une décision :
  - G1 : la formule est fausse.
  - R2 : le dream-cycle n'est pas une consolidation.
  - R7 : le gain HNSW est contredit par l'audit propre de ruflo.
  - A2 : le résumé n'est pas fait à la clôture.
  - T1 : l'archivage n'est pas sourcé.

### Le classement Tier 1/2/3, une fois l'existant Nokido compté

- **HippoRAG en Tier 1 : tient, mais pas pour la raison donnée.**
  - Le « PPR léger » existe déjà en trois exemplaires branchés sur un moteur canonique (`app/forge_graph_ppr.py:25`, `app/forge_graph_rag.py:265`, `app/forge_graph_linker.py:346`).
  - Le gain immédiat est le **manifeste d'identité d'index** (1.3) et la **comptabilité fail-closed** (1.4). L'ensemencement des graines est à mesurer (1.1).
- **tensorzero en Tier 1 : tombe.**
  - Comme passerelle, il est sans objet : Nokido a proxy, routeur DT, liveness et quotas.
  - Seuls le rejeu (5.3) et le feedback par variante (5.2) méritent d'être repris, comme algorithmes : c'est du Tier 2.
- **ruflo en Tier 1 : tombe.**
  - Le consensus majoritaire contredit la doctrine des preuves concurrentes (`app/forge_swarm_evidence.py:27`).
  - Les apports réels sont de l'hygiène à bas coût : « Use when » (6.2) et une mesure honnête de HNSW (6.3). C'est du Tier 2 bon marché.
  - Le code cœur n'a pas été lu.
- **pymdp en Tier 2 : tient**, avec une correction : Nokido **embarque déjà** un wrapper pymdp (`app/forge_active_inference_agent.py`) à matrices aléatoires. Le travail n'est pas d'« extraire l'algorithme », mais de **nourrir A et B** et de corriger l'EFE maison (`app/forge_active_inference.py:426`).
- **HiAgent en Tier 2 : tient.**
- **EasyEdit en Tier 2 : tombe en Tier 3, voire sans objet** : il faut 27 à 34 Go de VRAM pour un 7B, sur une machine CPU/iGPU.
- **generative_agents en Tier 3 : remonte en Tier 2** pour l'importance à l'écriture (3.1, coût S) et la réflexion déclenchée par la charge (3.2).
- **ai-town et Open-LLM-VTuber en Tier 3 : tiennent.**

### Le trio recommandé

1. **« Garde-fous d'index/coût + PPR léger (HippoRAG 2) ».** La moitié garde-fous **tient** et passe en tête. La moitié PPR léger **tombe** : il existe déjà, il faut le remplacer par un banc d'ensemencement.
2. **« Compaction par sous-objectifs (HiAgent) ».** **Tient**, avec la correction A2 : figer le résumé à la clôture.
3. **« Contrôleur routage/homéostasie (tensorzero + pymdp) ».** **Tombe tel quel.**
   - tensorzero apporte une passerelle redondante.
   - L'homéostasie POMDP (P2) n'est pas sourcée.
   - Nokido a déjà l'endocrinien, le gestionnaire de ressources et les quotas.
   - Ce qui reste utile : la valeur épistémique comme bonus d'exploration du PUCT (2.1) et l'apprentissage de Dirichlet (2.2).

---

## Top 10 des gains (rapport gain/coût)

| # | Gain | Dépôt | Coût | Verdict | Premier geste exécutable | NR qui prouverait l'effet |
|---|---|---|---|---|---|---|
| 1 | Manifeste d'identité de l'index vectoriel (modèle, dimension, normalisation), avec refus si dérive | HippoRAG | S | INTÉGRER | Écrire `index_manifest` (table ou JSON) au chargement de `app/forge_vector_index.py:56`. Une identité absente se marque `UNKNOWN` et ne se présume pas bonne. | `tests/nr/test_index_manifest_refuse_derive_nr.py` : un vecteur déclaré par un autre modèle ou une autre dimension est **refusé** avec un motif ; un index sans manifeste est rendu `UNKNOWN`, et non OK. |
| 2 | « Use when … » dans chaque description d'outil MCP, avec garde CI | ruflo | S | INTÉGRER | Compter dans `app/forge_mcp_registry.py` les descriptions qui ne disent pas *quand* utiliser l'outil, puis les compléter. | `tests/nr/test_mcp_descriptions_disent_quand_nr.py` : 0 outil exposé sans clause « quand ». Effet : baisse du taux d'outil mal choisi dans `promcp_tool_metrics` sur 7 jours. |
| 3 | Recall@10 mesuré de HNSW face à la recherche exacte | ruflo (son audit) | S | À MESURER | Banc `tools/bancs/banc_hnsw_recall.py` : 500 requêtes échantillonnées, `IndexHNSWFlat(M=32, efSearch=64)` contre `IndexFlatIP`. | `tests/nr/test_hnsw_recall_mesure_nr.py` : le recall est **calculé**, jamais une constante (le piège de ruflo), et le seuil est déclaré. |
| 4 | Valeur épistémique comme bonus d'exploration du PUCT ; EFE = risque + ambiguïté | pymdp | S | S'INSPIRER | Dans `tools/forge_roadmap_keeper.py:1731`, rendre le bonus injectable et brancher `epistemic_value` (`app/forge_active_inference.py:301`) sous un drapeau éteint. | `tests/nr/test_plan_puct_bonus_epistemique_nr.py` : avec un bonus uniforme, les attributions sont identiques à l'actuel ; un répondeur jamais essayé est préféré à force égale. Effet : regret sur les attributions rejouées. |
| 5 | Importance déclarée à l'écriture des leçons, intégrée au rang | generative_agents | S | S'INSPIRER | Ajouter un paramètre `gravite` (1 à 10, déclaré, sans LLM) à `anchor_solution` (`app/forge_self_correction.py:583`), puis un boost borné après `:2259`. | `tests/nr/test_lecon_grave_remonte_nr.py` : à pertinence égale, la leçon de gravité 9 précède la leçon de gravité 2 ; sans gravité, l'ordre actuel est inchangé. |
| 6 | Pas de cache ni de quota alimenté par un coût inconnu | HippoRAG | S | S'INSPIRER | Dans `app/forge_agent_proxy.py:545`, interdire qu'une ligne `ESTIMATED` alimente un cache de réponse ou un décompte de quota pris pour une mesure. Les fournisseurs sans usage sont listés nommément. | `tests/nr/test_usage_absent_pas_de_cache_nr.py` : une réponse sans `usage` n'est pas mise en cache et son coût reste `ESTIMATED`. |
| 7 | Compaction par sous-but GOAP clos, avec pointeur vers la trace | HiAgent | M | S'INSPIRER | Dans `app/forge_handoff.py:685`, quand les messages portent un `subgoal` (`app/forge_goap.py:113`), remplacer les sous-buts **clos** par un résumé figé et un identifiant. Le sous-but ouvert reste intact. | `tests/nr/test_compaction_par_sous_but_nr.py` : le sous-but ouvert n'est jamais résumé, chaque sous-but clos devient résumé + id, et la trace brute se relit par cet id. Effet : jetons par tâche L. |
| 8 | PPR ensemencé par les scores RRF (graines pondérées, retour 0,5, petit poids passage) | HippoRAG | M | À MESURER | Banc hors ligne : graines = top RRF de `app/forge_rag_engine.py:2171`, pondérées, envoyées dans `personalized_pagerank` (`app/forge_graph_rag.py:265`), puis comparaison avec RRF seul sur des questions multi-sauts. | Le banc rend rappel@5 et MRR, avec une moitié tenue à part, comme `tools/bancs/banc_voisinage_modules.py`. Pas de NR avant un gain mesuré. |
| 9 | Rejeu de N tâches historiques contre un nouveau prompt ou modèle | tensorzero | M | À MESURER | Outil `tools/forge_replay_bench.py` : rejouer N entrées de `shared_prompt_log` sur un fournisseur local uniquement, puis comparer verdict et jetons. | `tests/nr/test_replay_borne_local_nr.py` : le rejeu refuse un fournisseur payant et rend un écart chiffré, avec `UNKNOWN` si le juge est absent. |
| 10 | Apprentissage de A (Dirichlet) pour l'agent pymdp à partir des traces | pymdp | M | À MESURER | Dans `app/forge_active_inference_agent.py:101`, construire A à partir des comptes de `active_inference_priors` au lieu de `random_A_array`, sous un drapeau. | `tests/nr/test_agent_pymdp_A_appris_nr.py` : avec pymdp absent, l'agent dit `UNKNOWN` sans planter ; avec des comptes fournis, A reflète les fréquences (pas d'aléatoire). |

Classés hors du top 10 :
- Réflexion déclenchée par la charge (3.2, M).
- Feedback par variante de prompt (5.2, M).
- Bornes de débat (8, S, à vérifier d'abord dans `forge_debate_job`).
- `handle_interrupt(heard_response)` pour le tray (9).

Tout le reste est **SANS OBJET** pour Nokido aujourd'hui : passerelle tensorzero, consensus ruflo, EasyEdit, moteur ai-town, voix.
