## PATTERNS
- Une boucle saturée munie d'un anti-windup à gain élevé approche un système dynamique projeté. Elle converge alors vers l'optimum contraint sans connaître l'ensemble admissible.
- Pour vérifier la stabilité d'un contrôleur à réseau de neurones, on encadre ses non-linéarités par des bornes de secteur et on applique des tests Metzler/Hurwitz aux systèmes positifs.
- Un contrôleur peut être synthétisé à partir d'échantillons entrée-sortie : les contraintes non convexes sont relâchées en SDP résolus de façon itérative.
- Des fonctions barrières de contrôle (CBF) sont construites par linéarisation partielle pour garantir des contraintes de sûreté.
- La robustesse aux retards d'entrée repose sur un prédicteur, l'ISS et des arguments de petit gain.

## NOKIDO_EXISTING
- [OBSERVED] Le pré-contrôle CI prend un bail de priorité au hub sous l'identité CI_REFERENCE, classe « court », avec un TTL borné (source: tools/ci_local.py:5368) (code: C1 @eff4ed995d2b)
- [OBSERVED] Si la régulation est injoignable, le bail ne lève pas d'exception : il renvoie un contexte neutre portant REGULATION_INDISPONIBLE et le pré-contrôle continue (source: tools/ci_local.py:5368) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Le basetemp du pré-contrôle est rembourré jusqu'à la longueur de chemin de référence quand l'infra est touchée (source: tools/ci_local.py:5323) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] Les contrôles de promotion de la veille sont portés par une fonction dédiée (source: app/forge_watch_agent.py:616) (code: C3 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Un contrôleur intégral saturé augmenté d'un anti-windup donne un système dynamique projeté perturbé, robustement et pratiquement stable quand le gain anti-windup tend vers l'infini (preuve: E1 -- PARTIALLY_SUPPORTED)
- [DECLARED] Une implémentation en boucle qui exploite la saturation n'a besoin de connaître ni l'ensemble U ni la perturbation stationnaire w ; seule l'information de modèle H est requise (preuve: E15, E16)
- [DECLARED] Pour un système de Lur'e avec B, C ≥ 0 et des bornes de secteur adaptées, la stabilité exponentielle globale est acquise si A + BΣ1C est Metzler et A + BΣ2C est Hurwitz (preuve: E39)
- [DECLARED] La vérification par bornes de secteur s'exécute en moyenne en 2.5e-5 s pour un réseau 10/10/1 (preuve: E42, E43)
- [DECLARED] Le problème de synthèse non convexe est relâché en trois programmes semi-définis résolus itérativement (preuve: E54, E58)
- [DECLARED] Les CBF d'ordre élevé exigent un degré relatif uniforme sur l'ensemble sûr, ce qui peut être restrictif pour des contraintes simples (preuve: E65)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucun. Le corpus traite de théorie du contrôle continu (EDP, LTI, réseaux de neurones contrôleurs). Le code Nokido montré ne contient aucune boucle de régulation intégrale qui pourrait recevoir un anti-windup.

## NR
- Aucune non-régression à ajouter : la fiche ne propose aucune modification de code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_9eba1f808f (anti-windup et systèmes projetés, bornes de secteur pour contrôleurs neuronaux, CBF, stabilisation ISS avec retard) n'apporte aucun mécanisme directement transposable au bail de régulation ni aux contrôles de promotion existants.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme de régulation en cascade appliqué aux systèmes informatiques selon Janert ?
- [PARTIELLE] Quelles sont les conditions d'apparition de la saturation (windup) dans les boucles de rétroaction et comment l'anti-windup y remédie-t-il ? (affirmations: 1, 2)
- [NON_COUVERTE] Quel est l'impact de l'hystérésis sur la stabilité et la réduction du bruit dans le contrôle par rétroaction en 2026 ?
- [NON_COUVERTE] Quelles sont les limites opérationnelles de l'utilisation des boucles de contrôle PID dans les architectures logicielles distribuées ?
- [NON_COUVERTE] Quels sont les coûts en termes de latence et de surcharge CPU induits par l'implémentation d'un système de contrôle par rétroaction multi-étage ?
- [NON_COUVERTE] Comment les stratégies de contrôle de Janert se comparent-elles aux approches réactives basées sur des seuils statiques ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 3/4, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:48:35.079219+00:00

> Couverture de la matiere : PARTIAL -- 9/88 fragments cites, 33/88 montres en entier au modele ; non cites : E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E40, E41, E44, E45, E46 ; tronques : E34 ; NON montres au modele : E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74
