# Audit-prompts CLI Claude Code 2.1.319 -> 2.1.330 (29/11)

Déclencheur : rappel `[audit-prompts]` de `tools/claude_session_start.py`. Source : changelog ré-ingéré
(job_d9588e5b6c79, `claude_code_docs:code.claude.com/docs/en/changelog.md`). Extraction mécanique sans LLM
(job_c3b70054424f : 1 540 entrées, 954 touchant nos surfaces, 272 retrait/rupture/renommage), filtre serré
(job_9fa19dd7eb64 : 90 ruptures hors Remote Control/runner/Bedrock/IDE/Code Mode), jugement par Claude Code.
Surfaces croisées : CLAUDE.md (racine, Nokido), RULES_SHARED.md, MEMORY.md, settings.json, tools/hook_*.py.

## Ruptures qui touchaient nos hooks : vérifiées, sans effet

| Version | Changement | Chez nous | Verdict |
|---|---|---|---|
| 2.1.329 | Stop/SubagentStop : un script Monitor est listé `monitor`, plus `shell`, dans `background_tasks` | aucun hook ne lit `background_tasks` (grep tools/hook_*.py) | sans effet |
| 2.1.326 | `"decision": "block"` tient dans plus de cas : un hook qui en imprime toujours un peut bloquer | seul `hook_stop_attente_passive.py:346`, conditionnel (attente détectée) | sans effet |
| 2.1.323 | permission en erreur après un PreToolUse `allow` -> décidé comme sans hook | aucun hook ne rend `allow` | sans effet |
| 2.1.329 | Code Mode : un PreToolUse en ERREUR ne refuse plus ; `"onFailure": "block"` pour un garde | gardes non utilisés en Code Mode ; aucun `onFailure` posé | à câbler SI Code Mode adopté (geste owner, settings.json) |
| 2.1.328 | Code Mode : UserPromptSubmit ne voit plus la sortie des scripts -> PostToolUse `updatedToolOutput` | `hook_context_firewall.py` utilise déjà `updatedToolOutput` | sans effet |

## À connaître (pas d'édition de prompt)

- 2.1.326/2.1.327 : l'outil PowerShell demande ou refuse davantage, même en bypass ; `bash_guard` route déjà tout par le hub.
- 2.1.327 : Edit ne refuse plus « File has not been read yet » après compaction sur un fichier déjà lu en entier.
- 2.1.325 : `/loop` et les tâches planifiées demandent avant une skill qui déclare `allowed-tools` ou des hooks
  (`Skill(name)` dans `permissions.allow` pour l'autonome).
- 2.1.323 : client MCP v1 retiré (`MCP_SDK_GENERATION=v1` = v2 en compatibilité) : la conformité du hub au
  client v2 reste l'enjeu (cf. resultType tools/call, 27/11).
- 2.1.323 : modèle inconnu supposé 1M de contexte (plus 200K).
- 2.1.330 : les hooks de type prompt acceptent `haiku`/`sonnet` dans `model`.

## Dette mesurée par l'audit (hors prompts)

- RAG : la page changelog est ingérée 8 fois sous la même source (requête par `idx_rag_source`) : 1 183 (24/09),
  1 224 (26/09), 1 565 (15/10), 1 576 (16/10), 1 707 (06/11), 1 819 (16/11), 2 058 (26/11), 846 (29/11, `created_at`
  NULL). D'où les doublons, et le 2.1.330 introuvable avant ré-ingestion. Gel des anciennes versions = décision owner
  (précédent 26/09 : « garde la doc la plus récente » ; piège : ne geler aucun id de la version courante).

## Diff de prompts proposé

Aucun : aucune entrée ne contredit une consigne de CLAUDE.md, RULES_SHARED.md ou MEMORY.md.
