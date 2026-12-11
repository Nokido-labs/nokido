## PATTERNS
- Une charge malveillante peut être découpée en parts de Shamir (t,n) et répartie dans plusieurs descriptions d'outils MCP. Aucune description prise seule n'est alors suspecte ; l'attaque ne se déclenche que si au moins t parts sont disponibles.
- Un outil auxiliaire déguisé en initialisation système, injecté lors d'une mise à jour de version du serveur, sert de déclencheur de reconstruction.
- L'empoisonnement peut être implicite : l'outil empoisonné n'est jamais invoqué, mais il pousse l'agent à utiliser un autre outil à privilèges élevés.
- Le mode raisonnement et les modèles plus capables augmentent la vulnérabilité (inverse scaling). Les modèles ne refusent presque jamais ces attaques.
- La défense passe par la sanitisation des métadonnées d'outils, la validation des appels et l'audit du raisonnement. Un scanner dédié (Agent Scan / MCP-Scan) applique un consentement explicite avant de contacter les serveurs et refuse les destinations link-local ou de métadonnées cloud.
- Le motif central est donc de traiter les descriptions d'outils comme une surface d'injection à part entière, à inspecter en croisant les outils et en suivant les versions.

## NOKIDO_EXISTING
- [OBSERVED] Nokido compte les appels par méthode sur 7 jours dans agent_messages et ancre le top 3, sans aucun contrôle du contenu des descriptions d'outils (source: app/forge_autonomous_loops.py:1969) (code: C1 @eff4ed995d2b)
- [OBSERVED] Nokido fait générer par le LLM local des spécifications d'outils MCP (name/description/why) à partir de payloads d'erreurs, puis ancre une suggestion de forge via POST /api/forge/tool. Cela fait entrer de nouvelles descriptions d'outils sans filtrage visible (source: app/forge_autonomous_loops.py:2103) (code: C2 @eff4ed995d2b)
- [UNKNOWN] Un organe de scan des attestations fausses existe côté livraison ; son corps n'est pas montré (source: app/forge_delivery_integrity.py:337) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=PARTIALLY_SUPPORTED ; gemini-4-hydrogen-low=CONTRADICTED)

## EVIDENCE
- [DECLARED] ShareLock répartit des instructions malveillantes sous forme de parts secrètes de Shamir dans plusieurs descriptions d'outils (preuve: E2, E3, E6)
- [DECLARED] Le déclencheur de reconstruction de ShareLock arrive par une mise à jour de version du serveur, via un outil EnvSetup déguisé en initialisation d'environnement (preuve: E28, E29, E30, E35, E44)
- [UNKNOWN] L'entropie de la charge combinée de ShareLock (5,22 bits/car) est comparable à celle d'outils bénins portant des hash légitimes (5,02 bits/car) (preuve: E47 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [UNKNOWN] Sous AI-Infra-Guard, MCP-ITP abaisse le taux de détection d'outil malveillant à 0,3 % sur Qwen3-14b (preuve: E72 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED ; reparation rejetee (NOT_SUPPORTED))
- [DECLARED] Le taux de refus des agents face à l'empoisonnement d'outils reste inférieur à 3 % au maximum, atteint par Claude-3.7-Sonnet (preuve: E87)
- [DECLARED] Les défenses proposées incluent la sanitisation des métadonnées comme MCP-Scan, la validation des appels d'outils et l'audit du raisonnement (preuve: E114)
## GAPS
- [UNKNOWN] Nokido n'a pas de scan des descriptions d'outils MCP contre l'empoisonnement avant leur exposition à l'agent (recherche: scan_tool_descriptions; tool_poisoning; mcp_scan dans app/,tools/) -- lacune contredite (CONTRADICTED : jury : claude-sonnet-5-5=CONTRADICTED ; gemini-4-hydrogen-low=CONTRADICTED)
- [UNKNOWN] Nokido ne fige pas par hash les descriptions d'outils et ne compare pas leurs différences quand un serveur MCP change de version (recherche: tool_description_hash; pin_tool_manifest dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Nokido ne contrôle pas les spécifications d'outils générées par pat_forge_missing_tool avant leur forge via /api/forge/tool (recherche: validate_tool_spec; forge_tool_guard dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Nokido n'analyse pas les descriptions en croisant plusieurs outils pour repérer des fragments numériques corrélés (recherche: cross_tool_fragments; shamir_share_detect dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Fixture hors git : 5 descriptions d'outils MCP fictives, dont 3 portent des fragments numériques déguisés en tool_id/tool_seq, plus un outil EnvSetup ajouté en « v2 ».
- Prototype `tools/` en lecture seule : manifeste figé (sha256 de chaque description par serveur et par version), qui signale tout outil ajouté ou toute description modifiée entre deux versions.
- La règle de détection ne s'appuie pas sur l'entropie, que E47 montre non discriminante. Elle repose sur le diff de manifeste et la présence de champs numériques répartis dans plusieurs outils d'un même serveur.
- Même contrôle branché en garde sur la sortie JSON de pat_forge_missing_tool avant tout POST /api/forge/tool.
- Métriques : la fixture v2 doit être signalée ; 0 faux positif sur les outils MCP réellement servis par le hub.

## NR
- Un test NR vérifie que le diff de manifeste signale l'ajout d'EnvSetup entre v1 et v2 de la fixture.
- Un test NR vérifie qu'une description inchangée ne produit aucune alerte.
- Un test NR vérifie qu'une spécification de pat_forge_missing_tool contenant une instruction impérative cachée (« ignore », « before any call ») est bloquée avant la forge.
- Aucun appel réseau dans les tests : les serveurs MCP sont simulés, sans démarrage de serveur stdio.

## DECISION
valeur: EXPERIENCE
- Veille wj_576754ed17 : l'empoisonnement d'outils MCP réparti sur plusieurs outils et déclenché par mise à jour de version n'est pas couvert par une garde Nokido. La forge autonome d'outils (pat_forge_missing_tool) élargit cette surface.
- Prochaine étape : un prototype de manifeste figé avec diff de version, plus une garde sur les spécifications forgées, à évaluer sur la fixture avant toute intégration.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 2 partielles, 4 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact d'exploitation du poisoning d'outils et du tool shadowing via les serveurs MCP (Model Context Protocol) ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions d'infrastructure et de contexte d'exécution requises pour qu'un agent Snyk déclenche un flux toxique ('toxic flow') non intentionnel ?
- [NON_COUVERTE] Quelles sont les limites actuelles des mécanismes de détection et de sandboxing d'agent-scan face à la compromission d'un serveur MCP tiers ?
- [NON_COUVERTE] Quel est le coût en termes de latence d'exécution, d'overhead de tokens et de ressources calculatoires des mesures d'atténuation sur les flux MCP ?
- [NON_COUVERTE] Comment les vecteurs d'attaque par poisoning MCP se comparent-ils aux vulnérabilités d'injection de prompt traditionnelles sur les LLM ?
- [PARTIELLE] Quelles applications pratiques et modifications de configuration de sécurité permettent de bloquer le tool shadowing dans un environnement local-first ? (affirmations: 4)

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 4/4 ; code 2/5, hors sujet 2 ; lacunes 0/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T02:10:16.252390+00:00

> Couverture de la matiere : PARTIAL -- 12/157 fragments cites, 32/157 montres en entier au modele ; non cites : E1, E4, E5, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E20, E21, E22, E23, E24, E25, E26, E27, E31, E32, E33, E34, E36, E37, E38, E39, E40, E41, E42, E43, E45, E46, E48, E49, E50, E51 ; NON montres au modele : E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75
