## PATTERNS
- Intervalles de prédiction sans hypothèse de distribution : on calibre l'incertitude d'un modèle quelconque sur un jeu de conformalisation séparé, au lieu de supposer une loi gaussienne.
- Garantie de couverture valable sous des hypothèses minimales, à condition que les données soient échangeables.
- Test d'échangeabilité préalable pour savoir si la garantie conformelle s'applique au flux observé.
- Conformal adaptatif pour les flux non stationnaires, séries temporelles comprises.
- Contrôle de risque (conformal risk control, Learn Then Test) appliqué au cas LLM-as-Judge, avec bornes sur des métriques comme le rappel ou la précision.

## NOKIDO_EXISTING
- [OBSERVED] `predict_signal` renvoie l'attendu appris d'un couple signal/contexte sous forme `n`, `mean`, `std`, `mature` (source: app/forge_active_inference.py:84) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le schéma des signaux est garanti par `executescript` avant toute lecture (source: app/forge_active_inference.py:80) (code: C2 @eff4ed995d2b)
- [OBSERVED] Seuls les agrégats `n, mean, m2` sont stockés (moyenne et variance incrémentales) : pas d'historique des résidus, donc pas de quantile empirique possible (source: app/forge_active_inference.py:84) (code: C1 @eff4ed995d2b)
- [OBSERVED] L'incertitude est un écart-type paramétrique `sqrt(m2/(n-1))`, sans calibration de couverture (source: app/forge_active_inference.py:84) (code: C1 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] MAPIE calcule des intervalles ou des ensembles de prédiction pour la régression, la classification et les séries temporelles en estimant l'incertitude du modèle sur un jeu de conformalisation (preuve: E1)
- [DECLARED] MAPIE repose sur la prédiction conforme et l'inférence sans hypothèse de distribution, avec des garanties théoriques sous des hypothèses minimales sur les données et le modèle (preuve: E2)
- [DECLARED] Des tests d'échangeabilité ont été ajoutés pour vérifier quand MAPIE peut légitimement s'appliquer, ainsi que de nouvelles méthodes de prédiction conforme adaptative (preuve: E1, E2)
- [DECLARED] Le contrôle de risque de MAPIE est appliqué à des cas d'usage émergents comme LLM-as-Judge (preuve: E1)
- [DECLARED] MAPIE requiert Python >=3.10, NumPy >=1.23 et scikit-learn >=1.4 (preuve: E3)
- [DECLARED] MAPIE est un logiciel libre sous licence BSD-3-Clause (preuve: E8)
## GAPS
- [UNKNOWN] Aucun intervalle conforme (quantile de score de non-conformité) pour les signaux d'inférence active (recherche: conformal_interval; nonconformity_score dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun tampon de résidus par couple signal/contexte pour calibrer un quantile empirique (recherche: residual_buffer; calibration_set dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun test d'échangeabilité ou de dérive avant d'utiliser l'attendu appris (recherche: exchangeability_test; drift_test dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun contrôle de risque calibré sur les verdicts des juges LLM (recherche: conformal_risk_control; learn_then_test dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter une table `active_inference_residuals` (signal, context, résidu) bornée aux N=200 dernières observations, sans dépendance à MAPIE : le split conformal tient en environ 20 lignes de Python pur, ce qui respecte le local-first.
- Calcul : `q = quantile(|résidu|, ceil((n+1)(1-α))/n)`, puis intervalle `mean ± q` pour α=0,1.
- Comparaison hors ligne sur l'historique réel : couverture empirique et largeur moyenne de `mean ± q` contre `mean ± 1,645·std`, sur une découpe temporelle calibration/test.
- Critère de succès : couverture conforme dans [0,88 ; 0,92] et couverture gaussienne hors de cette plage sur au moins un contexte. Sinon, abandon.

## NR
- `predict_signal` garde exactement sa signature et ses clés de retour `n, mean, std, mature` ; le nouveau champ `q_conf` est optionnel et additif.
- Si n=0 ou si la base est illisible, le retour reste `{"n": 0, "mean": 0.0, "std": 0.0, "mature": False}`.
- `_ensure_signal_schema` reste idempotent : la nouvelle table est créée avec `CREATE TABLE IF NOT EXISTS`, sans migration destructive.
- Le tampon de résidus est borné : un test vérifie qu'il ne dépasse jamais N lignes par couple.

## DECISION
valeur: EXPERIENCE
- Veille wj_d84fe67378 (MAPIE, prédiction conforme) : Nokido ne quantifie l'incertitude qu'avec un écart-type paramétrique (`mean`/`std`), sans garantie de couverture. Le delta est actionnable, mais son gain n'est pas encore mesuré, d'où le choix d'une expérience bornée hors ligne avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme mathématique exact de génération des intervalles de prédiction conformes par MAPIE ? (affirmations: 1)
- [PARTIELLE] Quelles sont les hypothèses d'échangeabilité requises sur les données pour garantir la valadité des garanties de couverture ? (affirmations: 2, 3)
- [NON_COUVERTE] Quelles sont les limites computationnelles de MAPIE lors de l'application à des ensembles de données massifs (>10^6 échantillons) ?
- [NON_COUVERTE] Quel est le coût en inférence et en entraînement par rapport aux approches de régression bayésienne ou d'ensembles stochastiques ?
- [PARTIELLE] Comment MAPIE gère-t-il la dérive temporelle (concept drift) dans les séries temporelles pour la prédiction conforme en flux continu ? (affirmations: 3)
- [NON_COUVERTE] Quelles sont les alternatives open source directes à MAPIE et comment se comparent-elles en termes de performance et d'empreinte mémoire locale ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 4/4, hors sujet 0 ; lacunes 0/4 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:01:35.236755+00:00

> Couverture de la matiere : COMPLETE -- 4/8 fragments cites, 8/8 montres en entier au modele ; non cites : E4, E5, E6, E7
