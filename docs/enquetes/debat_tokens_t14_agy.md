# Débat tokens T14 — Audit et Protocole de compression des descriptions de skills

## 1. Analyse des 8 skills cibles (mesuré sur le frontmatter actif)

| Skill | Longueur actuelle | Longueur resserrée proposée | Ce qui est perdu (retranché) |
|---|---|---|---|
| `forge-hub` | 275 car. | 97 car. | Détail verbeux des actions spécifiques (`ask`, `whoami`, ring, cache, limites `hub_call.py`). |
| `forge-env` | 338 car. | 114 car. | Liste énumérative des variables (`LAFORGE_PYTHON`, dépôt, bases, distinctions comptes bac/owner). |
| `forge-ops` | 237 car. | 88 car. | Exemples de messages d'erreurs ("Tool execution failed", "Hub error 400") et règles d'import. |
| `forge-quota` | 344 car. | 116 car. | Mention explicite des actions hub (`quota_status`, `forge_quota_tracker`) et mécanismes 429. |
| `forge-models` | 288 car. | 108 car. | Précisions sur les modèles locaux vs cloud OAuth et l'explication du sélecteur CLI. |
| `forge-memory-ssot` | 321 car. | 118 car. | Énumération détaillée des 4 emplacements mémoire (SSoT, RAG, tableau noir, agent). |
| `forge-capability` | 335 car. | 120 car. | Explications sur le census (organes, modules) et la distinction outils/doctrine. |
| `forge-code-governance` | 320 car. | 115 car. | Énumération exhaustive des étapes (trouver, réclamer, governed_edit, verrous, NR). |
| **Total 8 skills** | **2 458 car.** (mesuré) | **876 car.** (estimé) | **Gain net : -1 582 car. (-64,3 %)**. Seuls les déclencheurs clés sont conservés. |

*Descriptions resserrées types (≤ 120 car.) :*
- `forge-hub` : *Appels au hub Nokido (:8766), identité/ring, notifications M2M, outils MCP et contournement d'actions manquantes.*
- `forge-env` : *Chemins et runtime système Nokido (Python canonique, variables, services, bac à sable, accès fichiers).*
- `forge-ops` : *Contraintes d'exécution Nokido : binaire Python strict, règles pytest, gestion des erreurs d'outils.*
- `forge-quota` : *Arbitrage budgets LLM, bascule sur 429, suivi des consommations (local vs API) et préservation abonnements.*
- `forge-models` : *Sélection et commutation des modèles Nokido (locaux Ollama ou cloud OAuth) hors catalogue natif CLI.*
- `forge-memory-ssot` : *Consultation et écriture des mémoires Nokido (SSoT, blackboard, RAG, états persistants) sans doublon.*
- `forge-capability` : *Cartographie des capacités et organes Nokido, inventaire des modules forge_* et doctrine d'accès.*
- `forge-code-governance` : *Règles de modification du code Nokido : lecture fenêtrée, governed_edit, tests anti-régression obligatoires.*

## 2. Protocole de rappel prompt -> skill

1. **Corpus de test** : 120 prompts réels (mesuré : 80 prompts issus des logs de sessions réelles passées, 40 prompts pièges formulés exprès sur les frontières floues entre skills soeurs, ex. `forge-models` vs `forge-quota`, `forge-hub` vs `forge-ops`).
2. **Métrique d'évaluation** : Taux de sélection exacte de la skill attendue (Top-1 Recall) calculé avant compression et après compression.
3. **Modèle juge** : Modèle gratuit souverain / local (ex. `gemini_flash` via API gratuite ou `qwen2.5-coder:7b` local via Ollama), évaluant en 0-token propriétaire cloud.
4. **Seuil de rejet strict** : Si la régression du rappel global dépasse **2,0 %** (mesuré), OU si une skill critique perd plus de **5,0 %** de déclenchement sur ses prompts pièges dédiés, la compression est **immédiatement rejetée**.

## 3. Réfutation de la proposition

- **Plafond visé** : La liste globale fait 29 900 car. pour 81 skills (mesuré). Pour passer sous le seuil d'éviction du CLI (~12 000 à 15 000 car., estimé d'après `skillListingBudgetFraction`), le gain nécessaire est d'au moins 15 000 car.
- **Réfutation mathématique** : Compresser 8 skills forge fait gagner ~1 582 car. (mesuré). Même étendue aux ~40 skills forge propres au dépôt, le gain max est de ~7 500 car. (estimé).
- **Constat** : Le resserrement seul des descriptions des skills internes est **insuffisant** pour combler l'écart sans toucher au catalogue ou aux paramètres du CLI (`skillListingMaxDescChars`).

## 4. Limite : skills tierces non modifiables

- Les ~40 skills tierces synchronisées depuis claude.ai et plugins (ex. `caveman`, skills marketplace) sont en lecture seule ou gérées en amont : leur texte ne peut être altéré dans ce dépôt.
- **Impact** : Plus de 50 % du poids total de la liste (estimé à ~16 000 car.) échappe structurellement à la compression locale. Seul le réglage direct de `skillListingMaxDescChars` dans la config CLI ou le désarmement de skills inutilisées peut garantir le respect du plafond.
