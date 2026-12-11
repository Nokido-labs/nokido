# Moisson des intentions owner : carte des organes et plan d'exécution (21/11/2026)

Lot J, taille L, **lecture seule**. Rien n'a été écrit en base et aucune moisson n'a été lancée.

**Intention servie (owner, 21/11).** Les conversations (conv_claude, conv_agy, conv_codex, conv_gemini, bientôt ChatGPT) contiennent des demandes de roadmap et des pistes de réflexion qui n'existent nulle part ailleurs. Il faut les faire remonter dans la roadmap, c'est-à-dire le SSoT. Chacune doit garder sa provenance (conversation, date), être dédupliquée et être proposée à l'owner.

**Méthode de lecture.** Le code a été lu en natif ou par `get_file_skeleton`. Sur la base vivante `RAG/embeddings.db` (47,5 Go), trois lectures seulement :
- `sqlite_master` ;
- `EXPLAIN QUERY PLAN`, qui donne le plan sans exécuter la requête ;
- **un** parcours borné de l'index `idx_rag_chunks_ingested_at`, limité à 600 000 lignes et coupé à 45 s par un `progress_handler`.

Aucun `COUNT(*)`, aucun `LIKE`, aucun `RAGEngine`. Les artefacts ont été datés par `stat` sur le disque du corps (`%NOKIDO_ROOT%`).

Conventions : **OBSERVÉ** = lu ou mesuré. **DÉDUIT** = raisonné à partir de l'observé. **ILLISIBLE** = n'a pas pu être lu.

---

## 0. Ce qu'il faut retenir

1. **Le passage nocturne du registre balaie toute la base.** `forge_intent_verifier.py --registre` est lancé chaque nuit par `proxy_deno/core/supervisor.ts:2537-2552`. Sa lecture des conversations (`tools/forge_intent_verifier.py:323-326`) est `WHERE source LIKE 'conv_%' OR source LIKE 'agy%'`. Le plan observé est **`SCAN rag_chunks`** sur 47 Go. Durée mesurée : 22:00:45 → 22:05:54 le 21/11 (`sandbox/jobs/job_282a9859acb6.log`), même ordre de grandeur les 19 et 20/11. C'est exactement ce que la consigne interdit, et cela tourne toutes les nuits.
2. **Le même passage perd presque tous les tours owner, sans le signaler.** `_RE_TOUR_OWNER` (`tools/forge_intent_miner.py:70-71`) est compilée **sans `re.M`**. Le mineur s'en sert ligne par ligne, et là elle fonctionne. Le vérificateur, lui, l'applique avec `split` sur le chunk entier (`tools/forge_intent_verifier.py:332`). Test hors base (OBSERVÉ) : un fragment `conv_claude_m` (`"[user] 2026-11-21\n…"`) donne 0 morceau, une fenêtre multi-tours en donne 0 aussi, et seul un chunk d'**une seule ligne** est découpé. DÉDUIT : les 349 « demandes distinctes » du 21/11 ne viennent que des chunks d'une ligne. Le corpus Claude épuré (`conv_claude_m`, la source active depuis le 14/10) ne contribue rien.
3. **Le corpus n'est pas figé.** Les familles `conv_claude_m`, `conv_codex` et `conv_agy` sont ingérées chaque nuit vers 03:00 ; dernière ingestion le 21/11 à 03:02. L'impression « corpus arrêté au 22/08 » s'explique ainsi (DÉDUIT) : le dernier `demandes_verifiees.json` date du 13/10, et son `revu_le` maximal vaut 1787326728, soit le **21/08/2026**. Ce sont les *dates de demande* de cet artefact qui s'arrêtent au 21/08, parce que les fenêtres d'avant octobre ne portaient pas de `created_at` exploitable. L'ingestion, elle, continue.
4. **La provenance n'existe nulle part dans la chaîne.** `_enonces` ne sélectionne même pas `source` (`:324`). Le registre inscrit un texte avec des dates et des « surfaces », jamais l'identifiant de conversation (`:1054-1056`). Le mineur ne garde que la *famille* (`source.split("/")[0]`, `:248`).
5. **Le registre et la roadmap ne sont pas reliés.** Les demandes orphelines sont inscrites en `[A TRIER]` dans la zone `demandes_owner`. La roadmap se lit dans `architecture_rules` (category `roadmap`), dans `roadmap` et dans `active_bugs`. Aucun organe ne fait passer une entrée de `demandes_owner` à un item de roadmap. De plus, la déduplication du registre ne consulte pas la zone `roadmap` (`:1027`).

