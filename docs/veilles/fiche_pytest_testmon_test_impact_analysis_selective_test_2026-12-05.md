## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- [DECLARED] pytest-selective, un plugin pytest pour l'analyse d'impact des tests (preuve: E1,E2,E3,E4,E8)
- [DECLARED] sélection des tests en fonction des modifications de code (preuve: E1,E2,E3,E4)
- [DECLARED] distinction entre sélection « scoped », « full » et « none » (preuve: E2,E3)
- [UNKNOWN] gestion des fichiers non suivis (preuve: E2 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] utilisation de Git pour la comparaison des arbres (preuve: E2)
## NOKIDO_EXISTING
- [OBSERVED] `tools/ci_local.py:4557-4564` : gestion des options de cache pytest (preuve: tools/ci_local.py:4557-4564) (code: C1 @150bbbf3df2d)
- [OBSERVED] `tools/ci_local.py:4539-4554` : gestion des arguments de sélection `--impacte` (preuve: tools/ci_local.py:4539-4554) (code: C2 @150bbbf3df2d)
- [OBSERVED] `app/forge_sensor_fusion_probe.py:505-527` : fonction coverage pour évaluer l'observabilité des services (preuve: app/forge_sensor_fusion_probe.py:505-527) (code: C3 @150bbbf3df2d)
- [OBSERVED] `app/forge_sensor_fusion_probe.py:60-70` : fonction _registry pour obtenir les ports des services en cours d'exécution (preuve: app/forge_sensor_fusion_probe.py:60-70) (code: C4 @150bbbf3df2d)
- [OBSERVED] `tools/forge_test_coverage_matrix.py:83-91` : fonction _tests_par_couche pour obtenir les fichiers de test par couche (preuve: tools/forge_test_coverage_matrix.py:83-91) (code: C5 @150bbbf3df2d)
- [OBSERVED] `tools/forge_m2m_debate_antiregression.py:59-69` : fonction _tokens pour obtenir le budget de sortie d'un rôle (preuve: tools/forge_m2m_debate_antiregression.py:59-69) (code: C6 @150bbbf3df2d)
- [OBSERVED] `app/forge_artificialanalysis.py:150-155` : fonction _cache_fresh pour vérifier la fraîcheur du cache (preuve: app/forge_artificialanalysis.py:150-155) (code: C7 @150bbbf3df2d)

## EVIDENCE
- [DECLARED] pytest-selective offre une sélection des tests basée sur les modifications de code (preuve: E1,E2,E3,E4)
- [UNKNOWN] la sélection « scoped » ne sélectionne que les tests affectés (preuve: E2,E3 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] la sélection « full » exécute tous les tests (preuve: E2,E3 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] la sélection « none » ne sélectionne aucun test (preuve: E2,E3 -- PARTIALLY_SUPPORTED)
- [DECLARED] pytest-selective utilise Git pour comparer les arbres de fichiers (preuve: E2)
- [UNKNOWN] pytest-selective prend en charge les modifications de fichiers non suivis (preuve: E2 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] pytest-selective fournit des explications de sélection (preuve: E9)
- [UNKNOWN] pytest-selective peut être utilisé pour valider la sélection contre une suite de tests (preuve: E8 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
## GAPS
- [UNKNOWN] aucune lacune identifiée -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- [UNKNOWN] expérience minimale non définie

## NR
- [UNKNOWN] NR non défini

## DECISION
valeur: A_ECARTER, NO_ACTIONABLE_DELTA

> Veille : `wj_7f16d17b7d` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 0 partielles, 8 non couvertes, 0 illisibles.

- [NON_COUVERTE] Comment pytest-testmon fonctionne-t-il et quels sont ses mécanismes d'analyse d'impact des tests ?
- [NON_COUVERTE] Quelles sont les conditions nécessaires pour une utilisation efficace de pytest-testmon dans un pipeline CI/CD ?
- [NON_COUVERTE] Quelles sont les limites et les contraintes de pytest-testmon en termes de couverture de tests et d'analyse de dépendances ?
- [NON_COUVERTE] Quels sont les coûts associés à l'utilisation de pytest-testmon en termes de ressources et de temps d'exécution ?
- [NON_COUVERTE] Comment pytest-testmon se compare-t-il à d'autres outils d'analyse d'impact des tests en termes de précision et d'efficacité ?
- [NON_COUVERTE] Quelles sont les meilleures pratiques pour intégrer pytest-testmon dans un pipeline CI/CD pour Python ?
- [NON_COUVERTE] Quelles sont les applications concrètes de pytest-testmon dans des projets réels et quels en sont les résultats ?
- [NON_COUVERTE] Quelles sont les dernières mises à jour et améliorations apportées à pytest-testmon en 2026 et quels en sont les avantages ?

