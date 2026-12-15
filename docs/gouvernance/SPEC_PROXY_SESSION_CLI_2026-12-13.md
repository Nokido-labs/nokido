# Spécification — proxy de session CLI gouverné par le hub (2026-12-13)

Statut : **SPÉCIFIÉ, NON CODÉ**. Décision owner du 13/12 : « Spec maintenant, code après la CI ».
Origine : proposition de ChatGPT web (collée par l'owner), confrontée au code et corrigée sur deux points (§1).

## 1. Objet et corrections apportées à la proposition

Un lanceur `nokido cli -- <commande>` relaie fidèlement le terminal d'un CLI quelconque (Claude, Codex, AGY, Vibe,
OpenCode…) et présente **dans ce terminal** les décisions owner que le hub attend, sans que l'owner aille au tray.

Corrections retenues :

1. **Canal de décision = les ordres à décision de `forge_ordres_bureau`**, pas l'élicitation MCP. Mesure du 13/12 :
   Claude Code 2.1.346 ne rend pas la réponse MRTR (`config/mrtr_liste_blanche.json`, `sandbox/logs/mrtr.jsonl`).
   Le proxy devient un **troisième consommateur** (`CONSOMMATEURS`, aujourd'hui `TRAY`, `MASTER`) et hérite de toutes
   les décisions existantes (négociation du pare-feu, intégration critique, administration OAuth…), sans canal
   parallèle.
2. **Preuve d'humain** : un proxy piloté par un agent (mode non interactif) pourrait répondre seul. Une décision
   n'est valable que si elle vient d'un humain au clavier d'une console réelle de la session owner (PXY-SEC-*).

L'apport est d'ergonomie (décider sans quitter le terminal) : le tray reste le canal de référence et le repli.

## 2. Exigences

| Id | Exigence | Critère d'acceptation observable | Menace couverte |
|---|---|---|---|
| PXY-TRA-001 | Relais transparent : clavier, sorties ANSI, redimensionnement, Ctrl+C, code retour de l'enfant | un TUI (Claude Code) s'affiche et réagit à l'identique avec et sans proxy ; le code retour est celui de l'enfant | régression d'usage |
| PXY-TRA-002 | Aucun nouveau PTY : extension de `forge_cli_harness` (mode avant-plan) | aucun module PTY ajouté ; `_WinPtyBackend` réutilisé | doublon d'organe |
| PXY-TRA-003 | Aucune touche perdue ni dupliquée hors d'une décision | NR d'injection : N octets émis = N octets reçus par l'enfant | corruption de saisie |
| PXY-DEC-001 | Le proxy PREND une décision par la voie `ordres_bureau` (consommateur nommé) et la rend par `decider` | journal `logs/ordres_bureau.jsonl` : `pris` puis décision, consommateur = PROXY | canal parallèle |
| PXY-DEC-002 | Pendant une décision, la saisie n'est PAS transmise à l'enfant | NR : touches frappées pendant la décision absentes du flux de l'enfant | réponse détournée vers l'agent |
| PXY-DEC-003 | Affichage = libellé et paramètres fournis par le hub, jamais déduits de la sortie du CLI | aucune expression régulière sur la sortie de l'enfant dans le code du proxy | faux prompt affiché par un CLI |
| PXY-DEC-004 | Une décision non prise par le proxy (absent, non interactif) reste au tray | NR : proxy absent ⇒ le tray affiche la décision | décision perdue |
| PXY-SEC-001 | Décision acceptée seulement si stdin ET stdout sont une console réelle (pas de tube ni de fichier) | NR : stdin redirigé ⇒ le proxy refuse de prendre la décision | agent qui répond à la place de l'humain |
| PXY-SEC-002 | Le proxy tourne dans la session Windows de l'owner, avec son propre jeton de consommateur (comme le tray) | NR : jeton absent ou d'un autre compte ⇒ `decider` refuse | usurpation de consommateur |
| PXY-SEC-003 | La réponse vient du clavier, jamais du processus enfant | l'enfant n'a aucun descripteur vers l'entrée du proxy ; NR d'écriture par l'enfant | auto-approbation |
| PXY-SEC-004 | Refus, expiration, perte du hub, rejeu, ordre d'une autre session : jamais d'exécution | NR par cas ; perte du hub ⇒ rien n'est décidé | faux accord |
| PXY-SEC-005 | Les décisions restent soumises au sceau HMAC des paramètres | paramètres altérés ⇒ refus (`consommer_empreinte`) | altération avant décision |
| PXY-DEC-006 | Prise = RÉSERVATION bornée dans le temps, restituée au tray si le proxy disparaît ou se tait avant la décision ; pas de seconde file | NR : proxy qui prend puis meurt (ou dépasse le bail) ⇒ l'ordre revient dans la file et le tray le prend ; aucune file propre au proxy | décision orpheline (`prendre` retire l'ordre par `pop(0)`, `app/forge_ordres_bureau.py:540`) |
| PXY-DEC-007 | Exclusivité : un seul consommateur décide d'un ordre, y compris pendant et après une restitution | NR : course tray/proxy sur le même ordre ⇒ exactement une décision journalisée, l'autre refusée (« pris par un autre consommateur », `forge_ordres_bureau.py:915`) ; décision du proxy après restitution refusée | double décision, décision contradictoire |
| PXY-SEC-006 | Preuve de console : la saisie est lue par le proxy sur l'entrée d'une console interactive qu'il possède dans la session owner ; l'enfant reçoit son PROPRE canal ConPTY, jamais cette entrée. `isatty()` seul n'est pas une preuve. | NR négatifs : réponse issue d'un tube, d'un fichier, d'un argument, d'une variable d'environnement ou du processus enfant ⇒ irrecevable, ordre laissé au tray ; NR positif : saisie console ⇒ décision | agent ou enfant qui répond à la place de l'humain |
| PXY-SEC-007 | Identité de session : le consommateur PROXY présente un jeton authentifié lié à la session Windows de l'owner ; toute incertitude (jeton, session, console) laisse l'ordre au tray | NR : jeton d'une autre session ou illisible ⇒ `prendre` refuse, l'ordre reste au tray | usurpation du consommateur PROXY |

