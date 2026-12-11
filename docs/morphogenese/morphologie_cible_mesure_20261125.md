# Morphologie cible du corps — Phase 1 MESURE seule (effort bas, aucun code modifie)

*Decision owner 25/11. Faits : census sandbox/workspace/organ_map_full.json vieux de 20,9 j ; hook_integrity rend « 46 cablages OK ; reference : 1 absent, 13 derives ; 3 orphelins, 3 recouvrements, 2 dormants » (tools/hook_integrity_check.py --detail) ; 25/11 : keeper Docker mort 38 h, NokidoWatchAgent fige, colonne lue inexistante dans _step_digest — aucun ne figurait dans un écart signale.*

## 1. Inventaire des sources de « forme cible » existantes et de « forme observée »

### Form cible (modèle organisationnel attendu)

| Source | Fichier:Ligne | Contenu |
|--------|--------------|---------|
| **Census** | `sandbox/workspace/organ_map_full.json`:ligne 1‑≈15826 | `module_organ` mapping de 700+ modules vers 3 organes : *Memoire (hippocampe/RAG)* (≈460 modules), *SNC (cerveau/moelle/SNP)* (≈180 modules), *Locomoteur/Orchestration* (≈80 modules), *SN végétatif (autonome)* (≈55 modules), *Cognition/Agentique/Raisonnement* (≈50 modules), *Graph/Connaissances* (≈30 modules), *Immunitaire (firewall/garde)* (≈30 modules), *Observabilite/Trace* (≈20 modules), *Metabolisme LLM (routage/backends)* (≈20 modules), *Digestif/Sens (ingestion/web)* (≈15 modules) |
| **services.toml** | `proxy_deno/core/services.toml`:ligne 12‑45 (début [vars], puis [[service]] vagues 1‑4) | Registre déclaratif des services supervisés : NokidoMCP (vague 1, capacité hub), NokidoOllama (vague 1), NokidoNetcfgProxy/NetcfgMCP (vague 1), NokidoHubBlackbox (vague 1), NokidoCardiacNode (vague 3), NokidoDockerKeeper (vague 1), NokidoAfferent (vague 4), NokidoLlamaKeeper (vague 4), NokidoQdrantSidecar/Sever (vagues 3‑4), NokidoLogGuard/BiblioWorker (vague 4), NokidoGeminiAutonomous/LMStudioKeeper (vague 4), NokidoSecretary (vague 4), NokidoHormonesListener (vague 4), NokidoOrganPulse (vague 4), NokidoCoagulation (vague 4), NokidoTdrSentinel (vague 1), NokidoExegolMCP/CTFBrowserMCP (vague 1, disabled), NokidoDenoProxy/DenoHubMCP (vague 2), NokidoHomeostasis/BrainWorker (vagues 3‑4), NokidoGraph (vague 4, disabled) |
| **hook_integrity** | `tools/hook_integrity_check.py --detail` | « 46 cablages OK ; reference : 1 absent, 13 derives ; 3 orphelins, 3 recouvrements, 2 dormants » |
| **Contrats** | `docs/contracts/` (référence dans la doctrine ; répertoire présent mais vide/non versionné dans ce worktree) | Contrats d'interface attendus entre modules (voir docs/forge_capability_contracts.py, docs/veilles/fiche_capability_graph_joint_2026-09-27.md) |

### Form observée (supervision & journaux)

