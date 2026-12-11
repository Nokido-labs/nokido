## PATTERNS
- Une boucle de génération fermée produit trois artefacts (code, docstring, annotations formelles) et n'accepte le code que s'ils restent cohérents deux à deux (veille wj_1f4e944d00).
- La correction (code → annotations) se prouve avec un vérificateur déductif ; la complétude (annotations → code) se teste en régénérant le code depuis les annotations puis en vérifiant l'équivalence.
- L'équivalence de code passe par des tests entrées/sorties, des tests concoliques ou une preuve formelle ; l'équivalence de docstrings passe par un juge LLM sémantique.
- On mesure le filtre sur un banc où chaque exemple correct a des variantes incorrectes adversariales. Le critère est zéro fausse acceptation, puis le taux d'acceptation du code correct.
- On fait k tentatives de reconstruction par contrôle : passer de k=1 à k=10 accepte plus de code correct sans dégrader le rejet des variantes incorrectes.
- Les retours du vérificateur sont réinjectés dans la génération pour corriger la syntaxe et les clauses manquantes.

## NOKIDO_EXISTING
- [OBSERVED] La génération UI est bornée par un sémaphore non bloquant. Un refus incrémente un compteur et s'écrit dans `logs/ui_generation_borne.log` (source: app/web_hub/ui_generate.py:728) (code: C1 @eff4ed995d2b)
- [UNKNOWN] L'état de la borne de génération (max, refus, armé) est exposé pour la mesure (source: app/web_hub/ui_generate.py:768) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Un module de génération existe, avec les définitions `_git` et `_paquets`. Leur corps n'est pas fourni et rien ne montre un contrôle de cohérence (source: app/forge_generation.py:97) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Les phases de boot sont horodatées dans un journal en ajout, avec un échec du journal muet et assumé (source: tools/nokido_hub.py:39) (code: C4 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)
- [UNKNOWN] Un verdict de fin de process unique et idempotent est écrit dans le même journal (source: tools/nokido_hub.py:80) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Clover filtre le code incorrect par la cohérence entre code, docstrings et annotations formelles (preuve: E1)
- [DECLARED] La complétude reconstruit le code via un LLM à partir des annotations et teste l'équivalence fonctionnelle (preuve: E60, E65)
- [DECLARED] L'équivalence de code s'appuie sur des comparaisons entrées-sorties sur un jeu de tests, des tests concoliques ou l'équivalence formelle (preuve: E60)
- [DECLARED] L'équivalence entre docstrings utilise GPT-4 pour juger de la similarité sémantique (preuve: E61)
- [DECLARED] Avec k=10, Clover accepte 52 exemples ground-truth sur 60 et rejette 100 % des exemples incorrects (preuve: E79, E80)
- [DECLARED] CodeLlama-34b est incapable de traiter le code Dafny et sa logique de vérification (preuve: E14)
## GAPS
- [UNKNOWN] Aucun contrôle de reconstruction docstring → code avec test d'équivalence sur le code généré (recherche: doc2code; reconstruct_equivalence dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun juge d'équivalence sémantique entre la docstring d'origine et une docstring régénérée depuis le code (recherche: code2doc; docstring_equivalence_judge dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun banc de variantes adversariales qui mesure le taux de fausse acceptation d'un filtre de génération (recherche: adversarial_variants; false_accept_rate dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Corpus : 20 fonctions Python déjà acceptées issues de `app/forge_generation.py`, plus 4 mutants par fonction (opérateur inversé, borne décalée, branche supprimée, valeur de retour altérée).
- Contrôle doc2code : un LLM local régénère le corps depuis la seule signature et la docstring, k=1 puis k=5 tentatives.
- Équivalence : tests entrées/sorties générés automatiquement (property-based) comparant l'original ou le mutant à la reconstruction.
- Métriques : taux d'acceptation des originaux et taux de rejet des mutants (cible 100 %), coût en tokens et en secondes par contrôle.
- Seuil de décision : on adopte si le rejet des mutants atteint au moins 95 % et l'acceptation des originaux au moins 70 % à k=5 ; sinon on écarte.
- Exécution hors du chemin chaud, journalisée en ajout comme `ui_generation_borne.log`.

## NR
- `_generation_admission` reste non bloquante et garde sa sémantique de refus : le contrôle ne consomme pas de slot UI.
- `generation_saturation` rend toujours les clés `max`, `refus`, `arme`.
- Le contrôle est désactivé par défaut (drapeau d'environnement) : aucun changement de comportement de `forge_generation` sans activation.
- Un échec du vérificateur (LLM indisponible, timeout) donne un verdict `INDETERMINE` journalisé, jamais une acceptation silencieuse.
- Les tests existants de `tests/nr` passent sans modification.

## DECISION
valeur: EXPERIENCE
- Delta actionnable : le filtre de cohérence par reconstruction doc2code et l'équivalence par tests est transposable à Python sans Dafny. L'expérience ci-dessus mesure s'il rejette les mutants avant toute intégration.
- Les annotations formelles (Dafny/Verus) sont écartées : pas de vérificateur déductif Python dans le périmètre, et les modèles ouverts échouent sur ces langages (E14).

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact de génération de code vérifiable en boucle fermée implémenté par Clover dans l'étude de Sun, Sheng, Padon et Barrett (CAV 2024) ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions formelles et matérielles requises pour garantir la correction syntaxique et sémantique du code généré par Clover ?
- [NON_COUVERTE] Quelles sont les limites actuelles de l'approche Clover concernant la scalabilité et la complexité des programmes cibles ?
- [NON_COUVERTE] Quel est le coût en ressources computationnelles (temps d'exécution, appels d'inférence, puissance de calcul) de la vérification en boucle fermée par rapport à une génération standard ?
- [PARTIELLE] Comment Clover se compare-t-il aux autres frameworks de génération de code vérifié (ex: AlphaCode, techniques basées sur des SMT solvers) en termes de taux de réussite et de robustesse ? (affirmations: 5)
- [NON_COUVERTE] Quelles sont les applications pratiques directes de Clover pour les pipelines CI/CD et la réduction de la dette technique en environnement de production ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 1/5, hors sujet 0 ; lacunes 0/3 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T04:35:38.582612+00:00

> Couverture de la matiere : PARTIAL -- 7/106 fragments cites, 35/106 montres en entier au modele ; non cites : E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42 ; tronques : E36 ; NON montres au modele : E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76
