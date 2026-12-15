# Spécification — arbre des capacités à rôles croisés (2026-12-13)

État : SPÉCIFIÉ, NON CODÉ (code après CI de référence verte, décision owner 13/12).
Demande owner (13/12) : « les clients de Nokido comme toi en cli ici doivent traiter l'information après passage de la
cognition et des mécanismes du corps de Nokido ; l'exécuteur et l'agent peuvent être Nokido, comme le cli peut déléguer
l'exécution et/ou être agent. La multiplicité des protocoles permet des croisements, il faut bien visualiser l'arbre des
capacités avec les compétences/droits accordés. »
Déclencheur : pid 21660 (`agy.exe`) pris pour une CI, puis identifié par sa seule parenté.

## 1. Modèle

Une action n'a pas UN auteur : elle a, à chaque SAUT, cinq attributs.

| Attribut | Question | Exemples |
|---|---|---|
| mandant | qui demande | owner, CLAUDE (client CLI), tâche planifiée, veille |
| agent | qui décide/raisonne | CLAUDE, ANTIGRAVITY, routeur LLM de Nokido, NOD |
| exécuteur | qui agit sur le système | hub (`run`, `run_job`, bac), exécuteur de tâches, CLI natif |
| protocole | par quel canal | MCP OAuth, MCP stdio, tâche (`tasks.db`), postal, ACP, HTTP direct, `run_job` |
| droits | ce que ce saut permet | ring, scopes OAuth, outils exposés, bac (compte, egress), worktree |

Un même acteur tient plusieurs rôles : Claude Code = mandant + agent, exécution déportée au hub ; AGY = agent, ses
appels hub exécutés par Nokido sous l'identité ANTIGRAVITY ; Nokido = exécuteur ET agent (routeur, veilles, Nod).
Toute information reçue par un client a d'abord traversé la cognition et les gardes du corps (introspect, mémoire,
membrane, firewall) : l'arbre le montre comme un saut, pas comme une donnée brute.

## 2. Exigences

| ID | Exigence | Critère d'acceptation observable | Menace couverte |
|---|---|---|---|
| ARB-001 | Un registre unique décrit, par acteur, les rôles qu'il peut tenir et, par (rôle, protocole), les droits accordés | un acteur sans entrée ⇒ `INCONNU`, jamais « tous droits » ; deux sources contradictoires ⇒ signalé | droits implicites |
| ARB-002 | Chaque saut journalisé porte mandant, agent, exécuteur, protocole, droits effectifs | rejouer une action CLI → `run_job` → bac : les 5 attributs lisibles à chaque saut | « X a fait Y » sans titre |
| ARB-003 | Un processus du corps se rattache à son saut (pid → tâche/job/session) dès le 1er niveau, sinon `INCERTAIN` dit | agy.exe enfant d'exécuteur ⇒ « ANTIGRAVITY tâche T via exécuteur » ; orphelin ⇒ `INCERTAIN`, pas `NON` | processus anonyme, faux positif d'admission |
| ARB-004 | Une session client ouverte par l'owner (sans exécuteur) se rattache à son identité OAuth par le jeton présenté | session Copilot/Claude locale ⇒ client_id + ring, pas « client du poste » | client indistinct |
| ARB-005 | Les droits effectifs d'un saut = intersection (ring, scopes du jeton, outils exposés, bac) ; jamais l'union | jeton à scope étroit sur ring large ⇒ scope gagne ; client sans scope ⇒ borné par le ring (2e fail-open OAuth) | élévation par croisement de protocoles |
| ARB-006 | Une vue génère l'arbre acteur → rôle → protocole → droits depuis le registre (pas écrite à la main) | registre modifié ⇒ vue régénérée identique ; écart vue/registre ⇒ NR rouge | doc qui ment |

## 3. Correspondance avec le code vivant

| Garantie | Organe | Fichier | État |
|---|---|---|---|
| Acteur, surface, canal, transport, ring, kind | registre des identités | `config/agent_identities.json` | EXISTE (rôles non explicités) |
| Ring → outils | gate d'outils | `tools/forge_tool_gate.py` | EXISTE |
| Client OAuth, scope, état | `forge_oauth_clients.verifier_acces` | `app/forge_oauth_clients.py:1411` | EXISTE ; 246/246 clients sans scope |
| Enfant d'exécuteur → agent + tâche | `identite_enfant_executeur` | `tools/forge_process_inventory.py` | FAIT 13/12 |
| Pouls d'exécuteur (agent, tâches, enfants) | `_ecrire_pouls` | `tools/forge_task_executor.py:839` | EXISTE |
| Pid → jeton OAuth (session locale) | — | — | INCONNU (à construire) |
| Saut journalisé à 5 attributs | journal du hub | INCONNU | À mesurer avant d'étendre |
| Vue générée de l'arbre | — | — | ABSENT |

## 4. Preuve d'effet attendue

NR positif ET négatif par exigence ; mesure réelle : l'arbre généré sur le poste vivant, et la chaîne du 13/12
(owner → CLAUDE → tâche → exécuteur AGY → agy.exe → hub `read`) reconstituée saut par saut depuis les journaux.

## 5. Ordre (après CI verte)

1. ARB-001 : expliciter les rôles dans `agent_identities.json` (extension, pas de second registre).
2. ARB-005 : intersection des droits ; ferme le 2e fail-open OAuth (client sans scope borné par le ring). Module de
   sécurité : Rust de préférence.
3. ARB-002/003/004 : attributs de saut, puis rattachement pid → jeton.
4. ARB-006 : vue générée (page du hub, à côté de la page Clients OAuth).
