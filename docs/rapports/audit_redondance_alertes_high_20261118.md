# Audit redondance des alertes HIGH remontees a l'owner (lecture seule)

Date : 2026-11-18. Portee principale : `app/forge_critical_events.py`, `tools/forge_organ_pulse.py`, `tools/claude_inbox_tick.py`. Complements lus : `tools/forge_coagulation.py`, `app/forge_oauth_clients.py`, `tools/forge_worktree.py`. Aucune modification de code, aucun scan de `%NOKIDO_DATA%\embeddings.db`, aucun commit. Precedents cites : `b14519182c8e`, `50ddd84d24fc`, `e82f68c1b340`, `4b5d2b8b6` (high sans habituation).

## 0. Methode

- Relecture complete des fichiers de portee (aucun illisible).
- Repérage des points d'emission HIGH : appels a `persist(kind, severity, payload)` avec `severity` HIGH (directs ou via `_voie_haute_amygdale`), appels a `alerter_owner(sujet, gravite, ...)` avec `gravite` high, et boucle de tick qui consomme/affiche les evenements non traites.
- Les emetteurs secondaires (coagulation, oauth, worktree) sont traites en complement au paragraphe 1.4/1.5 ; les autres restent marques `NON AUDITE`.

## 1. Points d'emission HIGH

### 1.1 `app/forge_critical_events.py`

