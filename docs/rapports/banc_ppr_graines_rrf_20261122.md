# Banc : PPR ensemencé par le top RRF (gain n°8, patron HippoRAG), 22/11/2026

Source : `docs/rapports/veille_9_depots_gains_nokido_20261122.md` §1.1 (verdict À MESURER, sans OpenIE).

## Verdict

**AUCUN GAIN MESURÉ à ce jour. Le banc est livré, la mesure sur le corpus réel n'a pas été exécutée.**
Je n'ai pas pu la lancer dans l'exécuteur : seul `python -m pytest` y est autorisé, et le sidecar `:8098` comme le graphe de
`%NOKIDO_DATA%\embeddings.db` sont des services réels. Aucune valeur de rappel ou de latence n'est donc donnée ici. Les inventer serait faux.
Aucun changement de production. **Aucun NR avant un gain mesuré sur la moitié tenue à part.**

## Ce qui est livré

- `tools/bancs/banc_ppr_graines_rrf.py`, au patron de `banc_voisinage_modules.py`.
- `tests/test_banc_ppr_graines_rrf.py` : 3 tests verts (base jouet en mémoire, RRF factice, aucun réseau). Le test a été écrit en même temps que le banc, sans passage par un rouge préalable.

## Méthode

- **Questions.** Environ 60 chaînes a → b → c prises sur des arêtes SEMANTIC réelles de `rag_graph_edges`.
  - La question est le début du texte de `a`. La référence connue est `c` (2 sauts, hors voisinage direct de `a`).
  - Échantillon par rowid au hasard, avec `LIMIT` : jamais de balayage.
  - Le graphe est lu comme le fait `GraphRAG.personalized_pagerank` : `idx_gre_src`, de proche en proche, borné en nœuds. La base est ouverte en lecture seule.
- **Bras.**
  - `rrf` : le classement du sidecar tel quel.
  - `ppr` : `forge_graph_ppr.ppr_multi`, graines = top-5 RRF pondérées par leur score, retour 0,5 (`restart_probability`), poids passage 0,05. Ce sont les paramètres de HippoRAG.
  - `rrf+ppr` : les `n_rrf` premiers du RRF, complétés par les meilleurs voisins du PPR.
- **Moitié tenue à part.** `n_rrf` est choisi sur la calibration (1ʳᵉ moitié) et jugé sur le tenu à part (2ᵉ moitié). À lire en premier : le tenu à part.
- **Métriques.** Rappel@5, MRR, latence p50/p95 (RRF seul, et surcoût du PPR).
- **Question sans réponse du RRF.** Elle compte comme RATÉE et n'est jamais écartée. Le nombre est rendu dans `muets_rrf`.

## Limites à connaître avant de lire un résultat

1. **Le sidecar `/search` n'embarque pas de texte.** Son handler attend `query_dense` ou `qvec`. Le client du banc envoie `query_text` (précédent de `banc_rappel_lexical`). Si le sidecar ne vectorise pas lui-même, toutes les questions sortiront « muettes ». Le champ `muets_rrf` le dira : ce serait alors un **UNKNOWN** et non un résultat. Il faudra alors passer un client injectable qui produit le vecteur par l'embedder de la production.
2. La référence `c` est dérivée d'arêtes SEMANTIC, donc d'un graphe de similarité. Le PPR navigue sur ce même graphe, ce qui peut le favoriser. C'est un biais de fabrication, pas une vérité indépendante. Une vérité par co-modification git ou par lien d'import serait plus indépendante.
3. Les nœuds sont des chunks. Il n'y a pas de couche entités (OpenIE), conformément au verdict « d'abord sans OpenIE ».
4. Le poids passage 0,05 est appliqué à toutes les graines, qui sont toutes des passages. Après normalisation il est sans effet. Il ne comptera qu'avec des nœuds-entités.

## Lancer la mesure (hors exécuteur)

```
python tools/bancs/banc_ppr_graines_rrf.py --sidecar http://127.0.0.1:8098 --n 60 --k 5
python tools/bancs/banc_ppr_graines_rrf.py --selftest
```

Une ligne JSON : `strates.{calibration,tenu_a_part}.{rrf,ppr,rrf+ppr}` et `gain_rappel_tenu_a_part`. Décision : n'ouvrir un chantier
(cadre de production, NR) que si le gain du tenu à part est positif **et** que `muets_rrf` est nul.
