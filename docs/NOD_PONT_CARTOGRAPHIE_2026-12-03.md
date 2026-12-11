# Pont Nokido ↔ Nod — cartographie du vivant (03/12/2026)

Consigne owner du 03/12 : cartographier l'existant AVANT toute conception, aucun registre ni orchestrateur parallèle,
nuit de référence sans Nod maintenue, pas de pilote avant sa vérification. Objectif : Nod = capacité cognitive
EXTÉRIEURE persistante du corps, pas un cron qui vide une file.

Niveaux : **DECLARED** (code présent) · **OBSERVED** (vu dans un état ou un journal) · **TEST_VERIFIED** (NR vert,
job_c9854c2bf0dc : 127 verts) · **EFFECT_VERIFIED** (effet mesuré). Sources : job_6163957a0df0, job_c9854c2bf0dc.
Une « extension minimale » ci-dessous est une PROPOSITION, jamais une capacité.

## 1. Producteurs de besoins et signaux (appartiennent à Nokido)

| Mécanisme | Où | Niveau | Note |
|---|---|---|---|
| Soins persistants (douleurs, compteurs de persistance par cycle) | `tools/forge_epistemic_daemon.py:253,345` → `sandbox/self_care_state.json` | OBSERVED | fichier frais (371 s), 12+ entrées ; inbox « SOIN requis persistant 61 cycles » |
| Demande d'organe à bail (issuer, raison, durée, journal ; DEMANDE séparée de la liveness) | `app/forge_organ_demand.py:211 acquerir`, `:251 renouveler`, `:157 poser_etat`, `:182 etat_courant` | TEST_VERIFIED | `test_organ_demand_nr` |
| Intentions à TTL `*.wanted` | `sandbox/*.wanted` (docker, embed, crawl4ai, ollama…) | OBSERVED | 11 fichiers ; plusieurs très anciens (snn 121 j, veille_gh 72 j) : péremption à vérifier |
| Blocage par dépendance | `tasks.status=BLOQUE_PAR_DEPENDANCE` (3), `watch_jobs` (7 au T0) | OBSERVED | |
| Soif épistémique (tension du corps, verdict de juge) | `app/forge_epistemic_veille.py:1056 corps_sous_tension`, `:1314` | DECLARED | en observation (décision 03/12) |

**Extension minimale (proposée)** : une VUE de lecture qui agrège ces producteurs, sans stockage propre, hébergée par
une brique existante (candidates : `forge_organ_demand.etat_courant`, `forge_health_diagnostic`). À trancher.

## 2. Besoin durable ≠ mission déléguée

- **Besoin** : les producteurs du §1 ; Nokido en est propriétaire.
- **Mission** : une ligne de `tasks.db`. Colonnes déjà présentes (OBSERVED, schéma réel) : `lease_until`, `attempt`,
  `exec_pid`, `exec_cree`, `executant_observe`, `progress_at`, `checkpoint`, `reaffectations`, `relance_de`,
  `next_retry_at`, `depend_de`, `from_agent`, `from_ring`.
- Revendication MCP : `app/forge_mcp_registry.py:7864 handle_task_claim` (filtre par agent, admission par lourdeur) —
  DECLARED.
- **Écart OBSERVED** : la mission nod du 24/11 (`job_5289aadc_…`) : `agent` = identité OAuth de nod (juste), mais
  `lease_until`, `exec_pid`, `executant_observe` NULL et `attempt=0`. Le claim MCP ne pose pas le bail.
- **Manque** : aucun lien mission → besoin d'origine. Extension minimale proposée : une référence de besoin portée par
  la mission (colonne additive, patron des ALTER existants).

## 3. Lecture versionnée et réconciliation

| Mécanisme | Où | Niveau |
|---|---|---|
| Lecture conditionnelle par empreinte (`si_etag`, `depuis_etag`) | `app/forge_mcp_registry.py:997`, `forge_token_cache.lecture_conditionnelle` | DECLARED |
| Re-lecture complète de l'état à chaque cycle (level-triggered) | daemon épistémique, `forge_heartbeat.Cadence` | OBSERVED |
| Notification `list_changed` (outils seulement) | `app/forge_tool_scope.py` | DECLARED |
| `resources/subscribe`, notification de ressource | non trouvé dans `tools/forge_mcp_http.py`, `app/forge_mcp_*.py` | absence DECLARED (recherche, pas preuve) |

**Extension minimale proposée** : empreinte (etag) sur la vue du §1, réutilisant `lecture_conditionnelle`. La
notification reste une optimisation ; la vue fait foi.

## 4. Provenance d'exécution

- `_resoudre_executant_reel` (`app/forge_mcp_registry.py:7153`) : l'exécutant réel = celui OBSERVÉ dans
  `executant_observe` — TEST_VERIFIED (`test_executant_observe_nr`, `test_task_status_executant_reel_nr`).
- **Cause de `INCONNU` pour nod (OBSERVED)** : le chemin claim MCP ne remplit pas `executant_observe`.
- **Extension minimale proposée** : au claim, poser `executant_observe` = identité OAuth authentifiée, `lease_until`,
  `attempt+1`, `exec_cree` ; session MCP, instance et hôte en métadonnées (`checkpoint` ou colonnes additives) ; à la
  restitution, vérifier que le restituteur est le revendicateur et que le bail court.
- **Contrainte** : `forge_mcp_registry.py` est un CRITICAL_FILE → dérogation owner (`allow_critical`) requise.

## 5. Capacités de Nod (deux mesures séparées)

- **Abonnement MCP** : le hub journalise `[mcp/initialize] client=… capabilities=[…]` (`tools/nokido_hub.py:3735`) —
  DECLARED. **0 ligne trouvée** dans `logs/hub.log`, `hub_boot`, `hub_crash`, `hub_restart` → **ILLISIBLE** (niveau de
  journal ou autre fichier), pas « nod ne s'abonne pas ».
- **Réveil** : planification interne de nod — DECLARED par nod lui-même (sa réponse M2M du 24/11) ; jamais observée.
- Mesures à faire : trouver où atterrit ce `logger.info`, puis lire la ligne d'une reconnexion de nod (geste owner) ;
  le réveil se mesure seulement après la nuit de référence.

## 6. Observation seule

| Mécanisme | Où | Niveau |
|---|---|---|
| Autorisation en ombre (SHADOW_ALLOW / SHADOW_DENY / AUTHZ_UNKNOWN, journal) | `app/forge_authz_shadow.py` | TEST_VERIFIED (`test_authz_shadow_nr`) |
| post_flight en observation | `app/forge_handoff.py:431` | DECLARED |
| Ring de nod = 1 (peut agir) | consentement tray 24/11 | OBSERVED (fiche de raccordement) |

**Manque** : rien n'impose aujourd'hui « nod analyse et propose, n'agit pas ». Extension minimale proposée : un mode
par client, appliqué par le garde existant (ring / exec_tier), jamais par la politesse de nod. Ce que chaque ring
autorise n'est pas mesuré ici.

## 7. Pilote

Non démarré. Aucune tâche planifiée nod de mon fait. Reprise après la photo T1 du 04/12 et sa vérification.

## Décisions owner attendues (après lecture)

1. Dérogation `allow_critical` pour la provenance au claim (§4).
2. Brique hôte de la vue des besoins (§1).
3. Moyen d'imposer l'observation seule à nod (§6).
4. Reconnexion de nod pour lire ses capacités (§5).
