## PATTERNS
- Ordonnancement OS conscient de l'ILP (parallélisme d'instructions) sur processeurs multicœurs multithreadés (wj_88c87adcf2).
- Suivi par thread de l'ILP disponible, comparé aux ressources ILP du système.
- Recalcul du plan d'ordonnancement à chaque quantum pour équilibrer l'usage des ressources.
- Gain de performance présenté comme potentiel, sans évaluation chiffrée.

## NOKIDO_EXISTING
- [OBSERVED] Les boucles autonomes sont planifiées par intervalle fixe (`interval_sec`), avec une fenêtre horaire préférée optionnelle (`preferred_window`) (source: app/forge_autonomous_loops.py:119) (code: C1 @8f2d0556699a)
- [UNKNOWN] Le schéma SQLite des boucles autonomes est initialisé par exécution séquentielle des instructions de `_SCHEMA` (source: app/forge_autonomous_loops.py:105) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] Le gate de capacités sélectionne ses règles selon la classe d'action (`run_job`, `trusted_script`, `shell`) et le shell visé (source: tools/hook_capability_gate.py:513) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] La source propose un algorithme d'ordonnancement OS tenant compte de l'ILP pour les processeurs multicœurs multithreadés (preuve: E1)
- [DECLARED] L'algorithme suit l'ILP disponible dans chaque thread et l'équilibre avec les ressources ILP du système pour établir l'ordonnancement du quantum suivant (preuve: E1)
- [DECLARED] Selon l'auteur, le nouvel ordonnancement pourrait équilibrer davantage l'utilisation des ressources et améliorer les performances (preuve: E1)
- [DECLARED] L'auteur indique que le travail peut être étendu par une évaluation quantitative détaillée (preuve: E1)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience. La source traite de l'ordonnancement de threads matériels au niveau OS (ILP CPU). Ce niveau est hors du périmètre de Nokido, qui planifie des boucles Python par intervalle et fenêtre horaire.

## NR
- Aucun test NR à ajouter, car aucune modification n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_88c87adcf2 ne contient qu'un fragment sur l'ordonnancement OS conscient de l'ILP, sans évaluation chiffrée. Ce contenu ne correspond pas au titre du brouillon (SME / e-graphs). Il n'existe aucun levier transposable à la planification des boucles Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de l'égalité modulo programmation (SME) appliqué au ordonnancement d'instructions par e-graphs ?
- [NON_COUVERTE] Quelles sont les conditions formelles et structurelles requises pour l'application des réécritures algébriques dans ce cadre ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de l'approche combinant e-graphs et programmation linéaire en nombres entiers (ILP) selon Hong & Aiken ?
- [NON_COUVERTE] Quel est le coût en temps de calcul et en mémoire de la saturation des e-graphs pour l'ordonnancement d'instructions par rapport aux méthodes classiques par liste ou par ILP pur ?
- [NON_COUVERTE] Comment l'approche SME se compare-t-elle quantitativement aux techniques traditionnelles d'ordonnancement modulo en termes de qualité de code généré et de passage à l'échelle ?
- [NON_COUVERTE] Quels sont les scénarios d'application réelle (architectures cibles, types de blocs de base) où cette méthode surpasse les compilateurs industriels actuels ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 4/4 ; code 1/3, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T15:06:15.597286+00:00

> Couverture de la matiere : COMPLETE -- 1/1 fragments cites, 1/1 montres en entier au modele
