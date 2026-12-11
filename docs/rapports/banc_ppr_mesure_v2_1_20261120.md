# Banc PPR — Mesure provisoire sur la vérité v2.1 (20/11/2026)

> **Statut** : **mesure provisoire, vérité non exhaustive**.  
> **Cause des 25 retraits** : **hypothèse non prouvée** (aucune attribution causale à l'arbre partagé vs worktree).

---

## 1. Périmètre et ensemble admissible

Source : `C:/tmp/banc_voisinage_traces_20261119/derivation_v1_v2_1_b/` (`comparaison.json`, `relations_v2_1.json`, `voisinage_par_germe.json`).

- **Fichiers prévus** : 300 (`fichiers_communs_compares` : 292 ; `non_observes_v2_1` : **8**).
- **Germes du périmètre** : **243** (dont **11** en état `UNKNOWN` en v2.1).
- **Paires totales** : **491**
  - **Stables (v1/v2.1)** : **457**
  - **Non stables** : **34** (25 retraits, 8 ajouts, 1 changement `DIRECT -> IMPORT`)
- **Règles d'admissibilité** :
  - Les **25 retraits** restent `UNKNOWN` et ne sont jamais transformés en faux négatifs.
  - Les relations `INCOMPLET` et `CHAINE_INCOMPLETE` sont marquées `UNKNOWN` et exclues de l'ensemble admissible.
  - Les **8 fichiers non observés** et les **11 germes `UNKNOWN`** restent explicitement hors périmètre.

---

## 2. Non-circularité et graphe mesuré

- **Graphe PPR mesuré** : graphe d'imports (`graphe_imports(racine)` dans `tools/bancs/banc_voisinage_modules.py`, via `scan_forge_modules`, orienté `aval` + `amont` dans `scores_imports`).
- **Moteur mesuré** : `app/forge_graph_ppr.py` (`ppr`, `ppr_multi`, `classer`).
- **Règle de non-circularité** : comme le PPR opère sur le graphe d'imports, les relations `IMPORT` de la vérité ne jugent **pas** le PPR.
  - **Mesure principale** : `DIRECT + CHAINE_COMPLETE` uniquement (paires stables).
  - **Mesure séparée (circulaire)** : relations `IMPORT` rapportées à part et explicitement qualifiées de **circulaires**.

---

## 3. Script de mesure et exécution

Le script `tools/bancs/banc_ppr_sur_verite_v2_1.py` (écrit par AGY `3889ab046`, intégré à alpha par `6201d1cbe`) implémente :
- l'extraction de l'ensemble admissible (`DIRECT + CHAINE_COMPLETE` stables), des 34 paires non stables, des paires `UNKNOWN` (`INCOMPLET` / `CHAINE_INCOMPLETE`), des 8 fichiers non observés et des 11 germes `UNKNOWN` ;
- le calcul de `rappel@5`, `rappel@10`, `MRR` (via `juger` de `banc_voisinage_modules.py`) pour `ppr` et `ppr_multi` sur `scores_imports` ;
- le calcul de la couverture (`germes_mesures_principal / 243`) ;
- le rapport séparé (circulaire) sur `IMPORT`.

Ajouts du 20/11 après-midi : référence « imports seuls » (`12feb9f8a`, voisins immédiats aval+amont, sans propagation) ; réordonnancement des MÊMES candidats par nom, degré croissant/décroissant et score PPR, plus taille du graphe et SHA de l'arbre mesuré (`ac6dad119`, `97c777c6d`). NR : `tests/nr/test_banc_ppr_reference_imports_directs_nr.py`, `tests/nr/test_banc_ppr_reordonnancement_nr.py`.

---

## 4. Résultats mesurés (20/11, job_2314648b6f39)

Exécution : `mesurer_banc()` par défaut (traces ci-dessus), arbre `ac6dad119aa5`, graphe d'imports **1 895 nœuds / 3 184 arêtes**, PPR `propagation_probability=0.85`, `max_iter=100`, `tol=1e-9`. JSON complet : `C:/tmp/laforge_jobs/out/banc_ppr_reference_20261120.json`. Germes mesurés : **141 / 243** (couverture 58 %). rappel@k = part des germes dont AU MOINS UN vrai voisin est dans le top-k.

### 4.1 Découverte (vérité DIRECT + CHAINE_COMPLETE)

| Bras | @5 | @10 | MRR@5 | MRR@10 |
|---|---|---|---|---|
| PPR | 0,773 (109) | 0,865 (122) | 0,560 | 0,573 |
| PPR multi | 0,773 (109) | 0,865 (122) | 0,560 | 0,573 |
| Référence voisins directs | **0,823 (116)** | **0,887 (125)** | **0,588** | **0,596** |
| Voisins directs sans coupe | 0,943 (133), 12,9 voisins en moyenne | – | 0,599 | – |

Circulaire (vérité IMPORT, ne juge pas le PPR) : PPR @5 0,723.

### 4.2 Réordonnancement des voisins directs (mêmes candidats, rappel liste entière 0,943 pour tous)

| Ordre | @5 | @10 | MRR liste entière |
|---|---|---|---|
| **score PPR** | **0,823 (116)** | **0,908 (128)** | **0,609** |
| degré décroissant | 0,801 (113) | 0,901 (127) | 0,578 |
| nom | 0,794 (112) | 0,872 (123) | 0,555 |
| degré croissant | 0,674 (95) | 0,830 (117) | 0,467 |

(La « référence » du 4.1 classe d'abord les voisins présents dans les deux sens, puis par nom : MRR 0,599.)

### 4.3 Lecture

- Comme DÉCOUVREUR, le PPR ne bat pas les imports directs sur cette vérité (−7 germes @5).
- Comme RÉORDONNANCEUR des voisins directs, il est premier, de peu (+3 germes @10, +0,01 MRR contre la référence) ; différence NON testée statistiquement.
- `ppr_multi` = `ppr` : un seul germe par requête dans ce protocole ; le multi-germes n'est PAS validé.
- Vérité EN PARTIE CIRCULAIRE (les appels suivent largement les imports) : favorise mécaniquement la référence. Strates non circulaires (runtime sans import, co-modifications git) déléguées le 20/11 (Codex, job_6b147b37).
- Écart MRR PPR 0,5628 (exécution dans le worktree AGY, 13 h 55) contre 0,5600 (alpha) à touches égales : `forge_graph_ppr.py` et `banc_voisinage_modules.py` IDENTIQUES entre les deux ; hypothèse = graphe d'imports scanné sur deux arbres différents. Le SHA et la taille du graphe sont désormais écrits par le banc pour trancher.
