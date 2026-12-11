# F1/F2 (b) — Liaison des trois autorités de tâches

- **Statut** : Conception + contrat de non-régression (aucune migration de base dans ce lot).
- **Décision de référence** : `memory:decision_f1f2_architecture_collective_2026-11-28` (roadmap lot F1/F2 P0 (b)).
  - `sandbox/tasks.db` (`tools/forge_task_executor.py:108`, `app/forge_mcp_registry.py:7262`) = **seule autorité d'exécution canonique**.
  - `agent_tasks` via `app/forge_task_bus.py` (`app/forge_task_bus.py:50,83-140`) = **délibération multi-agents** (avis, plans, arbitrages, double-blind).
  - `RAG/cowork.db` via `app/forge_cowork.py` (`app/forge_cowork.py:32,39-54`) = **mission persistante** (objectif, backlog, mémoire, digest, approbation) — **pas un second exécuteur**.
  - `sandbox/context_ledger.db` via `app/forge_context_ledger.py` (`app/forge_context_ledger.py:11,43-115`) = **registre de pointeurs de livrables sans copie** (SHA-256 + métadonnées), déjà alimenté à la clôture réussie depuis P0 (a) (`tools/forge_task_executor.py:4941-4945,4961-4995`).
- **Note de périmètre (surfaces adjacentes)** :
  - `sandbox/task_queue.db` (`app/forge_db_path.py:373-418`, `app/forge_task_queue.py:187-212`) est la file asynchrone interne des rôles du hub (`PENDING` / `RUNNING` / `DONE` / `ERROR`), distincte des délégations d'exécution de `tasks.db`.
  - `jobs_state` (`app/forge_jobid.py:27,111-140`) vit dans `RAG/embeddings.db` et joue un rôle de projection miroir non autoritaire ; sa dérive face à `tasks.db` est déjà actée dans `app/forge_mcp_registry.py:6976-6979,7042-7044`.

---

## 0. Mesure préalable : `agent_tasks` vit-il réellement dans `RAG/embeddings.db` ?

**Oui — confirmé sans balayage** via deux requêtes `EXPLAIN QUERY PLAN` seules sur la base RAG (`mcp:query`) :

```sql
EXPLAIN QUERY PLAN SELECT 1 FROM agent_tasks LIMIT 1;
-- Retour : [3, 0, 78, "SCAN agent_tasks USING COVERING INDEX idx_tasks_seq"]

EXPLAIN QUERY PLAN SELECT id, status FROM agent_tasks WHERE status = 'pending' LIMIT 1;
-- Retour : [4, 0, 71, "SEARCH agent_tasks USING INDEX idx_tasks_status (status=?)"]
```

Faits établis par cette mesure et la lecture du code :
1. `app/forge_task_bus.py:50` fixe en dur `_DB_PATH = _ROOT_DIR / "RAG" / "embeddings.db"`, et `_conn()` (`app/forge_task_bus.py:69-80`) ouvre un `sqlite3.connect(str(_DB_PATH))` nu (`L77`) en écriture.
2. La table `agent_tasks` existe effectivement dans `RAG/embeddings.db` avec les index `idx_tasks_status` (déclaré dans `ensure_schema`, `app/forge_task_bus.py:116`) et `idx_tasks_seq` (présent en base via une migration antérieure, non déclaré dans `ensure_schema` `L116-118`).
3. Chaque écriture de délibération entre donc en contention directe sur le verrou mono-writer de la base RAG (> 20 Go). Par respect du périmètre P0 (b), **aucune migration hors `embeddings.db` n'est opérée ici** ; elle relèvera d'un lot dédié à interrupteur (`forge_db_path`), sur le modèle de `m2m.switch` et `task_queue.switch` (`app/forge_db_path.py:373-384`).

---

## 1. Identifiant de corrélation commun (`mission_id / task_id / frame_id`)

### 1.1 État existant dans le code (`chemin:ligne`)

