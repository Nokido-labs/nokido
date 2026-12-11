## PATTERNS
- Évaluation hors ligne d'un classement : jugements de pertinence (Qrels) confrontés à un run de scores par requête et par document, au format dict `{requête: {doc: score}}`.
- Plusieurs métriques de classement calculées en un seul appel (ndcg@k, map@k, mrr).
- Comparaison de plusieurs runs avec un test statistique apparié et un seuil de p-value, puis un rapport tabulaire qui marque les écarts significatifs.
- Fusion de runs (somme pondérée après normalisation min-max), avec des poids optimisés sur des qrels d'entraînement puis appliqués aux runs de test.
- Qrels et runs de référence chargeables tels quels (ir-datasets, ranxhub).

## NOKIDO_EXISTING
- [OBSERVED] Le routeur de retrieval tourne en SHADOW par défaut et ne passe en ACTIVE que par la variable d'environnement LAFORGE_ROUTER_MODE (source: app/forge_retrieval_router.py:90) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le routeur de retrieval définit un chemin de journal dédié (source: app/forge_retrieval_router.py:58) (code: C2 @eff4ed995d2b)
- [OBSERVED] Un outil de balayage du retrieval définit un accès base et une fonction de surface (source: tools/forge_retrieval_sweep.py:63) (code: C3 @eff4ed995d2b)
- [OBSERVED] Les IDs de chunks RAG sont déterministes : sha256(source|text[:500])[:16], ce qui les rend stables comme clés de documents (source: app/forge_self_correction.py:80) (code: C4 @eff4ed995d2b)
- [OBSERVED] La CI sait détecter si un module optionnel est importable avant de s'en servir (source: tools/ci_local.py:4531) (code: C5 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] ranx construit des objets Qrels et Run à partir de dictionnaires qui associent à chaque requête des documents et leurs scores (preuve: E7)
- [DECLARED] evaluate calcule une métrique seule (ndcg@5) ou plusieurs métriques à la fois (map@5, mrr) (preuve: E10)
- [DECLARED] compare confronte plusieurs runs avec un test t de Student apparié bilatéral et un seuil max_p (preuve: E12)
- [DECLARED] Le rapport de compare marque en exposant les modèles par rapport auxquels un écart est significatif (preuve: E13 -- PARTIALLY_SUPPORTED)
- [DECLARED] optimize_fusion cherche les paramètres d'une fusion wsum normalisée min-max qui maximisent ndcg@100 sur des qrels d'entraînement, et fuse applique ces paramètres aux runs de test (preuve: E14)
- [DECLARED] ranx requiert python>=3.8, s'installe par pip et est distribué sous licence MIT (preuve: E6, E19)
## GAPS
- [UNKNOWN] Aucun jeu de jugements de pertinence (qrels) n'a été trouvé pour évaluer le routeur de retrieval (recherche: Qrels; qrels_dict dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune métrique de classement standard n'a été trouvée sur les résultats de retrieval (recherche: ndcg; mrr; evaluate dans app/,tools/) -- recherche tronquee (277 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs ndcg; mrr; evaluate)
- [UNKNOWN] Aucun test de significativité n'a été trouvé pour comparer le mode SHADOW à la voie de référence (recherche: ttest_rel; max_p; compare dans app/,tools/) -- recherche tronquee (483 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs ttest_rel; max_p; compare)
- [UNKNOWN] Aucune fusion de runs à poids optimisés n'a été trouvée (recherche: optimize_fusion; wsum; reciprocal_rank dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Constituer 30 à 50 requêtes réelles tirées du journal du routeur (`_chemin_journal`) et les annoter à la main sur des IDs de chunks `_make_id`, ce qui donne des qrels de grade 0 à 3.
- Produire deux runs sur ces requêtes : la voie de référence et la décision SHADOW du routeur, chacun au format `{requête: {chunk_id: score}}`.
- Si `_has("ranx")` est vrai, appeler `compare(qrels, runs=[ref, shadow], metrics=["ndcg@10","mrr@10","map@10"], max_p=0.05)`. Sinon, calculer ndcg@10 et mrr à la main, en une vingtaine de lignes.
- Critère : un ndcg@10 de SHADOW au moins égal à celui de la référence, sans écart significatif défavorable, est une condition nécessaire avant toute bascule `LAFORGE_ROUTER_MODE=ACTIVE`.
- Garder l'outil dans tools/ sous la forme d'un script isolé, hors CI certifiante. Les données restent locales.

## NR
- NR-1 : la CI de référence ne dépend pas de ranx, et l'absence du paquet ne fait rien échouer (passage par `_has`).
- NR-2 : `mode()` renvoie toujours SHADOW si LAFORGE_ROUTER_MODE n'est pas défini.
- NR-3 : `_make_id` reste inchangé, sinon les qrels annotés deviennent orphelins.
- NR-4 : deux exécutions de l'évaluation sur des qrels et des runs identiques donnent des scores identiques.

## DECISION
valeur: EXPERIENCE
- Veille wj_0c2eaa21dc (ranx, https://github.com/AmenRa/ranx). Le delta exploitable : mesurer le routeur de retrieval avant de l'activer, avec des qrels locaux, ndcg/mrr et un test apparié.
- La fusion optimisée (optimize_fusion) attend la première mesure. Les runs ranxhub et ir-datasets sont écartés : ce sont des corpus externes, sans rapport avec le RAG local.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les algorithmes de calcul sous-jacents de ranx pour les métriques d'IR en 2026 ?
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour l'optimisation des performances sous forte charge ?
- [NON_COUVERTE] Quelles sont les limites de passage à l'échelle (scalabilité) et les goulets d'étranglement mémoire documentés ?
- [NON_COUVERTE] Quel est le coût en cycles CPU et en allocation mémoire par évaluation de dataset de référence ?
- [NON_COUVERTE] Comment ranx se compare-t-il aux bibliothèques alternatives (trec_eval, ir_measures) en termes de latence et d'empreinte ?
- [NON_COUVERTE] Quels sont les cas d'usage en production locale (local-first) pour l'intégration de ranx dans un pipeline RAG souverain ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 5/5, hors sujet 0 ; lacunes 0/4 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:03:52.305108+00:00

> Couverture de la matiere : COMPLETE -- 7/19 fragments cites, 19/19 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E8, E9, E11, E15, E16, E17, E18
