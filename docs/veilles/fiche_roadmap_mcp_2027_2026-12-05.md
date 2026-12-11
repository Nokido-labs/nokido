## PATTERNS

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.
- [DECLARED] Adoption d'un cycle de release semestriel avec une cible au 30 mars 2027 (preuve: E3)
- [DECLARED] Convergence vers un transport HTTP natif unifié et durci pour les serveurs distants et locaux (preuve: E6)
- [DECLARED] Intégration de DPoP et de la fédération d'identités de charge de travail pour les agents (preuve: E7)
- [DECLARED] Redéfinition de l'interface `tools/call` pour clarifier le retour structuré et non structuré (preuve: E8)
- [DECLARED] Expérimentation de la découverte progressive des outils pour éviter l'ingestion complète du catalogue (preuve: E8)
## NOKIDO_EXISTING
- [OBSERVED] Point unique de résolution pour forge_oauth_route (source: app/forge_mcp_registry.py:66) (code: C1 @e3f55f0ceeb0)
- [UNKNOWN] Enregistrement unifié des outils MCP pour Nokido (source: app/forge_mcp_registry.py:804) (code: C2 -- NOT_SUPPORTED : jury : claude-opus-4-8=NOT_SUPPORTED ; gemini-3.1=NOT_SUPPORTED)
- [OBSERVED] Vérification de la présence d'un module par importation dynamique (source: tools/ci_local.py:4531) (code: C3 @e3f55f0ceeb0)
- [OBSERVED] Sélection des tests impactés via testmon (source: tools/ci_local.py:4539) (code: C4 @e3f55f0ceeb0)
- [OBSERVED] Point d'entrée oauth_token pour la gestion des jetons (source: app/forge_oauth_route.py:234) (code: C5 @e3f55f0ceeb0)
- [OBSERVED] Vérification de la preuve DPoP (source: app/forge_oauth_route.py:387) (code: C6 @e3f55f0ceeb0)

## EVIDENCE
- [DECLARED] La feuille de route cible une mise à jour de la spécification au 30 mars 2027 (preuve: E3)
- [DECLARED] Les primitives de messagerie agentique incluent les tâches et les événements initiés par le serveur (preuve: E5)
- [DECLARED] L'unification du transport vise un modèle HTTP unique supporté également sur stdio (preuve: E6)
- [DECLARED] Le groupe Agent Identity finalise la spécification DPoP pour les agents (preuve: E7)
- [OBSERVED] Encodage et décodage base64url sans padding pour DPoP (source: app/forge_dpop.py:95)
- [OBSERVED] Liaison d'identité de surface pour les clients OAuth (source: app/forge_oauth_clients.py:275)

## GAPS
- [UNKNOWN] Absence de support natif des événements initiés par le serveur (push/webhooks) dans l'architecture actuelle (preuve: E5 -- PARTIALLY_SUPPORTED) -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Absence d'intégration complète du protocole DPoP et de la fédération d'identités de charge de travail alignée sur le groupe Agent Identity (preuve: E7 -- PARTIALLY_SUPPORTED) -- lacune non instrumentee : aucune recherche declaree
- [UNKNOWN] Absence de mécanisme de découverte progressive des outils pour limiter l'ingestion massive du catalogue (preuve: E8 -- PARTIALLY_SUPPORTED) -- lacune non instrumentee : aucune recherche declaree
## MINIMAL_EXPERIMENT
- [DECLARED] Valider un prototype de transport HTTP unifié sur stdio pour un outil MCP (preuve: E6 -- PARTIALLY_SUPPORTED)
- [DECLARED] La feuille de route prévoit la finalisation de la spécification DPoP par l'Agent Identity WG pour obtenir une adoption généralisée. (preuve: E7 -- REPAREE)
## NR
- [OBSERVED] Exécution de la sélection d'impact via testmon avec configuration du fichier de données dédié (source: tools/ci_local.py:4552)

## DECISION
valeur: LACUNE_COMBLEE

> Veille : `wj_9c4ae5cb11` (reference posee par l'organe : le modele ne l'a pas citee)

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts d'agentic messaging et de transport HTTP natif introduits dans la release MCP du 30/03/2027 par rapport au SDK actuel ? (affirmations: 2, 7, 8, 10)
- [NON_COUVERTE] Quelles sont les conditions cryptographiques et protocolaires requises pour l'intégration de l'identité d'agent DPoP dans l'architecture MCP ?
- [NON_COUVERTE] Quelles sont les limites de performance et de scalabilité des nouvelles primitives MCP face au hub Nokido et à son registre `forge_mcp_registry` ?
- [NON_COUVERTE] Quels sont les coûts induits en termes de tokens et de latence réseau par l'adoption du transport HTTP natif et des jetons DPoP ?
- [NON_COUVERTE] Comment le système d'authentification OAuth du hub Nokido se compare-t-il, sur le plan de la sécurité et de la souveraineté locale, au nouveau standard d'identité d'agent MCP ?
- [PARTIELLE] Quelles applications concrètes et modifications de code sur le transport et l'orchestration du hub Nokido sont nécessaires pour s'aligner sur la roadmap MCP du 30/03/2027 ? (affirmations: 1, 6, 10, 11, 12, 13)

