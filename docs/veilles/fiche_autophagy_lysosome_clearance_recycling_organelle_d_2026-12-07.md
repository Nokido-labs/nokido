## PATTERNS
- Les revues externes insistent sur la distinction entre marqueurs statiques d'accumulation et mesure de flux réel de dégradation : compter les intermédiaires ne prouve pas la clairance.
- Un même compartiment dégradatif sert plusieurs fonctions couplées (dégradation, détection de ressources, tri, terminaison de signal), ce qui interdit de traiter sa défaillance comme un mécanisme unique.
- La conséquence d'une perturbation dépend du contexte (stade, type cellulaire, cargo, compartiment) : les phénotypes rapportés sont hétérogènes, parfois opposés.
- Stimuler l'initiation sans restaurer l'étape de fusion/clairance aggrave l'accumulation en aval plutôt qu'elle ne la résout.
- Les inhibiteurs à large spectre (chloroquine et dérivés) ne constituent pas une preuve sélective de dépendance à une voie donnée.
- Les biomarqueurs dynamiques validés manquent encore en situation humaine réelle, malgré une biologie expérimentale abondante.

## NOKIDO_EXISTING
- [OBSERVED] `RenalClearance` purge les artefacts obsolètes et nomme les fichiers qui résistent plutôt que de surestimer la propreté (source: app/forge_renal_clearance.py:133) (code: C5 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Les marqueurs statiques d'autophagie ne peuvent pas définir le flux fonctionnel (preuve: E2)
- [DECLARED] Une augmentation de LC3-II à un instant unique ne démontre ni dégradation accrue ni flux (preuve: E129)
- [DECLARED] Le recrutement de LC3 ou l'accumulation d'autophagosomes ne démontre pas une dégradation lysosomale achevée (preuve: E86, E87)
- [DECLARED] Une hausse d'autophagosomes peut refléter soit une initiation adaptative précoce soit une clairance aval défaillante (preuve: E149)
- [DECLARED] Stimuler l'autophagie précoce sans améliorer la fusion autophagosome-lysosome augmente l'accumulation d'autophagosomes (preuve: E111 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les dérivés de la chloroquine ont des actions endolysosomales larges et ne conviennent pas comme preuve sélective de dépendance autophagique (preuve: E155)
## GAPS
- [UNKNOWN] Aucune mesure de flux de clairance (entrées purgées / entrées admises sur deux instants) ne distingue une file qui se vide d'une file qui s'accumule (recherche: `purge_obsolete_bak; RenalClearance` dans app/,tools/) (8 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs purge_obsolete_bak; RenalClearance)
- [UNKNOWN] Aucun contrôle d'inhibition pour attribuer un gain à la clairance plutôt qu'à une baisse d'admission (recherche: `_args_selection_impacte; _has` dans app/,tools/) -- recherche tronquee (547 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs _args_selection_impacte; _has)
- [UNKNOWN] Aucune distinction entre file en accumulation adaptative et file bloquée dans le journal de clairance (recherche: `_conn; _Resultats` dans app/,tools/) -- recherche tronquee (1056 occurrences > 40 dans app/,tools/ @eff4ed995d2b : 2729 fichier(s), motifs _conn; _Resultats)

## MINIMAL_EXPERIMENT
- Instrumenter `RenalClearance` pour émettre, à chaque passage, le couple (candidats détectés, candidats effectivement purgés, échecs nommés) horodaté dans la base ouverte par `_conn`.
- Calculer sur deux passages consécutifs un ratio de clairance = purgés / détectés ; un stock croissant à ratio faible signale un blocage aval, un stock croissant à ratio élevé signale une admission accrue.
- Critère de succès : sur 3 passages, le journal permet de trancher entre les deux causes sans relecture manuelle du disque.
- Coût : une table d'historique et un compteur de détections ; aucun changement du comportement de purge.

## NR
- Un ratio de clairance mesuré sur un seul passage ne distingue rien : la mesure exige deux instants, sinon elle est un marqueur statique.
- Nommer les échecs est déjà acquis (`forge_renal_clearance.py:133`) ; ce qui manque est le dénominateur, pas la liste.
- Ne pas importer la taxonomie biologique (mitophagie, TFEB, cathepsines) : seul le principe flux-contre-stock est transposable.
- La veille wj_9c874bc57d n'apporte aucune preuve sur du code ; toute affirmation sur Nokido reste OBSERVED et sourcée fichier:ligne.

## DECISION
valeur: EXPERIENCE

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 6 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels sont les mécanismes moléculaires précis régissant la reconnaissance et l'engloutissement des organites endommagés par l'autophagosome ?
- [NON_COUVERTE] Quelles conditions physiologiques et métaboliques déclenchent la fusion spécifique entre l'autophagosome et le lysosome ?
- [NON_COUVERTE] Quelles sont les limites cinétiques et structurales de la capacité de dégradation lysosomale en cas de surcharge organellaire ?
- [NON_COUVERTE] Quels sont les coûts énergétiques (ATP, gradients ioniques) associés au cycle complet de clairance et de recyclage des organites ?
- [NON_COUVERTE] Comment l'efficacité de la clairance autophagique-lysosomale se compare-t-elle entre la macro-autophagie, la micro-autophagie et la chaperone-mediated autophagy pour un même type d'organite ?
- [NON_COUVERTE] Quelles applications thérapeutiques découlent de la modulation pharmacologique de cette voie dans le cadre des pathologies neurodégénératives et du vieillissement cellulaire ?

> Manifeste : modele claude-opus-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 1/6, hors sujet 5 ; lacunes 1/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:12:37.378226+00:00

> Couverture de la matiere : PARTIAL -- 7/161 fragments cites, 34/161 montres en entier au modele ; 100 ecarte(s) par le tri au budget ; non cites : E1, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41 ; tronques : E35 ; NON montres au modele : E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75
