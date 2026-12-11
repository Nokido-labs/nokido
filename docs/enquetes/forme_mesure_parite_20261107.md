# Enquete : Forme de mesure de parite RAG sans detresse RAM

**Date :** 07/11/2026  
**Auteur :** Antigravity  
**Contexte :** Le script `parite_pipeline_v2_20261107.py` (job `job_c3c4013a68d2`) a ete tue par `PLAFOND_RSS` a 6,28 Go suite a l'appel de `RAGEngine.search` in-process, contribuant a une detresse RAM.

---

### (1) Qu'est-ce qui consomme ces Go a l'import ou au premier `search` ?

Dans `app/forge_rag_engine.py` :

1. **Chargement de la totalite de la table `rag_chunks` en RAM (`self._load_embeddings()`, L280-312 et L1260-1345) :**
   - A l'initialisation (`__init__`, L312), `self._load_embeddings()` est execute de maniere inconditionnelle.
   - Si `LAFORGE_VEC_SIDECAR_PORT` n'est pas defini dans l'environnement du script (ou si `skip_emb=False`), le code execute `SELECT id, text, source, domain, role_hint, embedding, meta, quality_score FROM rag_chunks` (L1291).
   - Plus de 1,3 million de chunks sont materialises en memoire sous forme de dictionnaires Python (`self.chunks = []`, L1300-1335). Meme avec `skip_emb=True`, le texte (2,63 Go) + l'enveloppe d'objets Python dicts/strings pour 1,3M lignes montent a ~3,5 - 4 Go. Sans `skip_emb`, les blobs `embedding` (7,36 Go) sont decodes en listes Python (`_decode_embedding_blob`), propulsant immediatement le RSS au-dela des 6 Go.

2. **Matrice NumPy et fallback vectoriel dans `search` (L114-120 de `search`) :**
   - Si le sidecar n'est pas vu comme vivant par le script (ou sur timeout / environnement non configure), le script bascule sur le chemin P0 local : construction d'une matrice NumPy complete `_embs = np.array([...])` pour l'ensemble des chunks, entrainant une allocation contigue supplementaire de plusieurs Go et provoquant le depassement immediat du plafond RSS (6,28 Go).

---

### (2) La requete peut-elle passer par le chemin deja vivant du hub ?

**Oui, absolument :**
- **Via le hub HTTP (:8766) / outil MCP `rag` :**
  Le hub principal maintient deja son instance `RAGEngine` vivante et expose l'outil MCP `rag` (ou `tools/call` sur `POST http://127.0.0.1:8766/mcp` avec `{"name": "rag", "arguments": {"action": "search", "query": "...", "k": 10}}`). Le hub applique la recherche hybride (lexical FTS5 + dense via sidecar), la fusion RRF et le rerank sans aucune duplication de memoire cote script.
- **Via le sidecar Qdrant / FAISS (`POST http://127.0.0.1:8098/search` ou `:8097/search`) :**
  `tools/forge_qdrant_sidecar.py` (L485-530) implemente deja en daemon autonome :
  - `query_dense`, `query_sparse`, `query_colbert`, avec `FusionQuery(fusion=models.Fusion.RRF)` (L347, L375).
  - L'option `rerank: true` dans le payload JSON qui declenche `rerank_remote(...)` vers `:8100/v1/rerank` (service à la demande, souvent coupé ; L505-512) directement hors-hub et hors-script.
- **Benefice :** Le script de test n'importe ni `RAGEngine`, ni SQLite, ni NumPy, et ne materialise aucun chunk. Il agit comme un client HTTP pur.

---

### (3) Comment faire varier exact ou HNSW sans changer la configuration de production ?

Dans `tools/forge_qdrant_sidecar.py` :
- `search_hybrid` utilise `_search_params = models.SearchParams(exact=..., hnsw_ef=256, ...)` (L355-359).
- Pour faire varier `exact` vs `HNSW` a chaud sans perturber la production ni recharger le daemon :
  1. **Appel direct a l'API Qdrant native (:6333) pour le canal dense :**
     Qdrant expose l'API standard `POST http://127.0.0.1:6333/collections/laforge_rag/points/query` (ou `qdrant_client.query_points`). On peut passer a chaque requete un `search_params=models.SearchParams(exact=True)` ou `exact=False` (avec `hnsw_ef=...`).
  2. **Parametre dans le payload du sidecar :**
     Le sidecar :8098 accepte les requetes de recherche ; on peut faire varier le comportement soit via un parametre optionnel dans le JSON `/search`, soit en interrogeant directement le Qdrant natif :6333 pour la phase de test de parite dense vectorielle pure, comme le fait deja `tools/forge_qdrant_parity.py`.

---

### (4) Pourquoi `sandbox/rerank.wanted` n'a pas reveille :8100 lors de la mesure ?

Dans `tools/forge_llama_keeper.py` :
- **Qui lit `rerank.wanted` ?**
  La fonction `_piliers_on_demand(ram)` (L726-831), appelee par `tick()` (L227), avec le tuple `_PILIERS = (..., ("NokidoLlamaReranker", 8100, "rerank.wanted"))` (L467-468).
- **Quel delai ?**
  Le keeper boucle selon `INTERVAL = 30` secondes (L61). De plus, l'intention est soumise au TTL `_intention_voulue("rerank.wanted", ttl_s=900.0)` (L315).
- **Quel refus RAM ?**
  Condition d'allumage (L744) :
  ```python
  if voulu and not up and ram <= RELOAD_OK:
  ```
  Ou `RELOAD_OK` vaut **55 %** de RAM (`LAFORGE_LLAMA_KEEPER_RELOAD_OK`, L60).
  Or, la machine tournait avec une RAM sous tension (> 60-80 % suite aux jobs volumineux). Des que `ram > 55%`, la condition est fausse et passe dans la branche de contention (L767-775) :
  `NokidoLlamaReranker RECLAME mais NON DEMARRE : ram XX% > 55% (contention memoire)`.
  Le pilier est donc expressement refuse tant que la RAM globale n'est pas retombee sous 55 %.

---

### (5) Conclusion : Forme de mesure legere (RSS < 500 Mo cote script)

**Oui, cette forme de mesure legere existe et est immediate :**

1. **Principe : Script client HTTP pur (zero import lourd) :**
   - Ne jamais faire `import forge_rag_engine` ni instancier `RAGEngine` in-process.
   - Utiliser uniquement `urllib.request` ou `http.client`.
   - RSS du script client : **< 50 Mo** (Python de base + socket TCP).

2. **Architecture de la mesure :**
   - **Soit via le Hub (:8766) :** `POST http://127.0.0.1:8766/mcp` en appelant l'outil `rag` (`action: "search"`), qui delegue au RAG vivant deja charge sans dupliquer les structures en memoire.
   - **Soit via le Sidecar Qdrant (:8098) / Qdrant natif (:6333) :**
     - Le script envoie `{"qvec": [...], "k": 10, "rerank": false}` (ou `true` si :8100 est up) ou interroge `:6333/collections/...` avec `search_params={"exact": True/False}`.
   - **Reranker conditionnel :** Si `:8100` est sous contention RAM (> 55%), ne pas bloquer : mesurer la parite sur le rang dense brut (scores Qdrant vs FAISS) ou n'activer le rerank que si le port :8100 repond sur `/v1/rerank`.
