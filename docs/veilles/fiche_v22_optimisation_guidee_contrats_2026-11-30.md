## PATTERNS
- Traces d'exécution utilisées comme gradients : l'optimiseur LLM reçoit la trace d'exécution et un retour sur la sortie, puis modifie les paramètres (prompt, code, hyperparamètres) à chaque itération.
- Évaluateur automatique fourni par l'utilisateur : une fonction `evaluate` renvoie un dictionnaire de métriques scalaires à maximiser. Sans cet évaluateur, la boucle d'évolution ne peut pas fonctionner.
- La mutation reste cantonnée aux zones balisées (`EVOLVE-BLOCK-START`/`END`) et passe par des diffs SEARCH/REPLACE ciblés plutôt que par une réécriture complète.
- On n'accepte un gain de performance que si la mesure est robuste au bruit du matériel : filtre de correction par les tests, puis seuil de gain relatif minimal.
- Ensemble de modèles : un modèle rapide produit beaucoup de candidats, un modèle fort intervient de temps en temps pour proposer de meilleures idées.
- « Momentum » textuel : les gradients textuels et les paramètres des itérations passées sont réinjectés dans le prompt, et un nombre maximal d'itérations borne la boucle.

## NOKIDO_EXISTING
- [OBSERVED] `tracer_decision` écrit une trace `decision_trace` en ajout seul au registre d'évolution et lève `ValueError` si la chaîne de décision est incomplète (source: app/forge_autonomous_loops.py:659) (code: C1 @2474a841a5ee)
- [UNKNOWN] `_llm_grand_modele` applique un caviardage DLP fail-closed avant tout envoi, parcourt une liste ordonnée de fournisseurs, saute ceux dont le quota est épuisé et classe les causes d'échec par type (source: app/forge_watch_agent.py:1831) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] `_code_head` lit le sha `HEAD` via `git rev-parse` et renvoie `ILLISIBLE` en cas d'échec, sans jamais inventer de valeur (source: app/forge_watch_agent.py:2382) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] `_local_llm_available` sonde les ports locaux 8080 et 11434 pour savoir si au moins un LLM local répond (source: app/forge_autonomous_loops.py:410) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] `Trace` est défini dans l'outil d'exécution de skills ; son corps ne figure pas dans l'extrait, donc son contenu n'est pas établi (source: tools/forge_skill_execution.py:136) (code: C5 -- CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)

