# Rapport du rejeu complet unique f0b71085f (2026-12-09)

Job : `job_b2cd4fae9c5a` (journal `sandbox/jobs/job_b2cd4fae9c5a.log`). SHA figé : `f0b71085fd8be7df8a1aa5c60d757fb35b9c7458`, 11 fichiers modifiés, aucun fichier de code.

**Verdict : INCOMPLET.** Il n'est converti ni en PASS ni en FAIL.

> **Cause de la troncature (ajout à l'intégration, source : fiche de chantier 09/12 ~14 h 15).** Le journal s'arrête au
> bloc 5/16 parce que le job a été **arrêté volontairement** (`job_kill`, 7 pid, 0 survivant) sur décision owner :
> « pourquoi un rejeu complet si ce n'est pas durci ? ». Ce n'est ni un crash ni un gel. Le GO unique du rejeu est
> consommé ; le rejeu certifiant viendra après le durcissement P0 (fait : 42916ff53, aecbf29cf, 3fff92ff8, 48d15ba02,
> 8ee8a8fc8), sur nouveau GO owner.

## Limite de ce rapport
Cette session n'a lu que le journal. Elle n'a pas pu lire `ci_proof.json`, les JUnit par bloc, `tools/forge_ci_proof.py` ni `tools/ci_local.py`. Elle n'a pas pu non plus rejouer un nodeid seul. Ces fichiers sont hors du worktree : le shell (limité à git, pytest, tail, head, grep, ls) refuse les chemins hors worktree. L'outil Read ouvre `tools/forge_ci_proof.py`, mais ni le JUnit ni le `ci_proof.json` du rejeu n'ont été localisés, et la règle d'état final n'a pas été extraite. Une prochaine session devrait lire ce module avec Read pour combler les sections 3 et 4. Tout ce qui suit vient donc du journal seul. Les points non établis sont marqués « NON ÉTABLI ». Rien n'est déduit ni inventé.

## 1. Statistiques par bloc (journal seul)
Plan : 3068 fichiers, 16 blocs d'au plus 200 fichiers, 2 processus pytest isolés (RAM libre 12,5 Go).

Le journal est tronqué : il s'arrête au démarrage du bloc 5/16. Les blocs 1 à 3 ont une ligne de synthèse. Le bloc 4 n'en a aucune, et les blocs 5 à 16 non plus.

Les deux shards tournent en parallèle et leurs lignes de synthèse sont entrelacées. L'attribution ci-dessous est celle que le journal permet, d'après les lignes de pic mémoire qui suivent chaque synthèse.

| Synthèse pytest | Durée | Issue | Bloc |
|---|---|---|---|
| 1295 passed, 1 skipped | 278,5 s | OK rc=0 | 2 |
| 2 failed, 1203 passed, 1 skipped | 291,9 s | FAIL rc=1 | 1 |
| 1804 passed, 4 skipped | 196,2 s | OK rc=0 | 3 |
| bloc 4 | — | NON ÉTABLI | aucune synthèse |

Total des blocs 1 à 3 : 4302 passed, 2 failed, 6 skipped. Ce sont des blocs distincts, donc sans double compte. Les erreurs ne sont pas chiffrées dans le journal.

Quatre fichiers ont tué leur worker et sont exclus des passes suivantes :
- `tests/nr/test_c_nr.py`
- `tests/nr/test_0_nr.py`
- `tests/nr/test_1_nr.py`
- `tests/nr/test_2_nr.py`

Ils ne sont ni comptés comme passés ni comme échoués. C'est une perte de couverture.

## 2. Échecs nommés
Le journal affiche « 2 failed » pour le bloc 1 sans donner les nodeids. Ils sont dans le JUnit du bloc 1, que cette session n'a pas pu lire. **Les 2 nodeids sont NON ÉTABLIS, donc aucune cause (code, test, environnement, flaky) n'est démontrée.** Aucun nodeid n'a été rejoué seul.

Pour combler ce manque : lire le JUnit du bloc 1 dans le worktree `--reference`, puis lancer `python -m pytest <nodeid> -q` sur chaque nodeid, deux fois au moins, pour distinguer un flaky d'un défaut stable. Les 4 fichiers `tests/nr/*` qui ont tué leur worker sont à analyser de la même façon, chacun seul.

## 3. États coexistants
Le journal contient 8 lignes `[ci-proof] ci_proof.json — CAPTURED/...` avec le même `contrat=70c84acf5645` et le même `env=0601ca6bda25` :
- SUITE_COMPLETE : 6 lignes.
- SUITE_PARTIELLE : 1 ligne.
- SUITE_INCOMPLETE : 1 ligne.
- `plan=bfc6793d7ae4` partout, sauf une ligne à `92bda6fa06c8`.

Elles apparaissent pendant l'exécution, avant la fin du bloc 4. Ce sont donc des captures intermédiaires de `ci_proof.json`, pas un état final. Le journal ne permet pas d'en dire plus.

**État FINAL retenu par `forge_ci_proof` et règle de priorité : NON ÉTABLIS.** Le `ci_proof.json` final et le code de `tools/forge_ci_proof.py` n'ont pas été lus. La dernière ligne `[ci-proof]` du journal est SUITE_COMPLETE. Elle ne doit pas être prise pour l'état final, puisque le journal s'arrête au bloc 5/16.

## 4. « environnement DIVERGENT »
Le journal dit seulement : « NON CERTIFIANT : lock declare mais environnement DIVERGENT : un hash de lock sans reconciliation n'affirme rien ». Il donne `env=0601ca6bda25`.

- Lock déclaré : NON ÉTABLI.
- Environnement observé : NON ÉTABLI.
- Liste exacte des paquets et versions qui diffèrent : NON ÉTABLIE. Le journal n'en contient aucune.

Pour une preuve CERTIFIANTE, il faut produire cette liste, par exemple en comparant `pip freeze` de l'interpréteur du rejeu au lock déclaré. Puis il faut soit réconcilier le lock, soit réconcilier l'environnement. À proposer au propriétaire. Rien n'a été installé ni désinstallé.

## 5. Verdict : INCOMPLET
Preuves :
- Le journal s'arrête au bloc 5/16, sans synthèse pour le bloc 4 ni trace des blocs 5 à 16.
- Le bloc 1 a 2 échecs non nommés.
- 4 fichiers `tests/nr/*` ont tué leur worker.
- La preuve est NON CERTIFIANTE (environnement DIVERGENT).
- Le journal indique « verdict du job : failed » pour la chaîne `wj_t`.

Ce n'est pas un PASS. Un FAIL complet n'est pas non plus démontrable, faute d'avoir vu les blocs 4 à 16.

## Correctifs proposés (non appliqués dans ce lot)
Aucun fichier:ligne ne peut être cité, car le code n'a pas été lu.
1. Nommer les 2 échecs du bloc 1 depuis le JUnit, puis les rejouer seuls.
2. Analyser les 4 fichiers `tests/nr/*` qui tuent leur worker, chacun seul.
3. Lister les écarts lock/environnement et réconcilier l'un des deux.
4. Faire écrire à `ci_local.py` l'état final de la preuve dans une ligne de journal explicite.

La règle « le rejeu ne se relance jamais » est respectée : rien n'a été relancé.
