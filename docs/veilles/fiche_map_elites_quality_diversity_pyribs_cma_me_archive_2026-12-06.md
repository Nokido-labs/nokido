## PATTERNS
- Archive MAP-Elites : l'espace des descripteurs (measures) est découpé en cellules, et chaque cellule garde la meilleure solution trouvée pour sa région.
- Le framework RIBS sépare trois composants : archive, émetteurs (générateurs de candidats qui apprennent du résultat d'insertion) et scheduler qui coordonne le tout. Remplacer un composant donne un autre algorithme QD.
- Boucle ask/tell : `ask()` renvoie des candidats, l'appelant les évalue (objectif + measures), puis `tell()` les insère dans l'archive et transmet le retour aux émetteurs.
- Archive multi-éléments : une cellule conserve plusieurs solutions de bonne qualité au lieu d'une seule élite, ce qui augmente fortement le nombre de solutions uniques (red-teaming LLM).
- Recherche d'idées par agents LLM : les stratégies à archive (MAP-Elites, Go-Explore), à îlots et divergentes sont mesurées sur trois axes, qualité, diversité et nouveauté.
- Règles de compétition locale apprises par méta-apprentissage, avec une architecture à attention, à la place des heuristiques de grille ou de plus proche voisin.

## NOKIDO_EXISTING
- [OBSERVED] Archive d'élites indexée par cellule, chaque entrée au format {metrique, valeur, sens, entree, ts}. Une archive absente ou illisible donne {} et l'incident est journalisé (source: app/forge_autonomous_loops.py:777) (code: C1 @f83c0c80de04)
- [OBSERVED] L'archive d'élites est sauvegardée de façon atomique : écriture dans un fichier temporaire puis os.replace (source: app/forge_autonomous_loops.py:791) (code: C2 @f83c0c80de04)
- [UNKNOWN] Les permutations de librairies passent par une chirurgie AST avec validation triple (source: tools/forge_library_shifter.py:66) (code: C4 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## EVIDENCE
- [DECLARED] Dans la famille MAP-Elites, l'archive est une carte où chaque cellule contient le meilleur représentant découvert d'une région de l'espace des measures (preuve: E6)
- [DECLARED] RIBS découpe un algorithme QD en archive, émetteurs et scheduler, et en changeant ces composants on compose de nombreux algorithmes QD (preuve: E6, E13)
- [DECLARED] Le scheduler appelle `ask()` sur les émetteurs, l'utilisateur évalue objectif et measures, puis `tell()` insère dans l'archive et renvoie le retour à chaque émetteur, qui met à jour son état (preuve: E7)
- [DECLARED] RainbowPlus utilise une archive multi-éléments et génère jusqu'à 100 fois plus de prompts uniques que les méthodes QD à archive mono-prompt (preuve: E2)
- [UNKNOWN] Heuresis compare six stratégies, dont MAP-Elites et Go-Explore, sur la qualité, la diversité et la nouveauté, sur 3 222 runs notés (preuve: E3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Pyribs est sous licence MIT et fonctionne avec Python 3.10 et plus (preuve: E9, E20)
## GAPS
- [UNKNOWN] Pas d'interface ask/tell séparant émetteurs et scheduler autour de l'archive d'élites (recherche: emitter; scheduler.ask; tell( dans app/,tools/) -- recherche ILLISIBLE (error: missing ), unterminated subpattern at position 4)
- [UNKNOWN] Pas de métrique de couverture ni de QD-score calculée sur l'archive par cellule (recherche: qd_score; coverage; archive_couverture dans app/,tools/) -- recherche tronquee (150 occurrences > 40 dans app/,tools/ @f83c0c80de04 : 2728 fichier(s), motifs qd_score; coverage; archive_couverture)
- [UNKNOWN] Pas de cellule multi-éléments : l'archive ne garde qu'une entrée par cellule (recherche: multi_element; archive_inserer; top_k_cellule dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Lire l'archive existante avec `archive_charger`, puis calculer en lecture seule la couverture (nombre de cellules remplies) et le QD-score (somme des valeurs normalisées selon `sens`).
- Variante hors ligne : cellule top-k (k=3), écrite dans un fichier séparé avec `archive_sauver`, sans toucher à l'archive principale.
- Critère : la couverture et le QD-score sont journalisés pour chaque génération, et la variante top-k ne fait pas baisser la meilleure valeur par cellule. Si le gain est nul, A_ECARTER.
- Sans dépendre de pyribs : `ribs` sert de référence conceptuelle seulement, pas d'import.

## NR
- `archive_charger` continue de renvoyer {} quand le fichier est absent ou illisible, et de journaliser l'erreur.
- `archive_sauver` reste atomique : aucun `.tmp` résiduel après le `os.replace`.
- Le format d'une cellule mono-élite {metrique, valeur, sens, entree, ts} reste lisible sans migration.
- Le calcul du QD-score est pur : il n'écrit rien dans l'archive.

## DECISION
valeur: EXPERIENCE
Veille wj_59619148eb : Nokido a déjà une archive d'élites par cellule. Les écarts qu'on peut tester sont la métrique couverture/QD-score et la cellule multi-éléments. L'interface ask/tell est à ne reprendre que si l'expérience montre un gain.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes mathématiques et algorithmiques fondamentaux sous-tendant la génération et la mise à jour de l'archive dans CMA-ME et pyribs ? (affirmations: 1, 2, 3)
- [NON_COUVERTE] Quelles sont les conditions d'optimalité et les hypothèses requises sur l'espace des comportements pour garantir la convergence de l'illumination de la carte ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de scalabilité de l'archive MAP-Elites lorsque la dimensionnalité de l'espace des comportements dépasse 10 dimensions ?
- [NON_COUVERTE] Quel est le coût computationnel en termes d'appels d'évaluation de fonction objectif et d'empreinte mémoire pour pyribs par rapport aux approches d'optimisation mono-objectif classiques ?
- [NON_COUVERTE] Comment pyribs se compare-t-il empiriquement aux autres bibliothèques de diversité de qualité (ex. QDpy, QIM) en termes de débit d'évaluation et de couverture d'archive ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels et de recherche concrets où CMA-ME via pyribs surpasse l'apprentissage par renforcement traditionnel ou l'optimisation bayésienne ?

> Manifeste : modele claude-opus-5-5 ; code @f83c0c80de04 ; preuves 5/5 ; code 2/4, hors sujet 1 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-06T21:09:22.676455+00:00

> Couverture de la matiere : COMPLETE -- 7/22 fragments cites, 22/22 montres en entier au modele ; non cites : E1, E4, E5, E8, E10, E11, E12, E14, E15, E16, E17, E18, E19, E21, E22
