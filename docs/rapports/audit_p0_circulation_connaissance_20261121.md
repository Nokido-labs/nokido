# Audit P0 LECTURE SEULE — circulation de la connaissance (21/11/2026)

Ligne de base AVANT toute modification fonctionnelle. Aucun code modifié, aucune écriture en base, aucun `RAGEngine` en
script, aucune lecture massive de `%NOKIDO_DATA%\embeddings.db`. Ce rapport est le seul fichier livré.

**Provenance.** Exécutant : CLAUDE (surface `claude_headless_oauth`), modèle `claude-opus-5-5`, worktree de la tâche
`48af96bf23d8` (branche `tache/claude_headless_oauth/48af96bf23d8`, HEAD `2629873e7`), 21/11/2026. job_id de l'assignation :
INCONNU (absent de la consigne reçue). Les requêtes SQL sont passées par l'outil hub `query` ; la sonde LLM par l'outil hub
`ask` (thread `th_1795256571_47d7`, horodatage hub 1795256571 ≈ 21/11 10:23 UTC, `ollama` / `laforge-qwen:latest`).

**Réponse courte au critère de sortie.**
- **Où la connaissance cesse-t-elle de circuler ?** Elle cesse d'abord à l'**ASSIMILATION** : 0 question sur 30 a une
  affirmation (`chunk_claims`). Puis à l'**ASSOCIATION** : 3 questions sur 30 ont un nœud dans le graphe. Elle est fragile
  dès l'**ABSORPTION** : 4 questions sur 30 sont ABSENT, car leurs ids ont été supprimés par les réingestions de
  `RULES_SHARED.md`. Elle devient **invisible** entre la récupération et l'utilisation : les étapes 2 à 6 sont INCONNU sur
  30/30, parce qu'**aucun chemin de recherche réel n'est à la fois en lecture seule et observable** (§1).
- **La connaissance servie a-t-elle un effet démontrable ?** **Non démontré.** On sait seulement qu'elle est NÉCESSAIRE :
  sans elle, le modèle témoin répond correctement à 0 question sur 30 (§4). Le bras « avec connaissance » n'a pas pu être
  exécuté sans écrire en base (§1.2).

---

## 1. Les instruments : effet fonctionnel vérifié AVANT usage

Exigence de la consigne : chaque mécanisme de mesure ne doit introduire aucune mutation non prévue. Verdict par instrument,
avec la façon dont il a été vérifié (lecture du code).

| Instrument | Écrit-il ? (preuve) | Effet sur le classement ou la rétention | Utilisé ici ? |
|---|---|---|---|
| Outil hub `rag` (recherche) | **OUI.** Il fait `INSERT INTO query_log` et `UPDATE rag_chunks SET access_count=…+1` (`app/forge_mcp_registry.py:9248-9260`). Le chemin BM25 refait le même `UPDATE` (`:8491-8494`). Il écrit aussi le journal d'usage (`:8536-8538`). | `access_count` décide la purge de `forge_auto_compact` (`< 3`, `tools/forge_auto_compact.py:101,109`) et la copie gardée lors du dédoublonnage (`tools/forge_rag_dedup_hash.py:53`). `query_log` nourrit `forge_epistemic_daemon` (`forge_mcp_registry.py:8501-8508`). | **NON.** Chaque sonde aurait protégé de la purge les morceaux mesurés, donc modifié la rétention. |
| `ask` avec `rag_context=true` | **OUI.** `RAGEngine.search` appelle `_bump_access`, qui fait `UPDATE rag_chunks … access_count` (`app/forge_rag_engine.py:2405,2411-2430`), en plus du journal d'usage (`app/forge_agent_proxy.py:212-224`). | Même effet de rétention. | **NON** (le bras AVEC de l'étape 7 n'a pas été exécuté). |
| `ask` avec `rag_context=false` | Aucune lecture ni écriture RAG (`forge_agent_proxy.py:4074`). Il écrit le journal réseau et le suivi d'usage du fournisseur. | Aucun sur connaissances, index ou classement. | **OUI**, pour le bras témoin SANS connaissance (§4). |
| Outil hub `query` (`sql=`) | La connexion n'est **pas** ouverte en `mode=ro` (`forge_mcp_registry.py:4471`). Mais `SELECT`, `EXPLAIN` et `PRAGMA` ne déclenchent pas de commit (`:4511`). Budget de 20 s (`:4483-4486`). | Aucun, pour les requêtes émises ici, toutes en lecture. | **OUI.** Chaque `SELECT` sur la base RAG a été précédé d'un `EXPLAIN QUERY PLAN` (§1.1). |
| `tools/forge_veille_serving_audit.py` | Non : connexion en `mode=ro` (`:62`). | — | **NON.** Il est indexé par SOURCE, pas par id de morceau. Surtout, `SELECT chunk_id FROM rag_fts WHERE source = ?` sans `MATCH` (`:132-133`) balaie toute la table FTS, ce que la règle interdit. |
| `app/forge_rag_usage_signal.py` | Ajout seul dans `logs/rag_usage_signal.jsonl`, aucun SQLite (`:80-95`). | Aucun consommateur de `triplets()` ni du journal dans `app/` et `tools/` (grep). Aucun effet sur le classement aujourd'hui. | **OUI**, en LECTURE (§3, étape 5). |
| `app/forge_context_ledger.py` | **OUI**, dans `sandbox/context_ledger.db` : upsert, `DELETE` de purge, `access_count+1` à la lecture (`:175-177,301-335,650-653`). | Il sert les FICHIERS cités par une consigne de délégation (`tools/forge_task_executor.py:5518-5541`), pas le RAG. Ce n'est pas un instrument de circulation RAG. | **NON.** Son manifeste a seulement été observé dans la consigne de cette tâche (2 documents servis en entier). |
| Banc SAVOIR `tools/bancs/banc_rappel_lexical.py --sidecar` | Non : mini-index en `mode=ro`. `POST /search` du sidecar est en lecture, seul `/upsert` écrit (`tools/forge_qdrant_sidecar.py:580-617`). | — | **NON, instrument rompu.** Voir le détail sous ce tableau. |

