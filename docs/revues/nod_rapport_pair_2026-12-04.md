# Rapport au pair — Nod agent autonome sur Nokido, nuit du 03 au 04/12/2026

Niveaux de preuve : DECLARED (code présent), OBSERVED (vu en état ou journal), TEST (banc ou sonde réelle),
EFFECT (effet constaté sur le système en service). Rien n'est poussé ; le fork Nod n'est pas publié.

## But visé (rappel)

Nokido détecte ses besoins (registre physiologique, producteurs = vérité). Nod, agent persistant autonome, les
perçoit sans polling imposé, réévalue de lui-même, décide (investiguer, agir, déléguer, attendre, s'abstenir) et
Nokido VÉRIFIE que l'état s'est amélioré. Nokido n'ordonne pas à Nod quand penser.

## Ce qui est établi cette nuit

| Maillon | Niveau | Preuve |
|---|---|---|
| Hub : `resources/list|read` + `subscriptions/listen` (2026-07-28), `nokido://besoins` = projection versionnée du diagnostic de santé (FRAIS / PERIME / ILLISIBLE dits), autorisation par URI, ring ≤ 1 | DECLARED + TEST | commits e5857bc6d, 56d6f7cb9, 2ee32d6d3 ; NR test_mcp_ressources_listen_nr |
| Transport du fork Nod (client MCP v2) contre le VRAI hub, identité NOD ring 1 | TEST | lecture `FRAIS` (16 lacunes) ; `mcp_listen_acknowledged {honored:1}` ; réveil `updated` émis par le hub ~60 s plus tard, sans polling |
| Bug du fork : `catalog()` perdait le drapeau `resources` renvoyé par `listTools` → `servers()` ne marquait rien → `watch()` inerte sur un vrai serveur (les tests passaient avec des serveurs simulés) | corrigé | fork 5ef9fe88 ; **NR manquant** (harnais Postgres requis) |
| Le Nod self-host (Docker) s'abonne à `nokido://besoins` | **EFFECT** | journal serveur Nod : `mcp_listen_acknowledged honored 1` |
| Nod → hub par outils (RAG) avec modèle fort servi par la passerelle Nokido | EFFECT | réponse citant de vrais chunks ; auth_events : principal NOD ring 1 accepté |
| Nod → n8n (MCP manuel), Assistant n8n → sandbox de code | EFFECT | `search_workflows` ; sandbox-api POST /executions 200 |

Correctifs côté Nokido pendant la nuit : a4658166f (un modèle mesuré nommé `fournisseur/modele` est servi par la
même voie directe avec ou sans outils), 04fd1c579 (veilleur Docker : consommateur déclaré n8n), 1c9cdb968
(conteneurs Nod déclarés Nokido au broker, choix owner). Nuit de référence 1 figée (T1, empreintes sha256),
perturbations signalées sans correction rétroactive.

## Ce qui n'est PAS encore constaté

1. Après `updated` : `triage.triageEvent` → `proactivity.signal` → tour de l'observateur de Nod (cadence propre
   ~5 min) → décision. Aucun journal ne le montre encore (le réveil n'est pas journalisé côté Nod : ILLISIBLE).
2. Fermeture de boucle : aucune mesure que l'action de Nod a amélioré `nokido://besoins` (révision suivante,
   lacunes résolues confirmées par le producteur).
3. Seconde connexion MCP de Nod (n8n) : `honored 0` — n8n n'honore pas d'abonnement ; à confirmer comme attendu.
4. Avertissement `pg` « client.query() when the client is already executing » au démarrage : origine à établir
   (possiblement le code d'écoute du fork).
5. `nokido/auto` (cascade gratuite) épuisé sur des requêtes Nod avec outils (~16 k jetons) : un modèle fort nommé
   est requis aujourd'hui.

## Questions au pair

1. Quelle preuve minimale et non ambiguë d'AUTONOMIE accepterais-tu pour la chaîne
   « changement de besoin → réévaluation → décision (y compris s'abstenir) » ? Où l'instrumenter dans Nod sans
   créer de registre parallèle (événement de triage ? trace de l'observateur ?)
2. Fermeture de boucle : comment Nokido doit-il relier une action de Nod à une amélioration mesurée sans que Nod
   déclare lui-même la résolution (contrat : seul le producteur confirme) ?
3. Le NR manquant du fork (catalog → watch sur vrai `servers()`) : un test d'intégration avec Postgres est-il la
   bonne forme pour la PR amont, ou un test de `catalog()` isolé suffit-il ?
4. Priorités suivantes que tu recommandes, dans l'ordre, pour atteindre le but (une seule active à la fois).
