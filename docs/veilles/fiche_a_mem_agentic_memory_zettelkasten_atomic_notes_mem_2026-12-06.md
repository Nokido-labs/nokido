## PATTERNS
- Mémoire en trois granularités qui coexistent : dialogues bruts pour garder l'information intacte, faits atomiques pour la recherche, profils construits progressivement pour le raisonnement (wj_1ed196ef98).
- Extraction de faits atomiques traçables : chaque entrée garde les identifiants des messages d'origine, les pronoms sont remplacés par les noms et les dates relatives par des dates absolues.
- Une fenêtre d'extraction trop large dégrade la qualité : faits peu saillants perdus ou plusieurs faits fusionnés en une seule entrée.
- Évolution des prompts par une passe arrière : les échecs d'évaluation sont attribués soit au prompt d'extraction, soit au prompt de profil, puis corrigés par petits ajouts.
- La mémoire scientifique se mesure comme une restitution de contexte sous budget : la recherche hybride lexicale + dense est le levier principal.
- Contrôle avant chaque évaluation : vérifier par une requête connue que la recherche n'échoue pas en silence (0 caractère rendu, BM25 désactivé, nombre d'entrées incohérent).

## NOKIDO_EXISTING
- [OBSERVED] Le contrôle de syntaxe du release gate classe un fichier illisible comme non mesuré, jamais comme sain (source: tools/forge_release_gate.py:69) (code: C1 @b802591a77ef)
- [UNKNOWN] Le pattern de veille GitHub ne transforme jamais un HEAD illisible (`UNKNOWN`) en `NO_CHANGE`, et un échec ne remplace pas le dernier HEAD connu (source: app/forge_autonomous_loops.py:3224) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## EVIDENCE
- [DECLARED] TriMem garde trois granularités qui coexistent : dialogues bruts, faits atomiques et profils synthétisés (preuve: E4)
- [DECLARED] Le prompt d'extraction exige des identifiants de dialogue source pour chaque entrée, interdit les pronoms et convertit les dates relatives en dates absolues (preuve: E1, E2)
- [DECLARED] Avec une fenêtre plus large, l'extracteur perd des faits peu saillants ou fusionne plusieurs faits ; la fenêtre est donc fixée à 40 (preuve: E7)
- [DECLARED] Le prompt d'évolution réalise la passe arrière TextGrad sur un run d'évaluation complet et n'ajoute que peu de modifications ciblées par tour (preuve: E3)
- [UNKNOWN] Sur PTr, ajouter BM25 à la recherche dense donne la plus forte amélioration mesurée et fait converger les scores à 0,03 près (preuve: E20 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Une collection Qdrant vide renvoyait 0 caractère sans exception, et une dépendance absente désactivait BM25 en silence ; les auteurs recommandent une liste de six contrôles avant chaque run (preuve: E21)
## GAPS
- [UNKNOWN] Aucune sonde avant run qui vérifie qu'une requête connue renvoie un contexte non vide et que la modalité lexicale est active (recherche: rag_preflight_probe; bm25_enabled; known_query_probe dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune extraction de faits atomiques qui conserve les identifiants des messages d'origine (recherche: source_dialogue_ids; lossless_restatement dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune vérification que le nombre d'entrées stockées correspond au journal d'ingestion (recherche: stored_unit_count; ingest_manifest dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Ajouter un contrôle `ctrl_rag_preflight` dans le style de `ctrl_syntaxe` : une requête de référence sur embeddings.db doit renvoyer plus de 0 caractère.
- Vérifier que changer `top_k` change bien la taille de la réponse sur la requête de référence.
- Comparer le nombre de lignes en base au compteur d'ingestion.
- Résultat de chaque contrôle : VERT, ROUGE, ou ILLISIBLE si la sonde ne peut pas s'exécuter (jamais VERT par défaut).
- Mesure : nombre de pannes silencieuses détectées sur 7 jours, contre 0 aujourd'hui sans sonde.

## NR
- Test : une base vide ou une collection mal pointée doit donner ROUGE, pas VERT.
- Test : une sonde qui lève une exception doit donner ILLISIBLE, jamais VERT.
- Test : un `top_k` sans effet sur la taille de la réponse doit être signalé.
- Test : le contrôle ne modifie ni embeddings.db ni le comportement de `ctrl_syntaxe`.

## DECISION
valeur: EXPERIENCE
- Seul point actionnable de wj_1ed196ef98 : la sonde avant run contre les échecs silencieux de recherche (preuve: E21). Elle prolonge la règle déjà présente dans Nokido : illisible ne veut pas dire sain.
- L'architecture en trois granularités et l'évolution des prompts par TextGrad attendent le résultat de l'expérience.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'extraction et d'atomisation des faits par A-MEM couplé au protocole Zettelkasten et à Mem0-MCP ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions requises pour assurer la persistance et la cohérence des notes atomiques dans un stockage local-first ?
- [PARTIELLE] Quelles sont les limites actuelles de la structuration sémantique automatisée face au bruit et à la redondance des flux de données ? (affirmations: 3)
- [NON_COUVERTE] Quels sont les coûts en tokens, en calcul et en stockage de l'indexation continue par rapport à une approche RAG classique ?
- [NON_COUVERTE] Comment A-MEM se compare-t-il aux architectures de mémoire agentique existantes en termes de latence et de précision de retrieval ?
- [NON_COUVERTE] Quelle est l'application concrète de cette architecture pour un supercontrôleur souverain gérant des bases de connaissances locales ?

> Manifeste : modele claude-opus-5-5 ; code @b802591a77ef ; preuves 5/5 ; code 1/4, hors sujet 2 ; lacunes 0/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T21:47:01.819839+00:00

> Couverture de la matiere : SAMPLED -- 7/27 fragments cites, 27/27 montres en entier au modele ; 244 ecarte(s) par le tri au budget ; non cites : E5, E6, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E22, E23, E24, E25, E26, E27
