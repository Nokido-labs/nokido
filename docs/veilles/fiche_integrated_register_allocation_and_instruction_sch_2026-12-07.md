## PATTERNS
- Allocation de registres et ordonnancement d'instructions résolus conjointement par un modèle combinatoire et un solveur de contraintes, au lieu de phases heuristiques séparées.
- Des contraintes implicites, logiquement redondantes, élaguent l'espace de recherche du solveur.
- L'instrumentation se fait après compilation, directement dans le binaire, pour ne pas perturber l'allocation ni l'ordonnancement du compilateur.
- Les sondes sont alimentées par des registres morts au point d'insertion, identifiés par analyse de vivacité ; l'augmentation du budget de registres ne sert que de repli.
- Les dépendances inutiles sont éliminées (WAR sur scoreboard) et seule la dépendance RAW registre-registre est conservée.
- Une passe gloutonne rapide remplace la recherche optimale du plan d'épissage, pour un coût noyau équivalent.

## NOKIDO_EXISTING
- [OBSERVED] `register_pattern` est un décorateur qui enregistre une routine périodique dans `PATTERNS` (interval_sec, requires_local_llm, preferred_window), sans rapport avec l'allocation de registres matériels (source: app/forge_autonomous_loops.py:134) (code: C1 @8f2d0556699a)
- [OBSERVED] `DIContainer` enregistre des services par factory, en singleton ou en transient, avec un support async (source: app/core/di_container.py:49) (code: C2 @8f2d0556699a)
- [OBSERVED] `register` du DSL associe un nom d'opération, mis en majuscules, à un handler dans `_HANDLERS` (source: app/forge_dsl.py:180) (code: C3 @8f2d0556699a)
- [OBSERVED] `register` de forge_agency enregistre une action et son effet prédit, puis retourne un intent_id (source: app/forge_agency.py:55) (code: C4 @8f2d0556699a)
- [UNKNOWN] `_taille` retourne la taille d'un fichier, ou "ILLISIBLE: <exception>" sur OSError (source: tools/hook_instructions_loaded.py:37) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Unison implémente des modèles combinatoires et des techniques de résolution pour l'allocation de registres et l'ordonnancement d'instructions intégrés (preuve: E2)
- [DECLARED] Les contraintes implicites modélisent des relations logiquement redondantes entre variables pour réduire l'effort de recherche (preuve: E1)
- [DECLARED] Xtrace insère ses sondes dans les binaires de noyaux compilés en réutilisant les registres contenant des valeurs mortes et résout les aléas via les tables d'aléas du compilateur (preuve: E16, E17)
- [DECLARED] Xtrace préserve 94–98% des instructions et ajoute 0.9–2.8% de surcharge, contre 3.8–75.6% pour les outils existants (preuve: E17)
- [DECLARED] Neutrino et IKET insèrent leurs sondes avant compilation, ce qui permet au compilateur de planifier les instructions de sonde avec celles du noyau (preuve: E99)
- [DECLARED] La recherche du plan d'épissage prend 2.6 à 4.9 millisecondes, soit moins de 2% d'une épissure (preuve: E104)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_b597de3b06 porte sur des back-ends de compilateurs et le traçage de noyaux GPU (SASS/AMDGPU), un périmètre absent de Nokido, dont l'exécution LLM passe par des providers.
- Les homonymes `register` et `register_pattern` désignent des registres logiciels (dictionnaires), pas des registres matériels. Ils ne fondent aucune transposition.

## NR
- Aucune modification de code, donc aucun test de non-régression à ajouter.
- Le brouillon reste en archive (sha b6a6dc372e8a) ; aucune promotion vers les organes.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_b597de3b06 (Unison, Xtrace) ne contient aucun mécanisme transposable à l'orchestration, au RAG, au DevOps ou aux hooks de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts de modélisation par programmation par contraintes pour coupler l'allocation de registres et l'ordonnancement des instructions ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions d'optimalité et les hypothèses de graphe de dépendance requises pour garantir la faisabilité de la solution conjointe ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de passage à l'échelle (complexité temporelle et spatiale) des solveurs de contraintes sur de grandes fonctions ?
- [NON_COUVERTE] Quel est le coût en temps de calcul et en mémoire du solveur par rapport aux approches heuristiques traditionnelles (énumération vs passes séparées) ?
- [NON_COUVERTE] Comment les performances de cette approche se comparent-elles empiriquement aux méthodes basées sur la coloration de graphes et la programmation linéaire en nombres entiers (MILP) ?
- [NON_COUVERTE] Comment intégrer ce modèle contraint dans un compilateur de production (ex: LLVM) pour des applications temps réel sous contraintes strictes ?

> Manifeste : modele claude-opus-5-5 ; code @8f2d0556699a ; preuves 6/6 ; code 4/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T15:07:21.831442+00:00

> Couverture de la matiere : PARTIAL -- 6/116 fragments cites, 35/116 montres en entier au modele ; non cites : E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44 ; tronques : E36 ; NON montres au modele : E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76

Completee par [[fiche_integrated_register_allocation_and_instruction_sch_2026-12-07__wj_f0f6d1d389]] (veille wj_f0f6d1d389, meme sujet).