| # | Ligne | Fonction | Severite / gravite | Cle de dedoublonnage | Re-emission chaque appel ? |
|---|-------|----------|-------------------|----------------------|----------------------------|
| A1 | L201 `persist()` | insertion append-only dans `forge_critical_events` | celle passee par l'appelant (HIGH possible) | **aucune** au niveau persist (append-only) | **Oui** — chaque appel cree une nouvelle ligne |
| A2 | L183 `_voie_haute_amygdale()` | appelle `amygdala.appraise_and_publish(..., habituation=...)` | celle passee | `_cle_habituation(kind, severity, row_id)` (L162) | depend de la cle (voir A3) |
| A3 | L162 `_cle_habituation()` | — | — | pour HIGH/CRITICAL/FATAL/EMERGENCY (L143 `_SEVERITES_SANS_HABITUATION`) retourne `None` immediatement (L166-167), **avant** meme de consulter `_incident_ouvert` (L168) | **Non applicable** : cle = None => aucune habituation, salience pleine a chaque evenement |
| A4 | L146 `_incident_ouvert()` | consulte les lignes anterieures non consommees du meme `kind` | — | ignore pour HIGH (court-circuite par A3) | — |
| A5 | L345 `alerter_owner()` | insertion dans `alertes_owner` | celle passee (`"high"` possible) | `sujet` (chaine fournie par l'appelant) + fenetre `_SILENCE_ALERTE_S = 86400` s (L318) + rang de gravite `_rang()` (L326) | **Non** dans les 24 h si gravite <= precedente ; **Oui** apres 24 h ou si la gravite monte (L361-363) |
| A6 | L354-359 branche `flap:` | agregation dans `alertes_flaps` + `_resumer_flaps` | `"warn"` | `(jour, service)` | une alerte par jour termine, pas par tick |

Mechanisme de nouveaute existant dans ce fichier : `alerter_owner` ne re-signe pas un meme `sujet` dans les 24 h sauf hausse de gravite ; `persist` et l'amygdale n'ont **aucune** deduplication pour HIGH (volontaire, decision owner 18/11 : pas d'habituation pour HIGH/CRITICAL).

### 1.2 `tools/forge_organ_pulse.py`

| # | Ligne | Fonction | Severite / gravite | Cle de dedoublonnage | Re-emission chaque tick ? |
|---|-------|----------|-------------------|----------------------|----------------------------|
| B1 | L1056 `_alert()` | appelee sur verdict EMBOLIE (L1205 pulse unique, L1166 watch) | — | — | ecrit `PULSE_LOG` a **chaque** tick (L1059-1063), sans condition |
| B2 | L1137 | si `_absence_seule` (L1091) : `persist("organ_pulse:heartbeat", "high", {"embolies":..., "msg":...})` | `"high"` | **aucune** (HIGH => A3) | **Oui** — chaque tick tant que la condition d'absence persiste (cadence watch = 600 s, L1156) |
| B3 | L1141 | sinon : `alerter_owner("organ_pulse:heartbeat", "high", msg, "ORGAN_PULSE")` | `"high"` | `sujet = "organ_pulse:heartbeat"` + 24 h + rang (A5) | Non dans les 24 h meme gravite ; Oui apres 24 h ou hausse |
| B4 | L1091 `_absence_seule` | `set(embolies) <= ABSENCE_SIGNS \| DIGESTION_SIGNS` | — | determine B2 vs B3 | — |
| B5 | L1108-1120 | si blocage reel : `release("CORTISOL_FRUSTRATION", 0.9, ttl 1800)` | hormone, pas alerte owner | aucune (re-liberation chaque tick) | Oui chaque tick (secondaire) |

Note : `pulse()` (L1017) balaie tous les `CHECKS` (L995-1014) mais n'emet rien lui-meme ; l'emission passe par `_alert`. Cadence watch = 600 s (L1156). Un meme `sujet` `"organ_pulse:heartbeat"` est utilise pour **tous** les types d'embolie (hub_health, critical_signals, ram, disk, ...) dans la voie B3.

### 1.3 `tools/claude_inbox_tick.py`

Aucun appel a `persist` ni a `alerter_owner` dans ce fichier (consommateur, pas emetteur). Les emissions viennent d'ailleurs.

| # | Ligne | Fonction | Role | Cle de dedoublonnage | Re-surface chaque tick ? |
|---|-------|----------|------|----------------------|--------------------------|
| C1 | L78 `_sense()` | proprioception hub | — | — | — |
| C2 | L145 | `_ce.unprocessed(12, sauf_severites=("info",))` | lit jusqu'a 12 evenements non traites (HIGH inclus) | filtre par `processed_at IS NULL` (base) | **Oui** pour les lignes encore non traitees |
| C3 | L166-182 | affiche jusqu'a 4 lignes (`reels[:4]`) avec kind + chiffres + remedy | — | aucune a ce niveau (depend de `processed_at`) | **Oui** tant que les lignes restent non traitees |
| C4 | L159 `_bruit` | exclut les `flap:*` a `delta_restarts=0` et `restarts_total=0` | filtre de bruit existant | `(kind, payload.delta_restarts, payload.restarts_total)` | agregation, pas re-surface |
| C5 | L743 / L497 `_sans_repetition` | retire les sections deja montrees a l'identique dans la session | — | texte identique + session + fenetre `_RAPPEL_MEMOIRE_S = 3600` s (L493) | **Non** pendant 1 h dans la meme session ; **Oui** apres 1 h ou si le texte change ; aucune dedup inter-sessions |

### 1.4 `tools/forge_coagulation.py` (secondaire, lu en complement)

| # | Ligne | Fonction | Severite / gravite | Cle de dedoublonnage | Re-emission chaque cycle ? |
|---|-------|----------|-------------------|----------------------|----------------------------|
| D1 | L266-269 `_escalate()` | `alerter_owner(kind, severity, msg, "COAGULATION")` | celle de l'evenement draine (peut etre `high`) | `sujet = kind` + 24 h + rang (A5) | Oui pour chaque ligne non traitee drainee par coagulation, mais A5 bloque le doublon dans les 24 h meme gravite |
| D2 | L310-326 `coagulate()` | draine par lots de 200, marque `processed_at` | — | `mark_processed` retire la ligne de la file | le meme evenement n'est draine qu'une fois ; une re-emission cree une nouvelle ligne et donc une nouvelle escalade |

Note : la coagulation est le **relais** entre `persist` (A1) et l'owner : elle ne cree pas de nouvelle alerte owner si A5 la bloque, mais elle multiplie les appels a `alerter_owner` pour des `kind` differents.

### 1.5 `app/forge_oauth_clients.py` (secondaire, lu en complement)

| # | Ligne | Fonction | Severite / gravite | Cle de dedoublonnage | Re-emission ? |
|---|-------|----------|-------------------|----------------------|---------------|
| E1 | L232 `_emettre_alerte("oauth:famille_revoquee:" + nom, "high", ...)` | appele lors de la revocation d'une famille OAuth (renouvellement rejoue) | `"high"` | `sujet = "oauth:famille_revoquee:" + nom` + 24 h + rang (A5) | Non dans les 24 h meme gravite ; Oui apres 24 h ou si gravite monte |

`forge_worktree.alerter_owner_reconciliation` (L638-642) n'est qu'un passe-plat vers A5 : pas d'emission propre.

## 2. Cas de redondance (meme condition -> plusieurs alertes HIGH)

| Cas | Emplacements | Mecanisme | Effet |
|-----|--------------|-----------|-------|
| R1 | B2 a chaque tick (600 s) tant que l'absence persiste | `persist(HIGH)` sans cle (A3) cree une nouvelle ligne `forge_critical_events` a chaque tick | inflation de lignes HIGH identiques ; coagulation les draine une par une mais l'amygdale re-evalue a salience pleine a chaque fois |
| R2 | C2/C3 a chaque prompt tant que les lignes sont non traitees | `_sense` relit et re-affiche les memes evenements | l'owner (Claude) re-voit la meme alerte a chaque tour jusqu'a `mark_processed` ; mitigation partielle par C5 (1 h) |
| R3 | B2 (persist) puis coagulation escalade via `alerter_owner(kind="organ_pulse:heartbeat", "high")` | deux etapes pour la meme condition : persist cree la ligne, coagulation l'escalade | une alerte owner par ligne tant que le silence 24 h de A5 ne la bloque pas ; en pratique une par 24 h grace a A5, mais les lignes s'accumulent |
| R4 | B3 utilise un seul `sujet = "organ_pulse:heartbeat"` pour tous les types d'embolie | A5 dedup par sujet, pas par type de cause | risque inverse de la redondance : une nouvelle embolie reelle dans les 24 h apres une alerte precedente (cause differente) peut etre silenciee si gravite <= precedente — masquage, pas duplication |
| R5 | A1/A3 : HIGH exclu de `_incident_ouvert` et de `_cle_habituation` par construction | volontaire (decision 18/11) pour ne jamais masquer un vrai changement | toute repetition exacte d'une condition HIGH est re-emise a l'identique, y compris la strictement identique |
| R6 | B1 ecrit `PULSE_LOG` a chaque tick sans condition | journal append-only | croissance du log a chaque tick meme condition stable (bruit, pas alerte owner) |

Cas de deux emetteurs avec la meme cle : `organ_pulse` (B2/B3) et la coagulation (escalade) partagent le meme `sujet`/`kind` `"organ_pulse:heartbeat"` ; la dedup A5 s'applique donc entre eux. Les emetteurs secondaires D1 et E1 partagent le meme dedoublonnage A5 (par `sujet`), donc aucune redondance exacte supplementaire n'est etablie entre eux et organ_pulse. Aucun autre emetteur audite n'utilise le sujet organ_pulse. Les autres emetteurs (NON AUDITES) peuvent produire des lignes HIGH avec d'autres `kind` ; leur redondance exacte avec organ_pulse n'est pas etablie ici.

## 3. Mecanisme de nouveaute existant

| Couche | Mecanisme | Granularite | Re-signe l'identique ? |
|--------|-----------|-------------|------------------------|
| `persist` (A1) | aucun pour HIGH | — | Oui, toujours |
| amygdale voie haute (A2/A3) | `_cle_habituation` | par `(kind, severity)` pour severites non-HIGH ; None pour HIGH | Oui pour HIGH (salience pleine) |
| `alerter_owner` (A5) | silence 24 h par `sujet` sauf hausse de gravite | 24 h | Non dans les 24 h meme gravite ; Oui apres 24 h ou si gravite monte |
| `claude_inbox_tick` (C2/C3) | `processed_at IS NULL` | jusqu'a traitement | Oui tant que non traite |
| `claude_inbox_tick` (C5) | `_sans_repetition` | session, 1 h, texte identique | Non pendant 1 h dans la session |
| `_bruit` (C4) | exclusion des flaps sans restart | par evenement | — |

Conclusion : la nouveaute est geree a deux niveaux seulement (`alerter_owner` 24 h, `_sans_repetition` 1 h session). Au niveau `persist` et au niveau amygdale, un HIGH identique est re-traite a chaque appel. C'est coherent avec la decision 18/11 (pas d'habituation pour HIGH), mais cela produit une redondance exacte non filtree.

## 4. Correctif PROPOSE (non applique)

Principe directeur : supprimer la repetition EXACTE seulement. Une alerte dont la cause s'aggrave ou change doit RESTER signalee. Pas d'habituation au sens large : la fatigue ne doit jamais masquer un vrai changement. Donc on ne deduplique que sur l'egalite stricte du payload (apres scrub DLP), jamais sur la "similarite".

### 4.1 `app/forge_critical_events.py`

- Dans `persist()`, avant l'INSERT, verifier s'il existe une ligne non traitee (`processed_at IS NULL`) avec le meme `(kind, severity)` et un payload strictement egal (JSON canonique). Si oui : ne pas inserer, retourner l'id existant (ou 0 selon convention) et ne pas rappeler `_voie_haute_amygdale` (pas de nouvelle evaluation). Si le payload differe d'un seul champ : inserer normalement.
- Conserver `_SEVERITES_SANS_HABITUATION` tel quel pour l'amygdale : la cle d'habituation reste None pour HIGH ; la dedup se fait en amont dans `persist`, pas dans l'amygdale. Cela evite de toucher a la doctrine 18/11.
- `alerter_owner()` : conserver la regle de hausse de gravite (L362) ; ajouter la meme garde d'egalite stricte du `detail` pour eviter une re-emission identique apres 24 h si rien n'a change ? PROPOSITION MINIMALE : non, garder le comportement 24 h actuel pour `alerter_owner` (la fenetre 24 h est deja une dedup temporelle) ; se concentrer sur `persist` et les consommateurs. (Decision a valider par l'owner.)

### 4.2 `tools/forge_organ_pulse.py`

- Dans `_alert()`, memoriser la signature du dernier embolie traite (frozenset des noms d'embolie + msg canonique). Si la signature est strictement identique au tick precedent : ne pas re-executer B2/B3 (pas de nouveau `persist`, pas de nouvel `alerter_owner`), mais continuer a ecrire `PULSE_LOG` ? PROPOSITION : ecrire une ligne courte "identique au tick precedent, non re-emis" pour garder la tracabilite sans inflation. Si la signature change (nouvel embolie, disparition, worsening du detail) : emettre normalement.
- Garder B5 (cortisol) inchange : l'hormone est physiologique, pas une alerte owner ; la re-liberation a ttl 1800 est acceptable. Option : ne re-liberer que si la signature change, mais cela sort du perimetre "alertes owner".

### 4.3 `tools/claude_inbox_tick.py`

- Dans `_sense()`, memoriser par session la liste des ids d'evenements deja surfacés. Ne re-afficher un evenement que s'il est nouveau (id non vu) ou si son payload a change (impossible pour une ligne figee, donc en pratique : une fois affiche dans la session, ne plus le re-afficher tant qu'il n'est pas traite). Les nouveaux evenements continuent de s'afficher. Cela complete C5 sans perdre la nouveaute.

### 4.4 NR a ecrire (non ecrit ici)

Fichier propose : `tests/nr/test_audit_redondance_alertes_high_nr.py`, cas minimaux :

1. `persist(kind, "high", p)` appele deux fois avec le meme `p` et la ligne non traitee -> une seule ligne en base, second appel retourne l'id existant.
2. Meme appel avec `p` change d'un champ -> deux lignes distinctes.
3. `_cle_habituation("k", "HIGH", ...)` retourne `None` (inchange, doctrine 18/11).
4. `alerter_owner` : meme `sujet`/`gravite` dans les 24 h -> `"silence"` ; gravite superieure -> `"emise"`.
5. `organ_pulse._alert` : deux ticks avec la meme signature d'embolie -> un seul `persist`/`alerter_owner`.
6. `claude_inbox_tick` : meme evenement non traite affiche une fois par session.

Aucun de ces tests n'est ecrit dans ce livrable (audit en lecture seule).

## 5. Limites de cet audit

- Portee principale : les trois fichiers demandes. Les emetteurs secondaires coagulation, oauth et worktree sont traites en complement (1.4, 1.5). Les autres emetteurs de `persist` (hormones, veille, remediation, presence, service_crash_watcher, tdr_sentinel, comm_watch, epistemic_daemon, flap_journal, ami_train_cycle, homeostasis_orchestrator, watch_agent, supervisor_diag, autonomous_loops) sont marques `NON AUDITE` ; leur contribution a la redondance HIGH n'est pas etablie ici et meriterait un second passage.
- `%NOKIDO_DATA%\embeddings.db` non consultee (interdit).
- Aucune mesure sur la base `critical_events.db` reelle (mode ro non utilise) ; les chiffres de redondance sont deduits du code, pas mesures.
