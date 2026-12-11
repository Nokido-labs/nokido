## PATTERNS
- Une API Python unifiée enveloppe un modèle (whitebox HuggingFace ou blackbox compatible OpenAI) et un estimateur d'incertitude interchangeable ; un seul appel renvoie la génération et son score.
- En whitebox, les scores viennent des logits (entropie moyenne des tokens, probabilité de séquence, perplexité). En blackbox sans logits, ils viennent de la cohérence entre plusieurs échantillons (EigValLaplacian).
- Un banc d'évaluation reproductible compare les estimateurs, piloté par configuration, avec une variante vLLM et une image docker.
- Le score se calcule aussi au niveau de chaque affirmation, pas seulement de la réponse entière, pour repérer les hallucinations localisées.
- Les dépendances lourdes sont optionnelles et isolées en extras, pour ne pas imposer numpy<2 face à vLLM.

## NOKIDO_EXISTING
- [OBSERVED] Le module central référence un composant LLM ; aucune définition n'est lisible à cette ligne, donc le contenu n'est pas confirmé (source: app/Nokido.py:3) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Une seconde référence LLM existe dans le même module ; aucune définition n'est lisible à cette ligne non plus (source: app/Nokido.py:1366) (code: C2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED(deterministe) ; gemini-4-hydrogen-low=NOT_SUPPORTED(deterministe))

## EVIDENCE
- [DECLARED] LM-Polygraph s'installe depuis PyPI sous le nom lm-polygraph (preuve: E2)
- [DECLARED] La métrique COMET impose numpy<2.0, ce qui peut entrer en conflit avec vLLM ; on contourne en installant unbabel-comet sans ses dépendances (preuve: E3, E4)
- [DECLARED] Un WhiteboxModel combine un modèle HuggingFace et son tokenizer, puis estimate_uncertainty renvoie un score d'incertitude avec le texte généré (preuve: E4, E5)
- [DECLARED] BlackboxModel.from_openai fonctionne avec toute API compatible OpenAI, et EigValLaplacian se passe des logits (preuve: E6, E7)
- [DECLARED] L'outil polygraph_eval évalue les estimateurs sur des configurations comme CoQA, avec vLLM ou un conteneur docker (preuve: E10)
- [DECLARED] Le framework vise à repérer les hallucinations des LLM grâce à une batterie de méthodes d'estimation d'incertitude et à un benchmark extensible (preuve: E13)
## GAPS
- [UNKNOWN] Aucun calcul de score d'incertitude sur les sorties LLM n'a été trouvé (recherche: estimate_uncertainty; MeanTokenEntropy; token_entropy dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune récupération de logprobs depuis les fournisseurs LLM pour calculer une confiance n'a été trouvée (recherche: logprobs; supports_logprobs dans app/,tools/) (non trouve dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs logprobs; supports_logprobs ; recherche jugee probante)
- [UNKNOWN] Aucun estimateur blackbox fondé sur la cohérence entre échantillons n'a été trouvé (recherche: EigValLaplacian; BlackboxModel dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Installer lm-polygraph dans un venv isolé, sans l'extra comet, pour éviter le conflit numpy.
- Brancher BlackboxModel.from_openai sur un endpoint local compatible OpenAI (Ollama, llama.cpp ou LM Studio) avec supports_logprobs=True.
- Sur 50 questions dont la réponse est connue, calculer Perplexity, MeanTokenEntropy et EigValLaplacian, puis mesurer l'AUROC du score face aux réponses fausses.
- Critère de succès : AUROC ≥ 0,70 pour au moins un estimateur, avec une latence ajoutée ≤ 2× l'appel de base.
- Référence de la veille : wj_f02699703d.

## NR
- NR 1 : un score d'incertitude doit être un nombre fini, sinon l'appel lève une erreur explicite (pas de NaN silencieux).
- NR 2 : un fournisseur sans logprobs passe à un estimateur blackbox, sans plantage.
- NR 3 : l'installation de lm-polygraph ne fait pas baisser numpy sous la version 2 dans l'environnement vLLM.

## DECISION
valeur: EXPERIENCE
- Nokido n'a aucun signal de confiance sur ses sorties LLM. On valide d'abord l'apport en AUROC sur les modèles locaux, avant toute intégration au routage ou au RAG.
- Les définitions LLM de app/Nokido.py sont illisibles (lignes 3 et 1366), donc l'état réel de Nokido reste à confirmer.
- La recherche Grep dans app/ et tools/ sous C:\tmp n'a rien trouvé. Il n'est pas confirmé que ces dossiers y existent.
- Référence de la veille : wj_f02699703d.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme mathématique et architectural sous-jacent à lm-polygraph pour estimer l'incertitude des grands modèles de langage en 2026 ? (affirmations: 3, 6)
- [PARTIELLE] Quelles sont les conditions matérielles, logicielles et de tokenisation requises pour exécuter lm-polygraph en mode local-first et souverain ? (affirmations: 1, 2, 3, 5)
- [NON_COUVERTE] Quelles sont les limites opérationnelles de lm-polygraph face aux hallucinations complexes et aux biais de calibration des LLM actuels ?
- [NON_COUVERTE] Quel est l'impact de lm-polygraph sur la latence d'inférence et les coûts de calcul (en tokens et cycles GPU) ?
- [NON_COUVERTE] En quoi lm-polygraph se compare-t-il aux méthodes traditionnelles d'estimation d'incertitude (entropie, perplexité, Monte-Carlo Dropout) ?
- [NON_COUVERTE] Comment intégrer lm-polygraph dans une boucle d'orchestration DevOps pour rejeter ou ré-aiguiller automatiquement les réponses incertaines ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/2, hors sujet 0 ; lacunes 1/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:54:54.649718+00:00

> Couverture de la matiere : COMPLETE -- 8/13 fragments cites, 13/13 montres en entier au modele ; non cites : E1, E11, E12, E14, E15
