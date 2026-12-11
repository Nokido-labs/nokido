# Pont Nokido ↔ Nod — architecture intégrée (v1, 03/12/2026)

Suite de `docs/NOD_PONT_CARTOGRAPHIE_2026-12-03.md`, consigne owner du 03/12. Aucun organe parallèle ; rien qui active
Nod ni ne change le comportement du corps pendant la nuit de référence. Niveaux : **DECLARED** (code présent) ·
**OBSERVED** (vu en état/journal) · **TEST_VERIFIED** (NR vert) · **EFFECT_VERIFIED** (effet mesuré) ·
**PROPOSÉ** (conception, aucune capacité). Preuves : job_6163957a0df0, job_c9854c2bf0dc (127 NR verts),
job_f498a7a885cf, job_b55d7cf00e7c, job_c4bb85262d1c.

**Revue owner du 03/12 (confrontation au code vivant).** Corrections intégrées ci-dessous : fencing = `garde` et non
`attempt` ; principal authentifié ≠ `executant_observe` ; claim atomique de bout en bout et `args.agent` neutralisé ;
restitution contrôlée avant tout effet ; soif épistémique ajoutée ; raccord au P1 interoceptif ; observation seule par
ACTION ; borne STALE avec l'âge écoulé. Dérogation `allow_critical` : NON accordée. Pièces de revue :
`docs/revues/nod_contrat_mission_2026-12-03/`.

**2e revue owner du 03/12 (SHA 858988409198).** Dérogation toujours NON accordée. Quatre clôtures demandées et
instruites en v3 (§5) : course de la restitution, cycle du bail avec reprise réelle, lien besoin → mission, exceptions
du NR. Et une mise en garde de fond, retenue telle quelle : **trois réussites distinctes** — (1) rendre le contrat de
mission sûr, (2) construire le pont corps ↔ Nod, (3) démontrer un agent cognitif persistant mobilisé par les signaux du
corps. Ce document avance (1), prépare (2), **ne démontre pas (3)**. Le pont sert l'organisme ; il n'est pas l'organisme.

**Principe.** L'organisme produit ses signaux, calcule son rythme, possède ses besoins. Une mission est une délégation
révocable ; Nod est une capacité cognitive extérieure, mobilisée quand le corps le juge pertinent. Une notification
réveille, elle ne transporte jamais la vérité : on relit l'état.

## 1. Vue physiologique des besoins — projection de lecture

Aucun stockage propre : une fonction de lecture sur les producteurs, recalculée à la demande. C'est le **P1 déjà
planifié** de `docs/INTEROCEPTION_ENDPOINTS_PLAN.md` (« vue interoceptive read-only avec états triés et scopes RBAC ») :
le pont s'y inscrit, aucune définition concurrente. Hôte à instruire : un adaptateur de LECTURE isolé dans
`forge_health_diagnostic`, qui ne déclenche jamais `run_cycle()` (coûteux) ; pas `forge_organ_demand`, producteur
spécialisé qui « ne décide rien ».

| Classe (jamais fusionnées) | Source | Identité source | État lu | Révision | Niveau source |
|---|---|---|---|---|---|
| BESOIN_PHYSIOLOGIQUE (soin) | `sandbox/health_diagnostic.json` (`gaps`), via `_interoceptive_split(ecrire=False)` (`forge_epistemic_daemon.py:291`) ; persistance lue dans `self_care_state.json` | clé de lésion (hash) | défaut PRÉSENT dans le diagnostic courant + âge et lisibilité du diagnostic ; `n` = persistance (compteur dérivé, ne prouve pas la présence) | horodatage du diagnostic + `n` | DECLARED (fonction) / OBSERVED (17 compteurs) |
| AFFÉRENCE COGNITIVE (soif) | même `_interoceptive_split(ecrire=False)` : clé `soif` | question liée à la lésion | mécanisme à comprendre ; coexiste avec le soin du même défaut, jamais fusionnée | idem | DECLARED |
| DEMANDE_ORGANE (bail) | `forge_organ_demand` : tables `organ_demandes`, `organ_etats`, `organ_demandes_journal` | ident du bail + `issuer` | actif / expiré ; état d'organe, UNKNOWN au-delà de 900 s (`:77`) | rowid du journal | TEST_VERIFIED |
| INTENTION (TTL) | `sandbox/*.wanted` | nom de fichier | horodatage ou motif dans le fichier | mtime | OBSERVED (11) |
| MISSION_BLOQUÉE (symptôme, pas besoin) | `tasks.status=BLOQUE_PAR_DEPENDANCE`, `watch_jobs` | id de tâche / job | cause (`DEP_INCONNUE`, `DEP_GATED`…) | `updated_at` | OBSERVED |