---

## 1. Carte des organes (fichier:ligne)

| Organe | Lit | Comment (plan observé) | Produit | Dernière exécution (artefact) |
|---|---|---|---|---|
| `tools/forge_intent_miner.py` `extraire()` :191-291 | `RAG/embeddings.db` (`RAG_DB` :45), tours `[user]/[human]/[user_explicit]` (:70-74), lus ligne par ligne (:209-227) ; `git log` (:169-188) | `SELECT source, text FROM rag_chunks WHERE domain = 'conv' AND text IS NOT NULL` (:195-197) → **`SEARCH rag_chunks USING INDEX idx_domain (domain=?)`**. La requête est indexée mais lit tout le domaine `conv` d'un coup (`fetchall`), y compris les fenêtres gelées `active=0` | `sandbox/intentions.json` (:46, avec `--extract` :312-315) : signatures `action:cible`, occurrences, familles, couverture git, portée courte/longue | **13/10/2026 17:13** (426 Ko) : 47 788 chunks, 34 007 tours owner, 682 intentions ; familles conv_claude 455, desktop 433, agy 81, gemini_web 27, gemini 8. Ni `conv_claude_m` ni `conv_codex` |
| `tools/forge_archaeology_conversations.py` `crosswalk()` :96-128 | `IM.extraire()` (:62-67) et `sandbox/archaeology.json` (:49, 1 732 modules, vestiges) | Hérite de la requête du mineur, aucune requête propre | `sandbox/conversation_code_crosswalk.md` (:50) : IMPLEMENTED / PARTIAL / VESTIGE / NOT_FOUND | crosswalk **16/08/2026 10:19** ; archaeology.json **15/08/2026** |
| `tools/forge_intent_verifier.py`, mode par défaut `_main_enonces` :1067-1111 | `_enonces()` :309-334, puis index inversé du dépôt `_index()` :123 | `SELECT text, created_at FROM rag_chunks WHERE source LIKE 'conv_%' OR source LIKE 'agy%'` (:323-326) → **`SCAN rag_chunks`** (table entière) | `sandbox/demandes_verifiees.json`, `docs/demandes_graph.mmd` | **13/10/2026 17:22** : 236 demandes (ANCRE 53, PRESENT 105, PARTIEL 53, ABSENT 25) |
| idem, `--registre` `_main_registre` :1114-1147, **lancé chaque nuit** (supervisor.ts:2537-2552) | `_enonces()` (même SCAN) + `_enonces_captures()` :372-409 (`agent_messages` de la base M2M, `method='conversation.turn'`) + spool `sandbox/cli_capture_spool.jsonl` (absent) | Même SCAN. La lecture `agent_messages` (`substr(from_agent,1,4)='cli_'`) n'a **pas** été passée à `EXPLAIN` : son plan est ILLISIBLE | Zone pérenne `demandes_owner` (faits `[A TRIER …]`, :1047-1064), fait `resume_registre`, `sandbox/demandes_owner_registre.json` (:48) | **21/11/2026 22:05** : 349 demandes, code `{ANCRE 59, PRESENT 103, PARTIEL 144, ABSENT 43}`, 0 orpheline, 0 inscrite, **surfaces capturées en direct : aucune** |
| idem, `--memoire` `_lignes_memoire` :828-859 | chunks `memory:` | `source >= 'memory:' AND source < 'memory;'` → `SEARCH … USING INDEX idx_rag_source`. **Garde modèle** : le plan est vérifié avant exécution et refusé s'il contient un SCAN (:850-852) | `sandbox/workspace/ancrage_memoire.json` | 20/11/2026 23:07 |
| `tools/forge_roadmap_keeper.py` | `arbre()` :584-597 lit le tableau noir `architecture_rules` (category `roadmap`) ; `verify()` :1033-1070 lit `docs/ROADMAP.md`, `COMMUNICATIONS.md`, `app|tools/forge_*.py` et `docs/*.md` | Aucune lecture de la base RAG. **Ne lit pas les conversations** | `docs/roadmap_arbre.json` (:45), `docs/ROADMAP.md` canon (:41), `--plan` PUCT (observation seule) | roadmap_arbre **13/11/2026 23:30** (288 items : CLOS 192, PARTIEL 69, OUVERT 17…) ; ROADMAP.md 06/09/2026 |
| `app/forge_ssot.py` `point()` :255-265 | `consult_ssot(domaine)` | Aucune lecture RAG directe | Réponse SSoT uniforme | Sans artefact propre |
| `app/forge_ssot_maintainer.py` `iter_roadmap_items()` :328-364 | Zones `architecture_rules`, `roadmap`, `active_bugs` (:344) | `read_zone` du tableau noir | Périmètre canonique de la roadmap | — |
| `docs/*_state.json` | — | — | — | **ILLISIBLE** : aucun fichier ne correspond à ce motif dans le worktree |
| Écrivain du corpus : `app/forge_conv_indexer.py` | Transcripts sur disque, sources déclarées :90-99 | `INSERT OR IGNORE`, `domain='conv'` (:1018) ; dédup par `hash` (:989) | `conv_<famille>/…` ; Claude épuré `conv_claude_m/<session>/<id12>` (:230, :378-387), en-tête `"[role] AAAA-MM-JJ\n"` (:383) ; anciennes fenêtres `conv_claude/` gelées `active=0` (:390-399) | Chaque nuit, vers 03:00 (voir §3) |