**Pourquoi le banc SAVOIR rend ILLISIBLE.**
- **Son client n'envoie que du texte.** `_SidecarHTTPClient.search` envoie `{query, query_text, top_k, debug_etapes}`, sans
  vecteur ni `rerank`. Le sidecar ne produit donc aucun étage : `dense` et `fusion` exigent `query_dense`/`query_sparse`
  (`forge_qdrant_sidecar.py:495-533`), `rerank` exige `rerank:true` (`:589,600-603`) ou `query_colbert`. **Le banc rend
  ILLISIBLE pour 100 % des questions par construction.** C'est l'explication que `savoir1c_sidecar_etages_20261121.md`
  laissait en HYPOTHÈSE ; elle est confirmée par le code.
- **Son étage lexical est un mini-index figé** (`sandbox/workspace/bancs/rag_mini_index.sqlite`), pas la base de
  production.
- **Il n'est pas présent dans ce worktree.** `tools/bancs/banc_rappel_lexical.py` est suivi par git mais absent du disque
  (extraction partielle). Il a été lu dans le dépôt principal par l'outil hub `read`.

### 1.1 Plans d'exécution (EXPLAIN QUERY PLAN avant chaque SELECT sur la base RAG)

| Requête | Plan obtenu | Exécutée ? |
|---|---|---|
| `rag_chunks WHERE id IN (…34…)` | `SEARCH rag_chunks USING INDEX sqlite_autoindex_rag_chunks_1 (id=?)` | oui |
| `chunk_claims WHERE chunk_id IN (…)` | `SEARCH chunk_claims USING INDEX idx_chunk_claims_chunk (chunk_id=?)` | oui |
| `rag_graph_edges WHERE src IN (…)` | `SEARCH … USING COVERING INDEX sqlite_autoindex_rag_graph_edges_1 (src=?)` | oui |
| `rag_graph_nodes WHERE chunk_id IN (…)` | `SEARCH … USING INDEX sqlite_autoindex_rag_graph_nodes_1` | oui |
| `rag_snapshots WHERE chunk_id IN (…4…)` | `SEARCH rag_snapshots USING INDEX idx_snap_chunk` | oui |
| `rag_chunks WHERE source IN (RULES_SHARED.md#chunk0/5/14/22)` | `SEARCH rag_chunks USING INDEX idx_rag_source (source=?)` | oui |
| `MAX(rowid)` × 5 tables | `SEARCH` × 5 | oui |
| `rag_fts WHERE rag_fts MATCH '"LAFORGE_PYTHON" AND "8766" AND "miniforge3"'` | `SCAN rag_fts VIRTUAL TABLE INDEX 0:M4` | **NON.** Lu à la lettre, c'est un « SCAN sans USING INDEX ». |
| `rag_graph_edges WHERE dst = ?` (relations entrantes) | non tentée : aucun index sur `dst`, seuls PK `(src,dst,rel_type)` et `rel_type` existent | **NON** |

