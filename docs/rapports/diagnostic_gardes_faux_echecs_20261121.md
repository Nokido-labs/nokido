# Diagnostic gardes CONTEXTE_NON_SERVI / ARTEFACT_ABSENT (21/11/2026) — reprise

Livraison 72da65273~1..15d0201ab reappliquee a la main sur alpha (cherry-pick refuse par l'executeur ; diff identique). Ce qui n'est pas prouve est dit.

## 1. Ou sont les gardes
- CONTEXTE_NON_SERVI : `garde_livraison_contexte`, appelee en fin de `_juger_livraison`. Refuse si la consigne jugee ne porte pas `[CONTEXTE SERVI par Nokido]` alors qu'un document cite existe. Defaut vise : delegue sans les documents cites (cas 9/11). Livrable du contrat exclu.
- ARTEFACT_ABSENT : `_artefact_declare_absent` / `_ref_declare_absent`, appelees par `_juger_livraison`. Defaut vise : `OK_DONE` avec un `pointer_ref` vers un fichier inexistant (1/10, job_22f3db0c).

## 2. Verdict par cas
- **job_4c574bb0 : FAUX POSITIF prouve.** Le pointeur `tache/codex/4c574bb013ff` est un nom de branche. Faute : la garde (corps). Corrige.
- **job_a9685e2f : FAUX POSITIF prouve.** `Q1/Q2` dans la prose du `pointer_ref` lu comme fichier. Faute : la garde. Corrige.
- **CONTEXTE_NON_SERVI (job_ef18021c, job_7175285d, job_0eba0088, job_54bbe708) : cause NON prouvee, toujours.** Le champ `effet` de tasks.db n'a PAS pu etre lu dans cette reprise : l'executeur n'admet que `git status`, `git diff` et `python -m pytest` (aucun `python -c` sqlite), et `task status job_54bbe708` rend `not_found`. Pas de tranche (a)/(b)/(c), donc aucun correctif (regle : seulement si (b) prouve). Pas de preuve ≠ pas de faute : UNKNOWN. A faire par un acteur autorise a ouvrir `tasks.db` en `mode=ro`.
  Hypotheses (inchangees) : (a) document refuse au service (vrai positif) ; (b) document cree apres le service (faux positif du corps, exige un manifeste des documents servis) ; (c) payload vide.

## 3. TESTS TOUCHES (job_d8cbe626) — corrige
Le garde general `_contenu_livre` refusait toute modification d'un test existant. Il applique maintenant le compte d'asserts de `_tests_au_contrat` (`_RE_ASSERT`) : modification sans baisse d'asserts = adaptation acceptee ; suppression/renommage, baisse d'asserts, ou version illisible = refuse. NR deux sens : `test_tests_touches_adaptation_sans_baisse_acceptee`, `..._baisse_dasserts_refusee`, `..._suppression_refusee`.

## 4. Rouges de la verification integrateur
- `test_prose_avec_vrai_fichier_absent_reste_refuse` : VERT ici, test inchange (la prose ne perd que `Q1/Q2`, le fichier absent reste refuse). Le rouge a la tete d'origine n'a pas ete reproduit ; la base de reprise differe.
- `test_chemin_absolu_existant_hors_worktree_reste_accepte` et `test_tests_verts_illisible_pas_failed` : ROUGES AUSSI sans mon correctif (correctif neutralise temporairement, memes 2 echecs) : anterieurs, non causes par la livraison, non traites (hors contrat de fichiers).
  Note : un worktree jetable a la base n'a pas pu etre cree (`git worktree add` refuse) ; la preuve est par neutralisation du correctif.

## 5. Correctifs livres
1. `_est_alternative_prose` dans `_morceaux_ref` (prose seulement) ; chemins reels et fichiers absents restent refuses.
2. `_ref_declare_absent` : un pointeur `a/b/c` sans extension qui est une branche existante n'est pas dit absent ; branche inexistante = absent.
3. `_contenu_livre` : compte d'asserts (voir 3).

## 6. Lot 2 : pointeurs de consigne resolus dans TOUTES les voies (CONTEXTE_NON_SERVI)
**Cause** : `_resoudre_pointeurs_consigne` n'etait appliquee que par OpenCode et Mammouth. AGY, Codex, Vibe et Claude
(OAuth compris) servaient le texte court `consigne:<nom>@<sha12>` : `servir_documents_cites` n'y trouvait aucun document
cite, le marqueur `[CONTEXTE SERVI par Nokido]` manquait, et `garde_livraison_contexte` refusait des livraisons valides.

**Correctif** (`tools/forge_task_executor.py`) : les 4 voies appliquent `_resoudre_pointeurs_consigne` au meme endroit
qu'OpenCode, avant `precharger_corps_consigne` / `servir_documents_cites`. Pas de fonction commune : l'appel se place
dans la ligne de preparation existante de chaque voie.

**Manifeste par tache** : `_consigner_manifeste_contexte(task_id, manifeste)` retient la liste servis / refuses rendue par
`servir_documents_cites` dans `_MANIFESTE_CONTEXTE_TACHE[task_id]` et la journalise (`[contexte] ...`). Limite assumee :
c'est un dictionnaire en memoire du processus executeur, pas une table ; le juge et `forge_proprioception_mesure` ne le
lisent pas encore. Je n'ai pas trouve de table existante a etendre sans risque ; a trancher par l'owner.

**NR** : `tests/nr/test_pointeur_consigne_toutes_voies_nr.py` (pointeur resolu -> document servi -> garde passe ; document
hors racines -> garde refuse toujours ; chaque voie resout avant de servir et consigne le manifeste). Honnetete TDD : le
correctif a ete ecrit avant le NR, le rouge n'a donc pas ete observe ; le premier test montre le comportement d'avant
(texte court : rien servi) et le test par inspection de source echouerait sur l'ancien code.
Rejeu : NR gardes, `test_garde_contexte_livrable_nr`, `test_delivery_integrity` verts, sauf `test_scan_retourne_le_contrat`
(base `sandbox` absente du worktree, `sqlite3.OperationalError`), etranger a ce changement.
Aucun restart : effet au prochain redemarrage des executeurs.
