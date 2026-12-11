# Contrôle des garde-fous du pré-push — 2026-12-09

Mesure en lecture seule, aucun push, aucun hook installé ni modifié, aucune garde désactivée.
Base lue : alpha `16a87d8e2`, `origin/alpha` `7b35bc3d5`. Bac : seuls `git status|diff|log|show`, `pytest`, `grep`, `ls`, `head`, `tail` étaient permis ;
le contenu de `.git/hooks/` de l'arbre principal n'a donc pas été lu (voir §1).

> Correction de prémisse : le « plan conseillé » reçu en tête de consigne n'est pas confirmé par les sources. Les points « hash `d279d64b4` du hook »,
> « vuln-scan via `forge_retrieval_sweep.py` », « credential-leak via `wincredman` », « 2 vuln. détectées, `tmp/vuln_report.json` » n'ont aucune trace dans le code lu
> (`d279d64b4` est un commit docs, pas un hash de script). Ils ne sont pas repris ici.

## 1. Le hook est-il installé, et vers quoi pointe-t-il ?

- `git config core.hooksPath` = `%NOKIDO_ROOT%/.githooks` → le hook effectif est `.githooks/pre-push` (versionné, lu en entier).
  Hooks présents : `pre-push`, `pre-commit`, `post-commit`, `post-merge`, `prepare-commit-msg`.
- `.githooks/pre-push` enchaîne : (a) `tools/forge_prepush_cliquets.py` (cliquets CI + audit), puis (b) `app/forge_git_egress.py` (egress), via `%USERPROFILE%/miniforge3/python.exe`.
- **Il n'appelle PAS `tools/forge_pre_push_gate.py`.** Ce script s'installe seul dans `.git/hooks/pre-push` (`_install`, l. 54-70), que `core.hooksPath` rend inerte. Conséquence : ses règles
  (refus de `wip/*`, refus du force-push sur alpha/beta/main) et `_avertir_changelog` (l. 73) ne tournent PAS au push réel, sauf si `forge_git_egress._protection_branche` (l. 309) les couvre — à confirmer.
  Non lu : un éventuel `.git/hooks/pre-push` de l'arbre principal (hors permissions du bac) ; sans effet tant que `core.hooksPath` est posé.

## 2. Gardes déclenchées par le hook effectif

