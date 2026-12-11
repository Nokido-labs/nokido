# Audit lecture seule — Lacunes transverses cognition (18/11/2026)

Objet : recenser l'existant avant d'inscrire à la roadmap 3 hypothèses avancées par le contradicteur ChatGPT (retirées du statut de lacunes établies).
Périmètre : lecture seule via les outils du hub (`introspect`, `get_file_skeleton`, `read_function_body`, `rag` limit 3) et `organ_map_full.json`. Aucun nouvel organe proposé.

---

## Hypothèse 1 — Registre de fiabilité MESURÉE par modèle et par classe de tâche

**Statut : PARTIEL** (corrigé le 18/11 après contradiction, auparavant « GAP PROUVÉ » à tort). Des briques réelles existent (scores fournisseurs `forge_quota_tracker`, `effet_effort` de `tools/forge_free_tier_census.py:787` testé par `tests/nr/test_census_dimensions_nr.py:86-93`) ; une matrice vivante `(modèle × classe de tâche)` n'est pas démontrée DANS LE PÉRIMÈTRE INSPECTÉ, ce qui ne prouve pas son absence ailleurs.

### Porteurs existants vérifiés
- `app/forge_quota_tracker.py` (`_provider_score`, L273–L295 ; `capacite_observee`, L643–L686) :
  - `_provider_score(provider)` lit `provider_scores` (`ttft_ms`, `grade`, `status`, `measured_at`, `priority`) **par fournisseur**, sans dimension « classe de tâche » ni taux de réussite par modèle.
  - `capacite_observee(provider)` suit les en-têtes HTTP de quota restant et leur fraîcheur (`FRAICHE` / `PERIMEE` / `INCONNU`), pas la fiabilité fonctionnelle.
- `%NOKIDO_ROOT%/sandbox/surfaces_indisponibles.json` (8890 car.) :
  - Registre déclaratif/incident des **indisponibilités** et motifs d'échec par surface/modèle (ex. `MISTRAL` bloqué pour fabrication mesurée le 15/11, `CODEX`, `OPENCODE:*`, `AGY:*` `status: ok`), sans matrice systématique par classe de tâche.
- `tests/nr/test_census_dimensions_nr.py` (repéré via `rag`, commit `e9707fb40`) :
  - Teste `effet_effort(m, mesure...)` avec des champs `tache`, `effort`, `cout_usd`, `latence_ms`, `reussi` (non lu en entier ; signale une mesure d'effort côté census, pas un registre vivant de routage par modèle × classe de tâche).

### Ce qui a été cherché et où
- `introspect("registre de fiabilite mesuree par modele et par classe de tache")` : aucun module dédié retourné (seul `tools/forge_memory_staleness.py:259` sur le symbole `classe`).
- `app/forge_cognitive_router.py` (`_select_model`, L100–L118) et `app/forge_quota_tracker.py` : aucune table `(modèle, classe_tâche) -> fiabilité`.

---

## Hypothèse 2 — Contribution d'un organe mesurée par ABLATION (qualité, latence, coût)

**Statut : UNMEASURED** (corrigé le 18/11, auparavant « GAP PROUVÉ » à tort). Aucun protocole d'ablation trouvé dans les outils examinés ; `introspect`, un `rag` limité à 3 résultats et les 100 premières lignes de `organ_map_full.json` ne démontrent pas l'absence d'un protocole ailleurs.

### Porteurs existants vérifiés
- `tools/forge_organ_loop_test.py` (`Probe`, `run`, `main`) :
  - Sonde de boucle vérifiant que les organes importent et répondent (`live` ou non), sans protocole d'ablation (désactivation d'un organe pour mesurer le delta qualité/latence/coût).
- `tools/forge_regulation_replay.py` (signalé par `introspect` : définition `cout` L650, organe `SN vegetatif (autonome)`) :
  - Replay de régulation ; non identifié comme banc d'ablation d'organes.
- `tools/forge_swebench_modal.py` (`solve_instance`, `main`) :
  - Runner SWE-bench sur Modal, sans instrumentation d'ablation d'organes Nokido.
- `app/forge_llm_router.py` (procédure `bbc0ec202a1c` via `introspect`) :
  - Mesure le TTFT aux 3 sites d'appel après réponse réussie, pas l'ablation d'un organe.

### Ce qui a été cherché et où
- `introspect("contribution organe mesuree par ablation qualite latence cout")` : aucun module d'ablation retourné.
- `rag(limit=3, "ablation organe qualite latence cout bancs de biais")` : aucun résultat d'ablation d'organe.
- `%NOKIDO_ROOT%\sandbox\workspace\organ_map_full.json` (L1–L100) : recense les modules par organe (`Memoire (hippocampe/RAG)`, `SNC (cerveau/moelle/SNP)`), sans métrique d'ablation.

---

## Hypothèse 3 — Politique de recrutement : choix du modèle selon la fonction cognitive et sa fiabilité mesurée

**Statut : PARTIEL** (corrigé le 18/11, auparavant « GAP PROUVÉ » à tort). Limite PROUVÉE pour ce sélecteur précis (`forge_cognitive_router._select_model`, l.100-118 : table de backends fixe, sans fiabilité mesurée) ; les autres chemins de sélection et d'affectation de Nokido n'ont pas été examinés : pas de généralisation.

### Porteurs existants vérifiés
- `app/forge_cognitive_router.py` (`_select_model`, L100–L118 ; `route_task`, L359–L502) :
  - `_select_model(complexity, ring, task)` choisit un backend statique selon `ring == 0` (`"local"`), `_requires_cloud_capability(task)` (`"litellm_cloud"`), puis un dictionnaire fixe `{"simple": "onnx_local", "technical": "ollama", "strategic": "litellm_cloud"}`.
  - `route_task` orchestre les piliers (Modality, AMI Configurator `task_type`, MPC/MCTS, Capability, Context Pruning, Security-Aware, Fallback) sans consulter de fiabilité mesurée par modèle ni de fonction cognitive.
- `app/forge_routing_decision.py` (`RoutingDecision`, L50–L119) :
  - Contrat de sortie d'un routeur (`route`, `provider`, `confidence`, `uncertainty`, `margin`, `should_escalate`), sans politique de recrutement liée à une fiabilité mesurée.
- Décision owner du 6/11 (`rag`, `chunk:mem_f7611df72065` — `decision_classer_la_tache_modeles_gratuits_2026-11-06`) :
  - Pose la règle de classer la **tâche** (sujet privé → local/sans rétention ; sinon free tier d'abord), ce qui est une politique de **confidentialité/coût**, pas un recrutement par `(fonction cognitive × fiabilité mesurée)`.

### Ce qui a été cherché et où
- `introspect("politique de recrutement choix du modele selon fonction cognitive et fiabilite mesuree")` : pointe vers `tools/forge_gordon.py:88` (`politique`) et `forge_cognitive_router.py`, sans porteur de recrutement par fiabilité mesurée.
- `app/forge_cognitive_router.py` et `app/forge_routing_decision.py` lus par `get_file_skeleton` + `read_function_body`.
