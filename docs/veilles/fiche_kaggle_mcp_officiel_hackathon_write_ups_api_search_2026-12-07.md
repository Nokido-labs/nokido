## PATTERNS
- Le MCP Kaggle officiel fonctionne en JSON-RPC sur HTTP. Il exige l'en-tête `Accept: application/json, text/event-stream` et répond en flux SSE, avec des lignes `data:` contenant du JSON.
- Les échecs ne passent pas par le code HTTP. Le serveur répond 200 avec `isError: true` et un texte court ; un jeton invalide est traité comme une absence de secret.
- Les arguments d'un outil vont dans un objet `request`, avec des noms de champs en camelCase.
- Les outils couvrent les compétitions, les datasets, les modèles, les notebooks et les benchmarks. Une partie répond sans jeton, une autre exige un jeton `KGAT_`.
- Les write-ups de hackathon sont lisibles en JSON ou en CSV. Aucun outil ne permet de les créer ou de les modifier.
- Le compte expose un quota hebdomadaire de GPU et de TPU par un outil dédié.

## NOKIDO_EXISTING
- [OBSERVED] Le pont Kaggle décode une réponse MCP en JSON direct ou en SSE, en gardant le dernier `data:` JSON (source: app/forge_kaggle_bridge.py:114) (code: C1 @eff4ed995d2b)
- [OBSERVED] `_mcp_appel` envoie `initialize`, propage `Mcp-Session-Id`, retente sur 429 selon `Retry-After` et accepte `tools/list` (source: app/forge_kaggle_bridge.py:142) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Le serveur répond 406 si l'en-tête Accept ne contient pas `application/json, text/event-stream` (preuve: E84)
- [DECLARED] La réponse MCP est un flux d'événements dont chaque message est une ligne `data:` suivie de JSON (preuve: E84)
- [DECLARED] Un échec renvoie HTTP 200 avec `isError` à true dans le résultat et un texte court (preuve: E84)
- [DECLARED] Les arguments d'un outil se placent dans un objet `request`, en camelCase (preuve: E84)
- [DECLARED] Les write-ups de hackathon s'obtiennent en JSON (liste ou unité) et en CSV, mais aucun outil MCP ne crée ni ne modifie un write-up (preuve: E79, E100, E101)
- [DECLARED] `get_accelerator_quota` fournit l'utilisation hebdomadaire de GPU et de TPU pour tout le compte (preuve: E99)
## GAPS
- [UNKNOWN] Le pont Kaggle ne détecte pas un échec signalé par `isError` dans une réponse HTTP 200 (recherche: isError dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Aucun outil de lecture des write-ups de hackathon n'existe dans le pont ou le registre (recherche: ApiListHackathonWriteUpsRequest; ExportHackathonWriteUpsCsvRequest; hackathon_write_up dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Le quota d'accélérateurs Kaggle n'est pas consulté (recherche: get_accelerator_quota dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Appeler `_mcp_appel(methode="tools/list")` sans jeton puis avec, et compter les outils rendus (76 annoncés).
- Appeler un outil de lecture avec un argument invalide et vérifier si `_mcp_appel` rend une erreur ou un succès apparent.
- Appeler la liste des write-ups d'une compétition connue en enveloppant les arguments dans `request` en camelCase, puis comparer avec un appel sans enveloppe.
- Appeler `get_accelerator_quota` et consigner la forme de la réponse.

## NR
- Test NR avec un transport factice qui renvoie HTTP 200 et `isError: true` : `_mcp_appel` doit rendre `(None, motif)`, sans le jeton dans le motif.
- Test NR du décodage SSE pour un flux à plusieurs `data:` dont un n'est pas du JSON : le dernier JSON valide est retenu.

## DECISION
valeur: EXPERIENCE
Veille wj_f8c00d27d6. Écart actionnable : erreurs `isError` sous HTTP 200, enveloppe `request`, lecture des write-ups et du quota d'accélérateurs. Les patchs `hub_kaggle_writeups*` de `couture_rsi/` ne figurent pas dans `arbre_HEAD/app`.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes architecturaux utilisés par les solutions gagnantes pour intégrer le protocole MCP officiel de Kaggle lors du hackathon du 2026-12-07 ?
- [NON_COUVERTE] Quelles conditions d'infrastructure et d'authentification sont requises pour exploiter l'API search_content dans le contexte de ces compétitions ?
- [NON_COUVERTE] Quelles sont les limites techniques et les quotas imposés par l'API search_content lors de requêtes massives automatisées ?
- [NON_COUVERTE] Quel est le coût en termes de latence et de consommation de tokens des approches basées sur le MCP officiel par rapport aux méthodes de scraping traditionnelles ?
- [NON_COUVERTE] Comment les solutions finalistes comparent-elles l'efficacité de la recherche sémantique via MCP face aux requêtes SQL ou aux métadonnées statiques de Kaggle ?
- [NON_COUVERTE] Quels cas d'usage pratiques et patterns de code reproductibles peut-on extraire de ces write-ups pour automatiser la veille sur de futures compétitions ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/5, hors sujet 3 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:38:58.134881+00:00

> Couverture de la matiere : PARTIAL -- 5/101 fragments cites, 41/101 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40 ; tronques : E42 ; NON montres au modele : E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82