Index présents sur `rag_chunks` (OBSERVÉ dans `sqlite_master`) :
- utiles ici : `idx_rag_source(source)`, `idx_domain(domain)`, `idx_rag_chunks_ingested_at(ingested_at)`, `idx_rag_session(session_id)` ;
- FTS5 : `rag_chunks_fts` (external content sur `rag_chunks`, colonnes text/source/domain), `rag_fts` (sur `v_rag_fts`), `conv_archives_fts` (un autre magasin conversationnel, qu'**aucun** organe de moisson ne lit ; contenu non lu).

## 2. Réponses aux quatre questions

### Q1. Ce que lit chaque organe, et comment

Voir le tableau. Les plans `EXPLAIN QUERY PLAN` ont été lus sans exécuter les requêtes :

```
miner.extraire        SELECT source, text FROM rag_chunks WHERE domain='conv' AND text IS NOT NULL
                      => SEARCH rag_chunks USING INDEX idx_domain (domain=?)
verifier._enonces     SELECT text, created_at FROM rag_chunks WHERE source LIKE 'conv_%' OR source LIKE 'agy%'
                      => SCAN rag_chunks                                   <-- balayage 47 Go, nocturne
verifier._SQL_MEMOIRE SELECT source, text FROM rag_chunks WHERE source >= 'memory:' AND source < 'memory;'
                      => SEARCH rag_chunks USING INDEX idx_rag_source (source>? AND source<?)
proposé (keyset)      SELECT id, source, text, created_at FROM rag_chunks
                      WHERE source > ? AND source < ? AND +active = 1 ORDER BY source LIMIT 2000
                      => SEARCH rag_chunks USING INDEX idx_rag_source (source>? AND source<?)   (pas de TEMP B-TREE)
FTS rag_chunks_fts    ... WHERE rag_chunks_fts MATCH ? LIMIT 50  => SCAN rag_chunks_fts VIRTUAL TABLE INDEX 0:M3 (MATCH indexé)
```

**Aucun organe ne lit par FTS.** Le FTS sert au rappel ciblé, par exemple « cette demande existe-t-elle ailleurs ? ». Pour une moisson exhaustive, la bonne voie est la **plage de `source`** (préfixe de famille).

### Q2. Ce que chaque organe produit, où, et quand

Voir les colonnes « Produit » et « Dernière exécution ». En résumé :
- seul le **registre nocturne** est vivant (21/11) ;
- le mineur et le vérificateur en mode énoncés datent du **13/10** ;
- le crosswalk et l'archéologie datent de **mi-août** ;
- l'arbre de roadmap date du 13/11.

### Q3. Le corpus conversationnel est-il figé ?

**Non.** Lecture : parcours borné de `idx_rag_chunks_ingested_at` (`SEARCH … USING INDEX idx_rag_chunks_ingested_at`). La première fenêtre de 50 000 lignes a pris 2,2 s. La seconde a lu 511 109 lignes en 45 s avant la coupure, et couvre la période du 16/11 20:31 au 21/11 22:33. Toutes les familles vues ont `domain='conv'`.

| Famille (préfixe de `source`) | Dernier `ingested_at` | `created_at` max (epoch → date) | Chunks dans la fenêtre |
|---|---|---|---|
| `conv_claude_m` (Claude CLI épuré) | 2026-11-21T03:02:19 | 1795225505 → 21/11/2026 | 2 875 (du 17 au 21/11, ≈ 640 par jour) |
| `conv_codex` | 2026-11-21T03:02:36 | 1795224365 → 21/11/2026 | 330 (du 19 au 21/11) |
| `conv_agy` | 2026-11-17T03:03:39 | 1794851153 → 17/11/2026 | 11 |
| `conv_claude` (anciennes fenêtres) | 2026-10-18T19:30:47 (rowid 10 451 968) | `NULL` | 0 |
| `conv_gemini` | 2026-10-14T01:23:39 (rowid 10 335 249) | 1777396700 → 28/04/2026 | 0 |
| `conv_gemini_web` | 2026-07-04T21:19:34 (rowid 1 588 039) | `NULL` | 0 |
| `conv_claude_desktop` | 2026-07-04T21:19:33 (rowid 1 587 274) | `NULL` | 0 |
| ChatGPT (`conv_chatgpt/`) | **absent** : plage vide (max rowid `NULL`), et aucune entrée dans `SOURCES` (`forge_conv_indexer.py:90-99`) | — | — |

**Complément du 21/11 (correction après revue).** Les quatre lignes qui étaient ILLISIBLE ont été lues par une requête **indexée** par famille. On calcule `SELECT max(rowid) FROM rag_chunks WHERE source > '<famille>/' AND source < '<famille>0'`, puis on lit la ligne de ce rowid.
- Plan observé : `SEARCH rag_chunks USING COVERING INDEX idx_rag_source`. Seul l'index est lu, jamais les données. Chaque requête a pris moins de 0,02 s. Le plan était vérifié avant exécution, avec une coupure à 20 s.
- Hypothèse (DÉDUIT) : le rowid le plus élevé est la dernière insertion, parce que l'indexeur fait des `INSERT OR IGNORE` sur un rowid croissant.

Trois constats en sortent (OBSERVÉ) :
- `created_at` est stocké en **INTEGER** pour `conv_claude_m`, `conv_codex` et `conv_agy`. M11 est donc levé pour ces familles. Il vaut en revanche `NULL` pour `conv_claude`, `conv_gemini_web` et `conv_claude_desktop`.
- `conv_claude/` a encore reçu des lignes jusqu'au 18/10, et la plus récente est `active=1`.
- La plage `'agy' ≤ source < 'agz'` contient des sources **`agy_veille:fiche_*.md`** : ce sont des fiches de veille, pas des conversations (voir M12).

Ce que le diagnostic du 18/11 avait vu juste : `warmup_rag` n'appelle pas `backfill` (`docs/rapports/tsh_voies_muettes_20261118.md:19`). Mais cela concerne la *vectorisation* (`embedding IS NULL`), pas l'*ingestion* textuelle, qui continue. Pour une moisson **lexicale**, l'arriéré d'embeddings n'est pas un obstacle.

À noter : `ingested_at` mélange des formats (heure locale naïve `…T03:02:19` et UTC `…+00:00`). L'ordre de l'index est lexical, donc la borne basse annoncée est approximative à quelques heures près.

### Q4. Ce qui manque pour passer de « demande trouvée » à « item de roadmap proposé avec provenance »

| # | Manque | Où | Effet |
|---|---|---|---|
| M1 | Lecture par SCAN de toute la table | `forge_intent_verifier.py:323-326` | Interdit, et coûte environ 5 min de pression d'E/S chaque nuit |
| M2 | Regex de tour owner sans `re.M` dans `split` | `:332` (regex définie dans `forge_intent_miner.py:70`) | Tours multi-lignes perdus, dont **tout `conv_claude_m`** |
| M3 | Pas de `source` ni d'identifiant de session dans l'énoncé | `_enonces` :324, `_accumuler` :296, `inscrire_demandes` :1054 | Aucune provenance de conversation |
| M4 | Fenêtres gelées (`active=0`) relues | Mineur :195 et vérificateur :323 (aucun filtre `active`) | Doubles comptes ancien et nouveau schéma, occurrences gonflées |
| M5 | Familles attendues figées | Mineur :324-325 (pas de `conv_claude_m`, `conv_codex`) | La garde « famille muette » ne signale pas leur absence |
| M6 | Les « pistes de réflexion » sont coupées | `_accumuler` :277-281 : seuls les fragments de 20 à 600 caractères à l'impératif, tronqués à 6 000 caractères par tour | Les paragraphes de spec, questions et hypothèses (les pistes avancées dont parle l'owner) sont écartés. Le mineur garde une « portée longue » (:258-266), mais seulement comme signature agrégée, sans texte complet ni provenance |
| M7 | Dédup SSoT incomplète | `_suivis_ssot` :1027 (pas de zone `roadmap`) | Une demande déjà en roadmap peut être réinscrite, ou une demande voisine passer pour suivie |
| M8 | Aucun pont `demandes_owner` vers un item de roadmap | Aucun organe. Le keeper lit `architecture_rules`/roadmap (:597) et `structurer` (:311) n'écrit qu'avec un geste owner (:2115-2116) | Les demandes restent en `[A TRIER]` sans jamais être proposées comme items |
| M9 | Capture en direct muette | Le registre du 21/11 dit « surfaces capturées en direct : aucune » ; spool absent | Les demandes du jour n'existent qu'après l'ingestion de 03:00 |
| M10 | ChatGPT non déclaré, `conv_archives_fts` non lu | `SOURCES` ; aucun lecteur | Deux angles morts connus |
| M11 | Dates `created_at` hétérogènes (epoch ou ISO). Les valeurs `'1795225505'` sont-elles stockées en INTEGER ou en TEXT ? Non vérifié (affichage via `str()`). Si c'est du TEXT, `_instant` (:247-257) tente `fromisoformat` et rend `None` | `_instant` | **Levé le 21/11** pour `conv_claude_m`, `conv_codex` et `conv_agy` (`typeof` = integer). Reste vrai pour `conv_claude`, `conv_gemini_web` et `conv_claude_desktop`, où `created_at` vaut `NULL` : il faut une date de repli (`ingested_at` ou en-tête du chunk) |
| M12 | `LIKE 'agy%'` attrape aussi les fiches `agy_veille:*` | `forge_intent_verifier.py:323-326` | Des fiches de veille entrent comme « demandes owner ». La plage de moisson doit être `conv_agy/` seule, ou la plage `agy` doit exclure le préfixe `agy_veille:` |
| M13 | Aucun état de reprise persistant | Ni le mineur ni le vérificateur ne gardent de filigrane. Chaque passage relit tout | Coût répété, et rien ne garantit qu'une demande ingérée entre deux passages est vue une fois et une seule |