Inhibitions lues à côté, jamais fondues dans le besoin : pause endocrinienne (`forge_endocrine_system.py:272`),
tension du corps (`forge_epistemic_veille.py:1055`), dérive d'intention (`forge_intention_gate.py`), budget de repos
« intention ou sommeil ». Toutes DECLARED ici.

**Règles de normalisation (sans résolution inventée)** — PROPOSÉ :
- `_interoceptive_split` toujours en `ecrire=False` dans la projection : une lecture ne remet jamais à zéro un compteur ;
- un défaut ne compte comme présent que s'il figure dans le diagnostic courant ; diagnostic périmé ou illisible ⇒
  `INCONNU`, jamais le dernier connu ;
- état par LISTE BLANCHE : `ACTIF` seulement si la source le prouve ; source illisible → `INCONNU` ; intention plus
  vieille que son TTL → `PÉRIMÉE` (jamais besoin actif : snn.wanted 121 j, veille_gh 72 j) ; inhibée → `INHIBÉE` avec
  l'inhibiteur nommé ;
- provenance conservée telle quelle (producteur, identité source, révision) ; dédoublonnage seulement à l'intérieur
  d'une source, jamais entre classes ;
- aucune échelle de priorité commune : les sévérités des sources ne sont pas comparables, la vue les rend brutes
  (intensité ≠ priorité) ;
- version de la vue = empreinte des couples (source, identité, révision) triés ; lecture conditionnelle par
  `forge_token_cache.lecture_conditionnelle` (DECLARED, `forge_mcp_registry.py:997`).

Exposition : en lecture seule par le hub (candidat DECLARED : `hub action=alertes`, contenu à lire avant décision).

## 2. Régulation self-triggered — trois échéances distinctes (PROPOSÉ)

Briques existantes : tick du cœur adaptatif (`forge_cardiac_node`, lu par `Cadence._accorder`, TEST_VERIFIED par
`test_cadence_reprend_apres_reveil_nr`) ; `Cadence.differer` ; persistance par cycle et escalade sur transition
(`forge_epistemic_daemon`, DECLARED) ; recul exponentiel borné `next_retry_at` (`forge_task_executor.py:436`, DECLARED).

**(a) Réobservation d'un signal s** (appartient à l'observateur, jamais à Nod) :
`T_obs(s) = clamp(T_min, T_max(s), T_base(s) / (1 + α·u(s) + β·c(s)))`
- `u` = incertitude : âge relatif de la dernière mesure, dispersion récente, `INCONNU` ⇒ u maximal ;
- `c` = coût de l'ignorance : sévérité × vitesse de dégradation mesurée ;
- **plancher anti-Zeno** `T_min` = période du tick du cœur (jamais plus vite que le cœur) ;
- **plafond de fraîcheur** (corrigé, revue owner) : `T_reste(s) = T_STALE(s) − âge(s) − marge(s) − retard_ordo`, où
  `âge` = âge ACTUEL de la mesure et `retard_ordo` = retard d'ordonnancement MESURÉ (écart entre échéance et tick
  réel). Si `âge ≥ T_STALE` ⇒ état `STALE` ; si `T_reste < T_min` ⇒ état `DUE` (réobservation immédiate, ou
  `INFEASIBLE` si le tick ne peut pas la servir). Jamais de clamp qui masquerait ces états : sinon
  `T_obs = min(T_reste, max(T_min, T_base/(1+α·u+β·c)))`.
