## PATTERNS
- Ne pas lancer directement le travail entrant : il attend dans un backlog et n'est libéré qu'au rythme de la ressource goulot, le « drum » du Drum–Buffer–Rope (veille wj_65456ea5d3).
- Le planning du goulot fixe à la fois l'ordre de libération depuis le backlog et l'ordre de traitement en aval.
- La DBR classique utilise une seule règle, l'urgence, pour libérer et pour traiter ; séparer ces deux règles est un levier de performance.
- Une règle qui marche quand tous les travaux suivent le même chemin cesse de marcher quand les chemins varient.
- En période de forte charge, faire passer d'abord les travaux les plus courts sur le goulot améliore nettement la performance.

## NOKIDO_EXISTING
- [OBSERVED] `_load_stream` relit un flux JSON persisté et renvoie une liste vide en cas d'échec ; c'est un tampon de données, pas un mécanisme de libération de tâches (source: app/forge_phenomenological_buffer.py:40) (code: C1 @eff4ed995d2b)
- [OBSERVED] `_save_stream` tronque le flux aux MAX_STREAM derniers éléments et journalise une perte si l'écriture échoue (source: app/forge_phenomenological_buffer.py:47) (code: C2 @eff4ed995d2b)
- [OBSERVED] `Event` porte ts, kind, payload et seq : un enregistrement d'événement, sans durée de traitement ni échéance (source: app/forge_ring_buffer.py:46) (code: C3 @eff4ed995d2b)
- [OBSERVED] `_Recording` garde les événements d'une trace dans un deque borné par MAX_EVENTS_PER_TRACE, protégé par un verrou (source: app/forge_ring_buffer.py:53) (code: C4 @eff4ed995d2b)
- [OBSERVED] `check` indique si chaque patch du buffer MCP est appliqué, d'origine ou inconnu (source: tools/apply_mcp_buffer_patch.py:28) (code: C5 @eff4ed995d2b)
- [OBSERVED] `apply_patches` applique des remplacements de texte après une sauvegarde ; il n'y a aucune logique d'ordonnancement (source: tools/apply_mcp_buffer_patch.py:45) (code: C6 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Dans la DBR, les travaux attendent dans un backlog et sont libérés au rythme de sortie du goulot, appelé drum (preuve: E1)
- [DECLARED] Le planning du drum fixe l'ordre de libération depuis le backlog et l'ordre de traitement en atelier (preuve: E1)
- [DECLARED] La littérature DBR se concentre sur l'urgence des travaux et applique la même procédure au séquencement du backlog et au dispatching (preuve: E1)
- [DECLARED] Des simulations contrôlées montrent que la procédure d'origine fonctionne bien en flow shop pur mais devient dysfonctionnelle en flow shop général où les routages varient (preuve: E1)
- [DECLARED] Passer de la règle d'urgence à la règle du plus court temps de traitement sur le goulot en période de forte charge améliore significativement la performance (preuve: E1)
## GAPS
- [UNKNOWN] Aucune libération de tâches depuis un backlog au rythme de la ressource goulot (recherche: drum_buffer_rope; bottleneck_release_rate; release_backlog dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Les règles de séquencement du backlog et de dispatching ne sont pas séparées (recherche: backlog_sequencing_rule; dispatch_rule dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Pas de bascule de l'urgence vers le plus court temps sur le goulot quand la charge est forte (recherche: shortest_bottleneck_time; high_load_rule_switch dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Simulation hors ligne : rejouer une file de tâches LLM historiques dont la ressource goulot est le fournisseur sous quota.
- Bras A : libération immédiate, triée par urgence (échéance).
- Bras B : libération au rythme mesuré du goulot, triée par urgence.
- Bras C : comme B, mais avec le plus court temps estimé sur le goulot quand la charge dépasse un seuil.
- Métriques : retard moyen, part des tâches hors échéance, débit, taille du travail en cours.
- Critère : on retient C seulement s'il bat A et B sur le retard sans perdre plus de 5 % de débit.

## NR
- Test : le contrôleur de libération ne lâche jamais plus de tâches par fenêtre que le débit mesuré du goulot.
- Test : sous faible charge, l'ordre de traitement reste celui de l'urgence.
- Test : au-dessus du seuil de charge, l'ordre devient le plus court temps sur le goulot, et redevient l'urgence en dessous.
- Test : un backlog vide ou une estimation de durée absente ne bloque pas la file (repli sur l'urgence).
- Le comportement de `_Recording` et de `_save_stream` n'est pas modifié.

## DECISION
valeur: EXPERIENCE
- Veille wj_65456ea5d3 : le code Nokido fourni ne contient que des tampons de données (flux, ring buffer, patch MCP), sans mécanisme de libération ni de dispatching de tâches. Le motif DBR avec bascule de règle sous charge se teste par la simulation ci-dessus avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les algorithmes actuels de calcul dynamique du tambour (Drum) dans un flux asynchrone multi-contraintes en 2026 ? (affirmations: 1, 2)
- [NON_COUVERTE] Quelles sont les conditions d'activation et de dimensionnement optimal du tampon (Buffer) pour absorber la variance stochastique sans surstocker ?
- [PARTIELLE] Quelles sont les limites théoriques et pratiques de la méthode Corde-Tampon-Tambour (DBR) face aux micro-goulots distribués ? (affirmations: 4)
- [NON_COUVERTE] Quel est le coût computationnel et d'infrastructure de l'automatisation du DBR par rapport aux approches ERP traditionnelles ?
- [NON_COUVERTE] Comment le Throughput Accounting (TA) se compare-t-il aux métriques de coût complet (ABC) dans l'allocation des ressources d'un système souverain local-first ?
- [NON_COUVERTE] Comment appliquer le DBR et la Théorie des Contraintes à l'orchestration des flux d'inférence de modèles d'IA sur matériel contraint ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 6/6, hors sujet 0 ; lacunes 0/3 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T03:54:45.034737+00:00

> Couverture de la matiere : COMPLETE -- 1/1 fragments cites, 1/1 montres en entier au modele
