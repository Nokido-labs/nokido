## PATTERNS
- [DECLARED] Mutmut prend en charge le filtrage et la sélection des tests et modules par motifs glob (preuve: E3, E4 -- PARTIALLY_SUPPORTED)
- [DECLARED] L'isolation des processus propose `fork` ou `forkserver` pour éviter la contamination d'état des workers (preuve: E16)
- [DECLARED] Le paramètre `forkserver_warmup` accepte les valeurs "collect", "import" ou "none" pour définir la méthode de préchargement mutmut. (preuve: E18 -- REPAREE)
- [DECLARED] Le filtrage par type checker (mypy ou pyrefly) élimine les mutants invalides ou incohérents (preuve: E9, E10, E11)
## NOKIDO_EXISTING
- [OBSERVED] L'interpréteur cible est résolu localement sans dépendance au HOME via `_python_ui` (source: tools/ci_local.py:4947) (code: C1 @25c7ad284991)
- [OBSERVED] La détection de doublons s'appuie sur un normaliseur AST préservant les attributs et éliminant la docstring (source: tools/forge_dup_detector.py:54, tools/forge_dup_detector.py:73) (code: C2,C3 @25c7ad284991)
- [UNKNOWN] Le pont de communication gère une boucle d'écriture thread-safe et idempotente avec `_writer_loop` et `_start_writer` (source: tools/mcp_stdio_bridge.py:76, tools/mcp_stdio_bridge.py:89) (code: C4,C5 -- DESACCORD : jury en desaccord : claude-opus-4-8=HORS_SUJET ; gemini-flash-lite-latest=PARTIALLY_SUPPORTED)
- [UNKNOWN] Les éditions gouvernées valident la syntaxe par compilation stricte et scannent les secrets (source: tools/forge_governed_edit.py:61, tools/forge_governed_edit.py:70) (code: C6,C7 -- DESACCORD : jury en desaccord : claude-opus-4-8=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Mutmut requiert un système supportant `fork` ou l'utilisation de WSL sous Windows (preuve: E1)
- [DECLARED] La commande `mutmut browse` permet d'inspecter, retester et appliquer les mutants (preuve: E2)
- [DECLARED] Le paramètre `max_stack_depth` limite la profondeur de pile pour ignorer les fonctions universelles et accélérer les tests (preuve: E6 -- PARTIALLY_SUPPORTED)
- [DECLARED] L'option `mutate_only_covered_lines=true` restreint la mutation aux lignes couvertes par coverage.py (preuve: E8)
- [UNKNOWN] Le mode `forkserver` importe les dépendances une seule fois dans un processus dédié pour garantir un état propre (preuve: E16 -- DESACCORD : jury en desaccord : command-r-08-2024=CONTRADICTED ; gemini-flash-lite-latest=SUPPORTED ; reparation rejetee (DESACCORD))
## GAPS
- [UNKNOWN] absence de filtrage des mutants par type checker mypy dans le moteur de test (recherche: mypy dans app/,tools/) (30 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @25c7ad284991 : 2728 fichier(s), motifs mypy)
- [UNKNOWN] absence de configuration native `max_stack_depth` pour limiter la profondeur de pile des tests de mutation (recherche: max_stack_depth dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED)
- [UNKNOWN] absence d'intégration directe de coverage.py pour cibler uniquement les lignes couvertes lors des mutations (recherche: mutate_only_covered_lines dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- [DECLARED] Valider l'intégration d'un filtrage des mutants par type checking via mypy sur un sous-ensemble de modules (preuve: E9, E11 -- PARTIALLY_SUPPORTED)
## NR
- [DECLARED] Application des mécanismes d'isolation de processus et de filtrage de couverture pour le durcissement des tests de mutation (preuve: E8, E16 -- PARTIALLY_SUPPORTED)
## DECISION
valeur: EXPERIENCE

> Veille : `wj_8ca47fd4fd` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 0 non couvertes, 6 illisibles.

- [ILLISIBLE] Quel est le mécanisme exact d'injection de mutants syntaxiques par mutmut dans l'AST Python ?
- [ILLISIBLE] Quelles sont les conditions de robustesse de la suite de tests pour éviter les faux positifs et faux négatifs ?
- [ILLISIBLE] Quelles sont les limites de performance et d'analyse statique de mutmut sur de grandes bases de code ?
- [ILLISIBLE] Quel est le coût en temps d'exécution CPU et en ressources I/O par rapport à une exécution de tests standard ?
- [ILLISIBLE] Comment mutmut se compare-t-il aux outils alternatifs de mutation testing (Cosmic Ray, Descartes) en termes de précision ?
- [ILLISIBLE] Quelle est la méthodologie d'application pour intégrer mutmut dans un pipeline CI/CD sans bloquer les développeurs ?

> Manifeste : modele gemini-flash-lite-latest ; code @25c7ad284991 ; preuves ILLISIBLE ; code 2/4, hors sujet 0 ; lacunes 1/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-06T03:32:21.272602+00:00

> Couverture de la matiere : PARTIAL -- 11/44 fragments cites, 18/44 montres en entier au modele ; non cites : E5, E7, E12, E13, E14, E15, E17, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44 ; tronques : E19 ; NON montres au modele : E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44
