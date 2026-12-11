## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- [DECLARED] Le paradigme Memory-as-Ontology redéfinit la mémoire comme le socle existentiel de l'identité numérique (preuve: E1, E6)
- [DECLARED] La couche de constitution impose des règles immuables protégeant les mémoires centrales contre la suppression externe (preuve: E1, E2)
- [DECLARED] La récupération est un processus cognitif intégrant correction de biais et évaluation de la confiance (preuve: E1, E2)
- [DECLARED] L'oubli actif est un droit numérique distinguant l'inhibition temporaire de la destruction irréversible (preuve: E1, E2)
- [DECLARED] L'intégrité de la mémoire garantit la continuité d'un agent à travers les remplacements de modèles (preuve: E2, E6)
## NOKIDO_EXISTING
- [OBSERVED] ArchivalMemory gère une mémoire hiérarchique persistante pour les agents et sessions (source: app/forge_memory_archival.py:296) (code: C1 @1ab703c84616)
- [OBSERVED] get_agent_memory fournit le point d'entrée unique avec options d'écriture asynchrone (source: app/forge_memory_archival.py:607) (code: C2 @1ab703c84616)
- [UNKNOWN] recall assure une consultation rapide via un index FTS5 local sans re-scan (source: tools/forge_memory_keeper.py:92) (code: C3 -- DESACCORD : jury en desaccord : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] La mémoire constitue le fondement ontologique de l'existence numérique, le modèle n'étant qu'un conteneur remplaçable (preuve: E1)
- [DECLARED] Les mémoires centrales de l'identité et de la cognition ne peuvent être supprimées arbitrairement par des forces externes (preuve: E1, E2)
- [DECLARED] L'architecture CMA intègre une hiérarchie de gouvernance à quatre couches et un stockage multi-niveau (preuve: E3)
- [DECLARED] Le système gère la continuité de l'identité à travers les évolutions de modèles sous le principe du Bateau de Thésée (preuve: E6, E7)
## GAPS
- [UNKNOWN] absence de couche constitutionnelle d'immutabilité pour les mémoires centrales (recherche: Constitution, immutable dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] absence de mécanisme de filtrage cognitif et de correction de biais lors du rappel (recherche: bias, cognitive dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)
- [UNKNOWN] absence de gestion des droits d'oubli actif et de destruction irréversible hautement validée (recherche: forget, deletion dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=SUPPORTED)

## MINIMAL_EXPERIMENT
- [UNKNOWN] étendre ArchivalMemory pour marquer certaines entrées comme immuables par une couche constitutionnelle locale

## NR
- [UNKNOWN] non requis pour cette itération du pipeline

## DECISION
valeur: NOUVEAU

> Veille : `wj_9ca014ff5d` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 0 non couvertes, 6 illisibles.

- [ILLISIBLE] Quel est le mécanisme exact de virtual context paging utilisé par Letta/MemGPT pour gérer la mémoire core et l'archivage en 2026 ?
- [ILLISIBLE] Quelles sont les conditions matérielles et logicielles requises pour exécuter cette architecture agentique en local-first sans dépassement de budget token ?
- [ILLISIBLE] Quelles sont les limites de scalabilité et de latence lors du rappel (recall) de données depuis l'archivage persistant GitHub ?
- [ILLISIBLE] Quel est le coût comparatif en tokens et en temps de calcul entre une approche RAG classique et le paging virtuel de Letta ?
- [ILLISIBLE] Comment cette implémentation 2026 se compare-t-elle aux autres frameworks d'agents autonomes en matière de souveraineté des données ?
- [ILLISIBLE] Quels cas d'usage industriels justifient l'application directe de ce modèle de mémoire à un système de contrôle local souverain ?

> Couverture de la matiere : 5/30 fragments cites, 7/30 montres au modele ; non cites : E4, E5, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E24, E25, E26, E27, E28, E29, E30, E31 ; NON montres au modele : E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E24, E25, E26, E27, E28, E29, E30, E31
