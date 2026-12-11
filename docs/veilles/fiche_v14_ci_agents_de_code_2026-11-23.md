# Fiche de sortie — Veille V14 « CI pour agents de code : juge, contrat, réaffectation, gouvernance » (2026-11-23)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Contrat : PATTERNS → NOKIDO_EXISTING → EVIDENCE → GAPS → MINIMAL_EXPERIMENT → NR → DECISION. Pipeline B.
Veille digérée : wj_eec4c0cf14 (CI pour agents de code) ; arXiv 2607.12428 (*Trust but Verify? Uncovering the Security Debt of Autonomous Coding Agents*) ; Microsoft *Agent Governance Toolkit* (comparatif, sdk_gitingest).

## 1. PATTERNS

| Pattern | Source (passage réel) |
|---|---|
| Les agents de code autonomes introduisent des risques ciblés sur les chemins à fort impact, qui peuvent dépasser la revue humaine | arXiv 2607.12428 (résumé : « scoped security risks within high-impact file paths that can outpace traditional human review ») |
| Gouvernance des actions d'agents (identité, bac à sable) distincte de la validation de leur sortie | Agent Governance Toolkit, *COMPARISON.md* |

## 2. NOKIDO_EXISTING (mesuré le 23/11, job_26cf89ee0368 et journaux)

- Juge des livraisons, `tools/forge_task_executor.py` : `[HORS_CONTRAT]` (l. 5138) ; `servir_documents_cites` (l. 5997) ; `garde_livraison_contexte` (l. 6156) ; `_documents_cites_existants` (l. 6207).
- Repli : `_palier_par_defaut` (l. 10002), `_reaffecter` (l. 10696).
- Garde critique à l'intégration : `tools/forge_merge_gate.py:250` `_garde_critique_integration`.
- Création de tâches : colonne `from_ring` et `from_agent` dans `tasks` (`app/forge_mcp_registry.py:7001-7010`) — l'autorité du délégant est ÉCRITE ; aucune garde trouvée qui l'utilise pour refuser une création.

## 3. EVIDENCE (23/11)

| Élément | Niveau |
|---|---|
| `CONTEXTE_NON_SERVI` 2/2 sur CODEX : « 0 document(s) servi(s) » alors que la consigne par pointeur cite ~10 fichiers ; le juge refuse après 90 s de travail | **MEASURED** (`NokidoTaskExecutorCodex.log`) |
| Contrat `{"type":"commit","chemins":[]}` : tout fichier AJOUTÉ est `HORS_CONTRAT` (fiches V10-V14, L6, L7) ; un chemin listé devient obligatoire → un délégué a ajouté un commentaire inutile dans `nokido_hub.py` pour le « toucher » | **MEASURED** |
| Réaffectation silencieuse : lot 3 et fiches V10-V14 confiés à ANTIGRAVITY, exécutés par OPENCODE_GPTOSS ; la fiche V12 de GPTOSS citait des sources non ingérées et n'avait vérifié aucun existant | **MEASURED** |
| Un délégué en session (OPENCODE_GLM, ring 1) a créé par le hub une tâche à lui-même pour la même mission (`job_087617a6…`) | **MEASURED** |
| Un CRITICAL_FILE (`forge_mcp_registry.py`) livré par un délégué a été intégré par cherry-pick natif, hors garde critique | **MEASURED** |

## 4. GAPS

1. Recette de délégation incohérente : le service des documents et le juge ne lisent pas le même texte (consigne corrective `contexte_cite_non_servi_pointeur_20261123.md`, Claude headless job_3a02a044).
2. Sémantique du contrat inversée par rapport à l'intention : `chemins` vide = rien d'autorisé ; `chemins` listés = obligatoires.
3. Une tâche exigeant un exécutant outillé (MCP, vérification du code) peut être réaffectée à un modèle plus faible sans que le demandeur le sache.
4. Aucune garde contre la création de tâches par une session déléguée.

## 5. MINIMAL_EXPERIMENT

Rejouer le cas CODEX après le correctif : une consigne par pointeur citant 2 fichiers existants → manifeste « 2 servis », livraison acceptée. Puis une tâche marquée « exécutant outillé requis » : la réaffectation vers un modèle sans MCP est refusée et dite.

## 6. NR

- `contexte` : livré avec la consigne corrective.
- À écrire : `test_contrat_chemins_autorises_nr` (chemins = autorisés ; vide = tout ajout autorisé sous `docs/` ou `tests/`, à décider) ; `test_reaffectation_respecte_l_exigence_nr` ; `test_session_deleguee_ne_cree_pas_de_tache_nr`.

## 7. DECISION

1. Corriger la recette (en cours) avant toute nouvelle délégation qui cite des fichiers.
2. DÉCISION OWNER : sémantique du contrat `chemins` (autorisés ou obligatoires) et périmètre par défaut.
3. Exigence d'exécutant (« MCP requis », « pas de repli gratuit ») portée par la tâche et respectée par `_reaffecter`.
4. Interdire la création de tâches depuis une session déléguée, sauf `depend_de` explicite ; à inclure dans l'audit profond (`audit_contournements_hub_20261123.md`).
