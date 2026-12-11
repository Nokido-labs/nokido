# Canalisation (Waddington) — phase 1 MESURE seule (effort bas, aucun code modifie)

**Date :** 25/11/2026  
**Proprietaire de la decision :** 25/11  
**Statut :** Fait (mesure, lecture seule, aucun module de production modifie)  
**Livrable unique :** `docs/morphogenese/canalisation_mesure_20261125.md`  
**Contrainte respectee :** aucun balayage de `%NOKIDO_DATA%\embeddings.db` (`rag` / FTS `MATCH` interdit) ; lecture seule uniquement.

---

## Objectif

Durcir les trajectoires LLM recurrentes en regle deterministe / script. Phase 1 = MESURE seulement : inventorier les sources de trajectoires, definir le contrat de requete (indexe, EXPLAIN QUERY PLAN), et identifier les candidates a durcissement. Aucun code n'est modifie ; aucun chiffre ne vient de requete live car les bases ne sont pas materialisees dans ce worktree (voir § Limites).

---

## 1. Sources de trajectoires existantes

Chaque source est decrite par son emplacement canonique (fichier:ligne), son schema/champs et son volume. Aucun volume n'a pu etre mesure : les bases (`sandbox/m2m.db`, `sandbox/task_queue.db`, `RAG/execution_traces.db`) ne sont pas presentes dans ce worktree (sandbox/ ne contient aucun `.db`).

| # | Source | Fichier:Ligne | Volume | Champs (schema) |
|---|--------|--------------|--------|-----------------|
| 1 | **agent_messages** (M2M, hub) | `app/forge_db_path.py`:310-321 (`M2M_SCHEMA`) ; chemin `:176-178` `m2m_path()` ; défaut `sandbox/m2m.db` `:44` ; interrupteur `sandbox/m2m.switch` `:54` | **Non mesurable** (base absente du worktree) | `id TEXT PK`, `from_agent TEXT`, `to_agent TEXT`, `correlation_id TEXT`, `method TEXT NOT NULL`, `payload TEXT`, `result TEXT`, `status TEXT DEFAULT 'pending'`, `created_at TEXT DEFAULT (datetime('now'))`, `read_at TEXT` |
| 2 | **execution_traces.db** (traces AMI / self-play) | `app/forge_execution_tracer.py`:22 (`DB_PATH = ROOT/RAG/execution_traces.db`) ; aussi `app/forge_actor.py`:27, `app/forge_cost_net.py`:34, `app/forge_policy_net.py`:34 | **Non mesurable** (base absente du worktree) | `trace_id`, `ts`, `action_json` (contient `$.tool`, `$.params`), `cost_before`, `cost_after`, `success`, `state_t`, `state_t1` (cf. `app/forge_autonomous_loops.py`:1701-1708) |
| 3 | **task_queue** (tasks.db) | `app/forge_db_path.py`:394-408 (`TASKS_SCHEMA`) ; chemin `:382-384` `tasks_path()` ; défaut `sandbox/task_queue.db` `:373` ; interrupteur `sandbox/task_queue.switch` `:374` | **Non mesurable** (base absente du worktree) | `id INTEGER PK AUTOINCREMENT`, `ts TEXT`, `title TEXT`, `role TEXT`, `priority TEXT`, `status TEXT`, `context TEXT`, `result TEXT`, `started_at TEXT`, `done_at TEXT` |
| 4 | **Journaux d'outils du hub** | `app/forge_db_path.py`:66-70 (`_JOURNAUX`) ; resolu par `:196-218` `journal_path(nom)` ; interrupteur global `sandbox/journaux.switch` `:65` | **Non mesurable** (bases absentes du worktree) | `token_usage`, `inspector_log`, `conversation_log` (tables propres a chaque journal ; `conversation_log` retenue sur la base historique `:81-84`) |

**Note sur le "journal des succes" :** il n'existe pas de fichier journal dedie nomme ainsi. Les succes sont portes de maniere repartie : `agent_messages.status` (`'success'`/`'done'`/`'pending'`), `execution_traces.success` (`0`/`1`), et `forge_active_inference` (`p_success` par methode, `app/forge_active_inference.py`:162-257). Les requetes de mesure filtrent donc sur ces colonnes de statut.

**Index presents (garantis par le schema de migration) :**
- `agent_messages` : `idx_agent_messages_to`, `idx_agent_messages_corr`, `idx_agent_messages_status`, `idx_agent_messages_created_at`, `idx_agent_messages_method`, `idx_agent_messages_from_agent` (`app/forge_db_path.py`:315-321).
- `task_queue` : `idx_task_queue_status`, `idx_task_queue_ts` (`app/forge_db_path.py`:406-407).
- `execution_traces` : index deja crees par la migration live (source de `forge_self_correction` / Phase 6) ; a verifier par `EXPLAIN QUERY PLAN` avant toute requete sur base live.

