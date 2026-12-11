## PATTERNS
- Le raffinement pas à pas dérive un programme impératif ou logique à partir d'une spécification formelle (ZRC : notation Z, préconditions les plus faibles).
- La « conception de contrats » de la veille relève de la théorie économique (principal-agent, aléa moral). Ce sens n'a aucun rapport avec les contrats logiciels de Meyer (design by contract) : seul le mot est commun.
- Les résultats de complexité classent les familles de contrats : contrats explicites NP-difficiles ou APX-difficiles, contrats linéaires traitables par FPTAS, contrats ambigus calculables en temps polynomial.
- L'approximation passe par une grille de paramètres de pas 1/ε et par des oracles de meilleure réponse approchée.
- Les preuves sont formalisées en Lean 4, y compris les bornes sur le nombre d'opérations et d'appels d'oracle.

## NOKIDO_EXISTING
- [OBSERVED] Une étape de contrat de harnais existe sous la forme d'une classe dédiée (source: app/forge_harness_contract.py:53) (code: C1 @eff4ed995d2b)
- [OBSERVED] Le verdict d'observation est à trois valeurs : True, False ou None quand l'observation ne tranche pas, et None n'est jamais lu comme False (source: app/forge_harness_contract.py:78) (code: C2 @eff4ed995d2b)
- [OBSERVED] Le patch du contrat réseau vérifie une précondition (ancre unique), puis une postcondition (AST valide après patch), propose un dry-run et remplace le fichier de façon atomique (source: tools/forge_patch_run_network_contract.py:79) (code: C3 @eff4ed995d2b)
- [OBSERVED] Des structures de tour et de résultat de raffinement existent dans l'organe d'auto-raffinement (source: app/forge_self_refinement.py:36) (code: C4 @eff4ed995d2b)
- [OBSERVED] Le résultat d'un raffinement est typé à part (source: app/forge_self_refinement.py:48) (code: C5 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Les calculs de raffinement existants offrent un cadre pour développer pas à pas des programmes impératifs à partir de spécifications (preuve: E1)
- [DECLARED] ZRC est un calcul de raffinement formalisé, fondé sur les travaux de Morgan, qui intègre la notation Z et les préconditions les plus faibles (preuve: E2)
- [DECLARED] La conception conjointe de l'information et des contrats traite à la fois l'asymétrie d'information et l'aléa moral dans un modèle principal-agent (preuve: E3)
- [DECLARED] Calculer le mécanisme optimal avec des menus explicites de contrats ou des contrats uniques est APX-difficile (preuve: E3)
- [DECLARED] Les contrats linéaires, uniques ou en menus, admettent un FPTAS (preuve: E26)
- [DECLARED] Tous les résultats mathématiques, y compris les bornes sur les opérations et les appels d'oracle, ont été formalisés en Lean 4 (preuve: E59)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience. Les résultats portent sur la théorie économique des contrats et sur le raffinement formel en Z, sans mécanisme transposable aux contrats du harnais ni à l'auto-raffinement de Nokido.

## NR
- Aucun code modifié, donc aucun test de non-régression à ajouter.
- Les invariants déjà présents restent inchangés : verdict à trois valeurs de `_observation_ok`, refus en cas d'ancre non unique et en cas d'AST invalide dans `main`.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA pour la veille wj_06130cf32e. Le corpus mélange le raffinement formel (ZRC) et la conception économique de contrats (principal-agent), qui n'a de commun avec le design by contract de Meyer que le mot « contrat ». Nokido couvre déjà les pré- et postconditions des patchs et le verdict d'observation non binaire.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 1 partielles, 6 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes formels de raffinement de programmes selon Morgan et Back appliqués au calcul de raffinement ? (affirmations: 1, 2)
- [NON_COUVERTE] Comment le Design by Contract de Meyer s'articule-t-il mathématiquement avec le calcul de raffinement des spécifications ?
- [NON_COUVERTE] Quelles sont les conditions nécessaires et suffisantes pour garantir la préservation de la postcondition lors d'une étape de raffinement ?
- [NON_COUVERTE] Quelles sont les limites pratiques et algorithmiques de l'inférence automatique de raffinement sur des programmes complexes ?
- [NON_COUVERTE] Quels sont les coûts computationnels et en charge cognitive liés à l'application rigoureuse du calcul de raffinement en développement industriel ?
- [NON_COUVERTE] En quoi l'approche par raffinement se compare-t-elle aux méthodes de vérification déductive traditionnelles (ex: Why3, Dafny) ?
- [NON_COUVERTE] Quels cas d'usage industriels actuels (2026) valident l'application du calcul de raffinement pour des systèmes critiques locaux-first ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 5/6, hors sujet 1 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:54:03.973059+00:00

> Couverture de la matiere : PARTIAL -- 5/80 fragments cites, 27/80 montres en entier au modele ; non cites : E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E27, E28, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45 ; tronques : E28 ; NON montres au modele : E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69