---

## 3. Plan d'exécution (pour l'orchestrateur)

Règles communes :
- chaque requête sur la base passe d'abord par `EXPLAIN QUERY PLAN` et est **refusée** si le plan contient `SCAN rag_chunks` ou ne nomme pas l'index attendu (même garde que `forge_intent_verifier.py:850-852`) ;
- ouverture en `mode=ro` avec `PRAGMA query_only=1` ;
- `progress_handler` qui coupe la requête au-delà de T secondes ;
- itération en flux, jamais de `fetchall` sur une plage non bornée ;
- aucune écriture en base ni au tableau noir avant l'étape E5, qui est un geste owner.

### E0. Neutraliser le balayage nocturne (décision owner, avant tout le reste)

- **Constat** : `supervisor.ts:2537-2552` lance chaque nuit à 22:00 `forge_intent_verifier.py --registre`, qui fait un `SCAN rag_chunks`.
- **Geste demandé à l'owner** : suspendre ce lancement, ou le laisser tourner en connaissance de cause jusqu'à F1. Ce lot ne le modifie pas, puisqu'il est en lecture seule.
- **Coût** : aucun. Gain : environ 5 min de balayage de 47 Go évités chaque nuit.

### E1. Pré-vol, lecture seule, moins de 10 s

1. `mcp__nokido__run action=python` : `EXPLAIN QUERY PLAN` des requêtes E3 ci-dessous pour chaque famille. Attendu : `SEARCH rag_chunks USING INDEX idx_rag_source`.
2. Même appel, sur **une** page de 5 lignes de `conv_claude_m/` : `SELECT source, typeof(created_at), created_at FROM rag_chunks WHERE source > 'conv_claude_m/' AND source < 'conv_claude_m0' LIMIT 5`. Cela tranche M11.
3. `mcp__nokido__blackboard_read_zone zone=demandes_owner` : état du registre existant (`[A TRIER]` / `[CLOS]`), qui sert de base de dédup.