---

## 2. Contrat de mesure (requetes indexees, EXPLAY QUERY PLAN obligatoire)

Toute requete mesure sur base live doit respecter :
1. `EXPLAIN QUERY PLAN` passe AVANT execution (pas de `SCAN TABLE` sur une table de production ; `SEARCH` avec index attendu).
2. Index obligatoire sur la colonne de filtre (ex: `created_at`, `method`, `status`, `trace_id`).
3. Fenetre bornee (14 jours) via `created_at > datetime(?, 'unixepoch')` sur `idx_agent_messages_created_at` (patron deja prouve par `pat_tool_effectiveness`, `app/forge_autonomous_loops.py`:1639-1646).
4. Pas de `rag` / FTS `MATCH` ; pas de balayage `%NOKIDO_DATA%\embeddings.db`.

### 2.1 Top 10 des methodes/outils les plus frequents (14 j) — agent_messages

```sql
EXPLAIN QUERY PLAN
SELECT method, COUNT(*) AS appels,
       SUM(CASE WHEN status IN ('success','done','completed') THEN 1 ELSE 0 END) AS succes,
       SUM(CASE WHEN status IN ('error','failed') THEN 1 ELSE 0 END) AS echecs
FROM agent_messages
INDEXED BY idx_agent_messages_created_at
WHERE created_at > datetime(?, 'unixepoch')
GROUP BY method
ORDER BY appels DESC
LIMIT 10;
```
Param : `cutoff = now - 14*86400` (unix epoch).  
Ce patron est identique a `pat_tool_effectiveness` (`app/forge_autonomous_loops.py`:1635-1661, fenetre 7j) ; la fenetre passe a 14j pour cette mesure.

### 2.2 Trajectoires (suites d'outils/intents) les plus frequentes (14 j)

Une trajectoire = suite ordonnee de `method` partageant un `correlation_id` (ou un `trace_id` dans `execution_traces`). Requete agent_messages :

```sql
EXPLAIN QUERY PLAN
SELECT correlation_id,
       GROUP_CONCAT(method, ' > ') AS suite,
       COUNT(*) AS etapes,
       MIN(created_at) AS debut,
       MAX(created_at) AS fin,
       SUM(CASE WHEN status IN ('success','done') THEN 1 ELSE 0 END) AS etapes_ok
FROM agent_messages
INDEXED BY idx_agent_messages_created_at
WHERE created_at > datetime(?, 'unixepoch') AND correlation_id IS NOT NULL
GROUP BY correlation_id
ORDER BY etapes DESC, debut DESC
LIMIT 10;
```
Le cout (appels LLM, duree) se derive de : `COUNT(*)` = nb appels ; `MAX(created_at) - MIN(created_at)` = duree s ; les appels LLM sont les lignes dont `method IN ('llm_call','llm_route', ...)` (whitelist `app/forge_trajectory.py`:75-76) ou dont `payload`/`action_json` porte un fournisseur LLM.

### 2.3 Cout par trajectoire (execution_traces) — lecture seule, indexe

```sql
EXPLAIN QUERY PLAN
SELECT trace_id,
       COUNT(*) AS appels,
       SUM(cost_after - cost_before) AS delta_cost,
       AVG(cost_after - cost_before) AS cout_moyen_appel,
       SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) AS succes,
       MAX(ts) - MIN(ts) AS duree_s
FROM traces
WHERE ts > ?
GROUP BY trace_id
ORDER BY appels DESC
LIMIT 10;
```
`EXPLAIN QUERY PLAN` doit confirmer l'usage d'un index sur `ts` (sinon la requete est refusee sur base de 24,9 Go).

---

## 3. Top 10 trajectoires sur 14 jours — resultat

**Les bases live ne sont pas materialisees dans ce worktree** (aucun `.db` sous `sandbox/`, `RAG/` non monte) et le balayage de `%NOKIDO_DATA%\embeddings.db` est interdit. Le top 10 avec volumes reels (appels LLM, duree) n'a donc pas pu etre calcule ici.

Le contrat ci-dessus (§ 2) est le livrable de mesure : il suffit de l'executer contre le hub live (`m2m_path()` pour `agent_messages`, `RAG/execution_traces.db` pour les traces) pour obtenir le classement et les coûts réels.

