## PATTERNS
- Une phase de « sommeil lent » simulée isole les zones entre elles : les liens entre zones sont coupés et les liens internes renforcés. Pendant cette phase, des mécanismes d'inhibition et d'adaptation sortent le réseau des attracteurs mémoire.
- Le cycle NREM/REM réduit l'activité et la consommation du réseau sans dégrader sa performance au réveil. Le modèle prévoit un réveil après chaque phase NREM pour réévaluer la performance.
- Un extracteur pré-entraîné sur un domaine abondant (sommeil nocturne) sert de caractéristiques à un détecteur sur un domaine rare et bruité (micro-sommeil au volant).
- Une boucle fermée embarquée suit la phase d'une oscillation en temps réel et déclenche une stimulation calée sur cette phase.
- Les puissances EEG par bande et par stade de sommeil sont reliées, par modèle à effets mixtes, à la variabilité cardiaque (couplage cerveau-cœur).

## NOKIDO_EXISTING
- [OBSERVED] Le déclencheur NREM lit le travail en attente sur un capteur déjà calculé. Il s'abstient (None) si la mesure est impossible ou si le capteur est muet (source: app/forge_nrem_scheduler.py:63) (code: C1 @eff4ed995d2b)
- [OBSERVED] La disponibilité d'un backend d'embedding est prouvée par une seule sonde réelle qui doit rendre un vecteur, et non par un registre de quotas (source: app/forge_nrem_scheduler.py:102) (code: C2 @eff4ed995d2b)
- [OBSERVED] La consolidation nocturne traite un lot borné sous admission de lane. Le modèle est réveillé, puis déchargé. L'issue (OK|MUET|LANE_REFUSEE|ERREUR) et le nombre d'échecs consécutifs sont écrits (source: tools/forge_epistemic_extract_claims.py:805) (code: C3 @eff4ed995d2b)
- [UNKNOWN] Un second avis local plus grand (7B instruct) remplace le 1,5B dégénéré, avec le même contrat (source: tools/forge_epistemic_extract_claims.py:120) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] Un organe de nettoyage glymphatique définit `_vacuum_db` (source: app/forge_glymphatic_gc.py:48) (code: C5 @eff4ed995d2b)
- [OBSERVED] Un organe de nettoyage glymphatique définit `_rotate_logs` (source: app/forge_glymphatic_gc.py:105) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Dans l'état NREM du modèle, les connexions cortico-corticales entre zones sont coupées et les synapses internes à chaque zone sont renforcées (preuve: E19)
- [DECLARED] Après chaque phase NREM, le réseau peut être réveillé pour évaluer sa performance (preuve: E19)
- [DECLARED] Les modifications synaptiques induites par le sommeil réduisent les taux de décharge et l'activité synaptique sans réduire la performance cognitive (preuve: E16)
- [DECLARED] L'approche utilisant le sommeil nocturne améliore le kappa du modèle de base de 36 % (U-time) et de 30 % (DSN) (preuve: E10)
- [DECLARED] La latence d'endormissement a baissé sous stimulation pour un sous-groupe de sujets présentant des symptômes d'insomnie d'endormissement (preuve: E2)
- [DECLARED] Aux stades tardifs du NREM, les puissances delta et bêta ont un fort effet négatif sur la puissance HF-HRV (preuve: E3)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille porte sur la neurophysiologie clinique et un modèle de neurones impulsionnels. Elle n'apporte aucun mécanisme transposable aux organes cités au-delà de ce qu'ils font déjà : décider sur mesure, traiter un lot borné, réveiller puis décharger le modèle, nettoyer la base.

## NR
- Aucun nouveau test NR : aucune modification n'est proposée.
- Les contrats existants restent inchangés. `_backlog` rend None en cas de non-mesure. `consolidation_nuit` écrit toujours son issue et le compteur `echecs_consecutifs`.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. Veille wj_37d4959383 : les sources sont cliniques (EEG, HRV, désaturation), de la détection de micro-sommeil et un modèle de neurones impulsionnels. Le parallèle NREM/REM n'y est qu'une métaphore. Rien d'opérable n'y manque aux organes de consolidation nocturne déjà en place.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/8 couvertes, 0 partielles, 8 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de transfert des traces mnésiques de l'hippocampe vers le néocortex médié par les 'hippocampal replays' durant le sommeil NREM à ondes lentes (SWS) ?
- [NON_COUVERTE] Comment les 'sleep spindles' (fuseaux de sommeil) coordonnent-ils temporellement les ondes lentes et les ondulations ('sharp-wave ripples') pour optimiser la consolidation synaptique ?
- [NON_COUVERTE] Quelles conditions physiologiques et neurochimiques régissent l'efficacité de la clairance glymphatique pendant le sommeil par rapport à l'éveil ?
- [NON_COUVERTE] Quel est le rôle fonctionnel spécifique du sommeil REM succédant au sommeil NREM dans l'intégration et la stabilisation à long terme de la mémoire consolidée ?
- [NON_COUVERTE] Quelles sont les limites actuelles des modèles de consolidation mnésique double (hippocampe-néocortex) face aux données empiriques récentes de 2026 ?
- [NON_COUVERTE] Quels sont les coûts métaboliques et énergétiques pour le système nerveux central associés au maintien prolongé de ces processus de consolidation et de nettoyage nocturne ?
- [NON_COUVERTE] Comment les dynamiques comparatives entre les phases NREM et REM s'articulent-elles quantitativement pour maximiser le ratio consolidation/oubli sélectif ?
- [NON_COUVERTE] Quelles sont les applications pratiques directes de ces mécanismes pour l'optimisation des algorithmes de réactivation mnésique ciblée (TMR) en IA et neuro-ingénierie ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 5/6, hors sujet 0 ; lacunes 0/1 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-07T04:18:52.604717+00:00

> Couverture de la matiere : SAMPLED -- 5/27 fragments cites, 27/27 montres en entier au modele ; 59 ecarte(s) par le tri au budget ; non cites : E1, E4, E5, E6, E7, E8, E9, E11, E12, E13, E14, E15, E17, E18, E20, E21, E22, E23, E24, E25, E26, E27
