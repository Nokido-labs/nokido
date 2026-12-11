# Audit des frontières des seuils — `tools/forge_kpi_methode.py` (LOT-5, lecture seule)

- Date : 2026-11-21 — Statut : lecture seule, AUCUN seuil ni code modifié.
- Méthode : lecture du code (`tools/forge_kpi_methode.py`, imports : stdlib seule) et raisonnement sur les regex et comparaisons.
  **Limite dite** : l'exécuteur n'autorisait pas l'exécution d'un interpréteur ; les comportements ci-dessous sont **déduits
  de la lecture, pas observés par appel**. Chaque cas est reproductible par un appel pur (`verdict_journal`, `red_cite`,
  `lots_premier_passage`) ; confirmation par exécution : INCONNU à ce jour.
- **Preuve par exécution (21/11, intégrateur)** : `job_146fc18a0c38` (`C:/tmp/laforge_jobs/lot5_preuve_execution_20261121.py`),
  journal de base sain → VERT, puis 14 cas S1, S2, S4, S5a, S6, S7 appelés sur les fonctions pures : **14/14 CONFIRMÉS**
  (dont S4 « gates … -ils ? » → VERT, S5a `[ILLISIBLE, VERT]` → 1/1, S7 « pas de RED observé » → `red_cite` vrai).
  S3 et S8 non rejoués.
- Constat préalable : le module ne porte aucun seuil numérique ; ses « seuils » sont des **règles de décision** (égalités,
  regex, ordre de passage). Elles sont auditées comme telles.
- Consommateurs : `tools/forge_post_commit.py:500-503` (importe `red_cite`), `tests/nr/test_garde_red_post_commit_nr.py`,
  `tests/nr/test_kpi_methode_nr.py`, `tests/nr/test_kpi_methode_lit_le_vocabulaire_reel_nr.py`, `main()` (rapport JSON).

## S1 — Zéro strict des compteurs de preuve : `champs[k] == "0"` (l.53, `_ZEROS` l.36)

| Point | Constat |
|---|---|
| 1. Valeur / décide / consommé | chaîne exacte `"0"` pour `echecs, erreurs, timeouts, blocs_sans_preuve, declares_absents` ; décide VERT vs ROUGE ; consommé par `lots_premier_passage` → FPY. |
| 2. Domaine | journal `ci_complete_<sha>.txt` dont la ligne `[preuve]` écrit des entiers décimaux sans zéro initial ni ponctuation. |
| 3. Frontière | `0` → sain. `1` → ROUGE. `00`, `0.0`, `+0`, `0,` (la regex `\S+` capture la virgule), `0;` → **ROUGE** alors que la valeur est zéro. Champ vide (`echecs=`) : `\S+` ne matche pas, clé absente → ILLISIBLE (correct). `None` en entrée : `.splitlines()` lève `AttributeError` (crash, pas de verdict). |
| 4. Wobble | Un changement purement typographique du format de la preuve (`echecs=0` → `echecs=0,`) fait basculer VERT → ROUGE sans variation de la réalité. Une valeur non parsable est rangée **ROUGE** (« NO ») et non ILLISIBLE (« UNKNOWN ») : l'inconnu est compté comme échec et dégrade le FPY. Écart de sens avec la règle « UNKNOWN n'est pas NO » (ici dans le sens prudent, mais biaisé). |

## S2 — Condition de santé : `etat == "SUITE_COMPLETE"` (l.53)

| Point | Constat |
|---|---|
| 1. | égalité sensible à la casse ; décide VERT/ROUGE. |
| 2. | valeur d'état émise par la CI de référence (forge_ci_reference). |
| 3. | `SUITE_COMPLETE` → sain ; `suite_complete`, `SUITE_COMPLETE.`, tout autre état (y compris un nouvel état légitime) → ROUGE. Absent → ILLISIBLE. |
| 4. | Ajout d'un état voisin côté CI (ex. `SUITE_COMPLETE_PARTIELLE`) → ROUGE silencieux ; aucune alerte « état inconnu ». |

## S3 — Ligne de preuve retenue : la dernière `[preuve] sha=` (l.47, 50)

