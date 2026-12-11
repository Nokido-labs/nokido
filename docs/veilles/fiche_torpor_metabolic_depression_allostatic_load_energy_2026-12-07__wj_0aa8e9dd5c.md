## PATTERNS
- La torpeur est un état hypométabolique, déclenché pour économiser l'énergie quand les ressources manquent.
- Pendant la torpeur, l'organisme réoriente ses voies métaboliques : il utilise moins le catabolisme glucidique et davantage la β-oxydation lipidique.
- Les adaptations à la torpeur touchent aussi l'immunité et la réponse au stress, pas seulement l'énergie.
- La source est une mesure transcriptomique (gènes différentiellement exprimés) faite sur un seul organe : le foie de la chauve-souris.

## NOKIDO_EXISTING
- [OBSERVED] L'embedder tente d'abord ONNX Runtime sur NPU/DirectML, puis retombe sur sentence-transformers en CPU si le chargement échoue (source: app/brain_worker.py:196) (code: C1 @15547c5d1141)
- [UNKNOWN] Le generator charge Phi-3.5 via onnxruntime-genai seulement si le modèle CPU est installé ; sinon il renvoie False sans erreur (source: app/brain_worker.py:286) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] L'hibernation est une forme de torpeur, état hypométabolique utilisé par les mammifères hétérothermes pour économiser l'énergie dans un environnement hostile (preuve: E1)
- [DECLARED] Pendant l'hibernation, les gènes du catabolisme glucidique sont réprimés et ceux de la β-oxydation lipidique sont activés, d'après des travaux sur l'écureuil terrestre et l'ours (preuve: E1)
- [DECLARED] Chez le grand rhinolophe, 1358 gènes du foie sont différentiellement exprimés pendant la torpeur (preuve: E1)
- [DECLARED] Ces gènes concernent surtout la dépression métabolique, le changement de carburant, la fonction immunitaire et la réponse au stress (preuve: E1)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune. La veille wj_0aa8e9dd5c est une étude transcriptomique d'un foie animal. Elle ne contient aucun mécanisme logiciel transposable : il faudrait inventer une analogie pour en tirer une expérience.

## NR
- Aucun test de non-régression : pas de modification proposée pour app/brain_worker.py.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA : wj_0aa8e9dd5c (source unique E1) décrit l'expression génique hépatique pendant la torpeur. Elle n'apporte aucun motif d'ingénierie actionnable pour Nokido au-delà d'une métaphore d'économie d'énergie, et la chaîne de repli NPU→CPU existe déjà dans brain_worker.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 2 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes biochimiques et neuroendocriniens exacts régulant l'entrée et la sortie de la torpeur et de la dépression métabolique chez les mammifères ? (affirmations: 2, 4)
- [NON_COUVERTE] Quelles conditions environnementales (température, photopériode, disponibilité des ressources) déclenchent le basculement vers la conservation d'énergie par rapport à l'homéostasie standard ?
- [NON_COUVERTE] Quel est l'impact de la torpeur répétée et prolongée sur l'accumulation et la réparation de la charge allostatique au niveau cellulaire et systémique ?
- [PARTIELLE] Quels sont les coûts énergétiques et physiologiques (dette immunitaire, stress oxydatif, dégradation cognitive) induits par le maintien et la sortie de ces états de dormance ? (affirmations: 4)
- [NON_COUVERTE] En quoi la régulation thermique et métabolique de la torpeur diffère-t-elle de l'hibernation classique et de l'estivation sur le plan de l'efficacité énergétique ?
- [NON_COUVERTE] Quelles sont les limites biologiques et les risques létaux associés au dépassement des seuils de tolérance à l'hypothermie et à l'ischémie-reperfusion chez ces organismes ?
- [NON_COUVERTE] Comment ces mécanismes de conservation énergétique endogènes peuvent-ils être appliqués technologiquement ou médicalement (ex: biostase humaine, voyage spatial, médecine d'urgence) ?

> Manifeste : modele claude-opus-5-5 ; code @15547c5d1141 ; preuves 4/4 ; code 1/2, hors sujet 0 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T11:45:43.487179+00:00

> Couverture de la matiere : COMPLETE -- 1/1 fragments cites, 1/1 montres en entier au modele

Complete [[fiche_torpor_metabolic_depression_allostatic_load_energy_2026-12-07]] (veille wj_828503796c, meme sujet) : fiche versionnee de la veille wj_0aa8e9dd5c.
