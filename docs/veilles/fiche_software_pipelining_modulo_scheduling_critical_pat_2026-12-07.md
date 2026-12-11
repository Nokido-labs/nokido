## PATTERNS
- Le modulo scheduling ordonnance une boucle interne à partir d'un graphe de dépendances et d'une table de réservation de ressources, puis cherche le plus petit intervalle d'initiation compatible.
- Une boucle pipelinée en logiciel se compose d'un prologue, d'un régime permanent et d'un épilogue.
- Twill pose l'ordonnancement comme un problème de solveur (ZLP via SCIP, SMT via Yices2). Il optimise ensemble le pipelining logiciel et la spécialisation de warps sur GPU Hopper et Blackwell.
- La normalisation des coûts réduit les comptes de cycles pour que le solveur reste traitable. Les opérations à latence variable sont placées sur un warp dédié.
- Les contraintes de capacité mémoire reposent sur une analyse de vivacité en SSA.

## NOKIDO_EXISTING
- [OBSERVED] `_drain_agent_messages` vide une file SQLite `agent_messages`. Chaque message suit le cycle claim, firewall, gemini_cli, réponse, puis marquage `read`. C'est un drain de messagerie, sans rapport avec l'épilogue d'une boucle pipelinée (source: tools/forge_gemini_autonomous_agent.py:590) (code: C1 @c98b54fef609)
- [UNKNOWN] `_hub_health` classe le hub en trois états : up, LENT sur délai dépassé, INJOIGNABLE (source: tools/claude_inbox_tick.py:44) (code: C2 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)
- [OBSERVED] `main` applique un patch sur une ancre unique. Il valide l'AST avant d'écrire, puis relit le fichier pour confirmer (source: tools/patch_notify_reveille_drain.py:94) (code: C3 @c98b54fef609)
- [OBSERVED] `_decode` délègue le décodage des blobs d'embedding à `forge_rag_engine` (source: tools/forge_embed_eco.py:53) (code: C4 @c98b54fef609)
- [UNKNOWN] `_module_github_app` est le point unique de résolution d'import, avec repli de `nokido_agent.app` vers `app` (source: app/forge_mcp_registry.py:58) (code: C5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=HORS_SUJET ; gemini-flash-lite-latest=SUPPORTED)

## EVIDENCE
- [DECLARED] Swing Modulo Scheduling produit des ordonnancements quasi optimaux en intervalle d'initiation, registres et nombre d'étages, pour un faible coût de calcul (preuve: E1)
- [UNKNOWN] Twill dérive automatiquement des ordonnancements optimaux de pipelining logiciel et de spécialisation de warps pour Flash Attention sur Hopper et Blackwell (preuve: E5 -- DESACCORD : jury en desaccord : claude-sonnet-5-5=SUPPORTED ; gemini-flash-lite-latest=CONTRADICTED)
- [DECLARED] Twill formule le problème comme un ZLP résolu par SCIP avec U=300 pour trouver des minima globaux en moins de 500 ms. (preuve: E30 -- PARTIALLY_SUPPORTED -- REPAREE)
- [DECLARED] Sur Blackwell, l'optimisation conjointe pipelining plus spécialisation de warps de Twill termine en 19 secondes et retrouve la stratégie de Flash Attention 4 (preuve: E38)
- [DECLARED] Les opérations à latence variable ou statiquement inconnue sont affectées à un warp désigné W_vl (preuve: E59)
- [DECLARED] La normalisation des coûts utilise un problème ZLP pour dériver des comptes de cycles réduits dont les ratios approchent les comptes d'origine (preuve: E60)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience. Nokido ne compile pas de kernels GPU et n'ordonnance pas de boucles d'instructions, donc rien ici n'a de point d'application.

## NR
- Aucun test de non-régression à ajouter : la décision ne modifie aucun code.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA. La veille wj_df1b2fd395 traite de compilation : modulo scheduling, Twill, spécialisation de warps sur GPU Tensor Core. Nokido orchestre des agents, des files SQLite, du RAG et le patch de code, et aucun organe cité ne relève de l'ordonnancement d'instructions.
- Le mot « drain » apparaît des deux côtés avec deux sens différents (file de messages côté Nokido, épilogue de boucle côté veille), ce qui ne constitue pas un recoupement.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quel est le mécanisme exact du modulo scheduling appliqué au software pipelining pour drainer la latence du chemin critique en 2026 ? (affirmations: 1)
- [NON_COUVERTE] Quelles sont les conditions microarchitecturales et de dépendance de données requises pour déclencher ce drainage de latence ?
- [PARTIELLE] Quelles sont les limites théoriques et pratiques de cette approche face au goulot d'étranglement des registres et des unités de calcul ? (affirmations: 1)
- [NON_COUVERTE] Quel est le coût en termes de surface de silicium, de complexité de compilation et de consommation énergétique induit par cette technique ?
- [NON_COUVERTE] Comment cette méthode se compare-t-elle aux approches traditionnelles d'ordonnancement dynamique par anticipation (out-of-order) ?
- [PARTIELLE] Quels cas d'usage industriels ou types de charges de travail spécifiques bénéficient concrètement de cette optimisation ? (affirmations: 2)

> Manifeste : modele claude-opus-5-5 ; code @c98b54fef609 ; preuves 4/5 ; code 3/5, hors sujet 0 ; lacunes 0/1 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T15:47:00.428132+00:00

> Couverture de la matiere : PARTIAL -- 6/60 fragments cites, 27/60 montres en entier au modele ; non cites : E2, E3, E4, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E31, E32, E33, E34, E35, E36, E37, E39, E40, E41, E42, E43, E44 ; tronques : E28 ; NON montres au modele : E29, E30, E31, E32, E33, E34, E35, E36, E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60