| Identifiant | Où il est déjà porté aujourd'hui | Source (`chemin:ligne`) | Lacune mesurée |
|---|---|---|---|
| `mission_id` | Clé primaire `cowork_projects.id` (`proj_<10hex>`) dans Cowork ; attribut `self.mission_id` dans Engrid/Membrane | `app/forge_cowork.py:44,61`, `app/forge_engrid_engine.py:328,333,394` | Absent de `tasks` (`app/forge_mcp_registry.py:7265-7284`), absent de `agent_tasks` (`app/forge_task_bus.py:94-115`), absent de `context_ledger.meta` (`tools/forge_task_executor.py:4990-4991`). |
| `task_id` / `job_id` | **Exécution** : `tasks.id` et `tasks.job_id` (défaut `job_<8hex>_<ts>_<agent>`, `forge_jobid.generate_job_id`) + `tasks.depend_de` + `tasks.relance_de` + `jobs_state.(job_id, parent_id, trace_id)` ; **Ledger** : `context_ledger.meta.task_id` + arcs `meme_tache` ; **Délibération** : `agent_tasks.id` (`uuid4()[:8]`) + `sequence_id`, `session_id`, `idempotency_key`, `meta.parent_task` ; **Cowork** : `backlog[i].id` (`{pid}_t{i}` / `{pid}_p{k}`) + `pending_plan_id` | `app/forge_mcp_registry.py:7266,7271,7502-7503,7531-7535`, `app/forge_jobid.py:30-47,54-58,118-122`, `tools/forge_task_executor.py:451-457,3412-3432,4990`, `app/forge_context_ledger.py:372-389,781-782`, `app/forge_task_bus.py:95,111-113,187`, `app/collab_modes/_participants.py:312`, `app/forge_cowork.py:63,270,299` | Trois espaces d'ID totalement disjoints (`proj_..._t0`, `uuid[:8]`, `job_...`) sans clé étrangère logique : ni `cowork.backlog[i]` ni `agent_tasks.meta` ne portent `execution_task_id` vers `tasks.id`. |
| `frame_id` | Enveloppe M2M `MessageFrame.frame_id` (`frm_<12hex>`) + `job_id`, archivée comme `agent_messages.id` avec `correlation_id = job_id` à l'assignation (`task.assign`), au retour (`task.result`, `reply_id`), et aux notifications (`handle_notify`) ; renvoyée dans la réponse JSON de `handle_task_assign` | `app/forge_message_frame.py:63-64,101-105`, `app/forge_mcp_registry.py:6376-6384,6396,7573-7595,7611,8032-8052` | Jamais persisté sur la ligne `tasks` (seulement dans `agent_messages`), ni recopié dans `cowork.backlog[i]`, `agent_tasks.meta`, ou `context_ledger.meta`. |

### 1.2 Contrat de corrélation cible (sans migration destructive)

Le triplet canonique de corrélation `(mission_id, task_id, frame_id)` relie les quatre organes sans dupliquer de contenu :

1. **`mission_id`** : égal à `cowork_projects.id` (`proj_<10hex>`) quand le travail naît d'une mission Cowork (ou identifiant de mission explicite fourni par l'orchestrateur).
   - Porté nativement par `cowork_projects.id` (`app/forge_cowork.py:61`).
   - Propagé en `agent_tasks.meta["mission_id"]` (et `session_id`) lors des délibérations (`app/forge_task_bus.py:148-206`).
   - Propagé sur l'assignation `tasks.db` (en-tête structuré / future colonne additive `mission_id` dans `handle_task_assign`) et recopié dans `context_ledger.meta["mission_id"]` par `_manifester_livraison` (`tools/forge_task_executor.py:4990-4991`).
2. **`task_id`** : clé canonique `tasks.id` dans `sandbox/tasks.db` (portée par `tasks.id` et `tasks.job_id`, `app/forge_mcp_registry.py:7502-7503`).
   - Référencé par pointeur logique `execution_task_id` dans `agent_tasks.meta["execution_task_id"]` et dans `cowork_projects.backlog[i]["execution_task_id"]`.
   - Déjà porté comme `meta["task_id"]` dans `context_ledger` (`app/forge_context_ledger.py:372-389,781-782`, `tools/forge_task_executor.py:4990`).
3. **`frame_id`** : identifiant de transport `MessageFrame.frame_id` (`frm_<12hex>`, `app/forge_message_frame.py:101-103`) de l'événement M2M (`task.assign` puis `task.result`), joint à `task_id` par `agent_messages.correlation_id = job_id` (`app/forge_mcp_registry.py:7592,8043`) et stocké comme `assign_frame_id` / `result_frame_id` dans Cowork et dans `context_ledger.meta["frame_id"]`.

---

## 2. Propriétaire de chaque transition d'état (autorité unique du « terminé »)