| Point | Constat |
|---|---|
| 1. | `idx[-1]` : la dernière ligne gagne ; les clés dupliquées sur la ligne : `dict(findall)` garde la dernière. |
| 2. | un journal = un passage ; la ligne de preuve est supposée finale. |
| 3. | aucune ligne → ILLISIBLE ; une ligne ajoutée après coup (relance concaténée) remplace silencieusement la précédente. Sur une même ligne, `echecs=3` répété après `echecs=0` → la valeur finale seule compte (`echecs=0 … echecs=3` → ROUGE ; inversement `echecs=3 … echecs=0` → sain). |
| 4. | Journal concaténé de deux exécutions : le verdict est celui de la dernière, l'échec de la première disparaît. |

## S4 — Gate bloquant : `"Tous les gates bloquants passent" in ligne` (l.54)

| Point | Constat |
|---|---|
| 1. | recherche de sous-chaîne dans toute ligne **après** la dernière preuve ; sans lui, VERT impossible. |
| 2. | journaux où cette phrase n'apparaît que si les gates passent. |
| 3. | Phrase absente (journal tronqué juste après la preuve, gates non exécutés) → **ROUGE** alors que c'est un INCONNU : devrait être ILLISIBLE. Phrase présente dans un contexte négatif (« Tous les gates bloquants passent-ils ? », « … passent : NON », code ou log recopié sans préfixe `NNN |`) → **VERT** : faux sain. Seul le filtre `_LISTING` (`^\s*\d+\s*\|`, l.34) écarte le code recopié, et uniquement avec ce préfixe. |
| 4. | Un faux VERT est le défaut grave (la liste blanche est contournée par une sous-chaîne). Un journal tronqué bascule ROUGE/ILLISIBLE selon l'endroit exact de la coupure. |

## S5 — Regroupement en lots : `courant == 1` et traitement de ILLISIBLE (l.58-72)

| Point | Constat |
|---|---|
| 1. | un lot se ferme au premier VERT ; FPY = `verts_premier_passage / lots_clos` ; ILLISIBLE ignoré (ni pour ni contre). |
| 2. | passages triés par **mtime** (l.111) ; un journal par sha (limite dite l.14, passages sous-comptés). |
| 3. | `[]` → 0 lot, affichage « aucun lot clos » (correct, pas de division). `['VERT']` → 1/1. `['ROUGE','VERT']` → 0/1. `['ILLISIBLE','VERT']` → **1/1**. `['ROUGE','ILLISIBLE','VERT']` → 0/1. |
| 4. | (a) Un journal ROUGE dont une seule ligne de preuve perd un champ devient ILLISIBLE, sort du dénominateur et **fait passer le FPY de 0/1 à 1/1** : une variation négligeable du format retourne le KPI. L'inconnu est rangé du côté sain, ce qui est le défaut visé par la consigne. (b) L'ordre repose sur mtime : copier ou toucher les journaux réordonne les lots (`[ROUGE, VERT]` ↔ `[VERT, ROUGE]` : 0/1 + lot ouvert contre 1/1 + lot ouvert). (c) `lot_ouvert` n'entre pas dans le FPY : une série finissant en échec n'abaisse rien. |

## S6 — Qualification d'un correctif : `^(fix|feat)(\(|:)` (l.37, 78)

| Point | Constat |
|---|---|
| 1. | regex sensible à la casse (pas de `IGNORECASE`) ; décide le dénominateur `correctifs`. |
| 2. | sujets Conventional Commits en minuscules. |
| 3. | `fix: x`, `feat(a): x`, `fix(a)!: x` → correctif. `fix!: x`, `Fix: x`, `fix : x`, `fixup! …`, `feature: x`, `bugfix: x` → **non correctif** (exclu du dénominateur). `None` / `""` → non correctif (sans crash, `or ""`). |
| 4. | `fix!:` (rupture) est exclu alors que `fix(a)!:` est inclus : deux écritures voisines changent le dénominateur. Le RED vit souvent dans un commit **distinct** de type `test(...): RED --` (cf. historique : `a8629c9ff`) : le corps du commit `fix`/`feat` ne le cite pas, d'où un sous-comptage structurel. |

