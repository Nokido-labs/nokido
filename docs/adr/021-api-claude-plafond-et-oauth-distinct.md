# ADR-021 : API Claude : plafond de dépense obligatoire, OAuth headless = identité distincte

**Date** : 2026-11-26
**Statut** : Acceptée
**Auteur** : Claude (rattrapage depuis les fiches owner)

## Contexte

Le 2026-11-20, la clé API Anthropic a été interdite partout (coût mesuré dans le budget headless) tandis que l'OAuth headless restait permis. Le 2026-11-24, la clé est rallumée avec plafond. Le 2026-11-26, l'interdit est levé explicitement.

## Décision

- `CLAUDE_HEADLESS` (clé API) est réactivable, avec un PLAFOND de dépense obligatoire, posé et lu (`sandbox/claude_headless_budget.json` ou équivalent), effort adapté à la taille (`forge_palier_effort`) ; plafond atteint = pause automatique, jamais de dépassement silencieux ; dépense dite à l'owner à chaque bilan.
- `CLAUDE_HEADLESS` et `CLAUDE_HEADLESS_OAUTH` restent deux provenances DISTINCTES : ne jamais basculer l'un en l'autre.
- Remplace l'interdit du 2026-11-20 (fiche `decision_plus_d_api_claude_oauth_permis_2026-11-20`, partiellement le 2026-11-24, puis entièrement le 2026-11-26). Le reste de cet interdit tient pour toute autre surface.

## Conséquences

- L'état courant (levée ou pause) est un fait d'exploitation ; seule la règle du plafond est durable.

## Preuve dans le code

- `app/forge_cli_harness.py:401` (`api_claude_interdite`) ; `config/claude_headless.json:2` vaut `false`.
- `tools/forge_task_executor.py:9638` (`_CLAUDE_BUDGET`, fichier de budget) ; `app/forge_cli_harness.py:299` (clé de jeton OAuth distincte).

Source : fiches `decision_api_claude_relevee_2026-11-26`, `decision_api_claude_rallumee_plafond_2026-11-24`, `decision_plus_d_api_claude_oauth_permis_2026-11-20`
