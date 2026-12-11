# SAVOIR-1c — attribution des étages par le sidecar

Le service du port 8098 est `NokidoQdrantSidecar`. L’entrée `proxy_deno/core/services.toml:475-485` lance `tools/forge_qdrant_sidecar.py --serve --port 8098` et déclare `port = 8098`.

La sonde `job_4409828100ec` a bien reçu HTTP 200, un objet JSON avec `results: []`, et aucune clé d’étage. Son journal ne conserve pas le corps POST : la cause reste donc **HYPOTHÈSE**. Le code rend cette réponse si le POST n’apporte aucun vecteur : `search_hybrid` renvoie `[]` sans préfetch ni `query_colbert` (`tools/forge_qdrant_sidecar.py:315-349`), puis le gestionnaire retourne le contenu de `results` en HTTP 200 (`:580-610`). Cela explique la mesure si le payload n’avait ni `query_dense`/`qvec`, ni `query_sparse`, ni `query_colbert`. La mesure qui tranchera est de récupérer le payload du job ou de rejouer la sonde en journalisant son corps POST ; vérifier la présence de ces trois champs.

Le banc envoie désormais un POST par question avec `debug_etapes: true`; les listes reçues alimentent `attribuer_rates` et `attribuer_etape_pipeline`. Une erreur HTTP ou une réponse sans listes produit `ILLISIBLE`. `--sidecar <url>` est documenté par l’aide CLI. Le drapeau côté processus ne sera actif qu’après redémarrage du sidecar avec le code livré ; ce redémarrage relève de l’intégrateur.
