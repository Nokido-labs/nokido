## PATTERNS
- DSPy remplace l'écriture de prompts par du code Python composé de modules déclaratifs (signatures).
- Des optimiseurs automatiques ajustent les prompts et les poids, pour des classifieurs, des pipelines RAG ou des boucles d'agents.
- GEPA fait évoluer les prompts par réflexion et se présente comme une alternative à l'apprentissage par renforcement.
- La couche LM a été refaite : des moteurs natifs lm15 sont embarqués et LiteLLM n'est plus ni dépendance d'exécution ni repli, ce qui casse la compatibilité.
- Les assertions DSPy posent des contraintes calculées qui permettent à un pipeline de se corriger lui-même.

## NOKIDO_EXISTING
- [OBSERVED] Nokido a déjà un routeur DSPy, avec un point d'appel par signature (source: app/forge_dspy_router.py:95) (code: C1 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] DSPy sert à programmer les modèles de langage plutôt qu'à leur écrire des prompts (preuve: E2)
- [DECLARED] DSPy fournit des algorithmes qui optimisent les prompts et les poids, pour des classifieurs, des pipelines RAG et des boucles d'agents (preuve: E2)
- [DECLARED] L'intégration LM actuelle utilise des moteurs natifs lm15 embarqués, sans dépendance d'exécution ni repli LiteLLM (preuve: E4)
- [DECLARED] Un guide de migration décrit les changements cassants sur les options de fournisseur, les LM personnalisés, la complétion de texte et les embeddings (preuve: E4, E5)
- [UNKNOWN] GEPA (juillet 2025) affirme que l'évolution réflexive de prompts peut faire mieux que l'apprentissage par renforcement (preuve: E5 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les assertions DSPy introduisent des contraintes calculées pour des pipelines de LM qui s'auto-corrigent (preuve: E5)
## GAPS
- [UNKNOWN] Aucun test de compatibilité du routeur DSPy avec la nouvelle couche LM lm15 sans LiteLLM (recherche: lm15; dspy.LM dans app/,tools/) -- lacune non jugee (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun usage de l'optimiseur GEPA sur les signatures du routeur (recherche: dspy.GEPA; GEPA dans app/,tools/) (non trouve dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs dspy.GEPA; GEPA ; recherche jugee probante)
- [UNKNOWN] Aucune contrainte d'assertion DSPy sur les sorties du routeur (recherche: dspy.Assert; dspy.Suggest dans app/,tools/) (non trouve dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs dspy.Assert; dspy.Suggest ; recherche jugee probante)

## MINIMAL_EXPERIMENT
- Créer un venv jetable sous sandbox/, y installer la dernière version de `dspy` et noter la version installée.
- Lancer `signature_call` (app/forge_dspy_router.py:95) contre un fournisseur local (Ollama ou llama.cpp), puis comparer avec la version actuellement figée : réussite ou échec, temps de réponse, forme de la sortie.
- Si l'appel passe, lancer une compilation GEPA sur un petit jeu d'entraînement (20 exemples maximum) d'une seule signature, puis mesurer l'écart de score sur un jeu de validation séparé.
- Critère d'arrêt : un écart de score inférieur à 5 points, ou une rupture d'API sans correctif local simple, ferme la piste.

## NR
- Test qui vérifie que `signature_call` répond avec la version DSPy figée, sans aucun import LiteLLM.
- Test qui vérifie la dégradation propre quand `dspy` est absent, avec la détection par `_has` (tools/ci_local.py:4531).
- Test qui fige le format de sortie d'une signature de référence, pour détecter une rupture introduite par la migration lm15.

## DECISION
valeur: EXPERIENCE
- Veille wj_e45d6eed7e : DSPy est déjà intégré à Nokido, mais la refonte LM (lm15, LiteLLM retiré) peut casser le routeur, et GEPA n'est pas exploité. Il faut d'abord mesurer en sandbox avant de toucher à la version figée.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de ré-ingestion des données et de recompilation des prompts dans DSPy en 2026 ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions matérielles et logicielles requises pour maintenir une base vectorielle locale à jour sans latence excessive ?
- [NON_COUVERTE] Quelles sont les limites actuelles de la taille du contexte et de la dérive sémantique lors des cycles de ré-ingestion automatiques ?
- [NON_COUVERTE] Quel est le coût en tokens et en ressources de calcul (CPU/GPU) induit par la recompilation dynamique des programmes DSPy ?
- [NON_COUVERTE] Comment DSPy se compare-t-il aux approches RAG traditionnelles et aux frameworks concurrents en termes de précision et d'overhead ?
- [NON_COUVERTE] Quelle est l'application concrète de cette ré-ingestion dans un pipeline DevOps souverain et local-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 1/4, hors sujet 3 ; lacunes 2/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:06:22.396589+00:00

> Couverture de la matiere : COMPLETE -- 3/6 fragments cites, 6/6 montres en entier au modele ; non cites : E1, E3, E6
