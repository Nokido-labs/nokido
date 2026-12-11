# ADR-009 : Un worktree par tâche et par provenance, portant son ring

**Date** : 2026-10-29
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Un seul worktree par agent : deux tâches simultanées ont mélangé leurs fichiers sous une même étiquette. Puis tout le reste (owner, Claude Code CLI, clients OAuth, pair web) écrivait dans l'arbre partagé d'alpha.

## Décision

- L'exécuteur crée un worktree détaché depuis alpha par tâche (branche `tache/<agent>/<id>`), retiré après livraison ; un échec de création = refus motivé, jamais de repli sur un arbre partagé (2026-10-29).
- Chaque provenance a son worktree, portant son ring pour une revue graduée (2026-11-09).
- Un worktree jetable de vérification (détaché, créé sur le commit livré, retiré après rejeu) est autorisé : tout livrable de code se rejoue (NR du contrat + NR du domaine) avant d'atteindre alpha (2026-11-19). Cela ne couvre pas un worktree de travail d'agent.

## Conséquences

- Réconciliation par cherry-pick ; conflit seulement si deux chantiers touchent les mêmes lignes.

## Preuve dans le code

- `tools/forge_worktree.py:365` (`_EXECUTEURS_WT_EXACTS`), `:373` (alias headless), `:481` (`cible_ecriture`).
- Le routage de toutes les provenances (clients OAuth, pair) vers un worktree propre : INCONNU, non vérifié.
- Le worktree jetable de vérification : INCONNU, aucune ligne trouvée.

Source : fiches `decision_worktree_par_tache_2026-10-29`, `decision_un_worktree_par_provenance_avec_ring_2026-11-09`, `decision_worktree_jetable_de_verification_2026-11-19`