Note d'état (13/12, code vivant) : `CONSOMMATEURS = {"TRAY", "MASTER"}` (`forge_ordres_bureau.py:152`). Y ajouter
`PROXY` sans PXY-DEC-006/007 ouvrirait une course tray/terminal et une perte d'ordre si le proxy meurt après la prise.

## 3. Correspondance avec le code vivant

| Garantie | Organe | Emplacement |
|---|---|---|
| Lancement d'un CLI interactif | `forge_cli_harness.harness_for(interactive=True)` | `app/forge_cli_harness.py:471` |
| ConPTY | `_WinPtyBackend` | `app/forge_cli_harness.py:120` |
| Session PTY locale, redimensionnement | `LocalPTYSession` | `app/forge_pty_widget.py:408` |
| Consommateurs admis | `CONSOMMATEURS = {"TRAY", "MASTER"}` | `app/forge_ordres_bureau.py:152` |
| Prise et décision, appel du décideur | `forge_ordres_bureau` (prise, `decider`) | `app/forge_ordres_bureau.py` (~L900-945) |
| Sceau des paramètres | `consommer_empreinte` | `app/forge_ordres_bureau.py:345` |
| Décisions connues du tray | `DECISIONS_TRAY` (lit la source) | `tools/nokido_tray.py:80` |
| Décision de négociation du pare-feu | `_decideur_negociation` | `app/forge_mcp_registry.py` |
| Preuve d'identité du consommateur TRAY (« jeton propre, sujet prouvé ») | INCONNU | à localiser avant PXY-SEC-002 |
| Lanceurs à raccorder (`nokido_claude`, `nokido_codex`, `nokido_vibe`) | INCONNU | existence non vérifiée le 13/12 |

## 4. Preuve d'effet attendue

NR positif ET négatif pour chaque exigence, rouges sans le code ; puis mesure réelle : une négociation du pare-feu
déclenchée dans une session `nokido cli -- claude`, décidée au clavier du proxy, journal `ordres_bureau.jsonl` avec
consommateur PROXY ; et la même session lancée stdin redirigé, décision restée au tray.

## 5. Ordre de réalisation (après la CI de référence)

1. Localiser les deux INCONNU du §3.
2. PXY-TRA-* : mode avant-plan de `forge_cli_harness`.
3. PXY-DEC-* et PXY-SEC-* : consommateur PROXY de `forge_ordres_bureau` ; réservation/restitution (DEC-006/007)
   AVANT l'ajout de `PROXY` à `CONSOMMATEURS`. NR positifs et négatifs avant le branchement des lanceurs.
4. Mesure réelle : demande depuis Claude, affichage au terminal, réponse humaine, décision dans
   `logs/ordres_bureau.jsonl`, puis repli tray quand la console disparaît.
5. Code sécurité du consommateur PROXY (preuve de console, identité) en Rust de préférence (owner 13/12).
4. Raccorder les lanceurs existants.
