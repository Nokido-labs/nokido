## PATTERNS
- Régulation en trois niveaux : la correction locale d'écart (homéostasie), le décalage de la consigne selon le temps ou l'état (rhéostasie) et l'anticipation de la demande (allostasie).
- La consigne défendue n'est pas fixe : elle combine une base, une modulation rythmique ou d'état et une composante anticipatoire.
- L'erreur persistante ou l'activation prolongée s'accumule en charge, sauf si une phase de récupération la résorbe.
- On juge mieux un état par sa trajectoire (récupération, variabilité, phase, couplage) que par une moyenne isolée.
- Une anticipation qui se trompe souvent (faux positifs répétés) produit une surcharge, même quand les ressources suffisent.
- La marge de résistance aux perturbations se calcule comme les ressources disponibles moins le coût cumulé de la charge.

## NOKIDO_EXISTING
- [OBSERVED] `_lire_serie` lit les `fenetre` dernières lignes JSONL de la série physiologique et ignore les lignes illisibles (source: tools/forge_physiology.py:67) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le module de physiologie définit une mesure `_stabilite` (source: tools/forge_physiology.py:86) (code: C2 @eff4ed995d2b)
- [OBSERVED] L'apprenant de régulation définit une cible de référence `_cible_baseline` (source: tools/forge_regulation_learner.py:53) (code: C5 @eff4ed995d2b)
- [OBSERVED] Le proposeur de régulation définit `_distance` et `_etat_episode` (source: tools/forge_regulation_proposer.py:77) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] L'homéostasie y est modélisée comme une correction, à un taux kh, de l'écart à une consigne effective S(t) qui peut varier dans le temps (preuve: E4)
- [DECLARED] La consigne effective s'écrit S(t) = S0 + R(t) + As(t), soit une base, une modulation rhéostatique et une composante allostatique (preuve: E4)
- [DECLARED] Les troubles complexes seraient mieux caractérisés par les trajectoires, la variabilité, la phase et la récupération que par des moyennes isolées (preuve: E1)
- [DECLARED] Le modèle doit être testé en vérifiant si le temps de récupération prédit la dégradation indépendamment des valeurs moyennes (preuve: E6)
- [DECLARED] Mesurer plus souvent peut introduire des fausses alertes, et un indicateur dynamique doit prouver qu'il est reproductible et qu'il apporte une valeur prédictive supplémentaire (preuve: E6)
- [DECLARED] La surcharge de type II n'apparaît que si les réponses anticipatoires sont systématiquement erronées (faux positifs) (preuve: E24 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Pas de mesure du temps de retour dans la bande de base après une perturbation (recherche: temps_recuperation; recovery_time dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Pas de charge cumulée (intégrale de l'écart persistant avec résorption) (recherche: charge_allostatique; allostatic_load dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de suivi du taux de faux positifs des actions de régulation anticipatoires (recherche: anticipatory_false_positive; faux_positifs_anticipation dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de marge ressources moins charge exposée comme signal de décision (recherche: perturbation_resistance_potential; marge_ressources dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Script hors ligne en lecture seule, `tools/exp_allostasis_recuperation.py`, qui réutilise `_lire_serie` sans modifier l'orchestrateur.
- Pour chaque épisode : nombre de ticks avant de revenir dans ±1σ de `_cible_baseline`, et charge = somme des |écart| hors bande avec une décroissance exponentielle pendant la récupération.
- Comparer temps de récupération et charge à la moyenne glissante pour prédire un incident dans la fenêtre suivante (AUC ou précision@k).
- Critère : retenir l'indicateur si son AUC dépasse celle de la moyenne d'au moins 0,05 sur deux fenêtres disjointes. Sinon, abandonner.
- Mesurer en parallèle le taux de fausses alertes de l'indicateur, en réponse au risque de fausses alertes noté en E6.

## NR
- `_lire_serie` et `_stabilite` restent inchangés ; l'expérience ne fait que lire la série.
- Les tests existants de `forge_regulation_learner` et `forge_regulation_proposer` restent verts.
- Aucun chargement de modèle Ollama : `unintended_loads` ne bouge pas pendant l'expérience.
- La CI de référence complète (sans `--impacte`) passe avant toute intégration.

## DECISION
valeur: EXPERIENCE
- Veille wj_a73d172651 : la récupération et la charge cumulée sont absentes du code observé. On mesure d'abord hors ligne, sans rien intégrer avant que le critère soit atteint.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes neurobiologiques précis régissant la transition entre l'homéostasie réactive classique et la régulation allostatique prédictive selon le modèle de Sterling ?
- [PARTIELLE] Quelles conditions physiologiques et environnementales déclenchent l'augmentation de la charge allostatique (allostatic load) au détriment de l'organisme ? (affirmations: 6)
- [NON_COUVERTE] Quelles sont les limites bioénergétiques et informationnelles des systèmes de prédiction allostatique face à un stress chronique imprévisible ?
- [NON_COUVERTE] Quels sont les coûts métaboliques et tissulaires comparés de l'usure allostatique par rapport à un maintien homéostatique traditionnel ?
- [NON_COUVERTE] En quoi la régulation prédictive diffère-t-elle des boucles de rétroaction (feedback) négatives traditionnelles sur le plan de la latence et de l'efficience ?
- [NON_COUVERTE] Quelles applications concrètes ce modèle physiologiques offre-t-il pour l'optimisation des architectures de contrôle IA local-first et la gestion des ressources sous pression ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 4/6, hors sujet 2 ; lacunes 0/4 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T04:19:37.454973+00:00

> Couverture de la matiere : SAMPLED -- 4/24 fragments cites, 24/24 montres en entier au modele ; 181 ecarte(s) par le tri au budget ; non cites : E2, E3, E5, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23
