## PATTERNS
- Un test de sécurité ne compte comme PoC valide que s'il échoue avant le correctif et passe après. Le même jeu de tests vérifie aussi que le comportement fonctionnel n'a pas régressé.
- La validation des correctifs s'exécute dans des bacs à sable conteneurisés et jetables, pour rester reproductible et pour pouvoir lancer de nombreuses instances en parallèle.
- Chaque agent a un budget borné en nombre d'interactions et en durée, ce qui rend les comparaisons entre agents équitables.
- Les modèles se complètent : l'ensemble des modèles répare nettement plus de vulnérabilités que le meilleur modèle seul.
- Un correctif peut passer tous les tests sans corriger la faille, et un score peut être gonflé par une fuite des données d'entraînement. Un taux de réussite seul ne prouve donc pas que la faille est corrigée.
- Quand une étape échoue d'une manière qui touche la sécurité, la chaîne d'automatisation s'arrête et le signale au lieu de continuer.

## NOKIDO_EXISTING
- [OBSERVED] `c_benchmarks` refuse un score HumanEval/BFCL qui n'a ni date ni commit, sauf si l'absence est écrite explicitement (source: tools/forge_capability_audit.py:630) (code: C1 @b802591a77ef)
- [OBSERVED] `_lire` renvoie None quand un fichier est absent ou illisible, sans en faire un verdict (source: tools/forge_capability_audit.py:39) (code: C2 @b802591a77ef)
- [UNKNOWN] `scan_imports` repère par analyse AST les fichiers de app/ et tools/ qui importent un package donné (source: app/forge_diff_analyzer.py:34) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] `scan_function_calls` repère ligne par ligne les usages d'un symbole dans app/ et tools/ (source: app/forge_diff_analyzer.py:78) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Un test n'est retenu comme PoC valide que s'il échoue sur la version avant correctif et réussit sur la version corrigée, et chaque test s'exécute dans un bac à sable Docker isolé (preuve: E14)
- [UNKNOWN] Le meilleur LLM ou agent ne répare que 23.0 % (53/230) des vulnérabilités, alors que 98 sont réparées par au moins un modèle et 5 seulement par tous (preuve: E12 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les correctifs sont validés de deux façons : des tests dynamiques de sécurité et de fonctionnalité en bac à sable, et une comparaison statique avec le correctif du développeur (preuve: E13)
- [DECLARED] Chaque agent est limité à 100 interactions ou 30 minutes d'exécution dans le bac à sable (preuve: E11)
- [DECLARED] Un correctif peut passer les tests de sécurité et les tests unitaires sans corriger la faille si la couverture est limitée, et une fuite des données de pré-entraînement peut gonfler les scores (preuve: E18)
- [DECLARED] SEC-bench mesure au plus 18.0 % de réussite en génération de PoC et 34.0 % en correction de vulnérabilités (preuve: E9)
## GAPS
- [UNKNOWN] Aucune vérification qui exige qu'un test de sécurité échoue avant le correctif et passe après avant d'accepter le correctif (recherche: fail_before_pass_after; validate_poc; pre_patch_test dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun bac à sable jetable avec budget d'interactions et de durée pour valider un correctif généré (recherche: patch_sandbox; max_interactions; sandbox_timeout dans app/,tools/) (3 occurrence(s) jugee(s) non contradictoires dans app/,tools/ @b802591a77ef : 2728 fichier(s), motifs patch_sandbox; max_interactions; sandbox_timeout)
- [UNKNOWN] Aucune agrégation multi-modèles des correctifs candidats qui exploite la complémentarité entre modèles (recherche: patch_ensemble; best_of_n_patch dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Périmètre : veille wj_450b1bd9ed, sans toucher au thymus.
- Ajouter dans tools/ une vérification `fail_before_pass_after` qui prend un correctif et un test ciblé. Elle lance le test sur l'arbre avant correctif puis après, dans un répertoire temporaire jetable.
- Verdict ACCEPTE seulement si le test échoue avant et passe après, et que la suite fonctionnelle reste verte. Sinon REJETE avec un motif écrit ; tout cas illisible donne INDETERMINE, comme le fait `_lire`.
- Budget fixe par exécution (durée et nombre d'appels). Un dépassement arrête l'exécution et produit un rapport, sans continuer.
- Mesure : rejouer la vérification sur 10 correctifs de sécurité déjà produits et compter les correctifs dont le test passait déjà avant correctif (faux PoC).
- Chaque taux publié porte sa date et son commit, pour rester conforme à `c_benchmarks`.

## NR
- Un correctif dont le test passe déjà avant correctif est REJETE.
- Un correctif qui corrige le PoC mais casse un test fonctionnel est REJETE.
- Un dépassement du budget de durée donne INDETERMINE, jamais ACCEPTE.
- `c_benchmarks` signale toujours DIVERGE pour un score sans date ni commit.
- `scan_imports` garde la correspondance exacte sur le module de premier niveau.

## DECISION
valeur: EXPERIENCE
- Delta actionnable de la veille wj_450b1bd9ed : le critère « échoue avant, passe après » et la validation en bac à sable borné ne figurent pas dans le contexte du vivant fourni.
- Les fragments sur la sécurité edge et conteneurs (E1 à E8) sont écartés : ils ne correspondent à aucun usage de Nokido.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'évaluation des benchmarks de patchs de sécurité automatisés pour les contrôleurs de hubs IA en 2026 ? (affirmations: 1, 2)
- [PARTIELLE] Quelles sont les conditions matérielles, logicielles et d'isolation requises pour exécuter ces benchmarks de manière souveraine et locale ? (affirmations: 1, 3)
- [PARTIELLE] Quelles sont les limites techniques actuelles de la détection et du patch sans intervention humaine (faux positifs, régressions) ? (affirmations: 4)
- [NON_COUVERTE] Quels sont les coûts de calcul, d'inférence et de maintenance induits par ces processus d'auto-réparation ?
- [NON_COUVERTE] Comment ces benchmarks se comparent-ils aux méthodes traditionnelles d'audit de sécurité et de déploiement de correctifs (DevSecOps classique) ?
- [NON_COUVERTE] Quelle est l'applicabilité réelle de ces patchs automatisés sur un contrôleur local-first en production sous contrainte de budget de tokens ?

> Manifeste : modele claude-opus-5-5 ; code @b802591a77ef ; preuves 5/5 ; code 2/6, hors sujet 2 ; lacunes 1/3 gardees ; couverture SAMPLED ; detail : journal de promotion, ligne du 2026-12-06T21:57:29.378379+00:00

> Couverture de la matiere : SAMPLED -- 6/19 fragments cites, 19/19 montres en entier au modele ; 179 ecarte(s) par le tri au budget ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E10, E15, E16, E17, E19
