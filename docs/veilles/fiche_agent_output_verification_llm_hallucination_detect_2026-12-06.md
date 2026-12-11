## PATTERNS
- Une tâche n'est close que si des contrôles enregistrés satisfont les critères d'acceptation de l'implémentation courante ; toute modification annule les verdicts antérieurs (wj_20d06359ce).
- Une citation obligatoire, ligne par ligne, vers des identifiants d'exigence permet de détecter automatiquement les hallucinations, au prix d'un peu de déterminisme.
- Le score de confiance se calcule par affirmation : la réponse est décomposée, chaque affirmation est confrontée à des réponses échantillonnées, et celles sous un seuil sont retirées.
- Un ensemble pondéré combine plusieurs scoreurs (boîte noire, boîte blanche, LLM-juge) et peut être calibré sur une vérité terrain.
- Un vérificateur par agent juge chaque sortie selon des critères explicites définis par des humains.
- La détection d'anomalies par signaux internes (spectre des couches cachées) demande l'accès au modèle ; elle reste hors de portée des fournisseurs cloud vus en boîte noire.

## NOKIDO_EXISTING
- [OBSERVED] Le verrou de release ne marque un composant `ok` qu'après avoir lu le checkout et constaté qu'il correspond au SHA enregistré ; sinon l'état est `non_verifie` ou `desynchronise` (source: tools/forge_release_lock.py:94) (code: C1 @b802591a77ef)
- [UNKNOWN] Les appels git passent par un wrapper qui rend (rc, sortie) et renvoie rc=-1 quand une exception survient (source: tools/forge_release_lock.py:81) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Dans SemaPLC, la porte de complétion exige que les contrôles enregistrés satisfassent les critères d'acceptation de l'implémentation courante, et chaque édition invalide les verdicts précédents (preuve: E3)
- [UNKNOWN] SemaPLC dépasse la meilleure baseline de 8,7 points de verified-pass rate en moyenne, sur sept modèles (preuve: E3 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Seule la condition avec citations par ligne permet la détection automatique d'hallucinations (TDR 86,4 % et 88,0 %, FPR 0 %), au prix d'un déterminisme plus faible (preuve: E4 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Les scoreurs long-texte de UQLM découpent la réponse en affirmations, mesurent la cohérence de chacune avec des réponses échantillonnées et retirent celles sous un seuil (preuve: E21)
- [DECLARED] Les ensembles UQLM combinent plusieurs scoreurs par moyenne pondérée, utilisables avec des poids fixes ou entraînés sur une vérité terrain (preuve: E14, E19)
- [DECLARED] VeriLA évalue la sortie de chaque agent avec un vérificateur aligné sur des critères conçus par des humains (preuve: E2)
## GAPS
- [UNKNOWN] Pas d'invalidation constatée d'un verdict de juge quand l'artefact jugé change (verdict lié à un hash de contenu) (recherche: verdict_sha; invalidate_verdict dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de score de confiance par affirmation par auto-cohérence multi-échantillons sur les fiches produites (recherche: claim_level; LongTextUQ; semantic_entropy dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas d'ensemble de juges pondéré et calibré sur une vérité terrain (recherche: UQEnsemble; judge_panel; calibrate_judge dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Calculer un sha256 de l'artefact jugé (fiche Pipeline B) et le stocker avec le verdict du juge.
- À la relecture, considérer le verdict comme `non_verifie` si le sha diffère, sur le modèle des états `ok`/`non_verifie` de `composition()`.
- Mesure : nombre de verdicts devenus caducs après édition, sur 20 fiches, en comparant avant et après.
- Coût : aucun appel LLM supplémentaire. Tout se fait en local.

## NR
- Test : un verdict reste valide si l'artefact ne change pas, à l'octet près.
- Test : une modification d'un octet fait passer le verdict à `non_verifie`, jamais à `ok`.
- Test : un artefact illisible donne `non_verifie`, sans exception qui remonte.

## DECISION
valeur: EXPERIENCE

Source : wj_20d06359ce. Le delta actionnable est l'invalidation des verdicts par hash de contenu, idée issue de la porte de complétion de SemaPLC. Le scoring par affirmation et les ensembles de juges calibrés passent après, car ils coûtent des appels LLM.

Je n'ai pas pu lancer les recherches de GAPS : `chercher_code` attend une autorisation et `app/`/`tools/` sont absents de C:\tmp. Les termes de recherche sont donc ceux à lancer, et leur absence dans le code n'est pas vérifiée.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes cryptographiques ou probabilistes actuels pour valider la sortie d'un agent LLM en temps réel en 2026 ? (affirmations: 2, 3, 4)
- [NON_COUVERTE] Quelles sont les conditions d'infrastructure locale requises pour exécuter un détecteur d'hallucination à faible latence (edge/local-first) ?
- [NON_COUVERTE] Quelles sont les limites théoriques et pratiques de la vérification de sortie face aux attaques par injection de contexte sophistiquées ?
- [NON_COUVERTE] Quel est le coût en tokens et en temps de calcul (overhead) induit par les couches de vérification par rapport à l'inférence brute ?
- [NON_COUVERTE] Comment les approches de consensus multi-modèles comparent-elles les scores de vérifiance en termes de précision et de coût ?
- [NON_COUVERTE] Quelle est l'application directe de ces méthodes pour garantir l'autonomie et la sécurité d'un contrôleur souverain en environnement contraint ?

> Manifeste : modele claude-opus-5-5 ; code @b802591a77ef ; preuves 4/4 ; code 1/4, hors sujet 2 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-06T21:52:34.732545+00:00

> Couverture de la matiere : COMPLETE -- 6/30 fragments cites, 30/30 montres en entier au modele ; non cites : E1, E5, E6, E7, E8, E10, E13, E15, E16, E17, E18, E20, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E33