- **Volume lu** : quelques Ko.
- **Garde** : `LIMIT 5`, plan vérifié.

### E2. Rafraîchir l'existant qui est sûr : le mineur (optionnel, sans provenance)

- **Commande** : `mcp__nokido__run action=run_job script="tools/forge_intent_miner.py" script_args="--extract" rss_cap_mb=3000 lane=rag_lecture`
- **Plan** : `SEARCH … USING INDEX idx_domain`, indexé, mais il lit tout le domaine `conv`.
- **Volume estimé** (DÉDUIT, pas de COUNT) : 47 788 chunks le 13/10, plus environ 640 par jour de `conv_claude_m` et une centaine par jour de `conv_codex` depuis, soit **≈ 75 000 à 80 000 chunks**, de l'ordre de 150 à 300 Mo de texte. Durée : 2 à 6 min, dominée par `parse_intent` en CPU.
- **Garde** : `rss_cap_mb`, et une seule lane lourde.
- **Limites** : ce passage ne règle ni M3 ni M4. Il ne donne qu'une vue fraîche des signatures par famille.

### E3. Moisson par pagination keyset, famille par famille

À construire. C'est un **outil nouveau**, livré en TDD dans un lot d'écriture séparé : `tools/forge_moisson_intentions.py`. Il **réutilise** `_accumuler`, `_RE_MACHINE` et `_verdicts`/`_index` du vérificateur, ainsi que la portée longue du mineur, sans les réécrire.