- α, β, `T_base` et les marges ne sont pas calibrés : d'où la prévision seule.

**(b) Traitement d'un besoin b** (appartient au corps) : `T_trait(b) = t_apparition + budget(sev, classe)` ;
dépassement ⇒ escalade (transition existante), puis owner. Un besoin n'est clos QUE par réobservation de sa source
(REQUESTED ≠ ACHIEVED), jamais par la fin d'une mission.

**(c) Décision de solliciter Nod** : vraie seulement si (1) aucun organe ne porte de remède au besoin, (2) le besoin
demande de la cognition (analyse, synthèse, proposition), (3) `T_trait` approche, (4) disponibilité de Nod MESURÉE,
(5) budget/quota tenu — la condition (4) étant ILLISIBLE aujourd'hui, (c) reste INHIBÉE tant que la disponibilité
n'est pas mesurée, jamais supposée ; avec hystérésis (pas de re-sollicitation pour le même besoin avant `T_obs`). Nod ne fixe
jamais (a) ni (b) : ses sorties sont des propositions.

Mise en route : d'abord en PRÉVISION SEULE (patron AWS) — journaliser `T_obs`, `T_trait` et la décision (c) calculés,
sans agir, et comparer aux faits.

## 3. Autorité et observation seule — garde côté hub, par identité

