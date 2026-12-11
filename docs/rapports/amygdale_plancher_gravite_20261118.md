# Mesure avant/après — Plancher de salience par gravité (voie haute amygdale)

Date : 2026-11-18  
Base analysée : `%NOKIDO_ROOT%\sandbox\critical_events.db` (mode `ro`, table `forge_critical_events`)  
Périmètre : **3 666 événements** (plancher voie haute `0.6`, fenêtre d'habituation `600 s`).

## Modifications appliquées

- `app/forge_amygdala.py` (`appraise_and_publish`) : ajout du paramètre optionnel `plancher_salience: Optional[float] = None`, appliqué **avant** `_habituer` (`salience = round(max(v.salience, float(plancher_salience)), 3)`).
- `app/forge_critical_events.py` (`_plancher_par_gravite`, `_voie_haute_amygdale`) : mapping `critical`/`fatal`/`emergency` -> `1.0`, `high` -> `0.6`, autre -> `None`, transmis à `appraise_and_publish`. Voie basse inchangée.
- `tests/nr/test_amygdale_plancher_gravite_nr.py` : NR couvrant `high` (0.6), `critical`/`fatal`/`emergency` (1.0), `warning` (salience brute), habituation après plancher sur `high` répété, et passage du paramètre par `_voie_haute_amygdale`.

## Tableau comparatif avant / après (`floor = 0.6`, fenêtre `600 s`)

| Métrique | Avant (sans plancher) | Après (avec plancher) |
|---|---:|---:|
| Alertes émises (total) | 5 | 248 |
| — `high` | 0 | 243 |
| — `info` | 5 | 5 |
| Répétitions absorbées (habituation) | 2 | 7 |
| Faux négatifs `high`/`critical` restants | 250 | 7 |

Les 7 `high` non émis après modification correspondent exactement aux 7 répétitions absorbées par l'habituation dans la fenêtre de 600 s (0 faux négatif sur première occurrence).
