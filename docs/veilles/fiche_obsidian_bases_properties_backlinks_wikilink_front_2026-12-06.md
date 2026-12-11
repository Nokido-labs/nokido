## PATTERNS
- Un vault est un simple dossier local de fichiers Markdown : n'importe quel outil externe peut l'écrire, et Obsidian se met à jour tout seul quand ces fichiers changent.
- Les propriétés d'une note sont stockées en YAML dans son en-tête (frontmatter) et typées : texte, nombre, case à cocher, date, liste. Les liens internes placés dans une propriété doivent être entre guillemets.
- Bases : des vues de type base de données (table, cartes, liste, kanban), définies dans un fichier `.base` qui filtre et trie les notes selon leurs propriétés.
- Les formules d'une base peuvent lire les propriétés des notes liées (recherche d'une valeur ou agrégation de plusieurs), en passant par `asFile()`.
- Les backlinks (liens entrants) sont calculés par Obsidian à partir des `[[liens]]` : ils peuvent s'afficher dans un onglet ou en bas de la note.
- Obsidian Headless : un client en ligne de commande qui donne à un agent l'accès à un vault sans application de bureau.

## NOKIDO_EXISTING
- [OBSERVED] Le coffre Obsidian de Nokido produit des noms de note en ASCII snake_case, uniques et sûrs pour un `[[lien]]` (source: tools/forge_coffre_obsidian.py:63) (code: C1 @111065cefe95)
- [UNKNOWN] Le coffre résout sa racine de données par `forge_db_path.racine_donnees()` et se replie sur la racine du code (source: tools/forge_coffre_obsidian.py:40) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Obsidian stocke les notes en fichiers Markdown texte brut dans un dossier local et se rafraîchit lors de modifications externes (preuve: E13)
- [DECLARED] Une propriété s'écrit en YAML `name: value`, chaque nom est unique dans une note, et un lien interne dans une propriété texte doit être entre guillemets (preuve: E22)
- [DECLARED] Les propriétés de note sont réservées aux fichiers Markdown et stockées dans le frontmatter YAML ; les propriétés de formule sont définies dans le fichier `.base` (preuve: E40)
- [DECLARED] Bases permet de voir, modifier, trier et filtrer des fichiers selon leurs propriétés, en table ou en cartes (preuve: E21)
- [DECLARED] Les formules lisent les propriétés des notes liées via `asFile()`, mais ne se recalculent pas quand seule la note liée est modifiée (preuve: E1 -- PARTIALLY_SUPPORTED)
- [DECLARED] L'import CSV génère un fichier Markdown par ligne et un fichier Base qui les affiche en table (preuve: E23)
## GAPS
- [UNKNOWN] Les notes du coffre ne reçoivent aucun frontmatter YAML de propriétés typées (recherche: frontmatter; _ecrire_proprietes dans app/,tools/) -- recherche tronquee (114 occurrences > 40 dans app/,tools/ @111065cefe95 : 2728 fichier(s), motifs frontmatter; _ecrire_proprietes)
- [UNKNOWN] Aucun fichier `.base` n'est généré pour avoir une vue tabulaire des notes du coffre (recherche: ecrire_base; fichier_base dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun lien de propriété entre guillemets (`projet: "[[...]]"`) n'est produit pour que les formules lisent les notes liées (recherche: _lien_propriete; asFile dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Dans `tools/forge_coffre_obsidian.py`, ajouter une fonction pure qui produit un frontmatter YAML à partir d'un dictionnaire (`type`, `date`, `statut`, `source`), en entourant de guillemets les valeurs qui contiennent `[[`.
- Écrire 3 notes de test avec ce frontmatter, plus un fichier `coffre.base` minimal (filtre sur `type`, une vue table).
- Ouvrir le vault de test dans Obsidian et vérifier que la vue table affiche bien les 3 lignes avec leurs colonnes.
- Le test passe si les propriétés sont reconnues avec leur type et si le lien entre guillemets reste cliquable.

## NR
- Test NR pur : le frontmatter commence et finit par `---`, chaque clé y est unique et les valeurs qui contiennent `[[` sont entre guillemets.
- Test NR : `slug()` reste inchangé (même sortie avant et après le changement, avec le repli `sans_nom`).
- Test NR : une note sans propriétés garde exactement le même contenu qu'avant le changement (rétrocompatibilité).

## DECISION
valeur: EXPERIENCE
- Veille wj_17c8e3bf1a : le delta exploitable porte sur les propriétés YAML et les fichiers `.base` pour le coffre Obsidian.
- Écartés : Sync/Publish payants, licences, code de conduite, installation CLI, Web Clipper.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de stockage et d'indexation des propriétés frontmatter et des liens wikilinks par Obsidian Bases pour le coffre Nokido ? (affirmations: 1, 3)
- [NON_COUVERTE] Quelles sont les conditions requises pour que les backlinks et l'opérateur linksTo soient correctement résolus au sein de l'arborescence locale ?
- [NON_COUVERTE] Quelles sont les limites de scalabilité et de performance d'Obsidian Bases lors du traitement de requêtes complexes sur un grand nombre de fichiers Markdown ?
- [NON_COUVERTE] Quel est le coût en ressources (stockage, I/O, mémoire) de l'utilisation conjointe des bases et du frontmatter dans le contexte local-first de Nokido ?
- [NON_COUVERTE] Comment les fonctionnalités de requêtage d'Obsidian Bases se comparent-elles aux alternatives basées sur Dataview ou des scripts Python natifs ?
- [NON_COUVERTE] Quelle est l'application concrète de ces structures de liens et de propriétés pour automatiser l'orchestration et le RAG au sein du système Nokido ?

> Manifeste : modele claude-opus-5-5 ; code @111065cefe95 ; preuves 5/5 ; code 1/2, hors sujet 0 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T20:11:47.826015+00:00

> Couverture de la matiere : SAMPLED -- 6/63 fragments cites, 63/63 montres en entier au modele ; 3314 ecarte(s) par le tri au budget ; non cites : E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E14, E15, E16, E17, E18, E19, E20, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E41, E42, E43, E44, E45, E46
