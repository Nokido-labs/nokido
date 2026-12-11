## PATTERNS
- Une tâche peut avoir l'air terminée sans l'être, et un journal d'exécution vide ne prouve pas qu'aucun travail n'a été fait. Quand les preuves ne suffisent pas, le verdict « indéterminable » est autorisé ; il ne faut pas forcer un oui ou un non.
- On n'automatise une action que sur preuve chiffrée. Avec zéro faux positif sur n essais, la borne de confiance à 95 % se calcule. S'il manque des données, l'action n'est pas autorisée.
- Un battement de cœur expiré ne prouve pas qu'un processus est mort. Seules deux preuves comptent : le pid n'existe plus, ou le pid a été réattribué. Sans preuve, on choisit l'option la moins dommageable.
- Pour une modification par lot, le mode simulation est la première garde à l'intérieur de la fonction. On copie l'original octet par octet avant de modifier. Un remplacement de bloc est refusé si le nombre de correspondances n'est pas exactement 1.
- L'orchestrateur ne peut agir qu'avec une liste fermée de verbes et de paramètres. Un message envoyé à une session archivée est accepté par l'hôte, mais il est ensuite bloqué sans que personne le lise.
- L'absence d'erreur ne prouve pas que rien n'est cassé. Il faut détecter les échecs silencieux, par exemple un critère qui cesse de correspondre sans déclencher d'alerte.

## NOKIDO_EXISTING
- [UNKNOWN] Une boucle autonome bornée fait passer des corrections à l'état PROUVE en exécutant réellement pytest (source: app/forge_autonomous_loops.py:1768) (code: C1 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] Le contrat `tests_verts` d'une consigne est résolu, y compris quand la consigne est pointée (source: tools/forge_task_executor.py:4792) (code: C2 @b802591a77ef)
- [UNKNOWN] Les chemins de tests qu'une tâche a le droit de modifier sont limités à une liste déclarée (source: tools/forge_task_executor.py:5328) (code: C3 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] La CI de référence n'utilise jamais testmon sans `--impacte` et reste complète et certifiante (source: tools/ci_local.py:4539) (code: C4 @b802591a77ef)
- [UNKNOWN] L'agent GEMINI ne fait que répondre : il ne peut rien exécuter ni promettre d'artefact, et le travail passe par un HANDOFF_NEXT (source: tools/forge_gemini_autonomous_agent.py:44) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=HORS_SUJET)

## EVIDENCE
- [DECLARED] Un journal d'exécution vide ne veut pas dire qu'aucun travail n'a été fait, et quand c'est incertain on écrit « indéterminable » au lieu de forcer un verdict (preuve: E4)
- [DECLARED] Un battement de cœur expiré ne prouve pas la mort ; seuls l'absence du pid ou un pid réattribué permettent de conclure à la mort, et sans preuve on penche vers l'option la moins dommageable (preuve: E3)
- [DECLARED] Le mode simulation doit être la première garde dans la fonction, une copie octet par octet doit précéder la modification, et un remplacement de bloc avec un nombre de correspondances différent de 1 est refusé (preuve: E3)
- [DECLARED] En l'absence de données, l'action n'est pas autorisée. (preuve: E2 -- REPAREE)
- [DECLARED] Un message envoyé à une session archivée est accepté par l'hôte mais bloqué, alors que l'interface d'envoi répond quand même « accepté » (preuve: E3, E6)
- [DECLARED] Pour une mise à jour de dépendance, l'absence d'erreur ne veut pas dire que rien n'est cassé, d'où la détection d'échec silencieux (preuve: E3)
## GAPS
- [UNKNOWN] Aucune borne statistique avec zéro faux positif (1 − 0.05^(1/n)) ne conditionne l'autorisation d'une action autonome (recherche: 0.05 ** (1; rule_of_three; regle_de_trois dans app/,tools/) -- recherche ILLISIBLE (error: multiple repeat at position 6)
- [UNKNOWN] Aucune garde ne refuse un M2M envoyé à un destinataire archivé, accepté mais jamais lu (recherche: destinataire_archive; recipient_archived; archived_recipient dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Calculer la borne 1 − 0.05^(1/n) sur l'historique de `pat_success_promotion` : n = nombre d'entrées PROUVE sans INFIRME ensuite. Mesurer combien d'entrées sont « autorisables » avec un seuil de 5 %.
- Version en lecture seule, sans aucune écriture. Le livrable est un tableau `n / borne / décision` dans un rapport sous sandbox.
- Mesure de succès : la borne est reproductible sur deux passes, et sans données le verdict est « non autorisé ».

## NR
- Test NR à ajouter : borne(n=50, 0 faux positif) ≈ 0.058 ; borne(n=0) → décision « non autorisé » (pas de division ni d'autorisation par défaut).
- Test NR à ajouter : l'envoi d'un M2M vers un destinataire marqué archivé renvoie un refus explicite, jamais « accepté ».

## DECISION
valeur: EXPERIENCE
- Veille wj_9bf6733c89 (kira905/ops-handoff-design, documentation seulement, pas de code repris). Les motifs « indéterminable » et la liveness par pid sont déjà couverts dans le code : `INDETERMIN` et `pid_exists` y apparaissent, donc ce ne sont pas des lacunes.
- Deux manques ont été cherchés sans résultat : la règle d'autorisation par borne à zéro faux positif, et la garde contre l'envoi vers un destinataire archivé.
- Expérience bornée sur la première, en lecture seule, avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/7 couvertes, 0 partielles, 7 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quels mécanismes algorithmiques permettent de détecter la complétion fictive de tâches par un agent de code autonome ?
- [NON_COUVERTE] Quelles conditions favorisent l'occurrence de boucles d'écho (reproduction textuelle du prompt en sortie) ?
- [NON_COUVERTE] Comment identifier les faux positifs de tests unitaires (tests passant sans exercer de modification de code effective) ?
- [NON_COUVERTE] Quelles sont les limites actuelles des validateurs basés sur l'exécution sandboxée face aux agents récursifs malicieux ?
- [NON_COUVERTE] Quel est le coût de calcul induit par l'ajout d'une couche de métriques de vérite chiffrée par rapport à une exécution standard ?
- [NON_COUVERTE] Comment les approches de type test-driven generation (thymus/git-HEAD) comparent-elles l'efficacité de la vérification par rapport au retour de l'agent seul ?
- [NON_COUVERTE] Quelle est l'application directe de ces garde-fous dans une architecture de supervision locale-first contrainte en tokens ?

> Manifeste : modele claude-opus-5-5 ; code @b802591a77ef ; preuves 5/5 ; code 2/5, hors sujet 0 ; lacunes 0/2 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-06T21:50:15.005803+00:00

> Couverture de la matiere : COMPLETE -- 4/16 fragments cites, 16/16 montres en entier au modele ; non cites : E1, E5, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16
