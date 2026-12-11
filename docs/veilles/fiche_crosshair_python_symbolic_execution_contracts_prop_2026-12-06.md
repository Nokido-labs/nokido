## PATTERNS
- Exécution symbolique pilotée par contrats : des pré/postconditions sont posées sur une fonction, puis un solveur SMT cherche une entrée qui les viole et la rend comme contre-exemple.
- Un agent LLM écrit les contrats et les modèles de l'environnement (stubs de base de données). L'outil symbolique (CrossHair) cherche les violations, et un agent d'audit distinct attribue chaque candidat à l'application, au contrat ou à l'environnement.
- Aucun bug n'est rapporté sans un test concret rejoué contre l'application non modifiée.
- Pour les frontières externes (BD, HTTP, système de fichiers), le stub rend une valeur symbolique contrainte : ni une valeur concrète (un seul chemin exploré), ni une valeur libre (des faux positifs).
- Le code généré par LLM (Z3, contrats, stubs) passe un contrôle scripté (compilation, lint, parse) puis une boucle de réparation bornée, avec repli si elle échoue.
- Les traces symboliques servent de matière d'entraînement, triées pour ne garder que les bugs manifestes, et le format structuré d'origine est conservé.

## NOKIDO_EXISTING
- [OBSERVED] Classement d'une fuite détectée en quatre états, jamais « sain » par défaut ; fonction pure sur des chaînes (source: tools/forge_public_mirror.py:144) (code: C3 @f83c0c80de04)
- [OBSERVED] Prédicat pur de reconnaissance des assets tiers (bundles minifiés, vendor, static) (source: tools/forge_public_mirror.py:138) (code: C4 @f83c0c80de04)
- [OBSERVED] Prédicat pur de reconnaissance d'un interpréteur Python à partir d'un jeton de commande (source: tools/hook_capability_gate.py:915) (code: C5 @f83c0c80de04)

## EVIDENCE
- [DECLARED] CrossHair exécute symboliquement du code Python et a besoin à la fois de contrats et de modèles de l'environnement externe pour analyser des applications réelles (preuve: E21, E24)
- [UNKNOWN] Le harnais agentique fait passer la part des fonctions sous contrat que CrossHair exécute de 4,5 % à 81 % sur 5 406 fonctions, et trouve 1 050 bugs reproduits chacun par un test sur l'application non modifiée (preuve: E21 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les bugs trouvés par CrossHair sont surtout des plantages sur des cas limites du domaine d'entrée admis par la validation (chaînes vides, champs manquants, caractères inhabituels), que l'inspection LLM avec le même modèle rate souvent (preuve: E21, E26)
- [DECLARED] Chaque candidat est jugé par un agent d'audit distinct puis validé comme témoin par exécution concrète avant d'être rapporté (preuve: E23 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les stubs installés à l'import rendent une valeur symbolique contrainte par les contraintes que la base imposerait, ce qui évite de réduire l'exploration à un seul chemin (preuve: E28)
- [DECLARED] Un contrat lslpy vérifié par exécution symbolique produit un contre-exemple concret de type ContractViolation (preuve: E30 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Aucune vérification par exécution symbolique ou par contrats des prédicats purs de gouvernance (recherche: crosshair; icontract; deal dans app/,tools/) (9 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @f83c0c80de04 : 2728 fichier(s), motifs crosshair; icontract; deal)
- [UNKNOWN] Aucune conversion d'un contre-exemple en test de non-régression rejoué concrètement (recherche: crosshair_counterexample; ContractViolation dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun stub symbolique contraint pour les frontières externes, comme l'appel HTTP local, lors de l'analyse (recherche: crosshair_stub; register_patch dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Cibles : trois fonctions pures sur `str`, sans I/O : `_est_asset_tiers`, `_est_interpreteur_python`, `classer_fuite`.
- Contrats posés dans un fichier de harnais séparé, sans toucher aux organes. Exemple : `classer_fuite` rend toujours l'un des quatre états. Autre exemple : une valeur loopback n'est jamais `SENSITIVE_CONFIRMED`.
- Lancer `crosshair check` avec un budget par condition borné (30 s maximum), en local, sans réseau.
- Mesures : nombre de contre-exemples, conditions couvertes ou expirées, temps total.
- Chaque contre-exemple est rejoué concrètement : s'il reproduit le défaut, il devient un test ; sinon il est attribué au contrat et écarté.

## NR
- Chaque contre-exemple confirmé devient un test pytest concret dans `tests/nr/`, sur le modèle de `test_gate_ci_online_change_de_compte_nr.py`. Le test reste indépendant de CrossHair à l'exécution.
- Invariant verrouillé : `classer_fuite` ne rend jamais un état hors des quatre définis, quel que soit l'argument `chemin`.
- Invariant verrouillé : `_est_interpreteur_python` reste insensible à la casse et au séparateur `\\` ou `/`.

## DECISION
valeur: EXPERIENCE
- Veille wj_45ff3998e2 : le delta actionnable est la vérification CrossHair des prédicats purs de gouvernance, avec rejeu concret des contre-exemples. Elle comble un manque réel, sans changer les organes existants.
- Hors périmètre : l'entraînement sur des traces symboliques (E12–E20) et la traduction Python→Z3 par LLM (E2–E11). Nokido n'entraîne pas de modèle et n'a pas besoin de génération Z3 pour cette expérience.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de l'exécution symbolique de CrossHair pour l'évaluation des contrats Python et des vérifications basées sur les propriétés en 2026 ? (affirmations: 1, 5)
- [PARTIELLE] Quelles sont les conditions préalables et les structures de code requises (annotations de type, pré/post-conditions) pour qu'un module Python soit analysable par CrossHair ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les limites techniques actuelles de CrossHair face à la complexité des chemins d'exécution (explosion combinatoire) et aux appels de code natif/C ?
- [NON_COUVERTE] Quel est le coût en termes de surcharge de calcul et de temps d'exécution lors de l'intégration de CrossHair dans une pipeline CI/CD ?
- [NON_COUVERTE] Comment CrossHair se compare-t-il aux approches de fuzzing traditionnelles (comme Hypothesis) et aux analyseurs statiques de type MyPy en termes de couverture et de faux positifs ?
- [NON_COUVERTE] Quels sont les cas d'usage industriels concrets où le déploiement de CrossHair apporte un ROI mesurable sur la robustesse du code critique ?

> Manifeste : modele claude-opus-5-5 ; code @f83c0c80de04 ; preuves 3/3 ; code 3/6, hors sujet 3 ; lacunes 1/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T21:19:05.624156+00:00

> Couverture de la matiere : SAMPLED -- 6/30 fragments cites, 30/30 montres en entier au modele ; 66 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E22, E25, E27, E29