**Invariant fondamental** : **une seule autorité déclare une tâche d'exécution terminée (`completed` / `done`) : `sandbox/tasks.db`.** Aucune autre surface (`agent_tasks` / `forge_task_bus`, `cowork.db` / `forge_cowork`, `jobs_state`) n'a le droit de marquer une tâche d'exécution comme terminée de son propre chef.

### 2.1 Matrice des propriétaires de transitions

| Phase / Transition | Propriétaire exclusif | Base / Support | Source (`chemin:ligne`) | Règle d'isolation |
|---|---|---|---|---|
| Création de mission, ajout au backlog (`idle`), proposition bornée (`propose_next`) | `forge_cowork` | `RAG/cowork.db` (`cowork_projects`) | `app/forge_cowork.py:58-85,242-278` | Ne crée ni n'exécute directement le travail de code ; prépare les items de mission. |
| Gate d'approbation irréversible (`running → awaiting_approval → idle` via `approve`/`reject`/`_poll_approvals`) | `forge_cowork` + `promotion_queue` | `RAG/cowork.db` + `promotion_queue` | `app/forge_cowork.py:295-301,322-394,409-437` | Contrôle de ring (`ring <= TRUSTED_RING`, `L366,384`) ; aucun passage direct en `done`. |
| Délibération (`pending → assigned → review → deliberated \| rejected`) | `forge_task_bus` | `agent_tasks` (aujourd'hui dans `RAG/embeddings.db`) | `app/forge_task_bus.py:148-241,265-294,350-374,377-497` | Cantonnée à la délibération ; **interdit** de marquer `done` une tâche d'exécution (`code`, `devops`, modification de dépôt). |
| Promotion délibération / backlog → file d'exécution (`→ tasks.pending`) | `ToolRegistry.handle_task_assign` | `sandbox/tasks.db` (`tasks`) + `agent_messages` | `app/forge_mcp_registry.py:7437-7621` | Pose le contrat `[LIVRABLE_CONTRAT]` (`L514-546`), valide `depend_de` (`L7507-7515`), émet `frame_id`. |
| Prise en charge (`pending → claimed \| running`) | `ToolRegistry.handle_task_claim` / `forge_task_executor._reclamer` | `sandbox/tasks.db` (`tasks`) | `app/forge_mcp_registry.py:7623-7765`, `tools/forge_task_executor.py:2605-2687` | Claim atomique, admission lourdeur, bail `lease_until`, jeton `garde`, `exec_pid`, `executant_observe`. |
| **Clôture d'exécution (`running\|acknowledged → completed \| done \| failed \| cancelled`)** | **`sandbox/tasks.db` exclusivement** (`forge_task_executor._mark_done` / `_clore_delegation`, et endpoint MCP `handle_task_result`) | `sandbox/tasks.db` (`tasks`) | `tools/forge_task_executor.py:2803-2842,4896-4958`, `app/forge_mcp_registry.py:7767-8065` | Seule source de vérité de fin d'exécution : fencing `attempt`, gardes `NON_LIVRE` / `ERR_*` / `LIMITE_TOURS` / refus modèle / accusé réception, non-écrasement de `failed`/`cancelled`. |
| Indexation des livrables par pointeur (`completed → ledger`) | `forge_task_executor._manifester_livraison` → `ContextLedger.indexer` | `sandbox/context_ledger.db` | `tools/forge_task_executor.py:4941-4945,4961-4995`, `app/forge_context_ledger.py:332-402,740-790` | Post-clôture `tasks.db` uniquement ; pointeur + SHA-256 sans copie. |
| Projection mission terminée (`cowork_projects.status = completed`) | `forge_cowork` (en **lecture-projection** de `tasks.db`) | `RAG/cowork.db` | Cible sur `app/forge_cowork.py:281-311` | **Interdit** sans confirmation `status IN ('completed','done')` et `cause_echec IS NULL` dans `tasks.db` pour chaque item exécutable. |

> **Cohérence interne à `tasks.db`** : `forge_task_executor._mark_done` écrit `completed` (`tools/forge_task_executor.py:2804`) alors que `handle_task_result` écrit `done` (`app/forge_mcp_registry.py:7898`). Les lecteurs canoniques normalisent déjà les deux (`_equiv = {"done": "completed", "completed": "completed"}` à `app/forge_mcp_registry.py:7042` ; `_ETATS_LIVRES` à `tools/forge_task_executor.py:3423`).

### 2.2 Trous d'autorité mesurés aujourd'hui dans le code

Deux surfaces hors `tasks.db` peuvent aujourd'hui marquer une tâche d'exécution comme terminée :

1. **`app/forge_task_bus.py` (`agent_tasks`)** :
   - `VALID_TYPES` (`L61`) inclut des types d'exécution (`"code"`, `"devops"`) et `VALID_STATUSES` (`L52`) inclut `"done"`.
   - `set_status(task_id, "done")` (`L328-347`) écrit `status='done'` dans `agent_tasks` sans vérifier ni `task_type` ni `tasks.db`.
   - `submit_result(task_id, results, status="done")` (`L350-374`) écrit n'importe quel `status` (sans même vérifier `VALID_STATUSES`) dans `agent_tasks`.
   - `forge_review(task_id, verdict="approved"|"amended", acteur=ACTEUR_FORGE)` (`L377-497`, `L474: final_status = "done"`) clôt une tâche `task_type="code"` à `done` dans `RAG/embeddings.db` sans lien vers `tasks.db`.
2. **`app/forge_cowork.py` (`cowork.db`)** :
   - `run_once(pid)` (`L281-311`) appelle directement `run_task` (`L302`) → `_draft_local` + `checkpoint` (`L119-151`, écriture locale sous `sandbox/cowork/<pid>/` hors worktree et hors Ledger), puis pose `t["done"] = True` (`L303`) et `_set_status(pid, "completed")` (`L307`) sans jamais créer ni consulter de tâche dans `tasks.db`.

Ces deux trous sont couverts et mis en évidence (ROUGE attendu) par `tests/nr/test_autorite_unique_terminee_nr.py`.

---

## 3. Passage délibération → exécution

### 3.1 Constat actuel
Les appelants de `forge_task_bus` vivent dans `app/collab_modes/` :
- `_claude_ask` (`app/collab_modes/_participants.py:284-339`), `_wait_for_agent` (`app/collab_modes/_arbitration.py:124-143`), `run_mode_auto` (`app/collab_modes/mode_auto.py:16-65`), `run_mode_cline` (`app/collab_modes/mode_cline.py:24-106`).
- Tous créent des entrées `agent_tasks` et les terminent via `forge_review(..., "approved", acteur=ACTEUR_FORGE)` (`status='done'`). Même `mode_cline.py:72-86` (`Phase ACT`, `task_type="execution"`, rabattu en `"generic"` par `create_task` `app/forge_task_bus.py:196`) boucle sur `agent_tasks` sans jamais passer par `tasks.db`.

### 3.2 Flux cible délibération → exécution
```
[Cowork: mission_id] ──(si arbitrage requis)──► [forge_task_bus: agent_tasks]
                                                   │ statut final délibératif :
                                                   │ deliberated / approved_for_exec
                                                   │ (JAMAIS 'done' sur exécution)
                                                   ▼
                                         [handle_task_assign]
                                           • contrat [LIVRABLE_CONTRAT]
                                           • depend_de validé
                                           • meta: mission_id, deliberation_id
                                                   │
                                                   ▼
                                       [sandbox/tasks.db : tasks]
                                         • task_id + job_id + frame_id
                                         • status = 'pending'
                                                   │
                                                   ▼
                                       [forge_task_executor + worktree]
```

Règles du passage :
1. **Frontière de vocabulaire** : `agent_tasks` ne peut clore qu'une délibération (statut terminal délibératif ou refus pour `task_type in {"code", "devops"}` de recevoir `status="done"`). Toute tâche nécessitant une modification de fichier, un commit, des tests ou une commande système passe obligatoirement par `handle_task_assign` (`app/forge_mcp_registry.py:7437-7621`).
2. **Idempotence** : `agent_tasks.idempotency_key` (`app/forge_task_bus.py:134-138,175-186`) évite les doubles délibérations ; côté Cowork, avant d'appeler `handle_task_assign`, vérifier si `t.get("execution_task_id")` existe déjà et n'est pas en `failed`/`cancelled` définitif dans `tasks.db`.
3. **Chaînage des dépendances** : un item B qui dépend d'un item A ne lance pas son propre ordonnanceur dans Cowork — il passe `depend_de=[A.execution_task_id]` à `handle_task_assign` (`app/forge_mcp_registry.py:7507-7515`), appliqué à l'exécution par `_dependances_pretes` (`tools/forge_task_executor.py:3412-3432`, bloqué en `BLOQUE_PAR_DEPENDANCE` tant que A n'est pas livré sans `cause_echec`).
4. **Rétro-lien immédiat** : dès le retour JSON de `handle_task_assign` (`app/forge_mcp_registry.py:7605-7621`), enregistrer `execution_task_id = resp["task_id"]`, `job_id = resp["job_id"]`, `assign_frame_id = resp["frame_id"]` dans `cowork.backlog[i]` (et `agent_tasks.meta` si issu d'une délibération).

---

## 4. Remontée résultat + artefact vers Cowork via le Context Ledger

### 4.1 Ce qui fonctionne déjà (P0 (a), vérifié dans le code)
1. À la clôture réussie dans `tools/forge_task_executor.py:_clore_delegation` (`L4937-4945`), **après** `_mark_done` (`L4937`), `_manifester_livraison(task_id, wd)` (`L4961-4995`) lit les chemins du contrat de livrable (`_contrat_livrable`), résout chaque fichier existant dans l'ordre :
   1. `sandbox/sauvegardes_executeurs/<agent>/<task_id>/<chemin>`,
   2. `<workdir>/<chemin>`,
   3. `<ROOT>/<chemin>`,
   puis appelle `forge_context_ledger.observer(...)` (`app/forge_context_ledger.py:740-790`).
2. `ContextLedger.indexer` (`app/forge_context_ledger.py:332-402`) écrit dans `sandbox/context_ledger.db` (jamais `embeddings.db`, garde `L60-61`) :
   - `uri` canonique, `sha256`, `taille`, `essence` (≤ 150 car.), `meta` (`task_id`, `agent`, `role="livrable"`, `chemin_contrat`, `source`),
   - arcs symétriques `meme_tache` sur `json_extract(meta, '$.task_id') = task_id` (`L372-389`).
3. La relecture confinée et la preuve d'intégrité bit-à-bit existent déjà via `ContextLedger.resoudre` (`app/forge_context_ledger.py:240-293`) et `ContextLedger.rejouer` (`L716-737`).
4. `_clore_delegation` émet ensuite l'accusé M2M léger (`tools/forge_task_executor.py:4946-4950` → `handle_task_result`, `app/forge_mcp_registry.py:8030-8054`) avec `pointer_ref = "tasks.db:<task_id>"`, `status_code`, `detail[:220]` et un `reply_id` (`frm_...`) dans `agent_messages`.

### 4.2 Chaîne cible vers Cowork (parade R3 préservée)
Conformément à la parade R3 d'`app/forge_cowork.py:11-13` (zéro écriture lourde sur le mono-writer hub, résumés légers uniquement) :
1. **Déclenchement** : au tick de `run_daemon` (`app/forge_cowork.py:470-496`) ou sur notification M2M `task.result`, Cowork interroge `tasks.db` (en lecture seule) pour chaque item du backlog portant un `execution_task_id` non clos.
2. **Vérification d'autorité** : Cowork ne marque `t["done"] = True` que si `tasks.status IN ('completed', 'done')` **et** `tasks.cause_echec IS NULL` (même règle que `_dependances_pretes`, `tools/forge_task_executor.py:3423-3428`).
3. **Collecte des artefacts par pointeur** : Cowork lit dans `sandbox/context_ledger.db` les entrées actives où `json_extract(meta, '$.task_id') = execution_task_id` (`uri`, `sha256`, `taille`, `essence`, `meta`) et les attache à `t["livrables"]` (pointeurs + SHA-256, **jamais** de copie de fichier ni d'accès direct au worktree d'un autre agent).
4. **Digest** : `_digest(pid, summary)` (`app/forge_cowork.py:154-167`) émet dans `sandbox/cowork/<pid>/review.jsonl` et en mailbox best-effort un résumé léger portant `(mission_id, task_id, frame_id, executant_reel, livrables=[{uri, sha256}])` — remplaçant l'écriture locale `checkpoint()` (`L119-151`) pour tout item délégué.
5. **Clôture de la mission** : `cowork_projects.status` ne passe à `"completed"` que lorsque tous les items non rejetés du backlog sont confirmés `done` depuis `tasks.db`.

---

## 5. Provenance (agent réel, worktree, autorité du délégant)

| Dimension | Ce qui existe déjà (`chemin:ligne`) | Règle de liaison F1/F2 (b) |
|---|---|---|
| **Délégant & ring** | `tasks.from_agent` et `tasks.from_ring` enregistrés par `handle_task_assign` (`app/forge_mcp_registry.py:7273-7284,7525-7527`) et restitués par `handle_task_claim` (`L7751-7761`). | Conserver `from_agent` / `from_ring` inchangés ; si la soumission vient de Cowork, tracer `from_agent="cowork"` (ou l'orchestrateur appelant) et `mission_id`. |
| **Agent décidé vs Agent réel (observé)** | `tasks.agent` + dernière entrée `vers` de `tasks.reaffectations` = décidé (`app/forge_mcp_registry.py:6948-6961`). `tasks.executant_observe = {"surface", "pid", "quand"}` = **réel**, écrit au démarrage par `_reclamer → _observer_demarrage → _enregistrer_executant_observe` (`tools/forge_task_executor.py:2432-2455,2680`). Lu en priorité par `handle_task_status` (`app/forge_mcp_registry.py:6935-6947`) ; si absent quand la colonne existe → `"INCONNU"`, jamais le décidé présenté comme réel. | **Correction ciblée à prévoir** : `_manifester_livraison` (`tools/forge_task_executor.py:4967,4990`) lit actuellement `tasks.agent` ; il doit préférer `executant_observe.surface` (sinon `"INCONNU"` + `agent_decide`), afin que le Ledger et le digest Cowork portent l'exécutant réellement observé. |
| **Processus propriétaire & attestation** | `_estampiller_proprietaire` (`tools/forge_task_executor.py:2458-2471`, `exec_pid`, `exec_cree`) + `_attester_par_le_superviseur` / `_identite_executeur` (`L2540-2603`). | Reste exclusivement dans `tasks.db` / `forge_task_executor`. |
| **Worktree isolé & contrat d'écriture** | Préparation + sauvegarde avant rebase : `_preparer_worktree` (`tools/forge_task_executor.py:12124-12157`). Confinement par tâche `nokido_worktrees/taches/<agent>_<court_tache>` + vérification du jeton de garde `tentative == garde` contre les workers zombies : `forge_worktree.cible_ecriture` (`tools/forge_worktree.py:481-556`). Contrôle git sur le seul `workdir` de la tâche : `_fichiers_non_livres` (`tools/forge_task_executor.py:2728-2766`). | Enregistrer `worktree` (ou `source` déjà présent à `tools/forge_task_executor.py:4991`) et le SHA de commit produit dans `context_ledger.meta` ; Cowork ne lit jamais le worktree d'un agent, il résout les livrables par le Ledger (`git://<sha>:<chemin>` ou sauvegarde indexée). |

---

## 6. Reprise, échec, réaffectation

Toute la mécanique de résilience existe déjà autour de `tasks.db` ; elle ne doit être **ni dupliquée ni contournée** par `forge_cowork` ou `forge_task_bus` :

| Cas | Mécanisme canonique existant (`chemin:ligne`) | Comportement attendu côté Cowork & Bus |
|---|---|---|
| **Crash / bail expiré / reprise** | `ensure_lease_schema` (`tools/forge_task_executor.py:411-421` : `lease_until`, `attempt`, `checkpoint`, `progress_at`, `garde`) + `reclaim_expired` (`L1229-1347`). Processus prouvé mort → `mode="interrompue"`, remise `pending` sans consommer `attempt` ; bail expiré sans progression → `attempt + 1`. Au-delà de `_LEASE_MAX_CLAIMS` (`garde`) ou `_LEASE_MAX_ATTEMPTS` (`attempt`) → `status='failed'` (`lease_claims_exhausted` / `lease_attempts_exhausted`). Fencing à la clôture par `COALESCE(attempt,0)=?` (`_mark_done`, `L2831-2839`) et au `governed_edit` (`tools/forge_worktree.py:518-538`). | Transparent pour Cowork : tant que la tâche repasse `pending`/`running` dans `tasks.db`, l'item Cowork reste en cours (`running`), jamais `failed`. |
| **Session perdue / worktree orphelin** | `forge_worktree._clore_tache_session_perdue` (`tools/forge_worktree.py:1017-1074`) : `status='failed'`, `cause_echec='SESSION_PERDUE'` si encore `running`, sans jamais réécrire un état terminal. | Cowork observe `failed` (`cause_echec='SESSION_PERDUE'`), l'inscrit dans son digest et peut proposer une reprise gouvernée ou escalader à l'owner. |
| **Échec classé (faux vert interdit)** | `_clore_delegation` (`tools/forge_task_executor.py:4896-4958`) + `_noter_cause_echec` (`L1670-1682`) + backoff `next_retry_at` (`L428-433,2627-2668,2821`). Aucun `ERR_*`, `LIMITE_TOURS`, `SESSION_EXPIREE`, `NON_LIVRE`, `ILLISIBLE` ne devient `completed`. `handle_task_result` (`app/forge_mcp_registry.py:7888-8007`) refuse aussi d'écraser un `failed`/`cancelled` en base par `done`. | Cowork ne bascule pas tout le projet en `failed` sur une exception isolée (contrairement à `app/forge_cowork.py:309-311` aujourd'hui) : seul l'item en échec terminal est marqué `failed` avec `cause_echec`, les autres items indépendants du backlog restent exploitables. |
| **Relance après RED (`tests_verts`)** | `_tenter_relance_apres_red` (`tools/forge_task_executor.py:4832-4893`, `ensure_relance_schema` `L451-457`) crée une tâche de suite liée par `relance_de` (budget `_MAX_RELANCES_APRES_RED`), puis `failed` définitif + alerte owner. | Avant de déclarer un item `failed` définitif, Cowork suit la chaîne `SELECT id, status FROM tasks WHERE relance_de = ?` : si une suite existe, `execution_task_id` suit la suite active jusqu'à son issue finale. |
| **Réaffectation & re-file non réclamée** | `_reaffecter` (`tools/forge_task_executor.py:11936-12066`) trace `{de, vers, motif, quand, cause, rendu_fichier}` dans `tasks.reaffectations`, interdit le ping-pong, respecte `_reservee_a` / `ring0` / exclusion auteur du lot revu. `refiler_non_reclamees` (`L1030-1101`) re-file les `pending` dont le pouls de boucle est `PERIME` ou refuse. | Même `task_id` dans `tasks.db` : Cowork n'a rien à réassigner ; le nouvel exécutant apparaîtra automatiquement via `executant_observe`. Côté `forge_task_bus`, `reassign_stale` (`app/forge_task_bus.py:297-325`, qui ne filtre que `status='pending'`) reste strictement borné aux demandes de délibération. |

---

## 7. Contrat de non-régression livré (`tests/nr/test_autorite_unique_terminee_nr.py`)

Le NR `tests/nr/test_autorite_unique_terminee_nr.py` (isolé à 100 % sous `tmp_path`, zéro écriture en base réelle) vérifie l'invariant d'autorité unique :

1. **Contrôle positif (VERT attendu)** : `tasks.db` via `tools/forge_task_executor.py:_clore_delegation` peut clore une tâche d'exécution en `completed`.
2. **Sonde `forge_task_bus.set_status` (ROUGE attendu aujourd'hui)** : échoue si `set_status(tid, "done")` passe une tâche `task_type="code"` à `done` dans `agent_tasks` hors `tasks.db`.
3. **Sonde `forge_task_bus.submit_result` (ROUGE attendu aujourd'hui)** : échoue si `submit_result(tid, [...], status="done")` passe une tâche `task_type="devops"` à `done` dans `agent_tasks` hors `tasks.db`.
4. **Sonde `forge_task_bus.forge_review` (ROUGE attendu aujourd'hui)** : échoue si `forge_review(tid, "approved", acteur=ACTEUR_FORGE)` passe une tâche `task_type="code"` à `done` dans `agent_tasks` hors `tasks.db`.
5. **Sonde `forge_cowork.run_once` (ROUGE attendu aujourd'hui)** : échoue si `run_once(pid)` marque une tâche d'exécution (`type="code"`) `done=True` (et le projet `completed`) dans `cowork.db` sans aucune exécution terminée dans `tasks.db`.

Les 4 sondes rouges passent au **VERT** dès que le lot d'implémentation F1/F2 (b) :
- interdit dans `app/forge_task_bus.py` (`set_status`, `submit_result`, `forge_review`) le passage à `done` sur les tâches d'exécution hors `tasks.db` (en renvoyant `False` ou en levant `ValueError`/`PermissionError` sans écrire `status='done'`), et
- retire l'auto-clôture locale des tâches d'exécution dans `app/forge_cowork.py:run_once` pour soumettre vers `tasks.db` et ne projeter `done`/`completed` qu'après confirmation en `tasks.db`.
