# Revue — contrat de mission MCP (v4, 03/12/2026, après la 3e revue owner)

**Rien n'est appliqué.** `app/forge_mcp_registry.py` et `tools/hub_middleware.py` sont INTOUCHÉS (empreinte en octets
identique avant et après chaque preuve). Pas de reconnexion de Nod, nuit de référence inchangée. Dérogation
`allow_critical` : non demandée par ce document, décision owner.

Pièces :
- `contrat_mission.diff` — diff unifié du registre + adaptation de 2 NR de délégation ;
- `nr_contrat_mission_mcp.py` — NR du contrat (22 tests), à placer en `tests/nr/test_contrat_mission_mcp_nr.py` ;
- `hub_middleware.diff` + `nr_hub_middleware_jamais_tronquer.py` — incident de troncature (ci-dessous) ;
- architecture : `docs/NOD_PONT_ARCHITECTURE_2026-12-03.md` (§4 cible ≠ palliatif, §5 contrat).

Ce travail avance (1) **contrat de mission sûr** et prépare (2) **le pont**. Il ne démontre pas (3) **un agent
cognitif persistant** (§4 de l'architecture).

## Les quatre points de la 3e revue

| # | Demande | Réponse v4 | Test |
|---|---|---|---|
| 1 | `assign` : vérification `TASK_ID_EN_VOL` sur une connexion fermée, puis `INSERT OR REPLACE` sur une autre — un claim peut s'intercaler | La vérification est déplacée DANS la persistance : `BEGIN IMMEDIATE` (verrou d'écriture pris avant de lire), `SELECT status`, refus nommé ou `INSERT OR REPLACE`, jusqu'au `commit` existant. Plus aucune fenêtre | `test_assign_ne_peut_pas_ecraser_un_claim_executor_intercale` : le VRAI `forge_task_executor._reclamer` prend la mission au dernier instant avant la persistance (là où la v3 avait déjà vérifié) ⇒ `TASK_ID_EN_VOL`, mission `running` intacte. `test_pendant_la_persistance_d_assign_aucun_claim_ne_s_intercale` : un `_reclamer` concurrent pendant la transaction est bloqué par le verrou (garde de non-régression ; vert aussi sur le vivant, dont l'écriture implicite tient déjà le verrou après l'INSERT) |
| 2 | Schéma MCP de `task` incomplet, description encore `assign\|claim\|result\|status` | Description : `renouveler`, le contrat (principal authentifié, fencing exigé par `result` et `renouveler`). Propriétés déclarées : `fencing`, `checkpoint`, `besoin_ref` (`producteur`, `identite`, `revision` requis), `instance`, `session`, `tentative`, `pid`, `hote` (marquées DÉCLARATIONS non vérifiées) | `test_le_schema_mcp_de_task_expose_le_contrat` (lit le dict de l'outil `task` dans le source, sans instancier le hub) |
| 3 | `_duree_bail_s` : `except ImportError` trop large | `import nokido_agent.tools.forge_task_executor` ; repli sur `TASK_LEASE_DURATION_S` SEULEMENT si `ModuleNotFoundError` nomme ce module ou ses paquets. Dépendance cassée dans l'executor, `ImportError`, attribut disparu : l'erreur remonte | `test_duree_du_bail_jamais_masquee_par_une_dependance_cassee` (valeur nominale = `_LEASE_DURATION_S` ; `psutil` manquant ⇒ remonte ; module absent ⇒ repli) |
| 4 | Incident `governed_edit` (troncature à 16 000) | **Cause trouvée** : `tools/hub_middleware.py`, `sanitize_string` (l. 273) coupait toute chaîne d'argument > `MAX_STRING_LEN = 16_000` avec un avertissement au journal seul. Tous les outils du hub étaient exposés (un `run code` aurait exécuté du code coupé). `governed_edit` relisait ce qu'il avait REÇU, d'où « relecture disque identique ». Correctif proposé : refus nommé `STRING_TROP_LONG`, jamais de mutation | Reproduction sur le vivant : 26 148 caractères envoyés ⇒ `ok=True`, 16 000 rendus, aucune erreur. `nr_hub_middleware_jamais_tronquer.py` : rouge sur le vivant, 2/2 avec le correctif |

Conséquence du point 4 à trancher par l'owner : aujourd'hui, tout argument de plus de 16 000 caractères est tronqué en
silence ; après correctif, il est refusé. Un appelant qui envoyait de gros contenus (livrable `task result`, code)
perdait déjà des données sans le savoir ; il recevra désormais un refus. Ces pièces ont été publiées en morceaux de
moins de 13 000 caractères pour cette raison, puis comparées au banc.

## Preuve d'exécution — job_06660280d27b

Banc hors dépôt `C:/tmp/drafts/nod/` (`blocs_contrat_mission.py`, `build_and_prove.py`, `nod_patch_plugin.py`). La
copie patchée est chargée sous le nom du module ; le fichier vivant n'est jamais écrit.

| Exécution | Vivant | Copie patchée |
|---|---|---|
| NR du contrat (22) | 19 rouges, 3 verts (schéma de preuve identifié, historique inchangé, verrou pendant la persistance) | **22/22** |
| NR existants claim/result (10 fichiers) | 58/58 | 56/58 (les 2 de délégation qui revendiquaient pour autrui) |
| Délégation ADAPTÉE (`{}, "WORKER", 1`) | 16/16 | 16/16 |
| **Exécution COMBINÉE UNIQUE** (NR existants, délégation adaptée, contrat ; une invocation, `--rootdir` + `pyproject.toml` du dépôt) | — | **80 passed**, JUnit `C:/tmp/drafts/nod/combine_junit.xml` |
| NR middleware (2) | 1 rouge | 2/2 |

Pièces publiées identiques au banc (job_1cf5c5388316) : diff `3a3e1a088556`, NR `5dac2ecbb955`, diff middleware
`8479ece042d1`, NR middleware `5e14be827612` (sha256, 12 premiers caractères, fins de ligne LF).

Note de revue : le fichier NR vit sous `docs/revues/` (pièce de revue, collectée par aucune suite) ; il est suivi par
git dans le sous-module `Nokido`, branche `alpha`.

## Limites dites

- **Réconciliateur en production** : `reclaim_expired` tourne dans la boucle de l'executor (`:13007`, `:13065`) ;
  journaux `[lease] mission REPRISE / INTERROMPUE / FILE MORTE` jusqu'au 30/11 (job_0d34495d67b2), sur des missions
  `running`. Sur une mission `claimed` du registre : TEST_VERIFIED, pas OBSERVED.
- `reclaim_expired` exige bail échu ET progression périmée ; un détenteur qui renouvelle sans progresser réellement
  n'est pas détecté (même limite que pour l'executor).
- Mission historique `claimed` sans détenteur et jamais réaffectée : acceptée comme avant. Réaffectée ⇒
  `PROPRIETAIRE_NON_PROUVE`.
- `besoin_ref` POINTE vers le producteur ; le registre ne vérifie pas que le besoin est vivant.
- `manage_task` (`app/forge_meta_tools.py`) porte sur une AUTRE table (`agent_tasks`) : hors de ce contrat.
- Nouveau verbe `renouveler` : à inscrire dans l'allowlist par action de l'identité Nod (§3 de l'architecture) quand
  elle sera écrite.
