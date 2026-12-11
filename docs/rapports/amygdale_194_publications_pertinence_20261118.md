# Mesure lecture seule : pertinence des 194 publications `< 600 s` (variante C)

## 1. Perimetre et methode
- **Source** : `sandbox/critical_events.db` (`mode=ro`, table `forge_critical_events`), `id` **105009** a **108644** inclus (**3636** evenements).
- **Regle rejouee (variante C)** : `app.forge_amygdala.appraise` avec plancher `high -> 0.6`, `critical/fatal/emergency -> 1.0`, et `_SEVERITES_SANS_HABITUATION = {"HIGH", "CRITICAL", "FATAL", "EMERGENCY"}`.
- **Total publie** : **249** evenements (`salience >= 0.4`), dont **194** publies moins de `600 s` apres le `processed_at` de l'occurrence precedente du meme `kind`.

## 2. Ventilation par `kind` et `severity` (OBSERVE)

| `kind` | `severity` | Nombre | Part (/ 194) |
| --- | --- | ---: | ---: |
| `organ_pulse:heartbeat` | `high` | 189 | 97,4 % |
| `algedonic:port_reconcile` | `high` | 2 | 1,0 % |
| `algedonic:delivery_integrity` | `high` | 2 | 1,0 % |
| `algedonic:port_reconcile_recidive` | `high` | 1 | 0,5 % |
| **Total** | **`high`** | **194** | **100,0 %** |

## 3. Indices observables d'activite de l'incident (OBSERVE)

| `kind` | Suivant `<= 600 s` | Suivant `<= 1 h` | `trace_id` / payload observable | Remediation / acquittement trace |
| --- | ---: | ---: | --- | --- |
| `organ_pulse:heartbeat` (189) | 2 / 189 | 185 / 189 | `trace_id="system"` ; `119/189` avec `warns`/`embolies` modifies vs precedent, `70/189` identiques | Aucun `kind` de remediation/acquittement associe dans l'echantillon |
| `algedonic:port_reconcile` (2) | 1 / 2 | 1 / 2 | `trace_id="system"` ; `id=105971` (`[4800]`, `tick=18185`), `id=105974` (`[4704]`, `tick=18186`) | Le `kind` lui-meme trace la terminaison de listeners fantomes distincts |
| `algedonic:delivery_integrity` (2) | 0 / 2 | 0 / 2 | `id=106584` (`2 consecutif(s)`, `59aa0567`, `dt_prev_proc=-0.1 s`), `id=106755` (`3 consecutif(s)`, `d39f95d4`, `dt_prev_proc=-48.1 s`) | Aucun `kind` de remediation/acquittement associe dans l'echantillon |
| `algedonic:port_reconcile_recidive` (1) | 0 / 1 | 0 / 1 | `trace_id="system"` ; `id=107028` (`NokidoSearxng : 4 doublons d'ecoute en 24 h`, `tick=18354`, `dt_prev_proc=190.4 s`) | Aucune occurrence suivante ni remediation tracee dans la fenetre |

## 4. Classement par `kind` (DEDUIT / INCONNU)

| `kind` | Classement | Justification basee sur les indices observables |
| --- | --- | --- |
| `organ_pulse:heartbeat` | **PERTINENT** | **DEDUIT** : `185/189` sont suivis d'une nouvelle occurrence dans l'heure et `119/189` montrent une evolution des `warns`/`embolies` ; l'incident (`embolies=['phantom_services']`) reste actif a la publication (avec `70/189` repetitions a payload identique). |
| `algedonic:port_reconcile` | **PERTINENT** | **DEDUIT** : les 2 publications (`id=105971`, `id=105974`) ciblent des PID distincts (`[4800]` vs `[4704]`) sur des ticks distincts (`18185` vs `18186`). |
| `algedonic:delivery_integrity` | **PERTINENT** | **DEDUIT** : les 2 publications (`id=106584`, `id=106755`) portent sur des commits distincts (`59aa0567` vs `d39f95d4`) avec compteur d'echecs consecutifs croissant (`2` -> `3`). |
| `algedonic:port_reconcile_recidive` | **ILLISIBLE** | **INCONNU** : `0/1` occurrence suivante dans les `600 s` ou `1 h`, et aucune trace de remediation/acquittement ulterieure dans l'echantillon pour confirmer l'etat actif apres `id=107028`. |
