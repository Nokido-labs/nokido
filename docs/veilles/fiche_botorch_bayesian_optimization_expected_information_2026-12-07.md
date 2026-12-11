## PATTERNS
- Boucle d'optimisation bayésienne en trois étapes : ajuster un modèle probabiliste (GP) sur les évaluations déjà faites, construire une fonction d'acquisition (LogEI), puis l'optimiser pour choisir le prochain point à évaluer.
- Primitives séparées et interchangeables (modèle, acquisition, optimiseur), qu'on assemble entre elles.
- Fonctions d'acquisition Monte Carlo par reparamétrisation, sans hypothèse restrictive sur le modèle.
- Séparation en couches : bibliothèque bas niveau pour les chercheurs (BoTorch), plateforme haut niveau pour les utilisateurs finaux (Ax).
- Dépendances lourdes (PyTorch, gpytorch, linear_operator, pyro-ppl) avec un plancher Python >= 3.11, qui vont mieux dans une dépendance optionnelle.

## NOKIDO_EXISTING
- [OBSERVED] Une sonde teste si un module optionnel est présent et renvoie False en cas d'échec d'import (source: tools/ci_local.py:4531) (code: C1 @eff4ed995d2b)
- [OBSERVED] Un moteur optionnel (testmon) est activé seulement s'il est présent, sinon un repli heuristique prend le relais (source: tools/ci_local.py:4539) (code: C2 @eff4ed995d2b)
- [OBSERVED] Le gain du collectif est mesuré sans appel supplémentaire, avec deux baselines, oracle et moyen (source: app/forge_swarm_router.py:239) (code: C3 @eff4ed995d2b)
- [OBSERVED] Le routage des sous-tâches de l'essaim passe par une fonction dédiée (source: app/forge_swarm_router.py:16) (code: C4 @eff4ed995d2b)
- [OBSERVED] Un vérificateur déterministe HumanEval (extraction, compilation, tests) rend réussi ou non (source: tools/forge_collective_gain.py:58) (code: C5 @eff4ed995d2b)
- [OBSERVED] Un point d'entrée mesure le gain collectif sur un banc (source: tools/forge_collective_gain.py:84) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] BoTorch est une bibliothèque d'optimisation bayésienne construite sur PyTorch, encore en bêta (preuve: E1)
- [DECLARED] BoTorch fournit une interface modulaire pour composer modèles probabilistes, fonctions d'acquisition et optimiseurs (preuve: E1)
- [DECLARED] Les fonctions d'acquisition Monte Carlo passent par l'astuce de reparamétrisation (preuve: E1)
- [DECLARED] L'installation exige Python >= 3.11, PyTorch >= 2.0.1, gpytorch >= 1.14, linear_operator >= 0.6, pyro-ppl >= 1.8.4, scipy et multiple-dispatch (preuve: E3)
- [DECLARED] La boucle de base enchaîne un SingleTaskGP ajusté par fit_gpytorch_mll, LogExpectedImprovement, puis optimize_acqf sur des bornes (preuve: E9)
- [DECLARED] BoTorch est sous licence MIT (preuve: E12)
## GAPS
- [UNKNOWN] Pas d'optimiseur bayésien pour choisir les paramètres de fanout ou de routage de l'essaim (recherche: optimize_acqf; SingleTaskGP; LogExpectedImprovement dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de boucle propose → évalue → réajuste branchée sur le gain collectif mesuré (recherche: fit_gpytorch_mll; botorch dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Cible : 2 paramètres de l'essaim, par exemple le nombre de tentatives du fanout et un seuil de routage, bornés et normalisés dans [0,1]².
- Objectif : `gain_vs_moyen` renvoyé par `gain_collectif`, sur le banc HumanEval de `tools/forge_collective_gain.py` avec son vérificateur déterministe ; une tâche non mesurée ne fournit pas de point.
- Comparaison : 10 évaluations proposées par LogEI (SingleTaskGP, `q=1`) contre 10 évaluations tirées au hasard, à budget d'appels LLM identique.
- Dépendance optionnelle : `_has("botorch")` ; si le module manque, on se rabat sur le tirage aléatoire, comme `_args_selection_impacte` le fait pour testmon.
- Critère de succès : le meilleur `gain_vs_moyen` après 10 évaluations est strictement plus haut avec LogEI, sur 3 graines.

## NR
- Sans botorch installé, la CI de référence passe sans changement ; l'import reste confiné derrière `_has`.
- `gain_collectif` ne change pas de signature, et son résultat reste identique à tentatives égales.
- Aucun appel LLM supplémentaire n'est fait hors du budget prévu de l'expérience.
- Test NR : quand `_has("botorch")` vaut False, le proposeur renvoie un point tiré au hasard dans les bornes.

## DECISION
valeur: EXPERIENCE
- Source : wj_17345f1b27 (https://github.com/pytorch/botorch).
- La boucle GP + LogEI est un bon candidat pour régler des paramètres de l'essaim dont chaque évaluation coûte cher, et Nokido dispose déjà d'un objectif déterministe (`gain_collectif`).
- On n'intègre rien en dur : les dépendances sont lourdes et la bibliothèque est en bêta, d'où une dépendance optionnelle et un test isolé.
- Les deux lacunes de GAPS restent UNKNOWN : je n'ai pas pu lancer les recherches dans le code. La recherche locale a expiré et l'outil `chercher_code` m'a été refusé.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme mathématique exact de calcul du gain d'information attendu (EIG) dans BoTorch pour l'optimisation bayésienne ?
- [NON_COUVERTE] Quelles sont les conditions d'application et les hypothèses requises sur le modèle de substitution (surrogate model) pour garantir la convergence de l'EIG ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de l'évaluation de l'EIG en grande dimension (>20 variables) ?
- [NON_COUVERTE] Quel est le coût calculatoire (complexité en temps et mémoire) de l'EIG par rapport à l'amélioration escomptée (EI) standard dans BoTorch ?
- [NON_COUVERTE] Comment l'EIG se compare-t-il aux autres fonctions d'acquisition (UCB, PES, Entropy Search) en termes d'efficacité d'échantillonnage ?
- [NON_COUVERTE] Quelles sont les applications industrielles ou de recherche clés où l'utilisation de l'EIG surpasse les méthodes classiques d'optimisation bayésienne ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 6/6, hors sujet 0 ; lacunes 0/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:08:19.935848+00:00

> Couverture de la matiere : COMPLETE -- 4/12 fragments cites, 12/12 montres en entier au modele ; non cites : E2, E4, E5, E6, E7, E8, E10, E11
