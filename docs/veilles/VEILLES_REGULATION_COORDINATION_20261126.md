# Veilles régulation & coordination — 26/11 (owner)

Source : analyse externe collée par l'owner le 26/11, verbatim des requêtes et critères ci-dessous.
Cadencement owner : V1+V2 maintenant (Phase A/B) ; V3+V4 après arbitrage Phase B ; V5 en consolidation.

| # | Prio | État | Déclencheur | chain |
|---|---|---|---|---|
| V1 | P0 | INGÉRÉE 26/11 | maintenant | wj_c9f9d943c9 = 0 (vide) → relancée V1a wj_4d7aef80c6 = 1, V1b wj_9eba1f808f = 5 |
| V2 | P0 | INGÉRÉE 26/11 | maintenant | wj_8ea8df2596 = 4 (job_015933a07878) |
| V3 | P1 | EN ATTENTE | après arbitrage Phase B | — |
| V4 | P1 | EN ATTENTE | après arbitrage Phase B | — |
| V5 | P2 | EN ATTENTE | phase de consolidation | — |

## V1 (P0) — Réconciliation level-triggered & stabilité multi-boucles
- Lacune : conflits de régulateurs sur la même ressource dans `forge_resource_manager.py` (Hamilton plancher 60 s,
  éviction dure ≥ 78 %, arbitrage coder/embedder, gel endocrine 1,5 → 0,5 Go) ; oscillations sommeil/réveil.
- Ancres : Anvil (USENIX 2024, `reconcile()` idempotent) ; Janert *Feedback Control for Computer Systems* ;
  Åström & Murray *Feedback Systems* (cascade, anti-windup, hystérésis, découplage d'échelles).
- Requête : `("level-triggered" reconciliation controller Anvil OR Kubernetes) ("cascade control" OR "anti-windup" OR hysteresis) "computer systems" stability`
- Extraire : actionneur à propriétaire unique (un seul contrôleur appelle `/sleep` et `/service/start`) ; découplage
  formel des constantes de temps freinage rapide (exécuteur) / délestage lent (Hamilton).
- Rejeter : Kubernetes cloud multi-nœuds (CRD, etcd, scheduling distribué).

## V2 (P0) — Organic Computing : quand ne pas s'adapter & allostasie
- Lacune : set-points en dur par tissu (`forge_endocrine.py`), pas d'intégrateur qui déplace une consigne ; prouver
  que la régulation coûte moins que le problème (critère L4 Phase B).
- Ancres : Tomforde, Goller — Observer/Controller, *To Adapt or Not to Adapt*, *Beyond Homeostasis*,
  *A Measurement Framework for the Assessment of Self-Adaptation*.
- Requête : `("Organic Computing" "Observer/Controller" Tomforde) ("Beyond Homeostasis" OR "To Adapt or Not to Adapt" OR "self-adaptation" measurement)`
- Extraire : métrique coût/bénéfice d'adaptation (arbitrer les 4 régimes Phase B) ; déplacement borné de consigne
  (gain scheduling / allostasie) stable.
- Rejeter : modèles conceptuels sans équation de coût ni critère d'arrêt.

## V3 (P1) — Stigmergie sur état partagé & champs de pression pour LLM multi-agents
- Lacune : `forge_task_executor.py` lit `fresh_level` (contourne la demi-vie de `forge_endocrine.py`) ; intentions,
  transients, verrous dans 4 lieux (`endocrine_signals`, blackboard, `tasks.db`, `sandbox/*.wanted`).
- Ancres : Pressure Fields & Temporal Decay (Rodriguez, 2026) ; SBP Stigmergic Blackboard Protocol (2026, complément
  de MCP) ; Information Ablation and Closure Thresholds in LLM Multi-Agent (ISAL 2026).
- Requête : `("stigmergy" OR "pressure fields") "temporal decay" "multi-agent" LLM blackboard OR "Stigmergic Blackboard Protocol" OR "information ablation"`
- Extraire : portes à seuils composites (un mauvais signal ne cascade pas) ; ablation soustractive des canaux d'état.
- Rejeter : consensus LLM à la place de la validation déterministe (AST/tests).

## V4 (P1) — Allocation décentralisée de tâches par hormones (AHS / Task Window)
- Lacune : `_reaffecter`, `_ORDRE_REPLI`, `_SURFACES_INDISPONIBLES`, quotas par modèle, baux, `reclaim_expired`.
- Ancres : Artificial Hormone System (AHS / DodOrg), Uwe Brinkschulte (Francfort), extension Task Window : eager
  value, hormones suppressor/accelerator, self-healing, fenêtre glissante.
- Requête : `"Artificial Hormone System" Brinkschulte "task window" OR DodOrg "eager" "suppressor" task allocation self-healing`
- Extraire : formule d'eager value pondérée par capacité réelle + task window bornée → score homogène auditable sur
  `tasks.db`.
- Rejeter : couche matérielle temps réel (NoC / FPGA / cœurs embarqués).

## V5 (P2) — Éco-lois SAPERE pour unifier les fichiers d'état et TTL
- Lacune : `*.wanted`, `veto_sommeil/*.json`, `baux_priorite/*.json`, `regulation_evinces.json`,
  `surfaces_indisponibles.json`, `endocrine_signals`, chacun son format, son lecteur, sa purge.
- Ancres : SAPERE (Zambonelli, Castelli, Mamei) — espace LSA, éco-lois Bonding, Aggregation, Decay, Spreading.
- Requête : `SAPERE "eco-laws" Zambonelli "LSA" bonding aggregation decay middleware coordination`
- Extraire : réduire les 6+ registres à une table SQLite typée sous 3 lois (Bond, Aggregate, Decay), provenance tracée.
- Rejeter : couche spatiale/IoT distribuée.