Lectures de schéma exécutées sans `EXPLAIN` préalable (le dire plutôt que le taire) : `PRAGMA table_info(rag_chunks)`,
et `sqlite_master` filtré par nom (table catalogue).

**Décision demandée à l'owner.** Un `MATCH` FTS5 s'affiche toujours « SCAN … VIRTUAL TABLE INDEX n:M » : c'est l'index
plein texte qui est consommé, mais la règle telle qu'écrite l'interdit. Tant que ce point n'est pas tranché, l'étape 2
(RÉCUPÉRABLE par le canal lexical) reste non mesurable en lecture seule.

### 1.2 Conséquence : aucun chemin de recherche réel n'est à la fois en lecture seule et observable

| Chemin | Lecture seule ? | Expose les étapes 2 à 4 ? |
|---|---|---|
| outil hub `rag` | non (`access_count`, `query_log`) | partiellement (top-k final, mode) |
| `ask` | non (`_bump_access`) | non (rien n'est rendu à l'appelant) |
| `POST :8098/search` | oui | seulement avec des vecteurs, et aucun outil de lecture seule ne les fabrique |
| `MATCH` FTS par `query` | oui | bloqué par la règle EXPLAIN (§1.1) |

C'est la **rupture n° 0** de cet audit : **l'instrument manque**, et ce manque est démontré. Les étapes 2, 3, 4 et 6 sont
donc INCONNU, pas NON.

---

## 2. Échantillon : 30 questions réelles du banc SAVOIR

Source : `docs/rapports/golden_dataset_retrieval_20261019.json` (54 questions validées, remappées le 30/10). Ce jeu est
celui que juge `banc_rappel_lexical.py` (`GOLDEN`, ligne 50 du fichier lu dans le dépôt principal). Les 30 questions
couvrent ses 8 domaines et ses 3 niveaux de difficulté :

| Domaine | Questions |
|---|---|
| doctrine | 001, 003, 005, 007 |
| services et ports | 008, 011, 012, 014 |
| roadmap | 015, 016, 017, 020 |
| mémoire owner | 022, 024, 025, 027 |
| code `app/` | 029, 030, 033, 034 |
| `tools/` | 036, 037, 040, 041 |
| veille | 043, 045, 048 |
| incidents | 049, 052, 054 |

Total : 30 questions, 34 ids attendus distincts.

## 3. Cartographie des ruptures, question par question

**Vocabulaire.** ABSENT · NON_RECUPERABLE · NON_SELECTIONNE · NON_SERVI · NON_UTILISE · PERIME · INCONNU. `PRÉSENT` = le
contraire prouvé d'ABSENT.

**Lecture des colonnes.**
- **1 ABS** : absorption, présence par clé primaire dans `rag_chunks`, `active`.
- **1b ASSIM** : affirmations dans `chunk_claims`.
- **ASSOC** : nœud et arêtes sortantes dans `rag_graph_*`.
- **VEC** : embedding présent.
- **2-4** : récupérable, retrouvée, sélectionnée.
- **5 coupe** : le fait attendu est-il dans les 500 premiers caractères du texte brut ? C'est la coupe appliquée par
  `ask` (`forge_agent_proxy.py:314`). Approximation : `ask` coupe le `content` APRÈS la compression du moteur
  (`forge_rag_engine.py:2406`), que je n'ai pas observée.
- **5 réel**, **6** : service réel et utilisation.
- **7 SANS** : réponse du témoin sans connaissance (§4).