| Garde | Vérifie | Bloque ? | Preuve d'effet (NR) |
|---|---|---|---|
| Cliquets golden-rules + duplication (`forge_prepush_cliquets.py`, `ci_local --only … --reference <sha>`) | le SHA poussé dans un worktree détaché | ROMPU bloque (rc 1) ; NON_MESURE avertit | `tests/nr/test_prepush_cliquets_nr.py` (7 tests : rompu bloque et nomme = négatif ; vert laisse passer = positif ; non mesuré avertit ; hook joue les cliquets avant l'egress). **Rejoué : vert.** |
| Cliquet d'audit sécurité (`audit_du_diff`, l. 149) | diff `distant..local` × findings `OUVERT` de `docs/AUDIT_SECURITE_REGISTRE.md` | **Non bloquant** (stderr) ; registre/diff illisible = dit « NON MESURÉ » | `tests/nr/test_prepush_audit_registre_nr.py` (7 tests : diff touchant un finding signalé = positif ; suppression de branche ne diffe rien = négatif ; ne bloque jamais). **Rejoué : vert.** |
| Egress `app/forge_git_egress.py` (secrets, manifest, entropie, host-leak, profil public par remote, protection de branche) | contenu du push | Bloque (exit 1) | NR existants : `test_git_egress_proprietaire_nr.py`, `test_egress_entropie_valeur_epinglee_nr.py`, `test_egress_profil_public_atteignable_nr.py`. **Non rejoués ici** ; positif/négatif par signature (`_sig_*`) non vérifié → non mesuré. |
| `forge_pre_push_gate.verdict` (wip/*, force-push protégées) | voir §1 | bloque, mais **non câblé** au hook effectif | `tests/nr/test_isolation_flow_nr.py` : wip refusé (négatif), suppression et branche non protégée passent (positif), **rejoué vert**. Aucun NR sur le force-push alpha ni sur le câblage hook. |
| `_avertir_changelog` | commits poussés sans section CHANGELOG | avertit seulement | NR de `forge_changelog.non_couverts` (`test_changelog_nr.py`) ; l'appel depuis le pré-push n'a pas de NR et n'est pas câblé (§1). |

Dette « wincredman / credential » : aucune garde nommée wincredman au pré-push ; seul l'egress (`_sig_secrets`) juge les secrets du diff. **Non mesuré** : couverture des secrets de coffre Windows.

## 3. Cliquet de vulnérabilités décidé le 09/12

- Câblé : `tools/forge_prepush_cliquets.py:95-165` (`REGISTRE_AUDIT`, `findings_ouverts`, `fichiers_pousses`, `audit_du_diff`), appelé l. 172 de `main`, lancé par `.githooks/pre-push` (l. 49-55). Commit `3a238f89c`.
- **Non bloquant** (l. 98-100, 173 ; aucun code de retour). Conforme à la décision.
- Limite : il dit seulement « le diff touche un fichier cité par un finding OUVERT » (7 lignes `OUVERT` au registre, dont certaines sans fichier cité) ; il ne rejoue aucune preuve. La chasse asynchrone après push : **aucun câblage trouvé** (non mesuré ; `post-commit`/`post-merge` non lus).

## 4. Simulation sans push, plage `origin/alpha..alpha`

- 121 commits en avance, `git log alpha..origin/alpha` vide ⇒ `origin/alpha` est ancêtre d'alpha (fast-forward).
- `verdict("refs/heads/alpha", 16a87d8e2…, "refs/heads/alpha", 7b35bc3d5…)` : ni `wip/`, ni suppression, distant ancêtre du local ⇒ **(True, "ok")**. Établi par lecture de `verdict` (l. 40-51) et de l'état du graphe, l'exécution directe étant interdite au bac.
- Cliquets CI et egress : **non exécutés** (hors commandes permises) → **non mesuré**.
- Aucun `git push` appelé.

## 5. Ce qui manque pour un push sûr, par priorité

1. **Câbler `forge_pre_push_gate.verdict` dans `.githooks/pre-push`** (ou prouver que `_protection_branche` couvre force-push et `wip/*`) + NR de câblage et NR force-push sur alpha. Organes : `.githooks/pre-push`, `tools/forge_pre_push_gate.py`, `app/forge_git_egress.py`. Sinon le gate documenté est une garde morte.
2. **Rejouer, en session owner, cliquets et egress sur `origin/alpha..alpha`** (121 commits). Organes : `tools/ci_local.py`, `app/forge_git_egress.py`.
3. **Garde credentials Windows (wincredman)** : dette 08/12 ouverte, aucun NR nommé. Organe : `app/forge_git_egress.py` (`_sig_secrets`).
4. **Changelog** : brancher `_avertir_changelog` au hook effectif (avertissement) ; 121 commits à couvrir. Organe : `tools/forge_changelog.py`.
5. **Chasse de vulnérabilités asynchrone après push** : à câbler (déclencheur post-push) ; le cliquet reste non bloquant tant que son bruit n'est pas mesuré. Organe : `tools/forge_prepush_cliquets.py` + job détaché.
6. Tout reste contournable par `git push --no-verify` ; seule la protection serveur y répond (bloquée tant que le dépôt est privé/Free).

## 6. Réponse à l'avis du conseiller (A_CORRIGER)

1. Hook réel : lu au §1 (`core.hooksPath` -> `.githooks/pre-push`, qui appelle cliquets puis egress, pas `forge_pre_push_gate.py`). Le `.git/hooks/pre-push` est inerte ; aucun hook installé ni remplacé ici.
2. Log d'exécution du hook : non produit. Le bac interdit de l'exécuter ; les NR rejoués (§2) sont la seule preuve d'effet. Non mesuré en conditions réelles.
3. `git push --dry-run` : non lancé, il déclenche le hook pre-push et la consigne interdit tout appel à `git push`. La simulation reste `verdict` (§4), établie par lecture.
4. Fichiers ignorés : `.gitignore` exclut explicitement `RAG/` (l. 29) et `data_nr/` (l. 73) ; les autres entrées ignorées sont des `__pycache__` et `.pytest_cache`. Rien à corriger.
5. Mode de permission forcé : contrainte du bac, sans effet sur le contenu du dépôt ; non retenue comme constat.
