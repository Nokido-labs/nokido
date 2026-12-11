# RSI_VALIDATION_PROSPECTIVE_ROUTAGE.md

**Document de conception** : protocole de validation prospective du routage RSI.
**Statut** : conception — aucune application de politique. **Livrable** : ce fichier Markdown, à committer.

Contexte : `tools/forge_rsi_adaptateur_routage.py` (commit 3a36f96db) évalue des politiques
{lourdeur → exécuteur} sur l'historique `tasks.db` avec un estimateur stratifié. Campagne du 02/12
(sortie `sandbox/rsi_routage/run_20261202_093005/rapport.json`, sha256 `53e7eef407d6…`) : **AUCUNE_ELITE**,
arrêt « 15 evaluations sans progrès », support < 20 par classe. Relecture externe : l'historique ne dit pas
ce qu'un autre exécuteur aurait fait d'une tâche qu'il n'a pas reçue (biais intra-classe) → il faut des
données **prospectives**.

Objectif : transformer l'hypothèse de routage apprise en une décision encadrée par un protocole de
validation prospective, sans toucher au noyau. Aucun code de production n'est écrit ; la lecture de
`tasks.db` s'effectue en mode `ro` seulement.

---

## 1. Objectif & périmètre

Ce protocole définit une procédure de **validation prospective** pour les politiques de routage RSI
(LLM → exécuteur). Il ne s'agit pas d'appliquer une politique en production, mais de générer des
données contrôlées permettant d'évaluer objectively différentes configurations de routage.

**Périmètre** :
- Accès en lecture seule (`mode=ro`) à la base `tasks.db`.
- Aucune écriture dans le noyau, aucune mutation de tâche, aucune application automatique de politique.
- Toute décision de promotion vers production doit passer par la porte L1 `evolution_autorisee`
  du juge `forge_mutation_judge` et recevoir l'approbation de l'owner.

**But** : produire, classer et interpréter des estimateurs de taux de succès par classe de lourdeur
et par exécuteur admissible, avec des intervalles de confiance statistiquement valides et des corrections
pour les multiples comparaisons.

---

## 1b. Non‑application du code (conception, aucune application)

La consigne précise « conception, aucune application ». Les références ci‑dessous sont **purement descriptives** et ne seront pas mergées tant que le propriétaire de décision n'a pas validé.

- `forge_task_executor.agents_executables()` : cette fonction décrit la liste des exécutants admissibles ; elle ne sera invoquée dans aucun code de production tant que la décision owner ne sera pas acquise.
- `record_evolution_experience` : cet outil de journalisation d'expérience sera invoqué uniquement après validation owner, dans le cadre du juge `forge_mutation_judge` porte L1 `evolution_autorisee`.
- Toute politique évaluée comme supérieure dans le cadre de ce protocole reste **candidate** ; son application en production est formellement interdite tant que le juge L1 n'a pas rendu une décision `PROMOUVABLE` signée par l'owner.

---

## 2. Affectation aléatoire bornée (framework ε)

**But** : produire des données prospectives d'attribution de tâches sans biais intra-classe, en
tirant au sort un sous-ensemble restreint d'exécuteurs admissibles pour chaque classe de lourdeur.

**Mécanisme** :
Pour chaque classe de lourdeur (legère, modérée, lourde) :

1. Récupérer la liste des exécutants **admissibles** via `forge_task_executor.agents_executables()`
   (`tools/forge_task_executor.py:9750`). Sont admis les familles `agy`, `codex`, `claude_headless`,
   `mammouth`, `opencode`. Sont refusées toutes les identités hors registre (`MISTRAL`, `MAMMOUTH`,
   `OPENCODE`, OAuth, `WORKER`, etc.) — cf. `identités_refusees` du rapport de campagne.

2. Exclure les exécutants **suspendus** via `_executeur_suspendu` (`tools/forge_task_executor.py:2013`).
   État `None` = vivant ; état autre = surface indisponible / en repos / suspendu → exclusion.

3. Pour chaque classe, effectuer un tirage **uniforme** au sein des exécutants admissibles restants,
   limité à une fraction **ε** (proposition : ε ∈ [0.05‑0.15], ex. ε = 0,10 = 10 %) des tâches de cette classe.
   Le reste des tâches de la classe garde la **politique actuelle** (`policy_current`) comme **contrôle**.

4. Journaliser les probabilités d'affectation par tâche dans `tasks.db` (mode `ro`) sous forme de colonnes :
   - `affectation_prospectif` (TEXT) : champ JSON `{"executant":"X","prob":"p","timestamp":...}` describing
     the prospective assignment for this task, où :
     - `executant` est le nom de l'exécuteur désigné (ou `null` si politique actuelle/contrôle)
     - `prob` est la probabilité d'affectation à cet exécuteur dans le tirage ε
     - `timestamp` est l'horodatage ISO 8601 du tirage
   - `prob_alloc_{executor}` (float) : probabilité que la tâche soit attribuée à cet exécuteur
     dans le schéma de tirage borné ε (probabilité = ε / |admissibles| pour les exécutants tirés,
     probabilité = 0 pour les exclus, et probabilité = 1 - ε pour le contrôle/politique actuelle).
   - `alloc_timestamp` (texte ISO 8601) : horodatage du tirage.