- **Familles** : `conv_claude_m/`, `conv_claude/` (avec `+active=1`), `conv_codex/`, `conv_agy/`, `conv_gemini/`, `conv_gemini_web/`, `conv_claude_desktop/`, puis `conv_chatgpt/` quand la source sera déclarée.
  - La plage `agy` brute est **exclue** à cause des fiches `agy_veille:` (M12). Si d'autres sources `agy*` conversationnelles existent, on les liste d'abord par une page `LIMIT 50` sur la plage, puis on les ajoute nommément.
  - Si `created_at` est `NULL`, la date de provenance retombe sur `ingested_at`, marqué `date_approx=true`.
- **Requête par page** (plan vérifié en §2 Q1) :
  ```sql
  SELECT id, source, text, created_at FROM rag_chunks
  WHERE source > :dernier AND source < :fin_famille AND +active = 1
  ORDER BY source LIMIT 2000
  ```
  `:dernier` part de `'<famille>/'`, `:fin_famille` vaut `'<famille>0'`.
- **Extraction** :
  - regex de tour owner **avec `re.M`** ;
  - pour chaque énoncé, garder `{texte, source, session=source.split('/')[1], created_at, famille}` ;
  - capturer aussi les **blocs longs** (au moins 320 caractères, densité de parole, règle `_est_bloc_parole` du mineur :114-127) comme « pistes de réflexion », texte complet et provenance compris.
- **Sorties** : `sandbox/moisson/enonces_provenance.jsonl` (une ligne par occurrence) et `sandbox/moisson/journal.json` (pages, lignes et durée par famille).
- **Gardes** :
  - plan vérifié par famille ;
  - au plus 2 000 lignes par page ;
  - `progress_handler` à 30 s par page ;
  - au plus 100 pages par famille par passage (soit 200 000 lignes), avec reprise sur `:dernier` ;
  - aucun `COUNT`, la fin de plage tient lieu de total.
- **Volume et durée estimés** : ≈ 80 000 lignes au total, soit environ 40 pages. Le parcours d'index sans texte a été mesuré à 50 000 lignes en 2,2 s ; avec le texte, compter 5 à 20 s par page. Total : **2 à 8 min**, RSS borné à une page.

### E3-bis. Couverture garantie et reprise : filigrane persistant (réponse à M13)

E3 est un passage **initial exhaustif** : chaque famille est lue jusqu'à la fin de sa plage `source`, donc rien n'est sauté dans le stock. Il ne dit cependant rien des lignes ingérées *après* ce passage. Pour couvrir les nouvelles demandes, il faut un filigrane persistant.

1. **Avant E3**, on lit `SELECT max(rowid) FROM rag_chunks`. Le plan observé est `SEARCH rag_chunks`, ce qui revient à lire la dernière page du B-tree, en O(log n). On fige cette valeur `W0` dans l'état. Le passage E3 ne retient que les lignes de `rowid ≤ W0`, ce qui donne un instantané cohérent même si l'ingestion de 03:00 tombe pendant le passage.
2. **État persisté sur disque, pas en base** : `sandbox/moisson/etat.json`. Il contient :
   ```json
   {"filigrane_rowid": W0,
    "familles": {"conv_claude_m/": {"dernier": "<source>", "fini": true, "lignes": N, "pages": P}, "...": {}},
    "passage": "<iso>", "plans": {"<requete>": "<plan observe>"}}
   ```
   L'écriture est atomique : fichier `.tmp` puis `os.replace`. Le champ `dernier` permet de reprendre une famille coupée par la garde des 100 pages. `fini` n'est mis à `true` qu'à la fin de la plage, et seulement alors la famille est réputée couverte.