## S7 — Détection du RED cité : `_RED` (l.40)

| Point | Constat |
|---|---|
| 1. | `\bred\s+observ` ou `\bvus?\s+rouges?\b` ou `\bred\s+[0-9a-f]{7,40}\b`, insensible à la casse ; décide `red_cite`, **partagé avec la garde post-commit** (`forge_post_commit.py:500-503`). |
| 2. | corps de commit en français/anglais courant. |
| 3. | Frontière sur le sha : `red abcdef` (6) → non ; `red abcdef0` (7) → oui ; 40 hex → oui ; 41 hex → **non** (pas de `\b` après 40). `red observe`, `RED observé`, `red observes`, `red observation` → oui. `CI rouge` → non. |
| 4. | Faux positifs : `red defaced`, `red effaced`, `red facade1` (mots de 7 lettres a-f) comptent comme un sha. Négations : « pas de RED observé », « non vu rouge » → **red_cite vrai**. Faux négatifs : `RED vu`, `rouge observé`, `red-observe`, sha court de 6 caractères. Une phrase négative suffit donc à satisfaire une garde qui bloque les commits. |

## S8 — Plancher de date et bornes CLI (`--depuis`, `_valeur`, `_commits`, l.89-103)

| Point | Constat |
|---|---|
| 1. | défaut `2026-10-01` ; `git log --since=<depuis> alpha` ; `_valeur` lit l'argument suivant le nom. |
| 2. | date au format git ; branche `alpha` présente (échoue sinon). |
| 3. | `--depuis` en dernier argument → défaut silencieux ; `--depuis --sortie f` prend `--sortie` comme date. `alpha` absente → `RuntimeError` → `red = {"illisible": …}` puis « ILLISIBLE » (correct). Dossier de journaux absent : `journaux = []` → 0 passage, code retour 0, affiché comme une mesure vide et non comme INCONNU (à vérifier : aucun drapeau « dossier absent »). |
| 4. | `--since` est interprété par git au jour/heure locaux : un commit à la minute de la frontière dépend du fuseau (INCONNU, non vérifié par appel). Une date non parsable est acceptée de façon permissive par git : INCONNU. |

## Corrections PROPOSÉES (NON APPLIQUÉES, à ordonner par l'owner)

1. **P1 (S4, grave)** : exiger la phrase de gate en début de ligne et hors négation, ou une ligne structurée `[gates] etat=OK` ; phrase absente après une preuve saine → ILLISIBLE, pas ROUGE.
2. **P2 (S5a)** : un journal ILLISIBLE ne doit pas pouvoir faire passer un lot en « premier passage » : traiter ILLISIBLE comme « premier passage inconnu » (ouvre le lot comme douteux) ou publier FPY en intervalle [borne basse, borne haute].
3. **P3 (S1)** : parser les compteurs en entier (`int(re.sub(r"\D+$","",v))`), valeur non numérique → ILLISIBLE ; garder le contrat « zéro strict ».
4. **P4 (S2)** : état inconnu → ILLISIBLE avec raison, pas ROUGE.
5. **P5 (S3)** : refuser plusieurs lignes `[preuve]` contradictoires (ILLISIBLE) ou lire la dernière avec drapeau.
6. **P6 (S5b)** : ordonner par horodatage porté dans le journal (ou sha/ordre git), pas par mtime.
7. **P7 (S6/S7)** : documenter le périmètre de `fix!:` / `Fix:` ; remplacer le motif sha par un test `git cat-file -e` ou un format imposé `RED <sha>` précédé de marqueur ; ajouter un témoin négatif (« pas de RED observé ») aux NR. Ne pas modifier sans accord : la regex est partagée avec la garde post-commit.
8. **P8 (S8)** : analyseur d'arguments strict (`argparse`), drapeau « dossier de journaux absent » dans le rapport, date validée.
9. **Preuve par exécution** : ajouter un NR paramétré (hors de cet audit) fixant chaque cas ci-dessus, avant toute correction ; l'exécution ayant manqué ici, les cas S1-S8 restent à confirmer par appel.
