## PATTERNS
- Compression par signatures : Tree-sitter ne garde que les signatures de fonctions et de classes, sans le corps, pour réduire le nombre de tokens en gardant la structure (réf. wj_9fa097adcb).
- Inclusion graduée par glob : chaque fichier est inclus en entier, compressé, ou réduit à sa seule place dans l'arborescence.
- Budget de tokens bloquant : l'empaquetage sort en code non nul si le pack dépasse un plafond, ce qui sert de garde-fou pour la fenêtre de contexte.
- Détection de secrets avant l'export : les fichiers qui ressemblent à des clés d'identification sont retirés de la sortie.
- Découpage de la sortie en fichiers numérotés selon une taille maximale, avec un arbre des comptes de tokens par fichier et par dossier.
- Confinement du serveur MCP à un seul répertoire. La configuration et les processeurs d'un dépôt distant restent désactivés tant qu'ils ne sont pas approuvés explicitement.

## NOKIDO_EXISTING
- [OBSERVED] Nokido exporte déjà des packs de connaissances (source: tools/forge_knowledge_pack_export.py:547) (code: C1 @7afd49c0ab06)
- [OBSERVED] Nokido sait lire un pack de connaissances importé (source: tools/forge_knowledge_pack_import.py:88) (code: C2 @7afd49c0ab06)
- [UNKNOWN] Un pack n'est repris que si sa version et l'arbre git de son dist_commit correspondent à HEAD (source: tools/forge_release_assets.py:574) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Un pack RAG est construit pour la release (source: tools/forge_release_assets.py:600) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] L'option compress utilise Tree-sitter pour extraire les signatures de fonctions et de classes et réduire le nombre de tokens en préservant la structure (preuve: E5, E6, E12)
- [DECLARED] La compression Tree-sitter réduit l'usage des tokens d'environ 70 % en préservant le sens (preuve: E23, E24, E25, E34)
- [DECLARED] L'option output.tokenBudget échoue avec un code de sortie non nul quand la sortie dépasse le nombre de tokens fixé (preuve: E65, E66)
- [DECLARED] Repomix intègre Secretlint pour détecter les fichiers au format de clés d'identification connues et les exclure de la sortie (preuve: E5, E35)
- [DECLARED] output.patterns fixe par glob trois niveaux d'inclusion : contenu complet, compressé ou structure de répertoire seule (preuve: E13)
- [DECLARED] Le mode sandbox confine les outils fichiers du serveur MCP à un seul répertoire de travail et refuse les chemins absolus, ~, .. et les sorties par lien symbolique (preuve: E20)
## GAPS
- [UNKNOWN] Aucun garde de budget de tokens à l'export d'un pack de connaissances (recherche: token_budget; budget_tokens dans app/,tools/) (26 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @7afd49c0ab06 : 2729 fichier(s), motifs token_budget; budget_tokens)
- [UNKNOWN] Aucune réduction du code aux seules signatures avant indexation RAG (recherche: tree_sitter; extraire_signatures dans app/,tools/) (33 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @7afd49c0ab06 : 2729 fichier(s), motifs tree_sitter; extraire_signatures)
- [UNKNOWN] Aucun scan de secrets sur le contenu d'un pack exporté (recherche: secretlint; detect_secrets; scan_secrets dans app/,tools/) (11 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @7afd49c0ab06 : 2729 fichier(s), motifs secretlint; detect_secrets; scan_secrets)

## MINIMAL_EXPERIMENT
- Dans `export_pack`, compter les tokens du pack (tokenizer local) et refuser l'export avec un motif explicite au-delà d'un plafond passé en paramètre.
- Dans `export_pack`, appliquer un filtre de secrets par regex (clés API, blocs PEM) qui exclut les fichiers concernés et enregistre leurs chemins dans le manifeste.
- Pour la réduction aux signatures, mesurer d'abord : réduire un échantillon de `app/` aux signatures avec le module `ast` de Python (sans dépendance Tree-sitter), puis comparer le nombre de tokens et le rappel RAG sur les requêtes NR existantes.

## NR
- `test_export_pack_budget_tokens_nr` : un pack au-delà du plafond est refusé et le motif est donné.
- `test_export_pack_secret_exclu_nr` : un fichier qui contient une clé factice n'apparaît pas dans le pack, et son chemin figure dans le manifeste.
- `test_signatures_ast_rappel_nr` : le rappel RAG sur les signatures seules reste au-dessus d'un seuil fixé contre le pack complet.

## DECISION
valeur: EXPERIENCE

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de compression et de packaging du repository par repomix en utilisant Tree-sitter à la date du 2026-12-07 ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions techniques requises (dépendances, versions, structures de fichiers) pour que Tree-sitter analyse correctement l'arbre syntaxique dans repomix ?
- [NON_COUVERTE] Quelles sont les limites actuelles de la découpe syntaxique et de la sérialisation des structures de code par repomix (taille max, gestion des langages non supportés) ?
- [PARTIELLE] Quels sont les coûts en termes de ressources (temps de calcul CPU, empreinte mémoire, volume de tokens générés pour les LLM) induits par l'utilisation de ce package ? (affirmations: 2)
- [NON_COUVERTE] Comment repomix se compare-t-il aux autres outils d'empaquetage de code (ex: git-cliff, ctags, cat global) en termes de précision et d'efficacité pour le contexte LLM ?
- [NON_COUVERTE] Quels sont les cas d'application pratique optimaux pour l'intégration de ce flux de veille dans un pipeline de développement souverain local-first ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 2/6, hors sujet 2 ; lacunes 3/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T01:02:51.234232+00:00

> Couverture de la matiere : PARTIAL -- 12/173 fragments cites, 79/173 montres en entier au modele ; non cites : E2, E3, E4, E7, E8, E9, E10, E11, E14, E15, E16, E17, E18, E19, E21, E22, E26, E27, E28, E29, E30, E31, E32, E33, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51 ; tronques : E81 ; NON montres au modele : E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95, E96, E97, E98, E99, E100, E101, E102, E103, E104, E105, E106, E107, E108, E109, E110, E111, E112, E113, E114, E115, E116, E117, E118, E119, E120, E121