| Q | ids attendus | 1 ABS | 1b ASSIM | ASSOC | VEC | 2-4 | 5 coupe | 5 réel | 6 | 7 SANS |
|---|---|---|---|---|---|---|---|---|---|---|
| 001 | `dbba63298418bdd3` | **ABSENT** : 17 snapshots `delete`, dernier le 07/11 09:09. `RULES_SHARED.md#chunk0` est réingéré sous `5fab09d387cdf1d5` le 16/11 ; que le fait y soit est INCONNU | ABSENT | ABSENT | — | INCONNU | — | INCONNU | INCONNU | faux (`/usr/bin/python3`) |
| 003 | `3fc8dddebcb99a7d` | PRÉSENT (réingéré le 16/11, même id) | ABSENT (0) | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 005 | `5464f899b41490bf` | **ABSENT** : 6 `delete`, dernier le 04/11. `#chunk14` a été réingéré sous `2cf6331e6c73444e` avec un autre contenu en tête | ABSENT | ABSENT | — | INCONNU | — | INCONNU | INCONNU | faux |
| 007 | `c3be6e5934a58662` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux (paraphrase de la question) |
| 008 | `lf_e62e9cb358_00`, `gemini_identity_20260424` | PRÉSENT ×2 | ABSENT | `gemini_identity` : nœud de degré 5, 5 arêtes `CO_DOMAIN` ; `lf_…` ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux (`:8080`) |
| 011 | `policy_orchestration_04`, `lesson_sol_0fced…` | PRÉSENT ×2 | ABSENT | ABSENT | oui | INCONNU | oui (`:8767/mcp`) | INCONNU | INCONNU | faux (`8000`) |
| 012 | `lesson_sol_6a5c…`, `lesson_sol_4530…` | PRÉSENT ×2 | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux (`8080`) |
| 014 | `lesson_sol_0fced…`, `lesson_sol_6a5c…` | PRÉSENT ×2 | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux (une date) |
| 015 | `idx_…PROTOCOLE…_p0`, `card_1ee4d60b1ec5` | PRÉSENT ×2 | ABSENT | ABSENT | p0 **non**, card oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 016 | `idx_…PROTOCOLE…_p1` | PRÉSENT | ABSENT | ABSENT | **non** : le dense ne peut pas le rendre | INCONNU | oui (A ≥ 70 %, B ≥ 90 %) | INCONNU | INCONNU | faux (`100, 200`) |
| 017 | `idx_…_p0`, `idx_…_p2` | PRÉSENT ×2 | ABSENT | ABSENT | **non** ×2 | INCONNU | **non** : ADOPTE/ABANDONNE/INDECIDABLE n'apparaissent pas dans les 500 premiers caractères de p0 (2 163 car.) ni de p2 (1 375). Si le fait est plus loin, il est **NON_SERVI** par la coupe ; sa présence au-delà est INCONNU (non lue) | NON_SERVI ou INCONNU | INCONNU | faux (verdicts inventés) |
| 020 | `roadmap_jwt_hmac_routing_20260429` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux (« Oui ») |
| 022 | `1242577b2bbe2112` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 024 | `22d6206dd7f8d49a` | PRÉSENT (le fragment commence au milieu d'un mot : « é) dépasse ») | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 025 | `041856f6f09c393f` | **ABSENT** : 14 `delete`, dernier le 07/11 | ABSENT | ABSENT | — | INCONNU | — | INCONNU | INCONNU | faux |
| 027 | `e59ac5e9298835c9` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 029 | `impl_jwt_hmac_20260429` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 030 | `git_feat_1c5103d7567c` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui, à la limite (vers le 470e caractère) | INCONNU | INCONNU | faux |
| 033 | `lesson_sol_b3d035b3ed583aeb_…` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 034 | `337c1cea54ad5051` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 036 | `f60d68069530c531` | PRÉSENT (`access_count` = 3) | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 037 | `77ea374b2dea3e4d`, `9059be4a36592807` | `77ea` PRÉSENT ; `9059` **PERIME** (`active=0`, `superseded_by`) | ABSENT | `77ea` : degré 24 (`CO_SOURCE` 16, `SEMANTIC` 8). `9059`, le PÉRIMÉ : degré 28, avec `CALLS` et `IMPORTS` en plus | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 040 | `172a9a626962d65f` | **ABSENT** : 6 `delete`, dernier le 04/11 | ABSENT | ABSENT | — | INCONNU | — | INCONNU | INCONNU | faux (`tools/`) |
| 041 | `lesson_sol_fe204a43f50c4f93_…` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |
| 043 | `watch_33631e4f2b` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui pour l'id arXiv. Le titre réel est « LLM-Guided Evolution: An Autonomous Model Optimization for Object Detection » ; la réponse attendue du jeu reprend le *Keyword* comme titre (**défaut de l'instrument**) | INCONNU | INCONNU | faux |
| 045 | `bib_79ec2666b1b6` | PRÉSENT **mais contradictoire** : titre de fiche « Hala Point Intel Neuromorphic », corps = page arXiv 2404.14255 « Profinite rigidity of affine Coxeter groups » | ABSENT : la contradiction n'est vue par aucune affirmation | ABSENT | oui | INCONNU | étiquette seule | INCONNU | INCONNU | faux (« Intel ») |
| 048 | `watch_7d769e4852` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui (`ERR:no_llm`) | INCONNU | INCONNU | faux (`ERROR`) |
| 049 | `fix_e18fea99be1e979f` | PRÉSENT | ABSENT | nœud de degré 1 (`SEMANTIC` 1) | oui | INCONNU | oui | INCONNU | INCONNU | faux (paraphrase) |
| 052 | `lesson_err_4344c12d628d59aa_…` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux (paraphrase) |
| 054 | `git_fix_b78d100b1962` | PRÉSENT | ABSENT | ABSENT | oui | INCONNU | oui | INCONNU | INCONNU | faux |

