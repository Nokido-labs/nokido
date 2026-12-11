# ADR-012 : Le ring du registre fait foi pour les sujets privés (ring ≤ 1 sans filtre)

**Date** : 2026-11-20
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

La membrane décidait par listes de noms, non par ring : de nombreuses identités ring 1 du registre étaient filtrées. Règle antérieure (2026-11-06) : on classe la tâche, pas le modèle (code public = tout modèle gratuit ; privé = modèle sans rétention ou local).

## Décision

Un ring ≤ 1 (au registre, nom ou alias, ou passé par le hub) n'est jamais exposé au filtre sujets privés. Cela remplace « Codex seul » (2026-11-19) et l'interdit du repli beam-free (2026-11-18, accepté pour du code privé hors banc d'optimisation privé). Restent interdits : le banc d'optimisation privé, les sujets privés pour les rings ≥ 3 et les modèles qui entraînent sur les données.

## Conséquences

- Un ring ≤ 1 s'obtient au registre, geste ring 0 (`forge_ring_admin.set_ring`) via le tray (cas MAMMOUTH, 2026-11-22).
- Les listes de noms subsistent pour les rings ≥ 3.

## Preuve dans le code

- `app/forge_sovereign_membrane.py:187` (`agent_expose`) et `:194` : ring ≤ 1 → non exposé ; liste de noms `_AGENTS_SANS_FILTRE` encore présente à `:66`.

Source : fiches `decision_ring1_sans_filtre_sujets_prives_2026-11-20`, `decision_codex_sans_filtre_sujets_prives_2026-11-19`, `decision_repli_beam_free_accepte_2026-11-18`, `decision_classer_la_tache_modeles_gratuits_2026-11-06`, `decision_mammouth_ring1_2026-11-22`
