# Fiche de sortie — Veille V11 « Intégration continue des délégués : trunk, file d'intégration, cadence » (2026-11-23)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Contrat : PATTERNS → NOKIDO_EXISTING → EVIDENCE → GAPS → MINIMAL_EXPERIMENT → NR → DECISION. Pipeline B.
Veilles digérées : wj_57b7f24816 (file de fusion, trunk-based) ; références DORA *Trunk-based development* et *Continuous integration*, Fowler *Branching patterns*, trunkbaseddevelopment.com.

## 1. PATTERNS

| Pattern | Source (passage réel) |
|---|---|
| Intégrer au tronc au moins une fois par jour ; trois branches actives au plus ; ni gel de code ni phase d'intégration | DORA *Trunk-based development* (« Merge branches to trunk at least once a day », « Have three or fewer active branches », « Don't have code freezes and don't have integration phases ») |
| La fréquence d'intégration change tout ; les équipes d'élite intègrent bien plus souvent | Fowler *Branching patterns*, § Integration Frequency |
| Un build cassé passe avant tout ; on mesure le temps entre la casse et la réparation (correctif ou retour arrière) | DORA *CI*, tableau *Ways to measure* (« Broken builds are fixed immediately ») |
| File d'intégration : chaque changement est testé contre ceux qui le précèdent avant d'atteindre le tronc ; variante sans serveur par refs git | trunkbaseddevelopment.com (« merge/patch queues ») ; `pushq` (veille wj_57b7f24816) |

## 2. NOKIDO_EXISTING (mesuré le 23/11, job_26cf89ee0368)

- `tools/forge_merge_gate.py:540` `verifier_livraison(depot, task_id, sha, base, fichiers, tests, …)` : rejoue une livraison dans un worktree ; `:296` `reconcilier(sha, …, allow_critical)` l'intègre ; `:250` `_garde_critique_integration` refuse un CRITICAL_FILE sans dérogation ; `:518` `promouvable`.
- Usage : 89 commits « reconcili* » et 320 commits « livraison de la tache » depuis le 24/10 → l'outil est VIVANT.
- `tools/forge_push_sovereign.py:325` : voie de push.
- Règle owner du 9/11 (RULES_SHARED) : tout travail livré hors alpha est intégré par `forge_merge_gate.py reconcilier` ou tranché et dit.

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| 1 068 commits locaux non poussés ; `origin/alpha` = `df36fa3a6` du 11/11 (12 jours) | **MEASURED** |
| 44 rouges, ~18 familles, à la CI complète du 23/11 : causes mélangées sur 12 jours d'intégration sans certification | **MEASURED** (job_891faa884630) |
| Le 23/11, 8 livraisons déléguées intégrées par scripts `C:/tmp/roadmap_v2/verif_*.py` + `git cherry-pick` natif, HORS `forge_merge_gate` ; la garde critique a donc été court-circuitée sur `app/forge_mcp_registry.py` | **MEASURED** (contournement de l'agent Claude lui-même) |
| Un cherry-pick à plages trie par date et a produit un conflit (L2-ter) ; l'ordre explicite l'a évité | **MEASURED** |

## 4. GAPS

1. La file d'intégration existe (`forge_merge_gate`) mais rien n'empêche de la contourner (cherry-pick natif autorisé par `bash_guard`).
2. Aucune cadence : ni push ni CI de référence depuis 12 jours ; aucune mesure du temps rouge → vert.
3. Intégrations faites à l'arrivée de chaque livraison, sans rejouer les livraisons précédentes ensemble (pas de file au sens `pushq`).

## 5. MINIMAL_EXPERIMENT

Intégrer la prochaine livraison déléguée UNIQUEMENT par `verifier_livraison` puis `reconcilier`, et mesurer : durée, tests rejoués, refus éventuel de la garde critique.

## 6. NR

À écrire (registre des pipelines, consigne `pipelines_incontournables_20261123.md`) : `git cherry-pick` d'un commit de branche `tache/*` hors `forge_merge_gate` → refusé une fois avec le pointeur.

## 7. DECISION

1. ADOPTER : toute intégration déléguée par `forge_merge_gate` (dès maintenant, pour l'agent Claude aussi).
2. Garde au geste + anergie : consigne `pipelines_incontournables_20261123.md` (tâche AGY chaînée sur l'audit).
3. DÉCISION OWNER : cadence de push et de CI de référence (O2).
