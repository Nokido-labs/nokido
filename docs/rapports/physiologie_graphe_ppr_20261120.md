# Physiologie du graphe PPR — Étape 1 : Boucles réelles signal → récepteur → réponse → effet

Date : 2026-11-20
Statut : LECTURE SEULE (rapport d'étape 1, décision owner `decision_ppr_saillance_physiologique_2026-11-20.md`)
Sources inspectées :
- `app/forge_endocrine.py` (`DEFAULT_HALF_LIVES` L153-171, `RECEPTORS` L212-231, `NO_RECEPTOR_REASON` L235-246)
- `app/forge_signal_coupling.py` (`SIGNAUX` L107-181, `ORPHELIN_ASSUME` L186-189, `couplage()` L607-693, `findings()` L696-736)
- `app/forge_amygdala.py` (`publish()` L188-202)
- `sandbox/workspace/organ_map_full.json` (carte du corps existante, 16.2 j selon `introspect`)

Règle de provenance :
- **PROVEN** : émission, réception et transduction/effet vérifiés par mesure d'exécution ou NR.
- **OBSERVED** : émission ou lecture constatée en base/log (`emit_signal` / `observe_signal` / `releve_lecture_seule`), sans preuve complète de l'effet en aval.
- **DECLARED** : arête déclarée statiquement dans `RECEPTORS`, `SIGNAUX` ou commentaire/docstring, non encore prouvée en exécution dans cette session.
- **UNKNOWN** : non lu ou non instrumenté dans les fichiers inspectés.

---

## 1. Inventaire des hormones et signaux du bus

### 1.1 Bus endocrinien (`app/forge_endocrine.py`)

| Hormone | Émetteur(s) | Récepteur(s) déclarés (`RECEPTORS`) | Réponse / Effet attendu | Provenance (arête) |
|---|---|---|---|---|
| `INSULIN_VECTORIZATION` (L154, τ=1800s) | `UNKNOWN` (commentaire L35 : quand `pct_chunks_vectorized > 95%`) | `app/forge_rag_warmup.py` (L213) | Réduit la taille de batch GPU (`> 0.4 -> batch / 2`, `forge_signal_coupling.py:9`) | Émetteur : `UNKNOWN` ; Récepteur : `DECLARED` (`forge_endocrine.py:213`) ; Effet : `UNKNOWN` |
| `TSH_VECTORIZATION` (L155, τ=3600s) | `UNKNOWN` (commentaire L37 : quand `pct < 80%`) | `app/forge_rag_warmup.py`, `app/forge_pluripotent_workers.py` (L214) | Boost vectorisation | Émetteur : `UNKNOWN` ; Récepteur : `DECLARED` (`forge_endocrine.py:214`) ; Effet : `UNKNOWN` |
| `CORTISOL_QUOTA_CLOUD` (L156, τ=7200s) | `forge_token_monitor` (usage L99, `DECLARED`) | `app/forge_internal_sampling.py`, `app/forge_endocrine.py` (L215) | Force cascade locale (`forge_llm_router` cité L39, absent de `RECEPTORS`) | Émetteur : `DECLARED` (`forge_endocrine.py:99`) ; Récepteur : `DECLARED` (`forge_endocrine.py:215`) ; Effet : `UNKNOWN` |
| `ADRENALINE_HUB_PRESSURE` (L157, τ=600s) | `forge_coagulation_cascade` (L237, `DECLARED`) | `()` — aucun (L219, assumé L236-239) | Back-pressure daemons (non câblé volontairement) | Émetteur : `DECLARED` (`forge_endocrine.py:237`) ; Récepteur : `DECLARED` (aucun, L219) ; Effet : aucun |
| `LEPTIN_MAILBOX_FULL` (L158, τ=3600s) | `UNKNOWN` (commentaire L42 : `unread_pct > 50%`) | `app/forge_pluripotent_workers.py` (L216) | Purge / alerte mailbox | Émetteur : `UNKNOWN` ; Récepteur : `DECLARED` (`forge_endocrine.py:216`) ; Effet : `UNKNOWN` |
| `DOPAMINE_SUCCESS` (L159, τ=1800s) | `anchor_solution(quality_score>0.85)` (L44, `DECLARED`) | `app/forge_persona_engine.py`, `app/forge_pluripotent_workers.py` (L217) | Priorisation domaines | Émetteur : `DECLARED` (`forge_endocrine.py:44`) ; Récepteur : `DECLARED` (`forge_endocrine.py:217`) ; Effet : `UNKNOWN` |
| `CORTISOL_FRUSTRATION` (L160, τ=3600s) | `forge_motivation.punish` (L160, `DECLARED`) | `app/forge_novelty_search.py`, `app/forge_persona_engine.py` (L218) ; aussi `forge_resource_manager.py`, `forge_organ_pulse.py` (`forge_signal_coupling.py:165`) | Relève attention / durcissement seuils | Émetteur : `DECLARED` (`forge_endocrine.py:160`) ; Récepteur : `DECLARED` (`forge_endocrine.py:218`, `forge_signal_coupling.py:165`) ; Effet : `UNKNOWN` |
| `DIALOGUE_SATISFACTION` (L161, τ=1800s) | Aucun (jamais émise, L241) | `()` — aucun (L220, assumé L240-242) | Réservé AXE 8 | Émetteur : aucun (`OBSERVED` 2026-07-26) ; Récepteur : aucun (`DECLARED`, L220) |
| `NORADRENALINE_PRESSION_RAM` (L164, τ=600s) | Hamilton / pression RAM (L162, `DECLARED`) | `tools/forge_task_executor.py` (L221) | Régulation exécution sous pression RAM | Émetteur : `DECLARED` (`forge_endocrine.py:162`) ; Récepteur : `DECLARED` (`forge_endocrine.py:221`) ; Effet : `UNKNOWN` |
| `CYTOKINE_RSI` (L224) | `forge_self_patcher.transe_de_guerison` (L222, `DECLARED`) | `app/forge_epistemic_veille.py`, `tools/forge_self_patcher.py` (L224) | Léthargie (soif) / mutation (RSI) | Émetteur : `DECLARED` (`forge_endocrine.py:222`) ; Récepteur : `DECLARED` (`forge_endocrine.py:224`) ; Effet : `UNKNOWN` |
| `CORTISOL_EPISTEMIC` (L167, τ=1800s) | `forge_epistemic_veille` (L167, `DECLARED`) | `app/forge_subjective_time.py` (L227) | Arousal temps subjectif | Émetteur : `DECLARED` (`forge_endocrine.py:167`) ; Récepteur : `DECLARED` (`forge_endocrine.py:227`) ; Effet : `UNKNOWN` |
| `adrenaline` (L168, τ=1800s) | `forge_hormones` dual-write / pics SNN, `forge_resource_manager` (L168, `DECLARED`) | `app/forge_cardiac_node.py`, `app/forge_subjective_time.py` (L228) | Chronotrope cardiaque + arousal | Émetteur : `DECLARED` (`forge_endocrine.py:168`) ; Récepteur : `DECLARED` (`forge_endocrine.py:228`) ; Effet : `UNKNOWN` |
| `melatonin` (L169, τ=1800s) | `forge_glymphatic_gc` (L169, `DECLARED`) | `()` dans `forge_endocrine` (L229, assumé L243-245) | Aucun lecteur du registre endocrinien | Émetteur : `DECLARED` (`forge_endocrine.py:169`) ; Récepteur : aucun (`OBSERVED` 18/11) |
| `threat_salience` (L170, τ=120s) | `app/forge_amygdala.py:publish` (L196-198, `DECLARED`) | `app/forge_homeostasis_orchestrator.py` (`FlowRegulator._endocrine_factor`, L230) | Module le seuil de nouveauté ×1.0..1.5 (`forge_endocrine.py:21-22`) | Émetteur : `DECLARED` (`forge_amygdala.py:196`) ; Récepteur : `DECLARED` (`forge_endocrine.py:230`) ; Effet : `UNKNOWN` |
| `reward_salience` (absente de `DEFAULT_HALF_LIVES` et `RECEPTORS`) | `app/forge_amygdala.py:publish` (L196-198, `DECLARED`) | Aucun dans `RECEPTORS` ; `consumers=[]` dans `forge_signal_coupling.py:116-121` | Aucun (orphelin déclaré pour chantier PPR saillance) | Émetteur : `DECLARED` (`forge_amygdala.py:196`) ; Récepteur : aucun (`OBSERVED` 20/11) |

### 1.2 Signaux surveillés par `app/forge_signal_coupling.py` (`SIGNAUX`, L107-181)

- `llama.wanted` (`flag`, `FAIL_OPEN`, L128-134) : consommateurs `forge_resource_manager.py`, `forge_llama_keeper.py`, `forge_health_diagnostic.py` (`DECLARED`).
- `docker.wanted` (`flag`, `FAIL_OPEN`, L135-140) : consommateur `forge_resource_manager.py` (`DECLARED`).
- `rerank.wanted` (`flag`, `FAIL_OPEN`, L141-146) : consommateur `forge_resource_manager.py` (`DECLARED`).
- `lmstudio.wanted` (`flag`, `FAIL_OPEN`, L147-151) : consommateur `forge_resource_manager.py` (`DECLARED`).
- `snn.wanted` (`flag`, `FAIL_CLOSED`, L152-161) : consommateur `forge_resource_manager.py` (`DECLARED`, jamais exécuté car `FORGE_SNN_ENABLED` non posée).
- `self_care` (`fact`, `FAIL_OPEN`, L168-173) : consommateur `forge_autonomous_loops.py` (`DECLARED`).
- `orchestrator_recommendations` (`table`, `FAIL_OPEN`, L174-180) : `consumers=[]`, `ORPHELIN_ASSUME` (L187-188).

---

## 2. Les boucles ouvertes identifiées

1. **Signal sans récepteur (non assumé / à câbler pour PPR)** :
   - `reward_salience` : émis par `app/forge_amygdala.py:196-198` (`publish()`), absent de `forge_endocrine.DEFAULT_HALF_LIVES` et `RECEPTORS`, et déclaré avec `consumers=[]` dans `forge_signal_coupling.py:116-121`.
2. **Signaux sans récepteur (assumés dans `NO_RECEPTOR_REASON` / `ORPHELIN_ASSUME`)** :
   - `ADRENALINE_HUB_PRESSURE` (`forge_endocrine.py:219, 236-239`)
   - `DIALOGUE_SATISFACTION` (`forge_endocrine.py:220, 240-242`)
   - `melatonin` (`forge_endocrine.py:229, 243-245`)
   - `orchestrator_recommendations` (`forge_signal_coupling.py:174-180, 187-188`)
3. **Récepteur sans émetteur / zone sans émetteur** :
   - Zone `go_owner` sans émetteur avant R0-b (mesuré le 20/11, cité dans la consigne).
   - `snn.wanted` (`forge_signal_coupling.py:152-161`) : `FAIL_CLOSED`, dépendant de `FORGE_SNN_ENABLED` posée nulle part.
   - `INSULIN_VECTORIZATION`, `TSH_VECTORIZATION`, `LEPTIN_MAILBOX_FULL` : récepteurs déclarés dans `forge_endocrine.RECEPTORS` (L213-216), émetteurs `UNKNOWN` dans les fichiers inspectés.
4. **Effet jamais relu / transduction non prouvée (`DECOY_LECTEUR_PASSIF` potentiel)** :
   - `forge_signal_coupling.py:660-680` et `findings()` (L709-711) signalent que la majorité des signaux `DECLARED` n'ont pas de `transduce_signal()` prouvant que la lecture produit un effet réel en aval.

---

## 3. Les 5 boucles à fermer en premier (classées par valeur / coût)

| Rang | Boucle à fermer | Ce qu'elle débloque (valeur) | Coût estimé | Preuve de fermeture attendue (mesure ou NR) |
|---|---|---|---|---|
| **1** | `reward_salience` (`forge_amygdala.py:196` → `forge_endocrine.RECEPTORS` → récepteur PPR / saillance) | Ferme la boucle de saillance positive de l'amygdale ; indispensable pour que le PPR module l'attention par récompense et non seulement par menace (`threat_salience`). | Faible (déclaration `DEFAULT_HALF_LIVES` + `RECEPTORS` + 1 lecteur effectif). | `forge_endocrine.orphans()` ne remonte plus `reward_salience` + NR vérifiant `release("reward_salience")` → `read("reward_salience")` → modulation mesurée. |
| **2** | `threat_salience` (`forge_amygdala.py:196` → `forge_homeostasis_orchestrator.FlowRegulator._endocrine_factor`) | Seule boucle déjà câblée pour déplacer un set-point (`forge_endocrine.py:20-22`), mais `forge_signal_coupling.py:122-127` la voit encore `consumers=[]`. | Très faible (aligner `SIGNAUX["threat_salience"]` + instrumenter `observe_signal` / `transduce_signal`). | `forge_signal_coupling.couplage()` passe `threat_salience` à `COUPLE` + `TRANSDUIT` ; NR sur `_endocrine_factor()`. |
| **3** | `CORTISOL_FRUSTRATION` (`forge_motivation.punish` → `forge_novelty_search` / `forge_persona_engine` / `forge_resource_manager`) | Empêche les boucles d'échec silencieuses et les paralysies iatrogènes (`forge_signal_coupling.py:166`) ; régule la sensibilité à l'escalade. | Moyen (unifier les récepteurs entre `forge_endocrine.RECEPTORS` et `forge_signal_coupling.SIGNAUX`, instrumenter `transduce_signal`). | `forge_signal_coupling.couplage()` = `COUPLE` + `TRANSDUIT` sans `DECOY_LECTEUR_PASSIF`. |
| **4** | `NORADRENALINE_PRESSION_RAM` (Hamilton → `tools/forge_task_executor.py`) | Protège le corps contre les OOM en fermant la boucle entre pression RAM mesurée et exécution des tâches. | Moyen (vérifier l'émission périodique 60s et la réaction de `forge_task_executor.py` au-delà de 300s). | Mesure en base `emissions_journal` + NR vérifiant le comportement de `forge_task_executor.py` sous signal actif et sous signal périmé (>300s). |
| **5** | `INSULIN_VECTORIZATION` / `TSH_VECTORIZATION` (`pct_chunks_vectorized` → `forge_rag_warmup.py`) | Régule la charge GPU d'indexation RAG selon l'état réel de vectorisation (évite sur-consommation ou sous-vectorisation chronique). | Moyen (vérifier les émetteurs réels et instrumenter `transduce_signal` dans `forge_rag_warmup.py`). | `forge_signal_coupling.couplage()` = `COUPLE` + `TRANSDUIT` pour `INSULIN_VECTORIZATION`, `HormoneReading.chronic` non bloqué. |