### 3.1 Taux de couverture par étape (dénominateurs explicites, aucun score global)

| Étape | Prouvé positif | Prouvé négatif | INCONNU | Remarque |
|---|---|---|---|---|
| 1 ABSORPTION (question) | 26/30 | 4/30 ABSENT (001, 005, 025, 040 : tous `RULES_SHARED.md`) | 0 | Par id : 30/34 présents, dont 1 PERIME (`9059be4a…`) |
| 1 bis : contenu fidèle | 28/30 | 2 défauts : 045 (corps contredit l'étiquette), 043 (attendu du jeu erroné) | — | contrôle visuel des 500 premiers caractères |
| 1b ASSIMILATION (`chunk_claims`) | **0/30** | 30/30 ABSENT | 0 | Base entière : `chunk_claims` ≤ 956 lignes contre `rag_chunks` MAX(rowid) 12 354 522 (bornes supérieures, pas des comptes) ; `claim_reevaluations` ≤ 91 |
| ASSOCIATION (graphe, arêtes sortantes) | 3/30 (008, 037, 049) | 27/30 ABSENT | arêtes entrantes : 30/30 INCONNU (pas d'index sur `dst`) | `rag_graph_nodes` ≤ 14 284 ; `forge_graph_rag_hops` importé nulle part (grep) |
| Vecteur | 27/30 | 2 questions dont tous les morceaux sont sans embedding (016, 017) ; p0 sans embedding pour 015 | — | les 3 morceaux `idx_POST_COMMIT_…PROTOCOLE…` |
| 2 RÉCUPÉRABLE | 0 | 0 | **30/30** | instrument manquant (§1.2) |
| 3 RETROUVÉE | 0 | 0 | **30/30** | idem |
| 4 SÉLECTIONNÉE | 0 | 0 | **30/30** | idem ; par construction ≤ 3 morceaux (`k=3`, `forge_agent_proxy.py:4074`) |
| 5 coupe de 500 car. (condition nécessaire) | 24/26 présentes | 1 NON_SERVI probable (017), 1 étiquette seule (045) | 4 (ABSENT en amont) | |
| 5 SERVIE (réel) | 0 | 0 | **30/30** | voir les constats E5 sous ce tableau |
| 6 UTILISÉE | 0 | 0 | **30/30** | aucune exécution avec contexte (§1.2) |
| 7 CONTRIBUTION | bras SANS : 0/30 justes | — | bras AVEC : 30/30 INCONNU | §4 |

**Constats E5 (service réel).**
- Le journal d'usage (`logs/rag_usage_signal.jsonl`, 19 lignes ; les 15 dernières, lues, vont de ≈ 21/11 10:14 UTC (ts 1795256051) à 10:18 ; aucune archive `.1`)
  contient **0 ligne `source: ask`** et **0 ligne `type: citation`**. Toutes ses lignes viennent de `handle_rag`. L'historique
  antérieur est INCONNU.
- Dans cette fenêtre, aucun `ask` n'a servi de contexte RAG noté.

---

## 4. Étape 7 — bras témoin SANS connaissance

**Appel.** `ask` avec `provider=ollama`, `rag_context=false`, thread `th_1795256571_47d7`, modèle
`laforge-qwen:latest`, latence 35 s. Les 30 questions sont posées en un seul message, avec la consigne « INCONNU si tu ne
sais pas, n'invente rien ».

**Résultat.**
- **0 réponse juste sur 30.**
- **0 « INCONNU » sur 30** : le modèle a fabriqué ou paraphrasé la question les 30 fois, consigne ignorée. Exemples :
  Q001 `/usr/bin/python3`, Q011 `8000`, Q016 `100, 200`, Q017 `ACCEPTED, REJECTED, ABORTED`.

**Ce que ça prouve.** Ces 30 faits ne sont pas dans le modèle : la connaissance de Nokido est NÉCESSAIRE. Une bonne
réponse obtenue AVEC contexte serait donc attribuable à la connaissance servie.

**Ce que ça ne prouve pas.**
- Que la connaissance servie change la réponse : le bras AVEC n'a pas été lancé, il écrit `access_count` (§1).
- La généralisation à un modèle fort : le témoin est un petit modèle local.

**Comparaison manquante pour conclure.** Même modèle, mêmes questions, `rag_context=true`, avec relevé des ids servis. À
faire après le lot 1 du §6.

---

## 5. Ruptures nommées (là où la connaissance cesse de circuler), avec preuves

| # | Étape | Rupture | Preuve | Portée mesurée |
|---|---|---|---|---|
| R0 | 2 à 6 | **Aucun chemin de recherche à la fois en lecture seule et observable.** Mesurer modifie la rétention (`access_count`, `query_log`). Le banc sidecar est aveugle par construction. Le `MATCH` FTS est bloqué par la règle EXPLAIN. | §1, §1.2 | 30/30 INCONNU aux étapes 2 à 6 |
| R1 | 1 ABSORPTION | **Ids instables aux réingestions** (id = sha(source\|texte)). Les ids attendus de `RULES_SHARED.md` sont supprimés à chaque réingestion : jusqu'à 17 snapshots `delete` pour un même id, le dernier le 07/11. Le remap du 30/10 est déjà caduc. Tout ce qui référence un id (signal d'usage, claims, graphe, jeu de questions) devient orphelin. | `rag_snapshots` (§3, Q001/005/025/040) ; `golden…json` metadata `remap_20261030` | 4/30 questions ABSENT, toutes de la doctrine socle |
| R2 | 1b ASSIMILATION | **Assimilation quasi nulle.** Aucun morceau attendu n'a d'affirmation. La qualification des conflits du chemin vivant (`qualifier_resultats`, `forge_epistemic_retrieve.py:244-291`, appelée depuis `forge_agent_proxy.py:263-276`) n'a donc rien à lire pour ces questions : « aucun conflit » y veut dire « rien d'assimilé ». | §3 ; bornes `chunk_claims` ≤ 956 | 0/30 |
| R3 | ASSOCIATION | **Graphe clairsemé et non consulté.** 3/30 questions ont un nœud. Un morceau PÉRIMÉ (`9059be4a…`) porte plus de relations (degré 28) que son successeur actif (degré 24). `forge_graph_rag_hops` n'est importé nulle part. Les relations entrantes ne sont pas mesurables sans balayage. | §3 ; grep `forge_graph_rag_hops` | 27/30 ABSENT |
| R4 | 2 (dense) | **Morceaux sans vecteur** : les 3 fragments `idx_POST_COMMIT_…PROTOCOLE…` n'ont pas d'embedding. Seul le canal lexical peut les rendre. | `embedding IS NOT NULL` = 0 (§3) | 016 et 017 n'ont aucun morceau vectorisé ; 015 a un morceau sur deux sans vecteur |
| R5 | 4 et 5 SÉLECTION et SERVICE | **Goulot par construction** : `k=3`, 500 caractères par extrait, plafond de 3 000. Un fait au-delà du 500e caractère est NON_SERVI même s'il est sélectionné. | `forge_agent_proxy.py:314,324,4074` | 1 cas probable (017) sur 26 présents |
| R6 | 5 SERVICE | **Échec de service silencieux possible.** Si le `RAGEngine` du processus est en mode dégradé, `search()` lève une erreur (`forge_rag_engine.py:1987-1993`). `_get_rag_context` l'avale au niveau `debug` et rend `""` (`forge_agent_proxy.py:325-327`), ce qui se lit comme « aucun contexte ». Le hub déclare `LAFORGE_VEC_SIDECAR_PORT=8098` (`proxy_deno/core/services.toml:229`), ce qui doit éviter ce mode, mais l'environnement réel du processus est INCONNU. | §3 (constats E5) : 0 ligne `ask` | INCONNU (non tranché) |
| R7 | 6 UTILISATION | **Le signal d'utilisation confond citation, présence et usage.** `citations()` compare la réponse au contenu ENTIER du morceau, pas aux 500 caractères réellement servis (`forge_rag_usage_signal.py:156` ; `_noter_rag_servi` garde `content` intégral, `forge_agent_proxy.py:218-219`). Une reprise de 8 mots tirés d'une partie jamais servie compte comme citation FORT. Nommer la source suffit aussi (`:158-159`). `noter` journalise des ids dont le contenu vide a été écarté du service (`:289-291` contre `:323`). | code cité | structurelle ; 0 citation au journal |
| R8 | 1 (vérité) et instrument | **Contenu absorbé contradictoire et jeu de questions fautif.** `bib_79ec2666b1b6` : l'étiquette dit « Hala Point », le corps est un article de mathématiques. Q043 : la réponse attendue est fausse au regard du morceau. Aucune assimilation ne détecte la première ; le juge du banc comptera la seconde comme rate ou réussite à tort. | §3 | 2/30 |
| R9 | 4 SÉLECTION (orchestration) | `forge_knowledge_concierge` sans phase 2 : seules `classify`, `plan`, `source_map` et `_selftest` existent, aucun `execute`. Il n'est importé par aucun module : seuls des commentaires et des chaînes le nomment. | grep `^def` et imports | confirmé (diagnostic de départ) |

Le **routeur en SHADOW** (diagnostic de départ) n'a pas été relu dans ce lot : je le cite d'après la contre-expertise
`job_40fe0db84be9`, sans revérification.

## 6. Cas non mesurables nommés, et ce qui les rendrait mesurables

| Cas | Pourquoi non mesurable | Ce qui le débloque (lot proposé, sans le faire ici) |
|---|---|---|
| Étapes 2 à 4 sur la production | §1.2 | **Lot 1 : sonde de recherche en lecture seule.** Interrupteur explicite qui coupe `_bump_access`, `_log_query` et l'`UPDATE` BM25 pour un appel marqué « mesure ». NR : une recherche marquée laisse `access_count` et `query_log` inchangés. Ou bien décision de l'owner sur les plans `MATCH` FTS (§1.1). |
| Étapes 2 à 4 par le banc `--sidecar` | client sans vecteurs | Faire envoyer à `_SidecarHTTPClient` `query_dense` et `query_sparse` (même encodeur que le hub) et `rerank:true`. NR : la réponse porte `dense`, `fusion` et `rerank`. |
| Étape 5 réelle et étape 6 | pas d'exécution `ask` avec contexte sans écriture | Après le lot 1 : `ask` avec contexte en mode mesure, qui rend la liste des ids et des extraits **réellement servis** (après la coupe de 500 caractères). |
| Étape 7, bras AVEC | idem | Rejouer §4 avec `rag_context=true`, même modèle ; puis retirer un morceau à la fois pour attribuer. |
| Relations entrantes du graphe | pas d'index sur `rag_graph_edges.dst` | Hors périmètre lecture seule : un index est une écriture en base, à décider par l'owner. |
| Où sont passés les faits des 4 ids supprimés | il faudrait une recherche plein texte (`MATCH`) ou lire le texte entier des nouveaux morceaux | Mêmes déblocages que les étapes 2 à 4. |
| Historique `ask` antérieur aux 19 lignes du journal (21/11 matin) | journal sans archive | INCONNU, définitivement pour ce lot. |

## 7. Limites

- Une seule question témoin par fait, un seul modèle témoin, faible : le §4 établit la NÉCESSITÉ de la connaissance, pas
  l'effet de son service.
- Le critère « dans les 500 premiers caractères » est lu sur le texte brut ; `ask` coupe le `content` après compression.
- Aucun test rejoué. Aucune lecture de `tasks.db` ni de `jobs_state`.
- Les ordres de grandeur de base viennent de `MAX(rowid)` : ce sont des bornes supérieures, pas des comptes.
