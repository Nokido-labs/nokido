# Mesure lecture seule : `high` sans habituation (decision owner 18/11, commit `4b5d2b8b6`)

## 1. Echantillon fixe
Source : `%NOKIDO_ROOT%\sandbox\critical_events.db` (`mode=ro`, table `forge_critical_events`), `id` **105009** a **108644** inclus.

- **Total** : **3636** evenements
- **Ventilation par `severity`** :
  - `info` : 1647
  - `warn` : 1606
  - `high` : 244
  - `warning` : 129
  - `medium` : 10
  - `critical` / `fatal` / `emergency` : 0

## 2. Regles des trois variantes
Rejeu en memoire sur les 3636 evenements avec `forge_amygdala.appraise` (seuil de publication `floor = 0.4`, fenetre d'habituation `HABITUATION_FENETRE_S = 600` s) :

- **A (avant `4aa28ead9`)** : `appraise` seul, sans plancher de gravite ni habituation.
- **B (`4aa28ead9`)** : ajout de `_plancher_par_gravite` (`high -> 0.6`, `critical/fatal/emergency -> 1.0`) et habituation via `_cle_habituation` (`_SEVERITES_SANS_HABITUATION = {"CRITICAL", "FATAL", "EMERGENCY"}`, donc `high` est habitue apres consommation).
- **C (`4b5d2b8b6`, etat actuel)** : meme regle que B, mais `_SEVERITES_SANS_HABITUATION = {"HIGH", "CRITICAL", "FATAL", "EMERGENCY"}` (`high` n'est jamais habitue).

## 3. Tableau comparatif A / B / C

| Metrique | Variante A (avant `4aa28ead9`) | Variante B (`4aa28ead9`) | Variante C (`4b5d2b8b6`) |
| --- | ---: | ---: | ---: |
| **Evenements publies (total)** | **7** | **242** | **249** |
| Publies `high` | 2 | 237 | 244 |
| Publies `info` | 5 | 5 | 5 |
| Publies `warn` / `warning` / `medium` | 0 | 0 | 0 |
| **Recurrences d'un meme `kind` (evenements repetes)** | 5 | 237 | 244 |
| **Kinds distincts publies > 1 fois** | 2 | 3 | 5 |
| **`high/critical` NON publies** | **242** | **7** | **0** |
| **Faux positifs potentiels** (publies < 600 s apres `processed_at` precedent) | 2 | 187 | 194 |

## 4. Verifications obligatoires
- **`high` repete apres consommation reste publie en (C)** : verifie (0 `high` supprime sur les 244). Exemples :
  1. `id=105427`, `kind=algedonic:delivery_integrity`, `salience=0.6` (`dt_since_proc=7653.1` s)
  2. `id=105454`, `kind=algedonic:delivery_integrity`, `salience=0.6` (`dt_since_proc=7970.9` s)
  3. `id=105514`, `kind=algedonic:delivery_integrity`, `salience=0.6` (`dt_since_proc=7906.1` s)
- **`critical` / `fatal` / `emergency` a `1.0` en (B) et (C)** : verifie dans `_plancher_par_gravite` (`critical/fatal/emergency -> 1.0`) et exclus de l'habituation dans les deux variantes (0 occurrence dans l'echantillon 105009..108644).
