## PATTERNS
- Une homéostasie anatomique décrite comme une intelligence collective, avec des états-buts que l'on peut reprogrammer.
- Le couplage par jonctions communicantes étend un but local à l'échelle d'un tissu. Le découplage casse cette coordination.
- L'agence est vue comme un continuum, mesuré par le niveau d'intervention nécessaire pour modifier un système (axe de persuadabilité).
- L'intelligence est présentée comme la capacité à atteindre un but par des moyens variables, en évitant les maxima locaux grâce à la mémoire et à la prédiction.
- Des mémoires de motif non génétiques sont modifiables sur place, sans toucher au génome.

## NOKIDO_EXISTING
- [UNKNOWN] Routage des sous-tâches vers un agent cible après contrôle du Videur (source: app/forge_swarm_router.py:16) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [OBSERVED] Diversification des angles d'un essaim selon le mode et le fanout : minimal, cause_racine, contrat, adversaire, regression (source: app/forge_swarm_router.py:192) (code: C2 @eff4ed995d2b)
- [OBSERVED] Mesure du gain collectif d'un essaim (source: tools/forge_collective_gain.py:84) (code: C3 @eff4ed995d2b)
- [UNKNOWN] Vérificateur HumanEval utilisé pour la mesure du gain collectif (source: tools/forge_collective_gain.py:58) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Considérer l'homéostasie anatomique comme une intelligence collective permet de prédire et de reprogrammer le nombre de têtes chez la planaire (preuve: E1, E2 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les jonctions communicantes permettent une intégration spatiale et rehaussent le calcul distribué dans les réseaux cellulaires (preuve: E5)
- [DECLARED] L'axe de persuadabilité décrit un continuum d'agence, des horloges mécaniques, qu'il faut recâbler, aux humains, sensibles aux arguments (preuve: E39)
- [DECLARED] L'intelligence est à peu près proportionnelle à la capacité de mobiliser mémoire et prédiction pour éviter les maxima locaux (preuve: E53)
- [DECLARED] Le cadre TAME définit un Soi par la poursuite de buts, des mémoires associatives propres et un rôle de lieu d'attribution du crédit à une échelle supérieure à celle de ses composants (preuve: E48)
- [DECLARED] Chez la planaire, les mémoires de motif bioélectriques peuvent être modifiées sur place par des drogues ciblant les canaux ioniques ou par ARNi, ce qui produit des formes stables à deux têtes à partir de génomes sauvages (preuve: E59, E60, E61)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_4963da7a18 porte sur la biologie bioélectrique et la philosophie de la cognition, sans mécanisme logiciel transposable à Nokido.
- Les analogies possibles (couplage d'agents, diversité des angles) sont déjà couvertes par `_angles_pour` et `mesurer`, sans hypothèse testable nouvelle.

## NR
- Aucun test de non-régression : aucune modification du code n'est proposée.
- Les modules `forge_swarm_router` et `forge_collective_gain` restent inchangés.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : la veille wj_4963da7a18 (Levin, TAME, doi 10.3389/fnsys.2022.768201) n'apporte aucun mécanisme actionnable à Nokido. Les motifs d'intelligence collective restent métaphoriques face à l'essaim existant.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact par lequel les gradients bioélectriques supra-cellulaires codent et modifient la morphogenèse cible chez les métazoaires selon le cadre TAME de Michael Levin ? (affirmations: 1)
- [PARTIELLE] Quelles sont les conditions biochimiques et biophysiques requises pour initier et maintenir la réécriture de la morphologie à l'aide des outils de manipulation des canaux ioniques ? (affirmations: 2, 6)
- [NON_COUVERTE] Quelles sont les limites actuelles de la prédictivité computationnelle des états morphogénétiques cibles par rapport aux attracteurs dynamiques complexes ?
- [NON_COUVERTE] Quels sont les coûts énergétiques, computationnels et métaboliques associés au maintien d'une morphologie cible induite par perturbation bioélectrique ?
- [PARTIELLE] En quoi l'approche morphocinetique et l'intelligence collective tissulaire de Levin se comparent-elles aux paradigmes réductionnistes de l'édition génomique directe (CRISPR) ? (affirmations: 1)
- [NON_COUVERTE] Quelles applications thérapeutiques concrètes et validées en médecine régénérative découlent de cette modélisation de la morphogenèse à horizon 2026 ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 2/5, hors sujet 1 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:49:22.912793+00:00

> Couverture de la matiere : PARTIAL -- 9/98 fragments cites, 16/98 montres en entier au modele ; 137 ecarte(s) par le tri au budget ; non cites : E3, E6, E7, E8, E12, E23, E24, E25, E28, E31, E32, E33, E34, E35, E36, E37, E38, E40, E41, E42, E43, E55, E56, E57, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77 ; tronques : E35 ; NON montres au modele : E36, E37, E38, E39, E40, E41, E42, E43, E48, E53, E55, E56, E57, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76, E77, E78, E79, E80, E81, E82, E83, E84, E85
