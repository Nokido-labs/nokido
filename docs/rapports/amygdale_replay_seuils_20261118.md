# Rejeu historique — Calibration des seuils de l'amygdale (voie haute)

Date : 2026-11-18  
Base analysée : `%NOKIDO_ROOT%\sandbox\critical_events.db` (mode `ro`, table `forge_critical_events`)  
Périmètre : **3 636 événements** (`id` 105009 à 108644, `ts` 1794429074.47 à 1795023174.90), dont **244 `high`** (0 `critical`, 10 `medium`, 129 `warning`, 1 606 `warn`, 1 647 `info`) et **3 `processed_at IS NULL`**.  
Évaluation : `forge_amygdala.appraise(...)` pur (sans `publish` ni `appraise_and_publish`).

---

## 1. Grille planchers × fenêtres (avant et après `7c9ceaf87`)

### 1.1 Avant règle d'habituation (salience brute `v.salience >= floor`)

| Plancher (`floor`) | Alertes émises | Faux négatifs (`high`/`critical` non alertés) |
|---:|---:|---:|
| 0.3 | 2 133 | 237 |
| 0.4 | 7 | 242 |
| 0.5 | 7 | 242 |
| 0.6 | 7 | 242 |
| 0.7 | 0 | 244 |
| 0.8 | 0 | 244 |

### 1.2 Après `7c9ceaf87` (habituation par `kind|severity`, hors `high`/`critical` et hors `_incident_ouvert`)

| Fenêtre (s) | Plancher (`floor`) | Alertes émises | Répétitions absorbées | Faux négatifs (`high`/`critical`) |
|---:|---:|---:|---:|---:|
| 300 | 0.3 | 2 004 | 129 | 237 |
| 300 | 0.4 | 7 | 0 | 242 |
| 300 | 0.5 | 7 | 0 | 242 |
| 300 | 0.6 | 7 | 0 | 242 |
| 300 | 0.7 | 0 | 0 | 244 |
| 300 | 0.8 | 0 | 0 | 244 |
| 600 | 0.3 | 1 737 | 396 | 237 |
| 600 | 0.4 | 7 | 0 | 242 |
| 600 | 0.5 | 7 | 0 | 242 |
| 600 | 0.6 | 7 | 0 | 242 |
| 600 | 0.7 | 0 | 0 | 244 |
| 600 | 0.8 | 0 | 0 | 244 |
| 1800 | 0.3 | 1 338 | 795 | 237 |
| 1800 | 0.4 | 7 | 0 | 242 |
| 1800 | 0.5 | 7 | 0 | 242 |
| 1800 | 0.6 | 7 | 0 | 242 |
| 1800 | 0.7 | 0 | 0 | 244 |
| 1800 | 0.8 | 0 | 0 | 244 |

**Constat clé** : dès `floor >= 0.4`, **99,8 %** des événements (3 629 / 3 636) et **99,2 %** des `high` (242 / 244) sont sous le plancher en salience brute (`appraise`), rendant l'habituation inopérante à `floor = 0.6`. L'habituation n'absorbe des répétitions qu'à `floor = 0.3` (129 à 300 s, 396 à 600 s, 795 à 1800 s).

---

## 2. Distribution des intervalles entre répétitions d'un même `kind`

- **Global** (`N = 3 556` paires consécutives) : **médiane = 604,73 s**, **p90 = 13 384,34 s**.

Top 10 `kind` par volume :

| `kind` | Occurrences | Médiane (s) | p90 (s) |
|---|---:|---:|---:|
| `cli_present` | 1 584 | 108,87 | 517,31 |
| `organ_pulse:heartbeat` | 202 | 605,20 | 607,39 |
| `sarcopenia_stale` | 154 | 1 803,37 | 3 121,74 |
| `trace_writer_stale` | 129 | 306,90 | 494,81 |
| `flap:NokidoGraphExplorer` | 120 | 1 428,30 | 6 491,60 |
| `flap:NokidoAutonomousLoops` | 117 | 1 842,44 | 7 704,04 |
| `flap:NokidoHotFolder` | 107 | 1 758,45 | 7 056,52 |
| `flap:NokidoGithubBridgeMCP` | 102 | 1 151,02 | 5 619,13 |
| `flap:NokidoLogRetention` | 86 | 3 774,44 | 4 198,15 |
| `flap:NokidoLlamaEmbed` | 70 | 1 975,06 | 13 384,34 |

---

## 3. Réserves du contradicteur

### Réserve (1) — Limite « consommé != résolu » (`processed_at`)
Sur **2 660** paires consécutives d'un même `kind` où l'occurrence précédente a un `processed_at` renseigné (`ts_suivant >= processed_at_precedent`) :
- Récurrence **≤ 600 s** après consommation : **1 184** (44,5 %)
- Récurrence **≤ 1 h (3 600 s)** après consommation : **1 979** (74,4 %)
- Récurrence **≤ 24 h (86 400 s)** après consommation : **2 596** (97,6 %)

La quasi-totalité des récurrences survient après consommation par une sentinelle, confirmant que `_incident_ouvert` (basé sur `processed_at IS NULL`) ne capture pas la persistance d'un incident non résolu.

### Réserve (2) — Clé stable dans `payload` séparant deux incidents d'un même `kind`
Clés les plus fréquentes sur les 3 636 payloads JSON :
- `trace_id` : **3 636 / 3 636** (100 % — identifiant de trace par événement)
- `detail` : 1 630
- `source` : 1 588
- `service` : 1 419 (avec `delta_restarts`, `restarts_total`, `uptime_s`, `uptime_prev_s`, `cause` : 1 419)
- `remedy`, `origine` : 203 ; `embolies`, `msg` : 202 ; `attic_legacy` : 154 ; `stale` : 129.

`trace_id` est présent sur 100 % des événements ; `source` et `service` couvrent respectivement 43,7 % et 39,0 % des événements selon le `kind`.

### Réserve (3) — Faux négatifs (`high`/`critical` non alertés)
- **237 / 244** à `floor = 0.3`
- **242 / 244** à `floor ∈ {0.4, 0.5, 0.6}`
- **244 / 244** à `floor ∈ {0.7, 0.8}`

5 exemples de faux négatifs (`id`, `kind`, `severity`, `salience` brute) :
1. `id=105309`, `kind='algedonic:delivery_integrity'`, `severity='high'`, `salience=0.0`
2. `id=105427`, `kind='algedonic:delivery_integrity'`, `severity='high'`, `salience=0.0`
3. `id=105454`, `kind='algedonic:delivery_integrity'`, `severity='high'`, `salience=0.0`
4. `id=105514`, `kind='algedonic:delivery_integrity'`, `severity='high'`, `salience=0.0`
5. `id=105579`, `kind='algedonic:delivery_integrity'`, `severity='high'`, `salience=0.0`
