## PATTERNS
- Une vérification de conformité ne vaut que si l'entrée est contrôlée avant d'arriver au verdict. Sans contrôle de cohérence en amont, une entrée fausse produit une conclusion fausse.
- Un verdict produit par un LLM varie selon le modèle de base et la formulation du prompt. Il faut un rejeu stable, la comparaison des branches et une trace d'audit.
- Les métadonnées de conformité sont stockées sous forme d'attributs-valeurs typés (YAML/JSON), découpés par composant (projet, données, modèle). Un algorithme à règles if-then les évalue de façon déterministe.
- Un garde peut fonctionner en trois modes : `monitor` (il journalise sans bruit), `warn` (il alerte sans bloquer) et `block` (il arrête le pipeline par exception).
- Les preuves d'assurance sont produites pendant l'exécution, par des sondes concurrentes : AST, SHA-256 des données, SBOM. Elles sont ensuite validées contre un schéma normalisé (OSCAL).
- Un rapport peut paraître complet tout en restant flou : beaucoup de formules prudentes, mots-clés perdant leur précision. Le volume ne prouve pas la conformité.

## NOKIDO_EXISTING
- [OBSERVED] Le pool d'inférence locale choisit un backend préféré et bascule sur un autre en cas d'échec. Il applique un temps de pause exponentiel par backend et ordonne les backends selon leur latence moyenne (EWMA) (source: app/forge_local_inference_pool.py:178) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le garde recon-first relit un état JSON en écartant les entrées dont le TTL est dépassé. Si l'état est absent ou corrompu, il repart d'un état vide (source: tools/hook_recon_first.py:87) (code: C5 @eff4ed995d2b)
- [OBSERVED] La classe SovereignMembrane est définie, avec une préparation des contenus avant envoi au cloud (source: app/forge_sovereign_membrane.py:306) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Aucun des 12 vérificateurs étudiés ne contrôle explicitement la cohérence des entrées avant d'en tirer une conclusion juridique, d'où un mode d'échec « entrée fausse, sortie fausse » (preuve: E50, E51)
- [DECLARED] Deux modèles de base peuvent conclure différemment sur le même système : GPT-4o le classe « interdit », GPT-5 le classe « à haut risque » (preuve: E50, E51, E52)
- [DECLARED] Les assistants conversationnels de conformité ne permettent généralement pas de revenir en arrière de façon systématique, de comparer des branches, de rejouer un échange de façon stable ni de l'auditer (preuve: E50, E51, E52 -- PARTIALLY_SUPPORTED)
- [DECLARED] Le mode d'exécution (enforcement_mode) offre trois comportements : monitor, warn et block (preuve: E154, E155)
- [DECLARED] Les Compliance Cards stockent des attributs-valeurs typés, sérialisés en YAML ou JSON, et un algorithme à règles if-then les évalue (preuve: E98, E100, E101, E102)
- [DECLARED] La couche de preuve lance sept sondes concurrentes, dont l'analyse AST, l'intégrité des données par SHA-256 et un SBOM CycloneDX (preuve: E154)
## GAPS
- [UNKNOWN] Pas de mode d'application à trois niveaux (monitor/warn/block) configurable sur les gardes Nokido (recherche: enforcement_mode; ENFORCEMENT_MODE dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de mesure de l'écart entre les verdicts de plusieurs backends pour un même prompt de classification (recherche: verdict_divergence; compare_backends dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de rejeu stable d'une décision LLM à partir d'un journal (prompt, modèle, sortie) (recherche: replay_decision; decision_journal dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter à `tools/hook_recon_first.py` une variable d'environnement `LAFORGE_RECON_ENFORCEMENT=monitor|warn|block`, avec `block` par défaut pour garder le comportement actuel.
- En `monitor`, le garde journalise via `_ecrire` sans rien bloquer. En `warn`, il affiche un message sur stderr sans bloquer. En `block`, il garde son comportement actuel.
- Sur une semaine en `monitor`, compter les déclenchements qui auraient bloqué et les comparer au nombre de blocages réels de la semaine précédente.
- Critère : le taux de faux positifs se mesure sans interrompre aucune session. Sinon, abandonner.

## NR
- Sans la variable, le garde se comporte exactement comme aujourd'hui (`block`), et un test le vérifie.
- Une valeur inconnue de la variable retombe sur `block`, jamais sur `monitor`.
- `_charger` renvoie toujours `{}` si l'état est corrompu, quel que soit le mode.
- `_ecrire` reste muet en cas d'`OSError`, quel que soit le mode.

## DECISION
valeur: EXPERIENCE
- Source : veille wj_594b0376b4. Les obligations de l'EU AI Act ne s'appliquent pas à Nokido, qui est local et ne sort pas sur le marché. Je n'en reprends donc que deux motifs techniques : le mode d'application à trois niveaux et le contrôle de stabilité des verdicts d'un backend à l'autre.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 0 partielles, 7 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les seuils de mise en conformité de l'EU AI Act applicables aux modèles d'inférence ouverts et locaux exécutés sur infrastructure souveraine ?
- [NON_COUVERTE] Quels sont les mécanismes exacts de traçabilité et de documentation requis pour les composants open-source et les poids de modèles locaux autonomes ?
- [NON_COUVERTE] Quelles sont les conditions d'exemption ou d'allègement réglementaire pour les déploiements de type edge computing et local-first sans exfiltration de données ?
- [NON_COUVERTE] Quelles sont les limites techniques et juridiques de l'auditabilité des modèles décentralisés non hébergés par un tiers centralisé ?
- [NON_COUVERTE] Quels sont les coûts de mise en conformité (juridiques, calculs, documentation) induits par l'EU AI Act pour une structure souveraine locale ?
- [NON_COUVERTE] Comment les exigences de l'EU AI Act se comparent-elles entre une inférence centralisée cloud-first et une inférence souveraine locale-first ?
- [NON_COUVERTE] Quelles sont les applications industrielles concrètes bloquées ou complexifiées par le cadre réglementaire de l'EU AI Act à l'horizon 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 3/6, hors sujet 3 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:52:05.680524+00:00

> Couverture de la matiere : PARTIAL -- 9/192 fragments cites, 34/192 montres en entier au modele ; 41 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E35 ; NON montres au modele : E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75
