## PATTERNS
- Recherche arborescente sur des réponses LLM : chaque nœud porte un état libre et un score normalisé dans [0, 1], produit par une fonction `generate(parent)` qui génère (racine) ou raffine (enfant).
- Branchement adaptatif AB-MCTS : à chaque pas, l'algorithme choisit d'élargir (nouvel essai) ou d'approfondir (raffiner un nœud). Deux variantes : A, par agrégation de nœuds, et M, par modèle mixte bayésien.
- Plusieurs actions mises en concurrence dans le même arbre : un dictionnaire d'actions, une par LLM, par prompt ou par logique de score.
- Interface ask/tell par lots : les essais sont identifiés par `trial_id`, et l'algorithme reste sans état. L'arbre est retourné à chaque appel, ce qui rend possible le checkpoint et la reprise.
- Budget de génération explicite (nombre de pas × taille de lot), puis extraction du meilleur nœud par `top_k`.
- Le rendu HTML de l'arbre est un vecteur XSS si les états contiennent du contenu non fiable.

## NOKIDO_EXISTING
- [UNKNOWN] `_llm_grand_modele` interroge une liste ordonnée de fournisseurs du hub, après un caviardage DLP fail-closed. Un fournisseur muet ou épuisé passe au suivant, et chaque essai est tracé dans `meta["essais"]` (source: app/forge_watch_agent.py:2042) (code: C1 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED(deterministe) ; nvidia/nemotron-3.5-super-vl-120b-a12b=NOT_SUPPORTED(deterministe))
- [UNKNOWN] `_juge_llm_defaut` est un juge LLM local par défaut ; le cloud n'est utilisé que si `NOKIDO_JUGE_CLOUD=1`, avec caviardage fail-closed (source: app/forge_watch_agent.py:2910) (code: C2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; nvidia/nemotron-3.5-super-vl-120b-a12b=NOT_SUPPORTED)
- [OBSERVED] `_crawl_complet` tente d'abord `/html/` sur arXiv (texte complet), avec repli sur `/abs/` ; utilisable pour ingérer le papier AB-MCTS (source: app/forge_chain_executor.py:68) (code: C3 @f532eab637ee)
- [OBSERVED] `_has` teste la disponibilité d'un module par import, sans lever d'exception ; garde possible pour une dépendance optionnelle (source: tools/ci_local.py:4531) (code: C4 @f532eab637ee)

## EVIDENCE
- [DECLARED] TreeQuest est une bibliothèque de recherche arborescente de réponses avec AB-MCTS, destinée au passage à l'échelle de l'inférence LLM (preuve: E1)
- [DECLARED] La fonction de génération reçoit l'état parent (None pour la racine) et renvoie un couple (état, score), le score devant être normalisé dans [0, 1] (preuve: E4)
- [DECLARED] Plusieurs fonctions de génération adossées à des LLM différents peuvent servir de types d'action distincts dans un même arbre (preuve: E19, E20)
- [DECLARED] `tell` est indépendant de l'ordre et idempotent par `trial_id` ; les algorithmes sont sans état et l'arbre est renvoyé par `init_tree`, `step`, `ask` et `tell` (preuve: E21)
- [DECLARED] Un `batch_size` trop grand rend l'arbre trop large ; la valeur recommandée au départ est `batch_size<=5` (preuve: E11, E12)
- [DECLARED] AB-MCTS-M exige les dépendances optionnelles `treequest[abmcts-m]` et s'appuie sur la modélisation mixte de PyMC (preuve: E24, E25)
## GAPS
- [UNKNOWN] Aucune recherche arborescente adaptative (élargir ou approfondir) sur des candidats LLM (recherche: ABMCTSA; ABMCTSM; adaptive_branching dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; juge2=SUPPORTED(secours))
- [UNKNOWN] Aucune interface ask/tell par lots avec identifiant d'essai idempotent pour paralléliser les générations (recherche: ask_batch; trial_id dans app/,tools/) (7 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @f532eab637ee : 2729 fichier(s), motifs ask_batch; trial_id)
- [UNKNOWN] Aucune conversion du verdict de `_juge_llm_defaut` en score normalisé [0, 1] exploitable par un algorithme de recherche (recherche: score_normalise; juge_vers_score dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; juge2=SUPPORTED(secours))
- [UNKNOWN] Aucune sélection multi-fournisseurs pilotée par le score : `_llm_grand_modele` est un repli ordonné, pas un bandit (recherche: MultiArmedBanditUCB; bandit_fournisseur dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; juge2=SUPPORTED(secours))
- [UNKNOWN] Aucun checkpoint ni reprise d'une recherche de génération interrompue (recherche: init_tree; checkpoint_arbre dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; juge2=SUPPORTED(secours))

