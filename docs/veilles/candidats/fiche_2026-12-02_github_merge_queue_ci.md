---
brouillon: docs/veilles/brouillons/brouillon_wj_a0c002b209_github_merge_queue_merge_group_ci_concur_2026-12-02.md
brouillon_sha12: 6063234aab6c
modele: docs/veilles/fiche_v4_execution_durable_2026-09-23.md
provenance: CLAUDE_CODE claude-opus-5-5 (AGY sans livrable le 02/12 matin)
fiche: docs/veilles/fiche_2026-12-02_github_merge_queue_ci.md
job_id: wj_a0c002b209
---
# Fiche Pipeline B — file d'intégration (merge queue) et fluidité des CI, confrontées au merge gate (2026-12-02)

Veilles : `wj_a0c002b209` (17 pages docs.github.com : merge queue, `merge_group`, concurrence, déclencheurs, cache,
rulesets, runners) et `wj_208e9653e7` (GitHub engineering, GitLab merge trains, Mergify batches et checks parallèles,
bors « not rocket science », Uber « keeping master green », test impact analysis, testmon, trunk-based).
Demande owner 02/12 : « fluidifier les nombreuses CI qui attendent et les futurs CI/CD ».

## 1. PATTERNS

| Mécanisme | Ce qu'il garantit | Coût | Source |
|---|---|---|---|
| Merge queue : PR testée sur une branche temporaire = base + PR précédentes de la file + elle (`merge_group`) | ce qui entre dans la base a été testé SUR LE RÉSULTAT FUSIONNÉ | un run par groupe ; workflows déclenchés sur `merge_group` | `wj_a0c002b209` (`watch_983696c140_10`) |
| Éviction : check requis rouge ou conflit → PR retirée, groupes suivants reconstruits sans elle | un rouge n'arrête pas la file | relance des groupes situés derrière | `wj_a0c002b209` (`watch_983696c140_10/11`) |
| Lots (batch) + bisection sur rouge | N PR pour ~1 run quand tout est vert | rouge = log2(N) runs en plus | `wj_208e9653e7` (Mergify, GitLab merge trains) |
| Checks parallèles spéculatifs (base+L1, base+L1+L2, …) | latence d'une file ≈ un run | runs gâchés si un amont échoue | `wj_208e9653e7` (Mergify, Uber SubmitQueue) |
| Concurrence `group: ${{ github.workflow }}-${{ github.ref }}` + `cancel-in-progress: true` (incompatible avec `queue: max`) | un seul run utile par branche, le périmé est annulé | perte des runs avancés | `wj_a0c002b209` (`watch_282004a9a4_02..10`) |
| Filtres de chemins, runs sautés, tests par impact | ne tester que ce que le changement peut casser | oubli si la carte d'impact est fausse → suite complète périodique | `wj_a0c002b209` ; `wj_208e9653e7` (TIA, testmon) |
| « Not rocket science rule » | la base passe toujours ses tests | file sérialisée | `wj_208e9653e7` (bors) |
| `pull_request` teste la merge-ref (`GITHUB_REF`) | le test vise l'arbre fusionné | la merge-ref vieillit si la base avance | `wj_a0c002b209` (`watch_c6df1485f7_35`) |

## 2. NOKIDO_EXISTING

| Rôle | Porteur | Statut (mesuré 02/12) |
|---|---|---|
| Intégrer une livraison | `tools/forge_merge_gate.py::reconcilier` | VIVANT (`899a9a613`, 42 verts) |
| Tester l'arbre fusionné | `forge_merge_gate.py::_achever` (pytest à la racine partagée après application, interpréteur du hub) | VIVANT ; équivalent `merge_group`, sous le compte du hub |
| Dire les rouges | `forge_merge_gate.py::_extraire_rouges` | VIVANT depuis `b33c2c219` |
| Prédire les conflits | `forge_merge_gate.py::predire_conflits`, `_merge_tree_3_voies` | VIVANT, conflits TEXTUELS seulement |
| Vérifier avant intégration | `forge_merge_gate.py::verifier_livraison`, `pre_revue` | VIVANT |
| Tests lancés | liste nommée (`tests=[...]`), `suite_nr(explicit)` | VIVANT ; pas de sélection par impact |
| CI locale | `tools/ci_local.py` | VIVANT ; CI complète = GO owner |
| Isolement | worktrees `nokido_worktrees/taches/*`, `forge_worktree.cible_ecriture` | VIVANT |
| Admission | `app/forge_lane_admission.py::_get_system_health` | VIVANT ; fenêtre CPU 15 s (`bbd0fd6f2`) |

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| Fragments `wj_a0c002b209` (n_ingested=332, n_stored=17), brouillon `wj_208e9653e7` | **MEASURED** (02/12, `list_jobs`) |
| `reconcilier` intègre une livraison à la fois (alpha + elle seule) | **MEASURED** (02/12 : `899a9a613`, `b33c2c219`) |
| Gate ≠ bac : `NameError` d'import visible sous le hub, invisible sous le bac | **MEASURED** (02/12, `b86a3b8f0`) |
| Arbre fusionné ≠ commit livré (consigne partie d'alpha sans le lot) | **MEASURED** (02/12, `lot2b_correction_revue`) |
| 4 tâches AGY sérialisées sur un exécuteur, sans file commune | **MEASURED** (02/12, position_file) |
| Gain des lots et de la spéculation sur nos volumes | **NON MESURÉ** (cf. §5) |

## 4. GAPS

1. Pas de file d'intégration : deux livraisons vertes seules peuvent casser alpha ensemble ; `predire_conflits` ne voit que le texte.
2. Pas de groupes cumulés ni d'éviction : passes séquentielles, rouge traité à la main.
3. Tests choisis à la main : un test oublié passe inaperçu ; aucune sélection par impact.
4. Pas de péremption : une livraison re-soumise ne rend pas l'ancienne périmée.
5. Gate sous un seul compte : un défaut visible dans l'autre environnement échappe.

## 5. MINIMAL_EXPERIMENT

Fixture locale (0 réseau, 0 écriture dans `V:`) : dépôt git temporaire, alpha + L1 (vert), L2 (vert seule, ROUGE avec
L1), L3 (vert). Séquentiel (`reconcilier` ×3) : 3 passes, alpha rouge après L2. File cumulée avec éviction : alpha
toujours vert, L2 seule refusée, nombre de passes mesuré.

## 6. NR

- `tests/nr/test_merge_gate_file_cumulee_nr.py` (avec le chantier) : scénario §5, alpha jamais rouge, motif d'éviction.
- `tests/nr/test_merge_gate_tests_par_impact_nr.py` : un test qui importe un fichier touché rejoint la passe (union).
- Existant à garder vert : `test_merge_gate_dit_les_rouges_nr.py`.

## 7. DECISION

PROPOSÉE à l'owner, rien n'est implémenté :
1. Étendre `forge_merge_gate.reconcilier` d'un mode `file` (passes cumulées, éviction, reconstruction), séquentiel
   d'abord ; spéculation parallèle après mesure de la capacité du corps.
2. Sélection de tests par impact (union avec la liste nommée) ; CI complète périodique sur GO owner.
3. Péremption d'une livraison re-soumise (patron `cancel-in-progress`).
4. Gate sous les deux comptes pour les modules importés par le bac, en observation d'abord.
Ordre proposé : 2, 1, 3 ; 4 en observation. `wj_a0c002b209` et `wj_208e9653e7` digérées par cette fiche.
