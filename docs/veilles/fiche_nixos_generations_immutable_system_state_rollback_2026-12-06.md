## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- [DECLARED] Remplacement d'un modèle impératif et mutable de gestion système par un modèle fonctionnel pur basé sur Nix/NixOS (preuve: E1, E5)
- [DECLARED] Élimination structurelle par construction des échecs non-atomiques, des interférences de composants et de l'irréversibilité des configurations (preuve: E7, E8)
- [DECLARED] Extension de l'intégrité de la chaîne d'approvisionnement au système en cours d'exécution via la closure de système reproductible (preuve: E7, E8)
- [DECLARED] Utilisation d'un outil sans état (Panix) guidé par trois contraintes (statelessness, observer principle, phase isolation) pour le déploiement multi-flamme (preuve: E7, E8 -- PARTIALLY_SUPPORTED)
- [DECLARED] Validation empirique sur quatre mois de la reproductibilité bit-à-bit, du Secure Boot et de l'identité ancrée dans le TPM (preuve: E7, E8)
## NOKIDO_EXISTING
- [OBSERVED] Gestion des points de résolution dynamiques pour les modules d'extension via `_module_github_app` (source: app/forge_mcp_registry.py:58) (code: C1 @2abd884b99ff)
- [OBSERVED] Résolution modulaire similaire pour les routes d'authentification via `_module_oauth_route` (source: app/forge_mcp_registry.py:66) (code: C2 @2abd884b99ff)
- [OBSERVED] Définition des votes d'intention et des scores de confiance dans le pipeline NLU avec `IntentVote` (source: app/forge_nlu.py:59) (code: C3 @2abd884b99ff)
- [OBSERVED] Extraction de traits et de commandes d'action dans le système avec `FeatureExtractor` (source: app/forge_nlu.py:73) (code: C4 @2abd884b99ff)
- [OBSERVED] Traitement de l'état partagé de l'orchestrateur via `OrchestratorState` (source: app/forge_core_models.py:393) (code: C5 @2abd884b99ff)
- [OBSERVED] Gestion centralisée et singleton de l'état système avec `get_state_manager` (source: app/forge_state_manager.py:413) (code: C6 @2abd884b99ff)

## EVIDENCE
- [DECLARED] Les gestionnaires de configuration impératifs modifient l'état du système de manière destructive et non réversible (preuve: E1, E5)
- [DECLARED] Un modèle fonctionnel pur garantit des composants immuables construits par des fonctions pures comparables à un tas (preuve: E1, E5)
- [DECLARED] Le modèle de déploiement évalué valide quatre qualités : composition déclarative, reproductibilité, impermanence et sécurité (preuve: E7, E8 -- PARTIALLY_SUPPORTED)
- [DECLARED] L'outil sans état Panix ferme quatre des six lacunes identifiées dans l'écosystème de déploiement NixOS (preuve: E7, E8)
- [DECLARED] La closure de système reproductible vérifie le système d'exploitation du micrologiciel jusqu'aux services en cours d'exécution (preuve: E7, E8)
## GAPS
- [UNKNOWN] Absence dans Nokido d'un mécanisme de closure système globale garantissant l'immutabilité bit-à-bit similaire à NixOS (preuve: E7, E8 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED) -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Couplage persistant de l'état local dans certains gestionnaires contrastant avec le principe d'impermanence totale (preuve: E7, E8 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED) -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Absence de vérification complète de la chaîne d'approvisionnement du matériel au runtime via un équivalent de closure OS (preuve: E7, E8 -- CONTRADICTED : jury : claude-opus-4-8=CONTRADICTED ; gemini-flash-lite-latest=NOT_SUPPORTED) -- lacune non instrumentee : aucune recherche declaree
## MINIMAL_EXPERIMENT
- [UNKNOWN] Isoler la configuration d'un module Nokido sous forme de spécification purement déclarative évaluable hors-ligne (preuve: E7, E8 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
- [UNKNOWN] Mesurer la reproductibilité bit-à-bit d'un build d'artefact de l'agent Nokido dans deux environnements isolés (preuve: E7, E8 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
## NR
- [UNKNOWN] Aucune régression (NR) identifiée sur les composants `StateManager` (source: app/forge_state_manager.py:413) lors des simulations déclaratives (preuve: E7, E8 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-flash-lite-latest=NOT_SUPPORTED)
## DECISION
valeur: NOUVEAU

> Veille : `wj_bfd16b12ae` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 0 partielles, 0 non couvertes, 6 illisibles.

- [ILLISIBLE] Quel est le mécanisme exact de stockage et d'indexation des générations d'état système par le gestionnaire NixOS dans le profil du bootloader ?
- [ILLISIBLE] Quelles sont les conditions requises et les limites techniques pour garantir l'atomicité et l'immuabilité d'un rollback vers une génération antérieure ?
- [ILLISIBLE] Comment le garbage collector (`nix-collect-garbage`) isole-t-il et préserve-t-il les gc roots actives par rapport aux dépendances orphelines des anciennes générations ?
- [ILLISIBLE] Quel est l'impact des configurations non-reproductibles (canaux impurs, overlays non épinglés, state impermanence) sur la fiabilité à long terme du mécanisme de restauration ?
- [ILLISIBLE] Quels sont les coûts en espace disque et en complexité de maintenance induits par la conservation prolongée d'un historique étendu de générations système ?
- [ILLISIBLE] Comment l'approche de gestion d'état immuable de NixOS se compare-t-elle aux snapshots ZFS/Btrfs et aux images OCI immuables en termes de performance de boot et de réversibilité ?