5. La politique actuelle (`policy_current`) sert de groupe de contrôle ; elle est enregistrée dans les
   métadonnées de chaque tâche évaluée.

**Non-exclusions obligatoires** (toujours filtrées avant le tirage) :
- Tâches `reservee_a` (`_reservee_a`).
- Tâches nécessitant `ring0`.
- Tâches ciblées `modele_agy:`.
- Tâches sur surfaces payantes (`_SURFACES_PAYANTES`, repli gratuit seul uniquement si aucune alternative
  gratuite n'existe).

---

## 3. Estimateur de rendement

**But** : estimer le taux de succès de chaque politique de routage en corrigeant le biais d'échantillonnage
induit par le tirage borné ε et par la politique de contrôle.

**Choix d'estimateur** : on utilise soit :

- **IPS (Inverse Propensity Scoring)** : chaque observation est pondérée par le poids
  `weight = 1 / prob_alloc`, où `prob_alloc` est la probabilité d'avoir été attribuée à cet exécuteur
  dans le schéma de tirage borné ε.

- **Stratifié pondéré** : le taux de succès par (classe, exécuteur) est calculé en regroupant les
  observations et en appliquant les poids de probabilité issus du tirage ε.

**Formule commune** :
```
weight = 1 / prob_alloc
taux_estimé = sum(weight_i * succes_i) / sum(weight_i)
```
où `prob_alloc` est la probabilité d'inclusion dans le tirage ε pour l'exécuteur concerné.

**Seuil de support minimal** : au moins 30 observations par (classe, exécuteur). En dessous, le statut
est `UNKNOWN` (on ne devine jamais un FAIL ni un PASS). Si une (classe, exécuteur) a < 30 observations,
elle est regroupée sous la catégorie « autre ».

**Règle de regroupement** : lorsque le nombre d'observations pour une (classe, exécuteur) reste inférieur
à 30 tout au long de la campagne, la note « autre » regroupe effectivement toutes les (classe, exécuteur)
inadéquatement échantillonnées en une seule catégorie d'estimation non fiable. Les résultats pour ces
groupes ne sont pas publiés comme PASS/FAIL ; ils sont simplement marqués `UNKNOWN` et exclus des
classements de comparaison multiple.

**Comportement si un groupe n'atteint jamais le seuil** : si après la phase de collecte prospective le nombre
d'observations pour une (classe, exécuteur) est toujours < 30, on considère que le groupe est trop peu
représenté pour tirer une conclusion statistique. On ne produit ni estimateur ni intervalle de confiance pour
ce groupe ; on consigne `UNKNOWN` dans le rapport final et on poursuit l'analyse avec les groupes
suffisamment échantillonnés (≥ 30).

**Intervalles de confiance à 95 %** :
- **Wald binomial** : intervalle de confiance classique sur une proportion.
- **Bootstrap stratifié** : B répétitions (proposition : B = 1000) en resamplant stratifié par classe et
  exécuteur, en calculant la proportion de succès à chaque itération, et en prenant les percentiles 2,5 et 97,5.

**Correction pour la sélection multiple** : parmi N politiques candidates, on contrôle le taux de faux
positifs via :
- **Correction de Bonferroni** : seuil α divisé par N (conservateur).
- **Procédure de Benjamini‑Yekutieli** : contrôle du taux de faux découvertes (FDR) plus puissant quand
  les tests sont dépendants, comme c'est le cas ici.

---

## 4. Garde-fous

**But** : garantir que le tirage et l'évaluation n'introduisent pas de biais dangereux ou de comportements
non souhaités en production.

**Filtres stricts avant tout tirage** : on exclut formellement les tâches suivantes :
- Tâches `reservee_a` (`_reservee_a`).
- Tâches nécessitant `ring0`.
- Tâches ciblées `modele_agy:`.
- Tâches sur surfaces payantes (`_SURFACES_PAYANTES`, repli gratuit seul uniquement si aucune alternative
  gratuite n'existe).

**Arrêt automatique** : si le taux d'échec d'un bras (exécuteur + classe) dépasse un seuil de sécurité,
la campagne s'arrête automatiquement pour cet bras. Le seuil est défini dans `BudgetCampagne`
(`app/forge_autonomous_loops.py:813`, `campagne` :899) avec les paramètres `plafond_eval`, `stop_sans_progres`
et une frontière d'échec.

**Aucune application sans décision owner** : aucune politique évaluée comme supérieure n'est appliquée
automatiquement. Tout passe par la porte L1 `evolution_autorisee` du juge `forge_mutation_judge` (L1).
Une décision `PROMOUVABLE` n'est **proposée** à l'owner que via le mécanisme de mutation jugée ; elle
n'est jamais appliquée sans validation humaine explicite.

---

## 5. Points d'ancrage existants à étendre et effectifs nécessaires

**Aucun système parallèle** : tout s'enchaine sur l'existant. Les points d'ancrage suivants sont à
étendre/maturiser pour soutenir le protocole de validation prospective.

| Besoin | Point d'ancrage (fichier : fonction) | État / Action |
|---|---|---|
| Réaffectation / garde-fous de tirage | `tools/forge_task_executor.py:12289` `_reaffecter` (trace `reaffectations`, ping-pong interdit, `_reservee_a`, exigences `ring0`) | Existant ; à étendre pour y inclure le filtre ε et le journal `prob_alloc`. |
| Choix mesuré (arme) | `app/forge_motivation.py:724` `ordre_hedoniste_mesure` (+ armée dans `_reaffecter`, l.12381) | Existant ; à réutiliser pour prioriser les candidats dans le tirage ε. |
| Persistance / campagne | `app/forge_autonomous_loops.py` `record_evolution_experience` (652), `submit_candidate` (709), `BudgetCampagne` (813), `ControleurAB` (866), `campagne` (899) | Existant ; les colonnes `prob_alloc_{executor}` et `alloc_timestamp` doivent être ajoutées à la table `tasks`. |
| Juge / porte d'évolution | `forge_mutation_judge` — `evolution_autorisee` (L1) | Existant ; décisions `PROMOUVABLE` / `NON_PROMU` sortent de ce juge. |
| Données tâches | `app/forge_mcp_registry.py:7482` — `CREATE TABLE tasks` (`agent`, `status`, `cause_echec`, `lourdeur`, `created_at`, `classe`) | Existant ; il faut y ajouter les colonnes suivantes avec leurs types :

**Schéma récapitulatif de la table `tasks`** :

| Colonne | Type | Description |
|---|---|---|
| `affectation_prospectif` | TEXT JSON | Champ JSON `{"executant":"X","prob":"p","timestamp":...}` describing the prospective assignment for this task (nullable ; `null` si politique actuelle/contrôle). |
| `prob_alloc_{executor}` | FLOAT | Probabilité que la tâche soit attribuée à l'exécuteur concerné dans le schéma de tirage borné ε (probabilité = ε / |admissibles| pour les exécutants tirés, probabilité = 0 pour les exclus, et probabilité = 1 - ε pour le contrôle/politique actuelle). |
| `alloc_timestamp` | TEXT ISO‑8601 | Horodatage du tirage ε en format ISO‑8601 (utc, ex. `2026-12-02T09:30:00Z`). |

### 5.1 Effectifs nécessaires (calcul de puissance grossier)

- **Comparaison de deux proportions** : politique de contrôle vs candidat, α = 0,05, puissance 1−β = 0,80,
  marge Δ = 0,05 (paramètre `marge` du pilote), p̄ ≈ 0,8 (taux de succès attendu).
- **Taille de l'échantillon** : n ≈ ((1,96 + 0,84)² · 2 · p̄(1−p̄)) / Δ² ≈ **1000** évaluations-tâches par groupe
  (ordre de grandeur, suffisant pour distinguer Δ = 0,05).
- **Effectifs minimum par (classe, exécuteur)** : support minimal = 30 (`min_echantillons`) ; validation
  = base + élite → environ 3 × 30 par classe routée.
- **Élargissement MAP-Elites** : vers N candidats (suite au pilote en cours), ce qui multiplie le nombre
  d'évaluations nécessaires mais permet de découvrir des politiques supérieures.

### 5.2 Durée estimée au débit actuel de délégations

- **Phase 0 — Cadrage** : définition de ε, seed, min_echantillons, seuils d'arrêt (demi-journée).
- **Phase 1 — Collecte prospective** : tirage ε sur l'ensemble des tâches en cours, journalisation des
  probabilités (1 à 2 jours selon le volume de tâches en attente).
- **Phase 2 — Estimation** : calcul IPS/stratifié, CIs 95 %, corrections Bonferroni / Benjamini‑Yekutieli
  (1 jour).
- **Phase 3 — Validation / confirmation** : split exploration/validation (`part_validation` = 0,3), évaluation
  des candidats en validation (2 à 3 jours).
- **Phase 4 — Rendu owner** : proposition `PROMOUVABLE` ou `NON_PROMU` via le juge L1, décision finale (1 jour).

**Durée totale estimée** : **4 à 7 jours** au débit actuel de délégations, avec une phase de collecte
prospective qui peut être parallélisée selon la disponibilité des exécutants admissibles.

**Interdictions** : aucun code de production ; lecture de `tasks.db` en `mode=ro` uniquement.