# ADR-017 : La recherche web est un seul organe en cascade (`forge_web_fallback`)

**Date** : 2026-11-10
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis la fiche owner)

## Contexte

Cinq chemins de recherche parallèles coexistaient ; les moteurs généralistes de SearXNG étaient bloqués depuis l'IP ; des veilles « SearXNG muet » finissaient `completed` (faux vert). Exigence owner : la recherche directe d'un CLI ne doit pas battre la veille.

## Décision

Un seul organe, `forge_web_fallback`, en cascade : SearXNG (catégorie `it`) → moteurs généralistes cadencés → Tavily en repli budgété → sources primaires. Mise à jour de SearXNG et HTTP furtif (curl_cffi).

## Conséquences

- Les autres chemins de recherche convergent vers cet organe ; un silence de SearXNG ne se classe pas en succès.

## Preuve dans le code

- `app/forge_web_fallback.py:354` (`web_search_with_fallback`) ; `:219` (`web_search_diag`).
- Convergence effective des quatre autres chemins : INCONNU, non vérifiée.

Source : fiche `decision_organe_recherche_unique_2026-11-10`
