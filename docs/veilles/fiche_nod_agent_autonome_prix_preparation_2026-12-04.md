# Fiche Pipeline B — Nod, agent autonome : préparation, prix, approbations, lenteur (2026-12-04)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Veille adoptée `wj_0e16f79185` (préfixe `github:n8n-io/nod/`). Nod tourne en local (Docker), branché sur la passerelle `:7777`, modèle `nvidia/nemotron-3.5-super-vl-120b-a12b` (NVIDIA NIM gratuit).

## 1. PATTERNS

- **Préparation automatique** (observateur, revues de sources, tâches qu'il lance) financée par une allocation dédiée : désactivée sur un nouveau profil, minimum 1 $ ; un usage sans prix API positif connu ne démarre pas.
- **Usage « plan »** : compté pour la préparation à son estimation de prix, jamais pour la limite mensuelle de dépense.
- **Approbations** : les outils MCP qui modifient (créer, exécuter, lire une exécution) demandent un accord, même sous consigne « d'une traite ».
- **Effort de raisonnement** : Nod ouvre ses sessions en `thinkingLevel` `high` par défaut, `low` pour les tâches allégées.

## 2. NOKIDO_EXISTING

- `tools/forge_openai_proxy.py:1033` — `_toolcall_passthrough` sert les appels avec outils de Nod ; `tools/forge_openai_proxy.py:1050` les appelle sans flux amont (pare-feu de sortie avant rendu) : retard d'AFFICHAGE, pas de temps total ajouté.
- `tools/forge_openai_proxy.py:821` — les jetons de raisonnement atteignent `token_usage` depuis `b85e10d53` (NR `tests/nr/test_passerelle_reasoning_tokens_nr.py:27`).
- `app/forge_llm_router.py:252` — le slot nemotron (`app/forge_llm_router.py:240`) déclare `context: 32000` alors que des appels de 122 367 jetons passent : donnée fausse, non appliquée.
- `app/forge_watch_agent.py:4049` — `adopter_ingere`, le geste qui rend cette digestion possible (veille adoptée, lecture bornée `app/forge_watch_agent.py:1254`).

## 3. EVIDENCE

- [DECLARED] « Plan usage counts toward preparation only at a known positive API-price estimate. A plan request without a known price does not start. » — source: github:n8n-io/nod/docs/src/content/docs/use/spending.md (fragment 9ed737f0afc7824d)
- [DECLARED] préparation automatique désactivée sur un nouveau profil, exige un modèle au prix connu — source: github:n8n-io/nod/docs/src/content/docs/use/schedules.md (fragment aa74a18c50a1f3f4)
- [OBSERVED] 250 appels nemotron de 02:20 à 08:33 : latence médiane 15 s, p90 45 s, max 112 s ; sortie médiane 1 502 jetons, plafond 8 192 atteint — source: job_b89dddfc2034 (token_usage, source passerelle_7777)
- [TEST_VERIFIED] sur un appel d'outil simple, l'effort de raisonnement ne change presque rien (défaut, high, low : 120 à 160 jetons, 1,2 à 1,7 s ; none : 61 jetons, 0,7 s), appel correct partout — source: job_8c8c78277319
- [TEST_VERIFIED] un point d'accès compatible qui annonce ses prix rend la préparation bornable (fork nod-contrib c3a7ac52) — source: cmd-472131dc4816, TAP ancien code 1 échec, correctif 2 succès
- [OBSERVED] rapport de Nod exact sur les faits (3 archivés, exécution 18, seuil 20 Mo/s) mais nœud sans lecture d'entrée, `null` classé OK, 3 exécutions au lieu d'une — source: copie de la base n8n du 04/12 (cmd-24e2303daab3, rapport_n8n.txt)
- [UNKNOWN] part du raisonnement dans les 1 502 jetons médians — source: aucune mesure avant b85e10d53, effective au prochain redémarrage de la passerelle

## 4. GAPS

- Option 3 de l'owner (tarif virtuel de régulation 1 $ par million, dans le seul périmètre de préparation, dépense API affichée 0 $) non implémentée dans le fork : la proactivité de Nod reste bloquée sur nemotron.
- Contexte du slot nemotron faux (32K déclarés, Nod en exige 64K).
- Les approbations empêchent une exécution d'une traite ; aucune pré-approbation configurée.
- Nod n'applique pas de lui-même « absent ⇒ ILLISIBLE » (UNKNOWN ≠ NO) dans le code qu'il écrit.

## 5. MINIMAL_EXPERIMENT

1. Redémarrer la passerelle (geste owner) puis lire `reasoning_tokens` sur 20 tours de Nod : attribuer les 1 502 jetons.
2. Dans le fork, appliquer le tarif de régulation au seul scope de préparation (même chemin que l'usage « plan » : coût réel nul, estimation positive) et constater un tour proactif.

## 6. NR

- Fork : appel nemotron gratuit autorisé avec budget virtuel positif et 0 $ réel ; épuisement et réservations concurrentes sans dépassement ni fausse dépense ; conversations manuelles jamais bloquées (exigences owner).
- Nokido : le slot nemotron déclare le contexte mesuré chez le fournisseur.

## 7. DECISION

valeur: EXPERIENCE

Implémenter l'option 3 dans le fork Nod avec ses NR, corriger le contexte du slot nemotron, puis constater un tour proactif ; la lenteur s'attribue après redémarrage de la passerelle, pas avant. Veille `wj_0e16f79185`.