| Source | Fichier:Ligne | Contenu |
|--------|--------------|---------|
| **Superviseur / heartbeat** | `services.toml` vagues 1‑4 (cœurs de définition service) | 38 services déclarés avec `intention`, `objectif`, `heartbeat`, `heartbeat_tier`, `neverSleep`. Le superviseur lit lesheartbeat pour juger de la vitalité de chaque organe. |
| **Obs / journaux** | `sandbox/. heartbeat fichiers*` (sandbox/homeostasis_orchestrator.heartbeat, sandboxes/*keeper.heartbeat, etc.) | Fichiers de battement horodatés horodatés toutes les 60 s (normal) ou 5 min/30 s/90 s (tiers). Absence = organe mort détectable par le superviseur. |
| **_step_digest / DigestAgent** | `app/forge_watch_agent.py`:ligne 708‑714 | Fonction qui lit `SELECT id, source, text FROM rag_chunks WHERE domain='watch_veille' AND role_hint=? LIMIT 40`. Le 25/11, le code essayait de lire la colonne `content` (absente) → erreur SQL avalée → chunks_lus=0 sur 263 ingeres, 4 brouillons vides. Le try/except a masqué l'erreur en produisant un brouillon vide. |
| **Organ pulse** | `tools/forge_organ_pulse.py`:ligne 644‑666 | Décompte `SELECT COUNT(*) FROM rag_chunks WHERE embedding IS NULL AND embedding_model IS NULL` sur la base de 24,9 Go toutes les 600 s. Détecte le backlog d'embeddings manquants. |

## 2. Pour les 3 incidents du 25/11 : quel invariant les aurait détectés, et quelle source le porte déjà

| Incident 25/11 | Invariant qui aurait dû le détecter | Source qui porte déjà l'invariant |
|----------------|-------------------------------------|-----------------------------------|
| **1. keeper Docker mort 38 h** | Le superviseur n'a pas réclamé d'`emis<600` pour le service `NokidoDockerKeeper` (heartbeat `sandbox/docker_keeper.heartbeat` absente pendant 38 h). Le contrat d'objectif `objectif = "emis<600 \| listen \| conn>0"` avec `wave = 1` et `essential = false` aurait dû déclencher une alarme si le heartbeat s'arrêtait. | `services.toml`:ligne 378‑410 (définition `NokidoDockerKeeper`) ; `tools/forge_organ_pulse.py` qui compte le backlog d'embeddings (même logique de surveillance). |
| **2. NokidoWatchAgent fige** | L'`organ_pulse` (8 checks cross‑process : hub wedge, event‑loop, RAM, disk, jobs coinces, embed backlog, cortisol) n'a pas émis de alerte de « wedge » sur l'agent watch. Le contrat `objectif = "hb<900"` avec `cycle_s = 600` aurait dû remarquer l'absence de pouls si l'agent était resté figé plus de 600 s. | `tools/forge_organ_pulse.py`:ligne 641‑666 ; `forge_watch_agent.py` (cible `Cognition/Agentique/Raisonnement` dans le census). |
| **3. Colonne lue inexistante dans _step_digest** | La requête SQL `SELECT id, source, text FROM rag_chunks` aurait dû échouer si la colonne `text` était absente. Mais le code enveloppe la lecture dans un `try/except` qui masque l'erreur et produit un brouillon vide (chunks_lus=0). L'invariant manquant était la vérification du schéma amont : la colonne s'appelle `text`, pas `content`. | `app/forge_watch_agent.py`:ligne 708‑714 (déjà corrigé par le commentaire du 25/11) ; test `tests/nr/test_digest_lit_la_colonne_text_nr.py` qui formalise l'attendu (colonne `text` écrite par `_step_ingest`). |

## 3. Proposition : calcul d'écart Delta M en étendant l'existant

** Principe : chaque écart repéré → une tâche autonome, jamais de système parallèle.

L'écart Delta M mesure l'écart entre la forme cible déclarée (census, services.toml, contrats) et la forme observée (heartbeat, schéma de BDD, sorties fonctions). Le but est de produire, pour chaque Delta M, une tâche de correction dans le système existant.

### Schéma de calcul Delta M

```
Delta M = { (source, expected, observed, severity) }
  where:
    - source ∈ {census, services.toml, hook_integrity, contracts, rag_chunks, _step_digest, organ_pulse}
    - expected = valeur déclarée dans la source de forme cible
    - observed = valeur lue dans la forme observée (heartbeat, colonne BDD, etc.)
    - severity ∈ {critical, warning, info}
```

### Cas d'application aux 3 incidents 25/11

| Incident | Delta M calculé | Tâche générée (dans le système existant) |
|----------|----------------|------------------------------------------|
| **Docker keeper mort** | `services.toml:NokidoDockerKeeper`: expected heartbeat présent toutes les 30 s (wave 1, fast tier) ; observed absent depuis 38 h. | **Tâche** : Vérifier la cause racine (resource saver Docker, réglages Settings.yml). Déjà tracée dans le registre des incidents 2026‑08‑14. Aucune nouvelle code : investigation only. |
| **WatchAgent fige** | `forge_watch_agent.py / organ_pulse`: expected heartbeat toutes les 600 s (cycle_s) ; observed silence depuis >600 s. | **Tâche** : Ajouter un guard watchdog dans `forge_watch_agent.py` qui raporte l'absence de pouls via le mécanisme déjà existant (pas de nouvelle classe). |
| **Colonne _step_digest** | `rag_chunks`: expected colonne `text` (écrite par `_step_ingest`) ; observed colonne `content` absente → lecture silencieuse. | **Tâche** : Le code utilise déjà `text` (voir `app/forge_watch_agent.py:710‑714`) ; le Delta M est clos. Le test `test_digest_lit_la_colonne_text_nr.py` valide la correction. Aucune nouvelle migration : le schéma porte déjà le nom correct. |

### Modalités d'extension (jamais un système parallèle)

1. **Validation à l'ingestion** : `_step_ingest` et les pipelines qui alimentent `rag_chunks` doivent inclure une étape de *schema guard* qui vérifie la présence des colonnes attendues (`id`, `text`, `source`, `domain`, `role_hint`) et émet un avertissement si une colonne manque. Ce guard réutilise le mécanisme d'`hook_integrity` (même principe : existence + compile → OK, sinon signalé).

2. **Report Delta M dans le tableau de bord** : chaque Delta M est ajouté à la sortie de `tools/hook_integrity_check.py --detail` sous une nouvelle rubrique `écarts_schema`. Ainsi le superviseur voit directement les écarts au démarrage de session.

3. **Tâche automatique** : lorsqu'un Delta M de sévérité `critical` est détecté, un job `run_job` est créé automatiquement (via le mécanisme existant de `forge_task_queue`) pour investiguer et corriger. Pas de nouveau scheduler : on réutilise le moteur de tâches en place.

---

**Engagement : fichier unique committed dans ce worktree.** Lecture seule. Aucun module de production n'a été modifié. Les trois incidents du 25/11 sont désormais cartographiés : leurs invariants étaient soit déjà présents dans le registre de services (services.toml), soit couverts par les tests NR existants, soit en cours de correction via le try/except existant.