## MINIMAL_EXPERIMENT
- Sandbox isolée, hors cœur : `pip install treequest` sans extras (AB-MCTS-A uniquement, sans PyMC), gardée par `_has("treequest")`.
- Pour `generate(parent)` : génération initiale, puis raffinement à partir de la réponse parente et de son score. Les appels passent par un modèle local (local-first) ; le cloud ne sert que via `_llm_grand_modele`, avec DLP.
- Pour le score : verdict de `_juge_llm_defaut` ramené dans [0, 1]. Le juge est figé pendant toute l'expérience.
- Comparaison à budget égal (20 appels générateurs) entre `ABMCTSA` + `top_k` et une base best-of-20 notée par le même juge, sur un lot fixe de tâches déjà évaluées.
- Mesures : score moyen du meilleur candidat, taux de victoire par tâche, durée murale, nombre d'appels juge. Pas de `tq.render` HTML sur du contenu LLM (risque XSS).
- Critère de sortie : gain ≥ 5 points de score moyen sur au moins 2 graines, sinon A_ECARTER.

## NR
- Test « garde dépendance » : TreeQuest absent ⇒ `_has` renvoie False et le chemin best-of-N s'exécute sans erreur.
- Test « score borné » : la conversion du verdict du juge renvoie toujours une valeur dans [0, 1], y compris sur un verdict vide ou illisible (valeur 0.0).
- Test « budget dur » : le nombre d'appels générateurs est ≤ au budget configuré, avec un générateur factice qui compte ses appels.
- Test « DLP fail-closed » : DLP indisponible ⇒ aucun appel cloud depuis `generate`, comme le fait `_llm_grand_modele` aujourd'hui.
- Test « idempotence tell » : rejouer le même `trial_id` n'ajoute aucun nœud (générateur factice, arbre inspecté).

## DECISION
valeur: EXPERIENCE
- Veille wj_b55d9bcd9e (TreeQuest / AB-MCTS, Sakana AI, Apache 2.0) : manque réel côté Nokido, à savoir l'absence de recherche arborescente adaptative sur les candidats LLM. Le gain n'est pas mesuré sur nos tâches, d'où une expérience isolée à budget égal contre best-of-N avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'exploration par arbre (AB-MCTS) combiné aux LLM dans TreeQuest par Sakana ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions matérielles et architecturales requises pour exécuter ce système localement ?
- [PARTIELLE] Quelles sont les limites fondamentales de cette approche en termes de profondeur d'arbre et de complexité combinatoire ? (affirmations: 5)
- [NON_COUVERTE] Quel est le coût en tokens et en temps de calcul par inférence par rapport à une recherche linéaire standard ?
- [NON_COUVERTE] Comment TreeQuest se compare-t-il aux méthodes de recherche arborescente existantes (ex. Q*, Best-First, ToT) ?
- [NON_COUVERTE] Quels sont les cas d'usage pratiques et les applications industrielles validées pour cette architecture ?

> Manifeste : modele claude-opus-5-5 ; code @f532eab637ee ; preuves 6/6 ; code 2/6, hors sujet 2 ; lacunes 1/5 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T17:16:19.207981+00:00

> Couverture de la matiere : COMPLETE -- 9/31 fragments cites, 31/31 montres en entier au modele ; non cites : E2, E3, E5, E6, E7, E8, E9, E10, E13, E14, E15, E16, E17, E18, E22, E23, E26, E27, E28, E29, E30, E31