## EVIDENCE
- [DECLARED] Dans OPTO, l'optimiseur reçoit une trace d'exécution et un retour sur la sortie calculée, puis met à jour les paramètres de façon itérative (preuve: E1)
- [DECLARED] Sur du matériel courant, la variabilité de mesure des performances peut produire de fausses améliorations, ce qui a conduit à un environnement basé sur le simulateur gem5 (preuve: E6)
- [DECLARED] PIE ne conserve que les paires de programmes dont le gain relatif de temps d'exécution dépasse 10 % (preuve: E10)
- [DECLARED] AlphaEvolve exige une fonction `evaluate` qui renvoie un dictionnaire de scalaires maximisés, et ne fait évoluer que le code compris entre les marqueurs `EVOLVE-BLOCK-START` et `EVOLVE-BLOCK-END` (preuve: E13)
- [DECLARED] AlphaEvolve demande ses modifications sous forme de blocs SEARCH/REPLACE et combine Gemini 2.0 Flash pour le débit et Gemini 2.0 Pro pour la qualité (preuve: E15)
- [DECLARED] La variante TextGrad avec momentum inclut dans le prompt les hyperparamètres et gradients textuels des itérations passées, et s'arrête au plus tard à 10 itérations (preuve: E20 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Aucun évaluateur scalaire multi-métriques attaché à des zones de code balisées pour l'évolution (recherche: EVOLVE-BLOCK-START; EVOLVE-BLOCK-END dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun applicateur de diffs SEARCH/REPLACE qui rejette une correspondance absente ou ambiguë (recherche: apply_search_replace; appliquer_search_replace dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucune boucle qui réinjecte l'historique des gradients textuels dans le prompt de mutation (recherche: textual_gradient; TextualGradientDescent dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun seuil de gain relatif appliqué à une mesure de performance répétée et robuste au bruit (recherche: gain_relatif_min; mesure_mediane dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun équivalent du découpage en opérateurs de type OPTO pour tracer un workflow (recherche: OptoPrime; bundle dans app/,tools/) -- recherche tronquee (250 occurrences > 40 dans app/,tools/ @2474a841a5ee : 2728 fichier(s), motifs OptoPrime; bundle)

## MINIMAL_EXPERIMENT
- Cible : une seule fonction pure de `tools/`, encadrée par deux marqueurs, avec un `evaluate` qui renvoie `{"tests_ok": 0|1, "gain_rel": float}`.
- Mesure : médiane de N exécutions avant et après la modification. Le candidat n'est accepté que si `tests_ok == 1` et `gain_rel > 0.10`.
- Mutation : passe par `_llm_grand_modele` (DLP fail-closed déjà en place) et suit le format SEARCH/REPLACE. Le prompt contient la trace d'échec et les retours des deux itérations précédentes. Maximum 5 itérations.
- Trace : chaque verdict est inscrit avec `tracer_decision`, avec `passages=[]` quand aucune connaissance n'a pesé sur la décision.
- Critère de sortie : nombre de candidats acceptés, faux gains rejetés par le seuil et coût en tokens, chiffrés sur une seule série.

## NR
- Un candidat qui casse un test est rejeté, quel que soit le gain mesuré.
- Un gain inférieur ou égal à 10 % sur la médiane est rejeté.
- Un bloc SEARCH absent ou présent plusieurs fois rend un refus explicite, sans écriture partielle.
- Une modification hors des marqueurs est refusée.
- Si le DLP est indisponible, rien n'est envoyé au cloud (garde existante, rejouée dans la boucle).
- La boucle s'arrête à l'itération maximale même si l'évaluateur ne converge pas.

## DECISION
valeur: EXPERIENCE
Veille wj_24b07eabe2 : le delta actionnable porte sur l'évaluateur scalaire, les mutations par diffs SEARCH/REPLACE limitées aux zones balisées, le seuil de gain robuste au bruit et le momentum textuel. Nokido dispose déjà de la traçabilité des décisions (`tracer_decision`) et de l'appel cloud protégé par DLP (`_llm_grand_modele`). La suite consiste à valider l'expérience minimale sur une seule fonction avant toute généralisation.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'extraction et de propagation du gradient textuel dans TextGrad et AlphaEvolve par rapport à la rétropropagation numérique classique ? (affirmations: 1)
- [PARTIELLE] Quelles sont les conditions d'optimalité et les hypothérses de stabilité requises pour qu'un retour d'exécution (execution trace feedback) produise une mutation de code valide ? (affirmations: 2)
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques d'OptoPrime et PIE concernant la complexité cyclomatique et la taille du contexte modifiable ?
- [NON_COUVERTE] Quel est le coût comparatif en tokens et en temps de calcul par itération d'optimisation entre une approche d'auto-différenciation textuelle et une recherche stochastique par LLM standard ?
- [NON_COUVERTE] Comment les performances de ces frameworks d'édition de code auto-améliorants (performance-improving code edits) se comparent-elles aux baselines de compilation et d'optimisation traditionnelle (PGO/FDO) ?
- [NON_COUVERTE] Dans quel cas d'usage industriel en production ces boucles d'optimisation locale-first peuvent-elles être déployées sans risque de régression de sécurité ?

> Manifeste : modele claude-opus-5-5 ; code @2474a841a5ee ; preuves 5/5 ; code 1/6, hors sujet 1 ; lacunes 0/5 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T04:53:27.346006+00:00

> Couverture de la matiere : SAMPLED -- 6/25 fragments cites, 25/25 montres en entier au modele ; 63 ecarte(s) par le tri au budget ; non cites : E2, E3, E4, E5, E7, E8, E9, E11, E12, E14, E16, E17, E18, E19, E21, E22, E23, E24, E25