DECLARED : ring par identité (`_resolve_ring`, `nokido_hub.py:1295`) ; ring minimal par outil `_TOOL_MIN_RING`
(`forge_mcp_registry.py:1826`, défaut 3 ; filtre `:2175`) ; autorisation en ombre `forge_authz_shadow` (TEST_VERIFIED,
mais n'IMPOSE rien). Nod = ring 1 (OBSERVED) : il atteint tout outil dont le ring minimal est ≥ 1. **Le ring 1 ne peut
donc pas porter « observation seule ».**

PROPOSÉ — politique orthogonale au ring, au même point de contrôle que le ring (dispatch `tools/call`) :
- `mode=observation` attaché à l'IDENTITÉ OAuth (configuration hub, pas déclaration de Nod) ;
- allowlist PAR (outil, action), jamais par nom d'outil : `hub`, `memory`, `task`, `rag` ont des actions hétérogènes ;
  outil ou sous-action non classé = REFUS ;
- **lecture sans effet** (admise seulement après lecture de son handler) : candidats `introspect`, `read_function_body`,
  `get_file_skeleton`, `blackboard_read_zone`, `rag action=search`, la vue interoceptive ;
- **proposition cognitive inerte** : un chemin dédié, sans exécution ni installation (candidat existant :
  `blackboard_propose_fact`, handler à vérifier) ;
- **refus** : `query` (son handler accepte des mutations SQL), `task` claim/result (mutation d'état ; la restitution
  déclenche scorecard, dep_manager `dry_run=False`, notification, RAG) tant qu'un chemin purement propositionnel n'est
  pas garanti ; écriture (`governed_edit`), exécution (`run`, jobs), ordres, services, cycle de vie, toute mutation ;
- `forge_authz_shadow` reste l'instrument de MESURE (« SHADOW, ne refuse RIEN »), pas le garde ;
- **contournement ring 1 à vérifier** : le garde se place là où l'identité est résolue, devant TOUTES les branches —
  handlers `handle_*`, proxy Docker (`forge_mcp_registry.py:1567-1579`, branche qui a déjà court-circuité
  `_TOOL_MIN_RING`), outils dynamiques, code-mode et routes HTTP du hub accessibles à l'identité OAuth ;
- **preuve de refus** : erreur nommée + ligne de journal ; un NR par branche et par action refusée, en ring 1.

## 4. Nod, agent cognitif persistant — cible, palliatif, et trois propriétés mesurées séparément

Les missions ne sont qu'UN mécanisme de délégation ; elles ne sont pas le système nerveux. Trois fonctions distinctes :

| Fonction | Ce que c'est | État |
|---|---|---|
| 1. Perception persistante | Nod reste relié à la projection interoceptive (§1) et reçoit ou réobserve ses changements de révision | NON DÉMONTRÉE |
| 2. Mobilisation cognitive | Nod juge quand un changement mérite analyse, synthèse ou proposition ; il ne transforme pas chaque signal en tâche | PROPOSÉ |
| 3. Délégation et action | mission avec `besoin_ref`, bail, fencing ; l'autorité d'agir reste côté Nokido (§3, §5) | CONTRAT PRÉPARÉ (v3, non appliqué) |

**Architecture CIBLE (perception).** La projection du §1 est versionnée (révision + empreinte, lecture `ecrire=False`).
Nod tient une session ouverte et relit la projection QUAND sa révision change. La notification n'est qu'une
optimisation de latence : elle réveille, elle ne porte pas l'état ; Nod relit par révision (`si_etag`, différentiel).
Constat sur le vivant : le hub n'a ni `resources/list|read|subscribe` (`nokido_hub.py`, `tools/forge_mcp_http.py`), et
`initialize` annonce `listChanged: False` (`forge_mcp_http.py:435`). Il a en revanche des flux SSE vivants
(`hormones_stream` → `subscribe_event_queue`, abonnement `swarm_bus`). La cible est donc une EXTENSION de cette
plomberie (ressource interoceptive + `notifications/resources/updated`), pas un canal neuf. Côté Nod : capacité
d'abonnement ILLISIBLE (initialize du 24/11 hors fenêtre de journal) — à mesurer à la reconnexion, après T1.

**PALLIATIF (réveil planifié).** Tant que le hub ne notifie pas et que l'abonnement de Nod est ILLISIBLE, Nod se
réveille par sa propre planification, lit la projection et prend éventuellement une mission. Assumé comme palliatif :
**un polling périodique n'est jamais compté comme preuve de perception persistante**, même s'il « attrape » les signaux.

**Trois propriétés, trois mesures, jamais fusionnées :**

| Propriété | Mesure | Ce qui NE la prouve PAS |
|---|---|---|
| Disponibilité | session MCP de l'identité ouverte, dernière requête (`sandbox/hub.log*`) ; taux de présence sur la nuit | une mission réussie une fois |
| Réception autonome | pour chaque changement de révision (horodaté par le producteur) : délai jusqu'à la 1re lecture de CETTE révision par Nod ; lectures corrélées aux changements, latence ≪ période de réveil, peu de lectures à révision inchangée | des lectures à intervalle fixe non corrélées aux changements (= polling, classé palliatif) |
| Mobilisation cognitive | part des changements perçus suivis d'une décision journalisée (analyser / ignorer motivé) ; propositions UTILES, rattachées au besoin par `besoin_ref` et suivies d'un effet observé | le nombre de missions prises |

Chaîne d'attribution visée : signal physiologique → besoin (`producteur`, `identite`, `revision`) → mission
(`besoin_ref`) → proposition → effet observé → résolution éventuelle du besoin (révision suivante chez le producteur).
Une proposition peut aussi naître SANS mission, par le chemin inerte du §3.

## 5. Contrat de mission

Colonnes déjà là (OBSERVED, schéma réel) : `lease_until`, `attempt`, `exec_pid`, `exec_cree`, `executant_observe`,
`progress_at`, `reaffectations`, `relance_de`, `next_retry_at`. Calcul de l'exécutant réel TEST_VERIFIED
(`test_executant_observe_nr`, `test_task_status_executant_reel_nr`).

Écarts (code lu) : claim non atomique (`forge_mcp_registry.py:7977`, `WHERE id=?` seul) ; claim sans identité, bail ni
tentative ; restitution (`:8008`) sans contrôle du restituteur, du bail ni du fencing. Mission nod du 24/11 : champs
vides (OBSERVED).

PROPOSÉ (diff prêt, non appliqué : `C:/tmp/drafts/nod/diff_contrat_mission_registry.md` ; test rouge
`C:/tmp/drafts/nod/test_contrat_mission_mcp_nr.py`, 4 rouges pour la bonne raison) :
- **v2 après revue owner** (pièces : `docs/revues/nod_contrat_mission_2026-12-03/`) ;
- constat aggravant : filtre du claim `args.get("agent") or agent` (`:7882`) — tout appelant revendique les missions
  d'une autre identité ; corrigé : filtre = principal authentifié, `args.agent` différent refusé hors ring 0 ;
- claim = section critique `BEGIN IMMEDIATE` : revalidation de l'admission (lourdes recomptées), puis UNE écriture
  `WHERE id=? AND status='pending' AND upper(agent)=…`, validée seulement si une ligne exactement ;
- fencing = `garde` (contrat de `forge_task_executor.ensure_lease_schema`, +1 par claim) ; `attempt` intact ;
- `detenteur` = principal authentifié (champ neuf) ; `detenteur_declare` = instance, session, tentative, pid, hôte
  DÉCLARÉS ; `executant_observe` reste l'exécutant observé au démarrage, non écrit par le claim ;
- restitution : contrôle détenteur → bail → fencing (absent = refus) au tout début du handler, AVANT validation M2M,
  séparation, gates, scorecard, dep_manager, notification et RAG ; consommation du bail par compare-and-set (une
  restitution répétée ou concurrente échoue) ; écriture finale conditionnée à la garde consommée ;
- historique (`detenteur` NULL) : inchangé, sauf mission `claimed` déjà réaffectée ⇒ `PROPRIETAIRE_NON_PROUVE`.
- Survie du besoin : la mission porte une référence au besoin (à ajouter) ; expiration de bail ⇒ la mission revient
  en file par le réconciliateur existant (à identifier, aucune boucle neuve) ; le besoin vit dans son producteur.

**v3 après la 2e revue** (pièces mises à jour dans `docs/revues/nod_contrat_mission_2026-12-03/`) :
- formulation exacte : **revendication atomique** — la candidate est choisie hors transaction ; la revalidation et
  l'écriture conditionnelle sous `BEGIN IMMEDIATE` empêchent deux gagnants. Ce n'est pas une sélection transactionnelle ;
- **restitution sans fenêtre d'effets** : le contrôle initial ne fait que NOMMER un refus (aucune écriture) ;
  l'acceptation est l'écriture conditionnelle `status='claimed' AND detenteur AND garde AND lease_until > maintenant`,
  qui pose le résultat durablement ; quality gate, scorecard, `dep_manager` (`dry_run=False`), notification et RAG
  sont DÉPLACÉS après elle. Échec de l'écriture ⇒ rollback, refus nommé, aucun effet. NR : le réconciliateur reprend
  la mission PENDANT la séparation des pouvoirs ⇒ `MISSION_NON_EN_COURS`, zéro effet ;
- **cycle du bail** : renouvellement = `task action=renouveler` (mêmes colonnes et même durée que
  `forge_task_executor.touch_progress` : `progress_at`, `lease_until`, `checkpoint`, `_LEASE_DURATION_S`), sous le
  détenteur ET la garde courants, par écriture conditionnelle ; reprise = `forge_task_executor.reclaim_expired`
  (`_EN_VOL` inclut `claimed`, bail échu ET progression périmée ⇒ `pending`, `attempt+1` ; `garde ≥ 8` ⇒ file morte).
  Il tourne en production : boucle de l'executor (`:13007`, `:13065`), journaux `[lease] mission REPRISE/INTERROMPUE/
  FILE MORTE` jusqu'au 30/11 (job_0d34495d67b2) — observé sur `running` seulement ; sur une mission `claimed` du
  registre : TEST_VERIFIED (vrai `reclaim_expired` dans le NR), pas encore OBSERVED. Bail et progression écrits au
  format de l'executor (comparaison en chaînes) ;
- **lien besoin → mission** : `besoin_ref` optionnel `{producteur, identite, revision}` posé par `assign` (forme
  invalide ⇒ `BESOIN_REF_INVALIDE`, avant écriture), rendu par `claim`. Tâches ordinaires inchangées ;
- **trou trouvé en route** : `assign` faisait `INSERT OR REPLACE` sur un `task_id` existant — une mission en vol
  repassait `pending`, détenteur et garde effacés. Refus `TASK_ID_EN_VOL` ;
- **NR** : schéma de preuve identifié (`reel` / `repli`, testé) sans `except` ; import restreint à
  `ModuleNotFoundError` du chemin lui-même, au moins un module exigé ; colonnes par `PRAGMA` (plus d'`except
  OperationalError`). Preuve job_46ff3d4a8174 : 18/18 sur la copie, 16 rouges sur le vivant ; exécution COMBINÉE
  UNIQUE (NR existants + délégation adaptée + contrat) : 76 passed.

**v4 après la 3e revue** (intention validée par l'owner : « la v3 ne dérive plus » ; dérogation toujours non
accordée) : `assign` vérifie l'absence de mission en vol DANS la transaction de persistance (`BEGIN IMMEDIATE`, aucune
fenêtre ; NR avec le vrai `_reclamer` de l'executor intercalé) ; schéma MCP de `task` complété (`renouveler`,
`fencing`, `checkpoint`, `besoin_ref`, déclarations du preneur) ; `_duree_bail_s` ne se replie que si le module
executor est absent ; incident `governed_edit` : cause = troncature silencieuse à 16 000 caractères dans
`tools/hub_middleware.py` (tous les outils du hub), correctif proposé = refus nommé. Preuve job_06660280d27b : contrat
22/22, combinée 80 passed, middleware rouge → vert. Ordre maintenu : T1, puis veilles par le pipeline, puis décision
owner sur l'application.

## 6. Protocole expérimental

Nuit 1 (03→04/12) sans Nod actif, NON réévaluable. Rien de ce document n'est appliqué. Nod n'est pas reconnecté.
Instruments prêts : `C:/tmp/baseline_T0_nuit1.py` / `C:/tmp/baseline_T1_nuit1.py`, T0 pris (14:25). Tableau par
nuit : activations autonomes, missions exécutées/bloquées, effets, coût LLM, interventions owner.

## Ordre de réalisation (après vérification de la nuit de référence)

1. T1 + vérification de la nuit 1.
2. Contrat de mission (dérogation owner sur le diff) + NR.
3. Garde d'observation seule par identité + NR de refus — AVANT toute mission confiée à Nod.
4. Vue physiologique (projection) dans la brique hôte + empreinte + exposition en lecture.
5. Échéances (a)(b)(c) en prévision seule, journalisées.
6. Mesures Nod : capacités à `initialize` (reconnexion), disponibilité.
7. Pilote nuit 2 : Nod en observation seule, sollicité par (c). Comparaison des deux nuits.

Arbitrages owner du 03/12 : vue = P1 interoceptif, adaptateur de lecture isolé dans le diagnostic ; observation seule
= allowlist stricte par action, refus par défaut ; fencing absent = refus pour toute mission du protocole ; nuit de
référence intacte. Reste à décider : dérogation `allow_critical` après revue du diff v3. Contraintes maintenues :
aucune modification de `forge_mcp_registry.py`, aucune reconnexion de Nod, nuit de référence inchangée avant T1.
