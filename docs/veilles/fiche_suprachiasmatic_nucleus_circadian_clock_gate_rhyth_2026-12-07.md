## PATTERNS
- Horloge maîtresse unique (le noyau suprachiasmatique, ou SCN) qui coordonne des horloges périphériques capables de tourner seules.
- Le réseau est découpé en sous-populations spécialisées : entrée et synchronisation d'un côté, maintien du rythme et sortie de l'autre.
- Après un décalage, toutes les couches ne se recalent pas à la même vitesse : le cœur ventral est plus rapide que la coque dorsale, et la périphérie plus lente que le SCN.
- La remise à l'heure dépend de la phase : selon le moment du stimulus, l'horloge avance ou retarde, avec une amplitude différente.
- Un signal autre que la lumière (l'heure des repas) peut découpler les horloges périphériques de l'horloge maîtresse.
- Dans un tissu, les programmes géniques sont regroupés par fenêtres de phase, chacune avec sa propre fonction.

## NOKIDO_EXISTING
- [OBSERVED] Nokido modélise déjà un cycle circadien en phases nommées AURORE, JOUR, CREPUSCULE, NREM1, NREM3 et REM (source: app/forge_circadian.py:64) (code: C1 @7afd49c0ab06)
- [OBSERVED] Chaque phase déclenche une action liée à un service ou à un handler, à un organe et à une raison physiologique (source: app/forge_circadian.py:88) (code: C2 @7afd49c0ab06)

## EVIDENCE
- [DECLARED] Le SCN est le régulateur central de la hiérarchie circadienne chez les mammifères (preuve: E3)
- [DECLARED] Les neurones VIP et GRP donnent un accès privilégié à l'entrée rétinienne et à la synchronisation du réseau, et les neurones AVP soutiennent le rythme intrinsèque et la sortie du SCN (preuve: E2)
- [DECLARED] Après un décalage horaire, l'activité du SCN ventral se recale plus vite que celle de la coque dorsale, et les horloges périphériques se recalent plus lentement que le SCN (preuve: E14)
- [DECLARED] Après un choc sérique, des explants de ganglions de la racine dorsale (DRG) se remettent à l'heure selon la phase, avec des avances jusqu'à environ 6 h et des retards jusqu'à environ 10 h (preuve: E85)
- [DECLARED] Chez la souris, une alimentation restreinte découple les horloges périphériques du SCN (preuve: E131, E133)
- [DECLARED] Dans les DRG, les gènes rythmiques se répartissent en tranches de phase de 3 h aux fonctions biologiques distinctes (preuve: E91)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_e6b700c361 est de la neurobiologie et de la chronobiologie clinique, sans mécanisme logiciel transférable. Nokido a déjà un ordonnanceur de phases circadiennes, et ces sources ne montrent aucun défaut qui le concerne.

## NR
- Aucun test de non-régression à créer : aucune modification n'est retenue.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : les sources décrivent la physiologie du SCN, des DRG, du tryptophane et de l'alimentation à horaires restreints (eTRE). Tout transfert vers Nokido resterait une analogie sans preuve de manque.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme moléculaire exact par lequel le noyau suprachiasmatic (SCN) agit comme une porte ('gate') circadienne pour rythmer l'expression génique périphérique ?
- [PARTIELLE] Quelles sont les conditions physiologiques et environnementales requises pour maintenir le couplage entre l'oscillateur central du SCN et les horloges secondaires ? (affirmations: 5)
- [PARTIELLE] Quelles sont les limites temporelles et spatiales de cette régulation circadienne face à des perturbations chronobiologiques aiguës ? (affirmations: 3)
- [NON_COUVERTE] Quel est le coût métabolique et énergétique pour les cellules cibles lors du franchissement ou du blocage de cette porte circadienne ?
- [PARTIELLE] Comment les oscillations du SCN se comparent-elles aux rythmes autonomes observés dans les tissus périphériques isolés in vitro ? (affirmations: 4)
- [NON_COUVERTE] Quelles applications thérapeutiques en chronopharmacologie découlent de la modulation ciblée de la porte circadienne du SCN ?

> Manifeste : modele claude-opus-5-5 ; code @7afd49c0ab06 ; preuves 6/6 ; code 2/2, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T00:55:36.832539+00:00

> Couverture de la matiere : PARTIAL -- 7/120 fragments cites, 42/120 montres en entier au modele ; 88 ecarte(s) par le tri au budget ; non cites : E1, E4, E5, E6, E7, E8, E9, E11, E15, E23, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E42, E43, E44, E45, E46, E58, E59, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73 ; tronques : E73 ; NON montres au modele : E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85, E86, E87, E88, E89, E90, E91, E92, E93, E94, E95, E96, E97, E98, E99, E100, E101, E102, E103, E104, E105, E106, E107, E108, E109, E111, E115, E118, E119
