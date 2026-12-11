# Fiche de sortie — Veille V13 « Preuve de CI liée au commit et mesure de la livraison » (2026-11-23)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Contrat : PATTERNS → NOKIDO_EXISTING → EVIDENCE → GAPS → MINIMAL_EXPERIMENT → NR → DECISION. Pipeline B.
Veilles digérées : wj_8d80eb25ee (SLSA, provenance), wj_597720bda9 (métriques DORA, Four Keys) ; références SLSA v1.0 *levels*, DORA *CI* (*Ways to measure*), DORA *Deployment automation*.

## 1. PATTERNS

| Pattern | Source (passage réel) |
|---|---|
| Build L1 : une provenance décrit comment l'artefact a été construit (plateforme, processus, entrées) ; L2 : provenance signée par une plateforme hébergée (contre l'altération après build) ; L3 : plateforme durcie | SLSA v1.0 *Security levels* (tableau Build L1-L3) |
| Le consommateur compare la provenance réelle à la provenance attendue | SLSA v1.0 (« compare each package artifact's actual provenance to those expectations ») |
| Mesurer la CI : part des commits qui déclenchent build et tests sans intervention, réussite quotidienne, temps casse → réparation | DORA *CI*, tableau *Ways to measure* |
| Quatre métriques de livraison : fréquence de déploiement, délai des changements, taux d'échec des changements, temps de restauration | Four Keys (dora-team/fourkeys, veille wj_597720bda9) |

## 2. NOKIDO_EXISTING (mesuré le 23/11, job_26cf89ee0368)

- `tools/forge_ci_proof.py:56` `CHAMPS_REQUIS` = `target_sha`, `observed_head`, `test_plan_hash`, `ci_contract_hash`, `environment_fingerprint` (+ `observed_tree`, l. 178) ; `manifeste(…)` l. 173 ; reprise de preuve entre observateurs à concordance stricte (même sha, plan, contrat, lock, substrat).
- Métriques DORA : AUCUN module (0 fichier ne mesure lead time, change failure, fréquence ou restauration).

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| La preuve de CI de Nokido lie le verdict au sha, à l'arbre observé, au plan de tests, au contrat de CI et à l'environnement : équivalent fonctionnel de SLSA Build L1 (provenance existe) | **VERIFIED** (code lu) ; signature et plateforme hébergée (L2) : **absent** |
| Délai commit → push actuel : jusqu'à 12 jours (1 068 commits) ; aucune CI de référence verte depuis | **MEASURED** |
| Temps casse → réparation : non mesuré (les 44 rouges ont vécu sans être vus) | **INCONNU** |

## 4. GAPS

1. Aucune métrique de livraison : le corps ne voit ni son délai de push, ni son taux de lots à corriger, ni son temps rouge → vert.
2. La preuve n'est pas signée (L2) — sans enjeu tant que la publication reste soumise au GO owner.

## 5. MINIMAL_EXPERIMENT

Un script en lecture seule sur git et les manifestes de preuve existants : (a) délai commit → push sur 30 jours ; (b) part des livraisons déléguées refaites ou corrigées ; (c) temps entre une CI rouge et la suivante verte. Aucun nouveau service.

## 6. NR

À écrire avec l'expérience : `test_metriques_livraison_nr` (sur un dépôt factice de 5 commits et 2 manifestes, les trois mesures sont exactes).

## 7. DECISION

1. Ne PAS créer de chantier SLSA : `forge_ci_proof` couvre l'essentiel (L1) ; L2 inutile sans plateforme hébergée.
2. ADOPTER la mesure DORA par lecture seule (§5) et l'exposer en une ligne au démarrage quand une valeur dérive (ex. délai de push > 3 jours).
3. DÉCISION OWNER : seuils (délai de push, cadence de CI de référence).
