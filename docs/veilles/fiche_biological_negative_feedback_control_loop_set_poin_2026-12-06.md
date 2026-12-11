## PATTERNS
- Le signe d'une boucle de rétroaction est le produit des signes de ses arcs. Une boucle négative compte un nombre impair d'inhibitions et stabilise ; une boucle positive produit de la multistationnarité ou de la mémoire.
- La stabilité autour d'un point stationnaire dépend seulement des interactions qui appartiennent à une boucle, et seul le poids global de la boucle compte.
- La rétroaction négative cède du gain contre de la robustesse : le système reste correct malgré la variabilité de ses composants et de ses conditions de fonctionnement.
- La rétroaction intégrale cumule l'écart à une consigne et obtient une adaptation parfaite, indépendante des perturbations. La variante antithétique y parvient en connaissant mal les paramètres du système.
- Un contrôleur qui agit dans un seul sens ne peut pas stabiliser un système instable en boucle ouverte. La boucle ouverte doit déjà être stable.
- Pour la veille wj_1fc6100847, la transposition à Nokido serait un garde homéostatique à consigne explicite avec un intégrateur d'erreur persistant. La fiche ne tranche pas ici si cette transposition vaut le coût.

## NOKIDO_EXISTING
- [OBSERVED] L'état du watchdog d'homéostasie est relu depuis un fichier JSON. S'il est illisible, il repart d'un état vide (source: app/forge_homeostasis_orchestrator.py:96) (code: C1 @eff4ed995d2b)
- [OBSERVED] La persistance de l'état du watchdog est le mécanisme qui ferme la boucle. Si l'écriture échoue, l'échec est annoncé : les gardes retombent à zéro à chaque redémarrage et le watchdog redevient une boucle ouverte (source: app/forge_homeostasis_orchestrator.py:103) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Une boucle est négative si elle compte un nombre impair d'interactions négatives, et positive sinon (preuve: E1)
- [DECLARED] La stabilité d'un point stationnaire dépend seulement des interactions qui appartiennent à une boucle, et seul le poids de la boucle compte (preuve: E3)
- [DECLARED] La rétroaction négative diminue le gain mais rend le système robuste aux changements de ses conditions de fonctionnement et de ses paramètres internes (preuve: E4)
- [DECLARED] La rétroaction intégrale produit une adaptation et une homéostasie robustes, c'est-à-dire indépendantes des perturbations, sur la variable contrôlée (preuve: E11)
- [DECLARED] Le motif de rétroaction intégrale antithétique amène l'espèce régulée à une consigne et atteint une adaptation parfaite robuste en connaissant peu les vitesses de réaction (preuve: E13)
- [DECLARED] Le contrôleur ne peut agir que positivement sur le réseau en boucle ouverte et ne peut donc pas stabiliser un système instable (preuve: E19)
## GAPS
- [UNKNOWN] Le watchdog d'homéostasie n'a pas d'intégrateur d'erreur par rapport à une consigne, persisté dans son état (recherche: integral_error; erreur_cumulee; set_point dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] Aucun borneur anti-saturation (anti-windup) de l'intégrateur n'a été trouvé pour les gardes du watchdog (recherche: anti_windup; clamp_integral dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Script jetable dans la sandbox, sans toucher au code vivant : rejouer une série synthétique de perturbations sur une variable surveillée par le watchdog.
- Comparer deux variantes : le garde à seuil actuel (proportionnel ou sans mémoire) et un garde intégral dont l'erreur cumulée est persistée comme `_watchdog_etat_ecrire` le fait déjà.
- Simuler des redémarrages en cours de série. L'intégrateur doit survivre à la relecture par `_watchdog_etat_lire`.
- Métriques : écart résiduel à la consigne après stabilisation, nombre d'oscillations et dépassement maximal.
- Critère de succès : l'écart résiduel est plus faible qu'avec la variante à seuil, sans oscillation ajoutée.

## NR
- L'état de l'intégrateur survit à un cycle écriture/redémarrage/lecture du fichier d'état du watchdog.
- Un état illisible repart d'un état vide sans exception, comme aujourd'hui.
- L'intégrateur reste borné sous une perturbation constante prolongée (anti-windup).
- Si l'écriture échoue, l'affaiblissement des gardes est toujours annoncé dans la sortie.

## DECISION
valeur: EXPERIENCE

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme moléculaire exact par lequel la rétroaction négative biologique ajuste la variable régulée par rapport au point de consigne (set point) ?
- [NON_COUVERTE] Quelles sont les conditions cinétiques et thermodynamiques requises pour qu'une boucle de rétroaction intègre l'erreur de manière parfaite (integral feedback) ?
- [PARTIELLE] Quelles sont les limites théoriques et physiques (bruit stochastique, délais de retard) de la robustesse homéostatique conférée par ce système ? (affirmations: 3)
- [NON_COUVERTE] Quel est le coût métabolique et énergétique associé au maintien de cette boucle de contrôle par rapport aux stratégies de régulation en boucle ouverte ?
- [NON_COUVERTE] En quoi l'architecture de ce réseau de régulation biologique se compare-t-elle aux contrôleurs intégraux proportionnels (PID) utilisés en ingénierie des systèmes ?
- [NON_COUVERTE] Comment cette modélisation mathématique du contrôle par rétroaction peut-elle être appliquée en biologie synthétique pour concevoir des circuits génétiques stables ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/3, hors sujet 1 ; lacunes 0/2 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T04:20:59.357501+00:00

> Couverture de la matiere : SAMPLED -- 6/26 fragments cites, 26/26 montres en entier au modele ; 97 ecarte(s) par le tri au budget ; non cites : E2, E5, E6, E7, E8, E9, E10, E12, E14, E15, E16, E17, E18, E20, E21, E22, E23, E24, E25, E26