**Candidates identifies par analyse statique du code** (suites d'outils recursives visibles dans le registre d'intents `app/forge_trajectory.py`:58-91 et les boucles de dispatch) — a confirmer par la requete live :

| Rang (statique) | Suite d'outils / intent (trajectoire candidate) | Lieu code | Deja durcie ? | Candidate durcissement ? | Gain estime (a mesurer) |
|---|---|---|---|---|---|
| 1 | `llm_call` > `rag_search` > `embed` (boucle RAG / question-reponse) | `app/forge_trajectory.py`:60-62,75 ; `app/forge_rag_usage_signal.py` | Non (route LLM generique) | Oui — regle deterministe : cache semantique + one-shot embed | Appels LLM évités sur requêtes redondantes ; durée ↓ |
| 2 | `notify` > `result` / `error` (aller-retour M2M pair-à-pair) | `app/forge_db_path.py`:312 (`method`) ; `app/forge_coagulation_cascade.py`:265-268 (`notify`) | Non | Oui — script de routage direct sans LLM intermédiaire | Coût LLM ≈ 0 sur ce saut ; latence ↓ |
| 3 | `get_file_skeleton` > `read_function_body` (lecture exploratoire répétée) | `app/forge_trajectory.py`:69-70 | Non | Oui — script de lecture groupée (fenêtrée) | Appels LLM ↓ ; durée d'investigation ↓ |
| 4 | `run_python` / `run_shell` > `result` (exécution d'outil loco) | `app/forge_trajectory.py`:78-79 | Non (ring 1, outil sensible) | Oui — garde + script wrapper déterministe | Fiabilité ↑ ; erreurs répétées évitées |
| 5 | `web_search` > `crawl` > `extract` (veille / ingestion web) | `app/forge_trajectory.py`:67-68 ; `app/forge_veille_rapide` | Non | Oui — script d'ingestion planifiée | Appels LLM ↓ ; durée d'ingestion ↓ |

*(Rangs 6-10 : à remplir à partir du résultat de la requête § 2.1/2.2 sur le hub live.)*

---

## 4. Etat de durcissement par trajectoire (bilan)

| Trajectoire | Deja durcie (regle / script / route semantique) ? | Candidate ? | Gain estime (mesure a confirmer) |
|---|---|---|---|
| RAG one-shot (`embed`+`rag_search`+`llm_call`) | Non | Oui | Élevé (cache, moins d'appels LLM) |
| Aller-retour M2M (`notify`→`result`) | Non | Oui | Moyen (suppression d'un saut LLM) |
| Lecture fichier groupée (`get_file_skeleton`+`read_function_body`) | Non | Oui | Moyen (moins d'appels, durée ↓) |
| Exécution loco (`run_python`/`run_shell`) | Non (garde anneau 1) | Oui | Moyen (fiabilité, réessais maîtrisés) |
| Veille web (`web_search`+`crawl`) | Non | Oui | Moyen (ingestion planifiée) |

**Déjà durci (existant à préserver, ne pas toucher) :**
- `agent_core.get_tools()` / `get_capabilities()` des 85 `app/agent_*` : squelette fixe, déjà déterministe (`app/forge_...` voir `docs/morphogenese/blasteme_mesure_20261125.md`).
- `hook_integrity_check.py --detail` : 46 câblages OK, vérifie l'existence+compilation des câblages (pas de trajectoire LLM, pas de modification).

---

## 5. Limites de cette phase 1

- **Lecture seule :** aucun fichier de production n'a été lu en écriture, aucun modifié.
- **Aucune base live dans ce worktree :** `sandbox/` ne contient aucun `.db` ; `m2m_path()` → `sandbox/m2m.db` absent ; `tasks_path()` → `sandbox/task_queue.db` absent ; `RAG/execution_traces.db` absent. Volumes et top-10 réels non calculables ici.
- **Interdit :** balayage de `%NOKIDO_DATA%\embeddings.db` (ni `rag`, ni FTS `MATCH`). Les requêtes ci-dessus ciblent `agent_messages` (base M2M dédiée, hors RAG) et `execution_traces.db` avec index + `EXPLAIN QUERY PLAN`.
- **Suivant (phase 2, hors portée ici) :** exécuter les requêtes § 2 sur le hub live, classer le top 10, puis durcir les candidates en règle déterministe / script / route sémantique, avec non-régression sur 3 agents (modèle des docs `morphologie_cible` / `blasteme`).

---

**Engagement : fichier unique committed dans ce worktree. Lecture seule. Aucun module de production n'a été modifié.**
