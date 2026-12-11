## PATTERNS
- Boucle d'auto-jeu en deux temps : le modèle propose lui-même des tâches de raisonnement (abduction, déduction, induction), puis tente de les résoudre.
- Vérification par exécution : l'exécution Python sert d'arbitre pour valider une tâche proposée et pour juger une solution, sans juge LLM.
- Double récompense : la proposition est notée sur son apprentissabilité, la résolution sur son exactitude.
- Zéro donnée externe curée : seule une petite graine générée par le modèle lui-même amorce le curriculum.
- Récompenses intrinsèques configurables : diversité et complexité des tâches générées s'ajoutent en greffons.
- Exécuteur interchangeable : l'exécuteur brut de recherche peut céder la place à un bac à sable conteneurisé.

## NOKIDO_EXISTING
- [OBSERVED] Le banc de rejeu a déjà un type de refus dédié pour les fournisseurs non locaux, les dépassements de borne et les chemins interdits. C'est un point d'ancrage naturel pour un banc de tâches auto-générées (source: tools/forge_replay_bench.py:40) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le banc de rejeu définit une structure de résultat dédiée (source: tools/forge_replay_bench.py:106) (code: C2 @eff4ed995d2b)
- [UNKNOWN] Les capteurs distinguent trois états (lu, absent, illisible), ce qui évite les faux négatifs. C'est la discipline à appliquer au verdict d'exécution « valide / invalide / non exécutable » (source: tools/forge_playwright_browser.py:83) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Le dépôt alterne une phase PROPOSE, où le modèle génère des tâches d'abduction, de déduction et d'induction validées par exécution Python avec une récompense d'apprentissabilité, et une phase SOLVE, où les solutions sont vérifiées par exécution Python avec une récompense d'exactitude (preuve: E4)
- [DECLARED] AZR sur la base Coder sans données curées atteint 61.6 en code, 39.1 en maths et 50.4 en moyenne totale (preuve: E6)
- [DECLARED] Sur Qwen2.5-14B Coder, AZR gagne +22.8 en maths et +13.2 en moyenne totale (preuve: E8)
- [DECLARED] L'auto-jeu exige 2 GPU de 80 Go pour les modèles 3b, 4 pour les 7/8b et 8 pour le 14b (preuve: E13)
- [DECLARED] L'exécuteur Python du dépôt est brut, réservé à la recherche et non sûr en production (preuve: E11)
- [DECLARED] Des récompenses intrinsèques personnalisées, comme la diversité et la complexité, s'ajoutent dans `azr.reward.generation_reward_config` (preuve: E16)
## GAPS
- [UNKNOWN] Aucun générateur de tâches auto-proposées et validées par exécution pour évaluer les modèles locaux (recherche: self_play; propose_task; selfplay dans app/,tools/) (10 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs self_play; propose_task; selfplay)
- [UNKNOWN] Aucun score d'apprentissabilité pour filtrer les tâches générées, ni trop faciles ni insolubles (recherche: learnability dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune taxonomie abduction/déduction/induction dans les tâches de raisonnement (recherche: abduction dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)

## MINIMAL_EXPERIMENT
- Périmètre : évaluation seulement, sans entraînement. Le coût matériel déclaré (≥ 2×80 Go) exclut le RL sur la machine locale.
- Étape 1 : un modèle local (Ollama ou llama.cpp) propose N=30 triplets (programme, entrée, sortie) répartis sur les 3 types ; chaque triplet est exécuté dans le bac à sable local existant, et seuls les triplets déterministes sont gardés.
- Étape 2 : le même modèle résout les triplets gardés, avec vérification par exécution.
- Étape 3 : apprentissabilité = 1 − taux de réussite sur k=4 tirages. On écarte les tâches à 0 et à 1.
- Mesure : part de tâches valides, distribution des réussites, coût en tokens et en temps. Critère de garde : ≥ 30 % de tâches dans la bande utile.
- Branchement : sortie au format du banc de rejeu, refus des fournisseurs non locaux via le type de refus existant.

## NR
- Test : un fournisseur non local injecté dans le générateur lève le refus du banc de rejeu.
- Test : un triplet non déterministe (deux exécutions qui divergent) est rejeté.
- Test : un exécuteur indisponible donne l'état « non exécutable », distinct de « invalide » (trois états).
- Test : le délai d'exécution du bac à sable est borné, et un dépassement est rejeté puis journalisé une fois par type.
- Test : aucune écriture hors du dossier de sortie du banc.

## DECISION
valeur: EXPERIENCE
- Veille wj_695f3fe3c4 (Absolute Zero Reasoner) : on reprend le motif proposer/vérifier/résoudre comme générateur local de tâches d'évaluation, et on écarte l'entraînement RL, hors budget matériel.
- Recherche effectuée seulement dans l'arbre `arbre_HEAD`. Un module `forge_sandbox_exec.py` y existe mais n'a pas été lu : il faut confirmer qu'il peut servir d'exécuteur avant l'étape 1.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 1/6 couvertes, 2 partielles, 3 non couvertes, 0 illisibles.

- [COUVERTE] Quel est le mécanisme exact d'apprentissage par auto-jeu (self-play) implémenté dans Absolute Zero Reasoner pour le raisonnement mathématique et logique ? (affirmations: 1)
- [PARTIELLE] Quelles sont les conditions matérielles, architecturales et d'initialisation nécessaires pour lancer l'entraînement en autonomie totale sans supervision humaine ? (affirmations: 4)
- [NON_COUVERTE] Quelles sont les limites fondamentales de cette approche, notamment en matière de dérive de modèle, d'hallucination ou de saturation de l'espace d'exploration ?
- [NON_COUVERTE] Quels sont les coûts de calcul (en FLOPS et en tokens) mesurés pour atteindre une convergence stable par rapport aux méthodes de RLHF traditionnelles ?
- [NON_COUVERTE] Comment les performances d'Absolute Zero Reasoner se comparent-elles empiriquement aux modèles souverains basés sur la recherche arborescente (MCTS) classique sur des benchmarks standards (MATH, GSM8K) ?
- [PARTIELLE] Quels sont les cas d'application directe et les contraintes d'intégration de ce mécanisme dans un pipeline d'IA local-first souverain ? (affirmations: 5, 6)

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/4, hors sujet 1 ; lacunes 1/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:55:56.906448+00:00

> Couverture de la matiere : COMPLETE -- 6/20 fragments cites, 20/20 montres en entier au modele ; non cites : E1, E2, E3, E5, E7, E9, E10, E12, E14, E15, E17, E18, E19, E20