3. **Passages incrémentaux** (chaque nuit, après l'ingestion de 03:00) :
   ```sql
   SELECT rowid, source, text, created_at FROM rag_chunks
   WHERE rowid > :filigrane AND +source > 'conv_' AND +source < 'conv`' AND +active = 1
   ORDER BY rowid LIMIT 2000
   ```
   - Plan observé (EXPLAIN seul) : `SEARCH rag_chunks USING INTEGER PRIMARY KEY (rowid>?)`. Le `+` empêche le planificateur de basculer sur `idx_rag_source`.
   - On avance `:filigrane` au dernier rowid de chaque page et on le persiste page par page. Une ligne est donc vue **une fois et une seule**, sans dépendre des formats mêlés de `ingested_at`.
   - Volume : ≈ 100 000 lignes par jour, tous domaines confondus. C'est le débit observé dans la fenêtre lue : 511 109 lignes sur environ 5 jours. Soit environ 50 pages, et ≈ 2 à 5 min.
   - Gardes : plan vérifié, coupure à 30 s par page, au plus 200 pages par passage avec reprise au filigrane.
4. **Contrôle de couverture**, écrit dans `journal.json` à chaque passage. Pour chaque famille, on compare le `max(rowid)` de sa plage (index couvrant, < 0,02 s mesuré) au filigrane. Si `max(rowid)_famille > filigrane` après le passage, la famille est **en retard**, et c'est signalé, pas tu. Une famille dont la plage n'avance plus depuis plus de 7 jours est marquée **muette**, ce qui comble M5 sans liste figée.
5. **Persistance des résultats** : les occurrences vont en ajout seul dans `sandbox/moisson/enonces_provenance.jsonl`, avec la clé `(rowid, n° de tour)`. La dédup se fait à la relecture, donc un passage rejoué n'introduit pas de doublon. Rien n'est écrit en base ni au tableau noir avant E5.

### E4. Déduplication et confrontation (sans écriture SSoT)

1. Regrouper par `_norme` (vérificateur :266-268). Pour chaque groupe, garder toutes les provenances `(famille, session, date)`, `vu_le` et `revu_le`.
2. Verdict code avec `_index()` et `_verdicts()` (ANCRE / PRESENT / PARTIEL / ABSENT).
3. Croiser avec le SSoT :
   - `forge_ssot_maintainer.iter_roadmap_items()` (`architecture_rules`, `roadmap`, `active_bugs`), ce qui comble M7 ;
   - la zone `demandes_owner` ;
   - `discovered_facts` et `mission`.
4. Sortie : `docs/rapports/moisson_propositions_roadmap_<date>.md`. Chaque item proposé y porte un titre, le texte verbatim, la provenance (liste `conv_x/<session>` avec dates), les occurrences, le verdict code, l'item SSoT voisin s'il y en a un, et une catégorie « demande de roadmap » ou « piste de réflexion ».

- **Volume** : en mémoire seulement, sans base. Durée : moins de 2 min (index du dépôt compris).
- **Garde** : aucune écriture au tableau noir.

### E5. Arbitrage owner, puis inscription

- L'owner tranche chaque proposition : retenir, fusionner avec un item existant, ou clore.
- Les items retenus sont alors inscrits au format `structurer` (`forge_roadmap_keeper.py:311`), avec un champ de provenance, par un geste owner (`--appliquer` n'est pas branché : :2115-2116).
- Les demandes closes reçoivent le marqueur `[CLOS]` dans `demandes_owner`, jamais un effacement.

### Lots de correction à ouvrir (écriture, TDD, hors de ce lot)

- **F1** : `_enonces` lit par plages `idx_rag_source` (`'conv_' ≤ source < 'conv' || char(96)`, le backtick suivant `_` dans l'ordre ASCII, et `'agy' ≤ source < 'agz'`) avec la garde `EXPLAIN` copiée de `_lignes_memoire`, plus `re.M`, `source` dans le SELECT et `+active=1`. La plage `agy` exclut `agy_veille:`. Le passage repose sur le filigrane rowid d'E3-bis plutôt que de relire tout chaque nuit. Corrige M1, M2, M3, M4, M12 et M13.
  - Tests RED à écrire d'abord :
    - un chunk multi-lignes `"[user] 2026-11-21\n…"` doit produire au moins un tour ;
    - le plan de `_enonces` ne doit pas contenir `SCAN rag_chunks` ;
    - une source `agy_veille:x.md` ne doit pas être lue. **C'est la priorité**, puisque le passage nocturne en dépend.
- **F2** : `_suivis_ssot` consulte aussi la zone `roadmap` (M7).
- **F3** : liste `attendues` du mineur : ajouter `conv_claude_m` et `conv_codex` (M5).
- **F4** : déclarer `chatgpt` dans `SOURCES` une fois l'export disponible ; décider s'il faut lire `conv_archives_fts` (M10).
- **F5** : capture en direct : établir pourquoi « aucune surface » (M9).

---

## 4. Ce qui n'a pas pu être lu (ILLISIBLE)

- **Volume exact par famille** : non mesuré, car `COUNT` est interdit. Les estimations viennent de `sandbox/intentions.json` (13/10) et du débit observé.
- ~~Dernière ingestion de `conv_claude`, `conv_gemini`, `conv_gemini_web` et `conv_claude_desktop`~~ : **lue** le 21/11 par `max(rowid)` sur index couvrant (voir Q3). Desktop et gemini_web sont immobiles depuis le 04/07, ce qui est attendu pour des exports statiques (DÉDUIT). `conv_gemini` est immobile depuis le 14/10, sans explication lue : à surveiller.
- **Plan de la requête `agent_messages`** de `_enonces_captures` (base M2M) : non passé à `EXPLAIN`.
- **`docs/*_state.json`** : aucun fichier.
- **Contenu de `conv_archives_fts`** : non lu.
- **Contenu de la zone `demandes_owner`** : non lu ici, c'est l'étape E1-3.
- **CLAUDE.md §6.ter** (« six consignes retrouvées sans trace ») : non relu dans ce lot.

---

## 5. Réponse à la revue du conseiller (verdict A_CORRIGER, 21/11)

| Observation | Réponse | Où |
|---|---|---|
| 1. Coût excessif : 47 Go lus à chaque balayage nocturne, sans index filtrant `source` | C'est un **constat** du rapport (§0-1, M1), pas un geste de ce lot. Ce lot est en lecture seule : il ne modifie ni `supervisor.ts` ni le vérificateur. La correction est **E0** (décision owner de suspendre le lancement) puis **F1** (plages `idx_rag_source` avec garde `EXPLAIN`, et filigrane). Le plan de remplacement est vérifié : `SEARCH … USING INDEX idx_rag_source` ou `INTEGER PRIMARY KEY` | §3 E0, E3, E3-bis, F1 |
| 2. Perte silencieuse des tours owner (regex sans `re.M`) | C'est aussi un **constat** du rapport (§0-2, M2). La correction est F1, avec un test RED nommé. La moisson E3 l'applique dès sa conception | §3 E3, F1 |
| 3. La lecture bornée ne garantit pas la couverture des nouvelles demandes | Accepté. La fenêtre `ingested_at` ne servait qu'à dater Q3. Les familles hors fenêtre ont été **relues** par `max(rowid)` sur index couvrant, et Q3 n'a plus de case ILLISIBLE. La couverture est désormais garantie en deux temps : E3 lit chaque famille jusqu'au bout de sa plage `source`, figé à `rowid ≤ W0` ; E3-bis reprend ensuite par filigrane rowid, chaque ligne étant vue une fois, avec contrôle de retard par famille | §2 Q3, §3 E3-bis |
| 4. Aucune persistance des résultats ni de l'état | Accepté (M13). L'état de reprise `sandbox/moisson/etat.json` (filigrane, curseur par famille, `fini`, plans observés) est écrit de façon atomique. Les résultats vont en ajout seul et idempotent dans `enonces_provenance.jsonl`, avec un journal de couverture. Rien n'est écrit en base, conformément à l'interdit, avant l'arbitrage owner E5 | §3 E3-bis |
| Coût de la première passe (≈ 2,56 USD) | Le complément de ce correctif a coûté **deux** requêtes : neuf `max(rowid)` sur index couvrant (< 0,02 s chacun) et trois `EXPLAIN` sans exécution | §2 Q3 |
