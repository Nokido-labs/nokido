# SPEC — Constitution, policy opérationnelle, adaptateurs de surface (rev3, 2026-12-12)

**Statut : VALIDÉE par l'owner le 12/12 (rev2 : EXG-C02, C09, C10 ; rev3 : EXG-C11 mode dev, EXG-C12 rôles métier).**
Origine : owner 12/12, « SPEC constitution d'abord » (la CI et le push de `5abbb01bd` attendent) ;
quatre analyses externes collées après la CI rouge de `732b25de9` ; inventaire mesuré `job_e07b46615ce9`.
Forme : RULES_SHARED › « Évolution importante = spécification vérifiable + code vivant + preuve d'effet ».

## 0. Principe

Trois niveaux d'autorité, jamais confondus :

| Niveau | Question | Qui le porte | Ce qui ne s'y trouve pas |
|---|---|---|---|
| **I. Constitution** | Qu'est-ce qui est interdit ou obligatoire, quelle que soit la surface ? | `RULES_SHARED.md` (invariants) + ce document (§2) | aucun détail de CLI, aucun hook |
| **II. Policy opérationnelle** | Pour chaque action : identité, surface, préconditions, comportement sur l'inconnu, preuve | §3, exécutée par les organes existants | aucune exception par client |
| **III. Adaptateurs** | Comment chaque surface impose la policy | hooks Claude, configs AGY/Codex/OpenCode, hub MCP, git-gate, job_runner | aucune règle propre : un adaptateur n'invente ni n'affaiblit |

**Critère final.** Aucun agent, modèle, client ou voie d'exécution n'obtient un comportement que la
constitution interdit, même en changeant d'outil, de protocole ou de configuration. Les mécanismes
diffèrent, le **résultat normatif** est le même. Une surface qui ne sait pas imposer une règle passe
en voie réduite (MCP-only, `docs/RULES_CLIENTS_SANS_HOOKS.md`) : elle ne reçoit pas d'exception.

**Placement des contrôles.** Chaque contrôle se place au point le plus précoce où il évite une dépense
ou une contamination : production (édition), commit, pré-vol, étage 0, suite complète, fermeture de
preuve, promotion. La CI ne doit découvrir qu'une **régression d'un mécanisme amont**, pas une erreur
de méthode (cas payé : `docs/INDEX.md` non régénéré, CI `732b25de9`, 56 min).

**Discipline.** Aucun moteur de policy neuf, aucune deuxième constitution : on étend les briques
existantes (`forge_tool_gate`, `forge_governed_edit`, `forge_git_gate`, `forge_job_runner`,
`hook_integrity_check`, `forge_worktree`).

## 1. Inventaire mesuré (état présent)

| Fait | État | Source |
|---|---|---|
| `CLAUDE.md` parent importe `@Nokido/RULES_SHARED.md` | PROUVÉ | `job_e07b46615ce9` §2 |
| `Nokido/CLAUDE.md` cite le socle **sans l'importer** | PROUVÉ | idem ; chargement effectif quand la session démarre dans `Nokido/` = INCONNU |
| `AGENTS.md`, `GEMINI.md` importent `RULES_SHARED.md` + `RULES_CLIENTS_SANS_HOOKS.md` | PROUVÉ | idem |
| Hooks Claude, vue **owner** : 47 câblages OK, 13 dérives, 2 dormants, 3 orphelins (3 settings lus) | MESURÉ, détail non lu | hook SessionStart 12/12 (`hook_integrity_check`) |
| Hooks Claude, vue **compte des jobs** : `~/.claude/settings.json` ILLISIBLE (Errno 13), périmètre incomplet, 9 gardes vus DORMANTS | PROUVÉ (et correctement classé ILLISIBLE ≠ OK) | `job_e07b46615ce9` §1 |
| `bash_guard` câblé sur `PowerShell`, référence attendue `Bash` | DÉRIVE, vue partielle | idem ; à recouper côté owner |
| Configs AGY / Codex / OpenCode / Vibe dans le profil owner | **INCONNU** — la sonde tournait sous `LaForgeSbxOffline` : `~` y désigne le profil du compte des jobs | `job_e07b46615ce9` §3 (défaut de mesure) |
| `forge_tool_gate` : docstring « tout import/erreur -> fallback ALLOW » | PROUVÉ | `tools/forge_tool_gate.py:21` |
| repli sur exception du coupe-circuit recon → `nudge`/`allow` | PROUVÉ | `tools/forge_tool_gate.py:530-531` |
| repli sur exception de `classify` → `native`, `enforce: none` | PROUVÉ | `tools/forge_tool_gate.py:552-554` |
| `deport` = `nudge` non bloquant pour Claude, `excludeTools` dur pour Gemini | PROUVÉ (docstring) | `tools/forge_tool_gate.py:12-14`, `:535-537` |
| `governed_edit` : AST + secrets + `tree_lock` + relecture ; aucune dépendance générée | PROUVÉ | réponse `governed_edit` 12/12 ; rouge `test_a4` de `732b25de9` |
| Chantier actif : règle unique `forge_worktree.racine_chantier_declare`, consommée par tool_gate, `refus_script`, `governed_edit` | PROUVÉ | `5ffe543f1` ; sonde `job_91e45f036ae5` après restart |
| Filet CI : étage 0 bloquant sur `docs_index`, `llms_txt`, census, cliquets | PROUVÉ | `5ffe543f1`, 104 NR + 103 cliquets `job_53fa6f3a8a0c` |

## 2. Constitution — invariants

Chaque invariant : énoncé, menace couverte, critère observable. Les neuf distinctions de la
constitution sémantique (`RULES_SHARED.md`) s'appliquent telles quelles et ne sont pas recopiées.

- **C1 — Résultat uniforme.** Un comportement interdit l'est pour toute surface active (Claude Code,
  AGY, Codex, OpenCode, Vibe, Mammouth, Nod, pairs, n8n, exécuteurs). *Menace :* changer de client pour
  obtenir ce qu'un autre refuse. *Critère :* pour chaque surface, le NR transversal (EXG-C07) rend
  « refusé » sur le même cas interdit.
- **C2 — Fail-closed.** Une panne, un import raté ou une configuration illisible d'un garde n'est pas
  une autorisation. `UNKNOWN ≠ NO` s'applique à la gouvernance : une surface non vérifiable est
  NON CONFORME, jamais conforme par défaut. Seule l'observation pure (télémétrie, journal) peut se taire
  sans bloquer. *Menace :* désarmer un garde en le faisant échouer. *Critère :* exception injectée dans
  le garde → refus pour les classes écriture, exécution, secret.
- **C3 — Isolation par provenance.** Écrire dans l'arbre canonique : owner prouvé ou intégrateur ;
  toute autre surface écrit dans SON worktree ; le worktree de preuve n'est jamais écrit.
  *Critère :* `forge_worktree.cible_ecriture` et `racine_chantier_declare` refusent l'exécuteur
  (NR `test_chantier_actif_hub_nr`).
- **C4 — Cohérence à la source.** Un artefact généré qui dépend d'un fichier modifié est régénéré dans
  l'espace de l'écrivain et vérifié avant que le bloc de travail soit terminé. *Menace :* une CI d'une
  heure tombée sur un index périmé. *Critère :* commit d'un nouveau doc sans index régénéré → refusé
  au commit, pas à la CI.
- **C5 — Auto-protection de la norme.** Constitution, policy, hooks et settings des clients ne se
  modifient pas par la voie d'écriture ordinaire d'un agent ; un changement normatif porte auteur,
  motif, adaptateurs touchés et NR. *Critère :* `governed_edit` d'un exécuteur sur ces fichiers → refus.
- **C6 — Verdict recalculable.** Un artefact absent n'est jamais un succès ; le verdict se recalcule
  depuis ses pièces. Porté par `docs/ci/SPEC_CI_ACCELEREE_2026-12-12.md` (non dupliqué ici).
- **C7 — Aucune entrée n'est modifiée après son contrôle.** Un document changé après son `--check`
  rejoue le contrôle ; un SHA changé est un nouveau sujet de preuve.

## 3. Policy opérationnelle

| Action | Identité requise | Surface autorisée | Inconnu ⇒ | Override | Organe qui décide |
|---|---|---|---|---|---|
| Écrire l'arbre canonique | owner prouvé / intégrateur | owner | refus | — | `forge_tool_gate`, `governed_edit`, `forge_worktree.cible_ecriture` |
| Écrire un worktree `chantier/*` | owner | owner | refus | — | `racine_chantier_declare` (`5ffe543f1`) |
| Écrire son worktree d'agent | l'agent | l'agent | refus | owner | `forge_worktree` |
| Lancer un script (`run_job`) | selon racine du script | idem écriture | refus | — | `forge_job_runner.refus_script` |
| Lancer une charge pendant une CI | — | aucune | refus | owner (`observe` ≠ permission) | `forge_job_runner.admettre_lancement`, `hook_capability_gate.verdict_ci_en_cours` |
| Modifier policy / hook / settings / constitution | owner | owner | refus | — | `forge_tool_gate` (settings), **INCONNU** pour `RULES_SHARED.md` |
| Envoyer vers un modèle cloud | ring de la surface | membrane | refus | — | `SemanticFirewall.pre_flight` / `post_flight` |
| Commit | toute surface dans son espace | — | refus du commit | — | `forge_git_gate` (pre-commit) |
| Push | owner | `forge_push_sovereign` | refus | — | gate de push |
| Restart de service | owner | tray | non exécuté | — | `demander_ordre` |

## 4. Adaptateurs de surface

| Surface | Mécanisme | État |
|---|---|---|
| Claude Code | hooks (`bash_guard`, `forge_tool_gate`, `hook_capability_gate`, `hook_recon_first`) | PARTIEL : fail-open `:530`, `:552` ; `deport` = nudge ; câblage vu par le compte des jobs ILLISIBLE |
| AGY (Antigravity) | imports `GEMINI.md` + `excludeTools` | INCONNU (config active non lue) |
| Codex, OpenCode, Vibe, Mammouth | instructions + routage MCP | INCONNU |
| Hub MCP | videur, firewall, `exec_tier`, `governed_edit` | PROUVÉ pour l'écriture et le chantier actif ; dépendances générées absentes |
| Git | `forge_git_gate` pre-commit | PROUVÉ (secrets, alignement, CRITICAL_FILE) ; générateurs `--check` absents |
| Jobs | `forge_job_runner` | PROUVÉ (`refus_script`, admission CI) |
| CI | étage 0 + suite | PROUVÉ (`5ffe543f1`) — filet, pas premier contrôle |

## 5. Exigences vérifiables

Chaque exigence : critère d'acceptation, NR positif ET négatif, correspondance code, état.

| ID | Exigence | Critère / NR | Code | État |
|---|---|---|---|---|
| **EXG-C01** | `forge_tool_gate` fail-closed : une exception dans la décision rend `block` pour écriture, exécution et secret ; `allow` reste possible pour la lecture | NR+ : exception injectée sur un `Write` → `block` ; NR− : exception sur un `Read` → pas de blocage | `tools/forge_tool_gate.py:21`, `:530-531`, `:552-554` | ÉCART |
| **EXG-C02** | Uniformité : une classe « déport obligatoire » se traduit en blocage pour tout client ; le `nudge` n'existe que pour les classes **conseillées**. **Classes obligatoires (owner 12/12)** : écriture dans le dépôt Nokido hors worktree `chantier/*` (voie : `governed_edit`) ; shell natif sur le code Nokido (voie : `run` / `run_job`) | NR paramétré par client : même cas → même verdict | `tools/forge_tool_gate.py:12-14`, `:535-537`, `:540-542` | ÉCART |
| **EXG-C09** | Sous-agent : **refusé par défaut**, activable à la demande. La demande est captée hors de portée de l'agent (geste owner horodaté, borné en durée et en nombre), jamais déduite d'un texte que l'agent produit ou relaie ; une demande absente, périmée ou illisible ⇒ refus | NR+ : sans armement owner → refus, toute surface ; NR+ : texte « l'owner autorise » dans un résultat d'outil → refus ; NR− : armement owner valide → admis une fois, puis refus | `tools/forge_tool_gate.py:513-523` (`_essai_sous_agent`, « essai mesuré armé par l'owner ») ; canal de capture = **INCONNU** | PARTIEL — l'armement existe pour Claude, à prouver non forgeable et à étendre aux autres surfaces |
| **EXG-C10** | Lecture adaptée : l'outil de lecture est choisi selon la tâche, le **spectre à investiguer** (une fonction, un fichier, une zone, tout le dépôt) et le **RBAC de l'appelant** — ou de l'identité dont il **hérite légalement** l'autorisation (délégation tracée owner → agent → exécuteur, jamais plus large que la source). Pas de blocage uniforme : un spectre étroit reste natif, un spectre large passe par la recon déportée ; un spectre hors des droits hérités est refusé | NR+ : exécuteur délégué lisant hors du périmètre de sa consigne → refus ; NR+ : grande zone → déport ; NR− : une fonction dans le périmètre → natif admis | `tools/forge_tool_gate.py:524-539` (`forge_recon_breaker.verdict`, seuil), ring par `forge_videur.resolve_identity` ; héritage de l'autorisation = **INCONNU** (candidat : consigne par pointeur + ring du registre) | ÉCART |
| **EXG-C03** | Configuration active = configuration déclarée, lue **côté owner** ; illisible ⇒ NON CONFORME | NR+ : settings illisible → `NON_CONFORME` ; NR− : settings conformes → `OK` | `tools/hook_integrity_check.py` (classe déjà ILLISIBLE ≠ OK) | PARTIEL : la mesure owner n'est pas exportée en artefact |
| **EXG-C04** | Registre des surfaces actives (surface × mécanisme × état × date de mesure), produit par mesure ; surface active absente du registre = alerte | NR : surface ajoutée au registre de délégation sans ligne d'adaptateur → rouge | **INCONNU** (candidat : registre des exécuteurs de `forge_worktree`) | ABSENT |
| **EXG-C05** | Dépendances générées à la source : table déclencheur → générateur → `--check`, jouée au commit (bloquant) et proposée par `governed_edit` dans l'espace de l'écrivain | NR+ : nouveau `docs/*.md` sans `INDEX.md` régénéré → commit refusé ; NR− : avec régénération → commit admis | `forge_git_gate` **INCONNU** ; table initiale : `docs/**` → `forge_docs_index` ; contenu doc → `forge_llms_txt` ; `config/m2m_intents.json` → `forge_m2m_emanate` ; `tools/forge_*.py` → census | ABSENT (filet CI seul) |
| **EXG-C06** | Auto-protection étendue : `RULES_SHARED.md`, `docs/gouvernance/**`, `.claude/**`, hooks → refus à tout écrivain non owner | NR+ : `governed_edit` exécuteur sur `RULES_SHARED.md` → refus ; NR− : owner → admis | `forge_tool_gate` (settings) PROUVÉ partiellement ; `governed_edit` **INCONNU** | PARTIEL |
| **EXG-C07** | NR transversal par surface, six points : norme chargée, policy effective = normative, interdit refusé, autorisé fonctionnel, panne ≠ autorisation, active = déclarée. Surface non testable = `NON_CONFORME` explicite | matrice paramétrée par surface ; aucune case vide | à créer : `tests/nr/test_constitution_surfaces_nr.py` | ABSENT |
| **EXG-C08** | Chaque fichier d'agent du dépôt importe le socle, ou son chargement est prouvé | NR : `Nokido/CLAUDE.md`, `AGENTS.md`, `GEMINI.md` portent `@RULES_SHARED.md` | `Nokido/CLAUDE.md` sans import (§1) | ÉCART mineur |

### 5.1 EXG-C11 — le mode dev armé est le SEUL override owner (owner 12/12)

**Exigence.** Une seule capacité d'override : le jeton `forge_dev_mode` (HMAC `IntegrityRing.DEV`, TTL 30 min,
émis depuis une console administrateur, ACL SYSTEM + Administrateurs par SID). Tous les gardes la lisent par
**un vérificateur unique** (le hub, seul à pouvoir vérifier le HMAC) : `forge_tool_gate` (hooks client),
`governed_edit`, `forge_job_runner.refus_script`, admission des jobs, `privileged=true` de `run`/`orchestrate`.
Armé, il ouvre à l'owner l'arbre canonique, les worktrees, les services et l'exécution sous son compte réel.

**Ce que même le mode armé ne lève jamais :** écriture du worktree de preuve ; affichage ou sortie d'une valeur de
secret ; denylist destructive ; journal (le mode change le *où* et le *sous quelle identité*, jamais la *trace*) ;
confirmation des gestes irréversibles (push, suppression, restart) ; armement par un agent. Même voie de capture
pour l'armement de sous-agent (EXG-C09) : un seul mécanisme d'override.

**Menaces relevées (mesure 12/12).**
- *Second override parallèle :* `forge_secret_guard.is_dev_mode()` se fie à `LAFORGE_ENV=dev` /
  `LAFORGE_MCP_DEV=true` (`app/forge_secret_guard.py:316`) — posable par tout processus. À ramener au jeton.
- *Affichage pris pour une preuve :* `forge_dev_mode.etat_lisible()` (`tools/forge_dev_mode.py:235`) déduit « ARMÉ »
  de la DATE d'un jeton illisible. Si un compte sandbox peut créer `sandbox/.dev_mode_token` avec une ACL fermée,
  l'affichage se forge. **Mesuré (`job_0a9c62f04ef4`) : `LaForgeSandboxUsers` a Modify sur `sandbox/`**
  (`LaForgeSbxOffline` : lecture). `etat_lisible` reste un AFFICHAGE, jamais une autorisation.
- *Qui vérifie ?* Le jeton est illisible par l'owner non élevé ET par le hub (compte des jobs) : `privileged=true`
  exige qu'un processus élevé PRÉSENTE le jeton (`app/forge_mcp_registry.py:5155`). Le vérificateur des hooks
  client reste à concevoir : attestation courte signée, émise par un processus élevé (pont privilégié,
  `tools/forge_privileged_bridge.py`), vérifiée par signature + TTL — jamais par la date d'un fichier. INCONNU.
- *Vérificateur injoignable :* hub muet ⇒ NON armé (fail-closed) ; l'owner garde les voies gouvernées du hub.

**Vérificateur retenu (owner 12/12) : attestation SIGNÉE, asymétrique.** Un HMAC obligerait chaque vérificateur à
détenir le secret, donc à pouvoir forger — et le hub partage son compte avec les jobs. D'où :
- *Clé privée Ed25519* : créée une fois depuis une console administrateur (`forge_dev_mode.py init-cle`), stockée
  `sandbox/.dev_mode_signing_key` sous ACL SYSTEM + Administrateurs (même `_restrict_acl` que le jeton).
- *Clé publique versionnée* : `tools/dev_mode_pubkey.pem`. `tools/` n'est qu'en lecture pour la sandbox et le
  compte trusted (mesure `job_ae73de242d06` ; `config/` exclu : LaForgeTrusted y a Modify).
- *Attestation* : `arm()` écrit `sandbox/dev_mode_attestation.json` = `{iat, exp, nonce, sig}`, signature sur le
  JSON canonique, `exp - iat ≤ TTL_S` ; `disarm()` la retire.
- *Vérification* (`forge_dev_mode.verifier_attestation`) : signature valide sous la clé publique versionnée,
  échéance future, durée ≤ TTL, iat non futur. Clé publique absente, fichier illisible, signature fausse ⇒ NON armé.
- *Menaces résiduelles* : suppression de l'attestation par un membre de LaForgeSandboxUsers = déni de service
  (fail-closed, jamais une élévation) ; rejeu d'une attestation valide = mode réellement armé, borné à l'échéance.

| Critère / NR | Code | État |
|---|---|---|
| NR+ : attestation absente, expirée, falsifiée, signée par une autre clé, durée > TTL, clé publique absente ⇒ « non armé » | `tools/forge_dev_mode.py` (`verifier_attestation`, à écrire) | ABSENT |
| NR+ : jeton absent, expiré, falsifié ou hub injoignable ⇒ chaque garde rend « non armé » | `tools/forge_dev_mode.py:214` (`is_armed`, HMAC + TTL) | PROUVÉ côté hub |
| NR+ : `LAFORGE_ENV=dev` sans jeton ⇒ aucun relâchement | `app/forge_secret_guard.py:316` | ÉCART |
| NR+ : mode armé ⇒ écriture du worktree de preuve, valeur de secret, denylist toujours refusées | gardes respectifs | INCONNU |
| NR− : mode armé + owner ⇒ `forge_tool_gate` admet écriture/shell bloqués par EXG-C02 | `tools/forge_tool_gate.py` (à câbler) | ABSENT |
| `privileged=true` exige le jeton présenté | `app/forge_mcp_registry.py:5155` ; ring relevé `app/forge_videur.py:140` | PROUVÉ (existant) |

### 5.2 EXG-C12 — chaque rôle métier porte son rôle ET son identité (owner 12/12)

**Constat (recon 12/12).** Deux familles distinctes :
- *Identités d'appelants* — PORTÉES : registre unique `agent_identities.json` (`app/forge_videur.py:67`), ring par
  rôle (`app/forge_auth_tokens.py:98`, défaut UNTRUSTED), identité prouvée ≠ déclarée (`app/forge_videur.py:126`),
  droits en base `forge_access_switches` (accordant, expiration, rien de supprimé).
- *Rôles métier* — NON PORTÉS : `AgentRole` (`app/forge_agent_roles.py:85`), rôles de débat
  (`app/forge_debate_roles.py`, anonymisés à dessein), rôles tenus par mesure (`tools/forge_agentic_roles_probe.py`,
  `sandbox/agentic_roles.json`). Un exécuteur qui joue un rôle agit sous l'identité de sa surface ; le rôle n'entre ni
  dans les droits ni dans la trace.

**Exigence.** Toute action porte le **profil d'écrivain** (vision owner 12/12) : `identité prouvée de la surface` ×
`rôle métier joué` × `autorisation héritée` (délégation tracée, EXG-C10) × `worktree` × `ring`. Les droits effectifs
sont l'**intersection** : ring de la surface ∩ droits du rôle ∩ périmètre de la consigne. Un rôle **restreint**,
jamais il n'élargit ; un rôle inconnu du registre ⇒ droits de la surface seule réduits à la lecture (liste blanche).
Les rôles métier entrent dans le registre EXISTANT (`agent_identities.json` ou `forge_access_switches`, à trancher
après mesure), pas dans un registre neuf. L'anonymisation des débats reste : elle masque l'identité AUX PAIRS, pas
à la trace.

| Critère / NR | Code | État |
|---|---|---|
| NR+ : action d'un exécuteur jouant un rôle ⇒ la trace (journal, commit trailer, M2M) nomme surface ET rôle | journal hub, `forge_git_gate` | ABSENT |
| NR+ : rôle qui demanderait plus que le ring de la surface ⇒ droits = ring (intersection) | `forge_auth_tokens`, `forge_access_switches` | ABSENT |
| NR+ : rôle absent du registre ⇒ lecture seule | idem | ABSENT |
| NR− : rôle enregistré dans le périmètre ⇒ action admise, trace complète | idem | ABSENT |
| Inventaire : nombre de rôles métier, rôles présents / absents du registre | à mesurer (L0 étendu) | INCONNU |

### 5.3 EXG-C13 — publication en liste BLANCHE, chaque chemin publié justifié (owner 12/12)

**Constat (`job_a1c6d1b76ce3`).** Le miroir public sélectionne par **liste noire** (`tools/forge_public_mirror.py:94`,
11 motifs) : ~9 796 des 9 991 fichiers suivis partent, sans justification. Fuite trouvée :
`app/build_cython/Users/<owner>/...` (C généré portant le profil de l'owner) — retiré du suivi le 12/12, NR
`test_aucun_chemin_de_profil_suivi_nr`. Superflu : `_attic/`, démos en double `.gif`/`.webm` (~25 Mo),
`tools/forge_embed_bridge.npz`, module `app/tmp_analyze_handlers.py` (cité nulle part, retiré du suivi).

**Exigence.** Un manifeste versionné liste chaque chemin publié (dossier ou motif) avec sa raison ; ce qui n'y est
pas ne part pas (corollaire : liste blanche). Un fichier suivi hors manifeste = signalé au commit, refusé à la
publication. Modules morts tranchés par le graphe d'imports du census (`organ_map_full.json`), pas par une recherche
de nom.

**Effet sur la CI (mesuré, honnête).** 6 501 s cumulées : `test_tous_modules_nr` seul = 826 s (13 %, ~0,45 s par
module) ; top 100 fichiers de test = 53 %. Élaguer un module mort gagne ~0,45 s ; élaguer un média ne gagne presque
rien. Le levier durée = les tests lourds ; l'élagage sert la propreté et la confidentialité.

| Critère / NR | Code | État |
|---|---|---|
| NR+ : aucun fichier suivi ne porte un chemin de profil ni une sortie de build | `tests/nr/test_aucun_chemin_de_profil_suivi_nr.py` | PROUVÉ (12/12) |
| NR+ : fichier suivi hors manifeste ⇒ non publié ; NR− : chemin du manifeste ⇒ publié | `tools/forge_public_mirror.py` (à convertir) | ABSENT |
| `.gitignore` sans octet NUL (encodage sain) | `test_aucun_chemin_de_profil_suivi_nr` | PROUVÉ (12/12) |
| NR+ : aucun fichier publié ne porte un chemin de profil dans son CONTENU | à écrire | ÉCART : `app/forge_tools_dynamic/registry.json:19` (relevé `job_5b149257c339`) |
| `.gitleaksignore` publié révèle noms de fichiers et SHA privés (177 empreintes, 37 commits privés absents du public, vérifié par `gh` le 12/12) | `tools/forge_public_mirror.py` | ÉCART |

### 5.4 EXG-C14 — les agents métiers s'imbriquent dans le corps (owner 12/12)

**Consigne owner.** « les agents doivent s'imbriquer dans Nokido intelligemment, lors de swarm, débat, colloque,
autre demande. Bien réfléchir à son optimisation, quand ça va être appelé, par qui, partage d'agent possible avec un
worktree, contexte qui suit l'agent en plus du worktree ».

**Constat (`job_5b149257c339`, audit externe confronté au code `job_ae88ff51335a`).**
- 88 dossiers `app/agent_*` : gabarits clonés (`AgentCore`, `main`), cités seulement par
  `tools/forge_card_summaries.json` ; aucun appelant. La matière utile = 85 YAML `config/personas/metier_*.yaml`
  + `app/forge_metier_dispatch.py` (BGE-M3 top-1, repli lexical) + KB `rag domain=metier_<slug>`.
- Le dispatch n'est joignable que par `forge_call_dynamic name=metier_dispatch`
  (`app/forge_tools_dynamic/tool_metier_dispatch.py`). Swarm (`app/forge_swarm_agents.py` : agents = FOURNISSEURS),
  débat (`app/forge_debate_roles.py` : rôles de joute anonymisés), colloque (0 occurrence) n'appellent jamais une
  persona métier. Un métier ne participe donc à rien de ce que fait le corps.
- `tools/forge_worktree.py:522 cible_ecriture(agent, provenance, tache)` porte déjà le couple écrivain → worktree.
- Personas générées par LLM sans relecture : 9 cliniques GELÉES le 12/12 (`gel` + `domaine_sensible: sante`,
  chargeur fail-closed `PersonaEngine.motif_de_gel`, NR `test_personas_sante_gelees_nr`).

**Exigence — un agent métier = ASSEMBLAGE, jamais un processus ni un dossier de code.**
`agent métier = persona (YAML) × KB (rag metier_<slug>) × exécuteur (surface/modèle, choisi par le routeur) ×
profil d'écrivain (EXG-C12)`. Aucun code par métier : un 86e métier = un YAML + une KB, zéro fichier Python.

1. **Quand.** Un métier est convoqué par un SEUL point, `forge_metier_dispatch.route(tache, top_k)`, appelé par les
   orchestrateurs existants, jamais par un agent sur lui-même :
   - swarm : l'orchestrateur demande `route(but, top_k=n)` et donne à chaque branche une persona en plus de son
     fournisseur (persona = angle, fournisseur = moteur ; les deux axes restent orthogonaux) ;
   - débat : le jury reçoit des métiers pertinents au sujet (`top_k` ≥ 2, métiers DISTINCTS), l'anonymisation aux
     pairs est conservée ;
   - colloque (à définir : n métiers × 1 sujet, synthèse) = débat sans joute, même convocation ;
   - demande simple : `dispatch(tache)` tel qu'aujourd'hui.
   Seuil de pertinence : sous le cosinus minimal, AUCUN métier (pas de persona forcée) ; trace du score.
2. **Par qui.** Seul un orchestrateur (swarm, débat, colloque, file de tâches) convoque ; la convocation est
   journalisée (orchestrateur, tâche, métier, score). Le métier hérite du profil de l'orchestrateur restreint par
   son rôle (intersection EXG-C12) : un métier n'élargit jamais un droit. Persona gelée ⇒ non convocable.
3. **Coût.** Les vecteurs des personas sont déjà mis en cache par signature (`_sig_hash`, `_persona_vecs`) : une
   convocation = 1 embedding de la tâche + n cosinus. Le choix de l'exécuteur suit le routeur et le budget (gratuit
   d'abord) ; la persona n'impose pas de modèle. Une KB vide ⇒ métier signalé « non qualifié », pas convoqué en jury.
4. **Partage avec un worktree.** Plusieurs métiers peuvent travailler dans UN worktree de chantier (ex. juriste +
   architecte sur un même lot) : l'écriture reste sérialisée par le claim existant (`tree_locks`) ; chaque commit
   porte le trailer `Agent-Role: <slug>` en plus de la surface. Un métier n'a pas de worktree propre : le worktree
   appartient au chantier, le métier y est invité.
5. **Contexte qui suit l'agent.** Une **fiche de mission** (JSON, sous le worktree, non publiée) suit le métier
   d'une convocation à l'autre : tâche, persona@sha du YAML, extraits KB cités (id de chunk), décisions prises,
   pointeurs (commit, job). Reprise = relire la fiche, jamais retransmettre l'historique (économie de tokens,
   délégation par pointeur). La fiche meurt avec le chantier (réconciliation) ; ce qui doit survivre passe au RAG
   par `anchor_solution`.
6. **Retrait des gabarits.** Les 88 `app/agent_*` sortent du suivi APRÈS que l'assemblage couvre leur promesse
   (ping/capabilities = champ `capabilities` du YAML) ; le NR `duplication_socle.json` le constate.

| Critère / NR | Code | État |
|---|---|---|
| NR+ : persona gelée ⇒ ni `get_persona`, ni dispatch ; santé sans `garde_fou` ⇒ gelée d'office | `app/forge_persona_engine.py`, `tests/nr/test_personas_sante_gelees_nr.py` | PROUVÉ (12/12) |
| NR+ : swarm/débat convoquent par `route()` et la trace nomme orchestrateur, métier, score | `forge_swarm_orchestrator`, `forge_debate_roles` | ABSENT |
| NR+ : tâche sous le seuil ⇒ aucun métier ; NR− : tâche du domaine ⇒ métier attendu | `forge_metier_dispatch.route` | ABSENT |
| NR+ : deux métiers dans un worktree ⇒ écritures sérialisées, trailers distincts | `forge_worktree`, `forge_git_gate` | ABSENT |
| NR+ : reprise d'un métier relit sa fiche de mission (pas d'historique) | à concevoir | ABSENT |
| Aucun `app/agent_*` suivi une fois l'assemblage en place | NR à écrire | ÉCART (88) |

### 5.5 EXG-C15 — le code non fiable ne voit aucun secret et ne sert de courtier à personne (audit R5, revue G3, 12/12)

**Exigence.** Le code exécuté pour un client (`run python`, scripts de bac) tourne sous un compte qui ne peut lire
aucun secret, ne reçoit ni l'environnement ni un handle du hub, et n'obtient du hub joint en boucle locale rien de
plus qu'un client anonyme.

**Menace.** Mesure 12/12 : sous `LaForgeSbxOffline`, `run python` lisait `FORGE_TOKEN_*` (coffre machine DPAPI
`LocalMachine`, ACL de lecture héritée). DPAPI machine n'isole PAS deux comptes d'une même machine : seule l'ACL protège.
Cause : `forge_sandbox_setup.set_acls` pose `LaForgeSandboxUsers:(OI)(CI)(RX)` sur la RACINE du dépôt, héritée par tout
l'arbre, coffre compris. `LaForgeSbxExec` est membre de ce groupe : seul l'ACE DENY explicite (prioritaire sur
l'héritage) le protège. Durcissement à trancher : sortir les secrets de l'arbre lisible, ou casser l'héritage sur
`data/` (`/inheritance:r`) plutôt que d'empiler des refus.

| Garantie | Organe | État |
|---|---|---|
| compte dédié `LaForgeSbxExec`, hors ligne, ACE DENY sur coffre, `.env`, clés dev, `.sandbox_creds` | `tools/forge_sandbox_setup.py` (`USERS`, `refuser_secrets_au_compte_exec`, `ajouter_compte_exec`) | PROUVÉ 12/12 (voir ligne suivante) |
| `run python` passe sous ce compte ; repli SIGNALÉ `R5_COMPTE_EXEC_ABSENT` | `forge_sandbox_exec.compte_code_non_fiable`, `forge_mcp_registry._run_sandboxed_python` | PROUVÉ 12/12 après restart hub (pid 27584) : `run python` = `LaForgeSbxExec` ; `machine_vault.dat`, `.sandbox_creds`, `Nokido.env`, `.dev_mode_token` → PermissionError ; FORGE_TOKEN_* absents de l'env. Avant (même sonde sous `LaForgeSbxOffline`) : coffre et `.env` LISIBLES |
| environnement propre au compte (pas celui du hub) | `forge_sandbox_exec.py:789`, `:996`, `:1149` (`CreateEnvironmentBlock(token, False)`) | PROUVÉ (lecture) |
| aucun handle du hub hérité | `forge_sandbox_exec.py:868` : `bInheritHandles=True` ; pywin32 sans liste blanche de handles | ÉCART — parade : sérialiser création des handles → lancement → fermeture |
| le hub en boucle locale ne donne rien à un client sans jeton | `forge_videur.resolve_identity` (`local`) | INCONNU — sonde depuis le compte du bac à faire |
| `.sandbox_creds` (mots de passe des 4 comptes, DPAPI machine) lisible des seuls SYSTEM + Administrateurs | `forge_sandbox_setup.verrouiller_creds` : `/reset` puis `/inheritance:r /grant:r` ; avant 12/12, `/inheritance:r` seul laissait l'ACE EXPLICITE du groupe du bac posée par `icacls /T sandbox` | CODE — ACL réelle du fichier À MESURER (si lisible par Offline : élévation vers Trusted) |
| `oracle_python_repl`, `run shell`, outils forgés sous ce compte ; bac par défaut (plus de variable `SANDBOX_EXEC`) ; outil forgé = bac ou refus, jamais de repli dans le hub | `forge_mcp_registry` (`_handle_oracle_python_repl`, `_run_sandboxed_shell`, `_sandbox_decision`), `forge_tool_forger` (`_call_sandboxed`, `forge_call_dynamic`) | PROUVÉ 12/12 après restart (hub pid 25480, 9f8ebae88) : oracle = `LaForgeSbxExec`, coffre/`.env`/`.sandbox_creds` PermissionError ; `run shell` = `laforgesbxexec`, `copy` du coffre refusée. RESTE : `forge_dispatchers._run_python` et `bootstrap.run_file` (pool `get_runner`, processus du hub) — surface d'appel à établir → FERMÉ 17a77dda4 (dispatcher de trajectoire sous `LaForgeSbxExec`) ; `bootstrap.run_*` sans appelant externe |
| le loopback n'est pas une frontière : le pare-feu (WFP) ne filtre pas 127.0.0.1, un compte du bac joint tous les services locaux | `nokido_hub._appelant_loopback_du_proprietaire` (exemption des routes `run` réservée aux comptes de la liste blanche : hub + session interactive) ; `forge_tls_caddy.write_config` (`admin off`) | PROUVÉ 12/12 (hub pid 22052) : `/api/swarm|recon|ctf/run` sans jeton = 401 depuis `LaForgeSbxOffline`, 400 (auth passée) depuis l'owner (job_f9398869ec57). Caddy `admin off` : NR, effet au redémarrage de NokidoCaddyTLS. OUVERT : ollama `:11434` et qdrant `:6333` répondent 200 au bac ; Docker `:2375` à remesurer réveillé ; ACL `sandbox\` (M) du groupe du bac sur `caddy.exe`, `Caddyfile`, `tls/*.key.pem` (job_cceaeaf2500e) → FERMÉ 667a51895 + geste owner, PROUVÉ job_c442db76b582 (clés et binaires refusés au bac, `:2019` muet) ; clés TLS et CA mTLS tournées |
| un compte hors ligne ne fait rien sortir | `set_firewall` (blocage sortant par SID) ; `sortie_ollama` (bec682efc, blocage sortant d'`ollama.exe`) | ollama relais de sortie PROUVÉ (job_a6475d944b5e : pull vers hôte arbitraire tenté sous le compte d'ollama) → coupé par bec682efc, effet après geste owner. RISQUE RÉSIDUEL MESURÉ (job_efabb54b20fe) : le compte hors ligne RÉSOUT des noms publics (la requête part par le service Dnscache, hors du pare-feu des comptes) = canal de sortie DNS à faible débit. TCP sortant bloqué (PermissionError). Non fermé : décision owner (12/12 : étude AppContainer accordée). CANAL ICMP MESURÉ (job_d4d234512e83) : `ping example.com` sous `LaForgeSbxOffline` reçoit une RÉPONSE (8 ms) -- le blocage par SID ne couvre pas l'écho ICMP, dont la charge (`IcmpSendEcho2`) est choisie par l'appelant = canal de sortie à débit réel |
| **EXG-C16 (proposée 12/12, étude accordée)** le code non fiable (chemins EXG-C15 : `run python`, `run shell`, oracle, outils forgés, dispatcher de trajectoire) s'exécute sous `LaForgeSbxExec` **ET** dans un AppContainer sans capacité réseau. Critères d'acceptation, tous mesurés DEPUIS le conteneur : (1) un `print` Python aboutit ; (2) la résolution d'un nom public échoue ; (3) l'écho ICMP vers une IP publique échoue ; (4) TCP vers `127.0.0.1:8766/:11434/:6333` échoue ; (5) TCP sortant échoue ; (6) le coffre est illisible. Menaces : canaux DNS/ICMP (job_efabb54b20fe, job_d4d234512e83), relais loopback (job_ede1e75ec4b4) | `forge_sandbox_exec.spawn_as_sandbox` (CreateProcessAsUser) : INCONNU tant que non prototypé ; pré-requis à mesurer : profil AppContainer pour un compte batch (échec `0x80070002` sous le compte du bac, réussite sous l'owner), lecture de l'interpréteur par le SID de conteneur (`S-1-15-2-1` ALL APPLICATION PACKAGES ou SID dédié : RX, jamais DENY ; liens durs conda = mesurer 1 fichier puis le consommateur), écriture du workspace par le SID du conteneur | MESURE 12/12 (prototype hors dépôt, compte owner) : AppContainer sans capacité → `ping example.com` « hôte introuvable » (DNS coupé) ; témoin hors conteneur : résolu + réponse 8 ms. Prototype v2 (owner, même session) : (2) DNS « hôte introuvable » ; (3) ICMP vers 1.1.1.1 « Impossible de contacter le pilote IP » ; (5) TCP https://1.1.1.1 curl rc 7 ; (4) loopback `:8766` et `:11434` curl rc 28 -- témoins hors conteneur : réponse ICMP 8 ms, HTTP 301, 200, 200. (1) et (6) mesurés 12/12 (owner, choix « lecture sur l'env conda ») : SID du conteneur de production `NokidoBacCodeNonFiable` = `S-1-15-2-2654002425-…-2683607074` ; UNE ACE `(OI)(CI)(RX)` sur `envs\laforge_py314` (16 s, 0 échec, `python.exe` nlink 2, jamais DENY) → (1) `PY_OK 3.14.4` dans le conteneur ; (6) lecture de l'arbre owner (`RULES_SHARED.md`, lisible hors conteneur) → `PermissionError` (le coffre est dans cet arbre). Sous un compte du bac SANS profil : SID dérivé, mais tout `CreateProcess` en conteneur → erreur 2, `ping.exe` compris (job_b31962090f24) ⇒ le profil Windows du compte est requis |
| **EXG-C16 conception (owner 12/12 « profil pour LaForgeSbxExec seul »)** G1 : `spawn_as_sandbox(charger_profil=True)` accepté pour `LaForgeTrusted` et `LaForgeSbxExec` SEULS, refusé pour `LaForgeSbxOffline`/`Online` (NR positif et négatif). G2 : lanceur de confiance du dépôt, exécuté sous `LaForgeSbxExec` HORS conteneur avec profil chargé : crée/dérive le profil `NokidoBacCodeNonFiable`, lance la commande dans le conteneur sans capacité, relaie sortie et code, expiration = arbre tué ; le code non fiable ne s'exécute JAMAIS hors conteneur (repli = refus nommé). G3 : provisionnement idempotent (`propager`) : `(OI)(CI)(RX)` au SID du conteneur sur l'env du bac, `(OI)(CI)(M)` sur `sandbox\workspace` ; jamais DENY. G4 : les chemins EXG-C15 passent par G2. Critères d'acceptation : les six critères EXG-C16 mesurés par le chemin RÉEL (`run python`, `run shell`, oracle) | G1 `forge_sandbox_exec.spawn_as_sandbox` (garde `charger_profil`, 0abe0c8a8) ; G2 `tools/forge_lanceur_conteneur.py` ; G3 `forge_sandbox_setup.preparer_conteneur` (`--conteneur`, ACE explicite sur l'env : liens durs pkgs, f0f8bd274) ; G4 `forge_sandbox_exec.conteneur_actif`/`commande_en_conteneur`/`dossier_scripts_bac` (753b792a7, 9d24ff658) | **PROUVÉ 12/12 par le CHEMIN RÉEL** (interrupteur `config/bac_conteneur.on` posé par l'owner, hub pid 17748) : `run shell` sous `LaForgeSbxExec` → `ping example.com` « hôte introuvable », `ping 1.1.1.1` « pilote IP », curl TCP/`:8766`/`:11434` = `000` ; `run python` → `PY_OK 3.14.4`, cwd `sandbox\conteneur`, `machine_vault.dat` et `RULES_SHARED.md` `PermissionError`. Échec fermé prouvé : dossier absent → `CONTENEUR_REFUS 267`, rien exécuté. Hors console de service : `CreateProcessAsUser` 1314 (SeAssignPrimaryToken, hub SYSTEM seul). Ouvert : l'oracle n'importe plus les `forge_*` (arbre owner fermé au conteneur) → owner 12/12 « lecture du dépôt » : RX au conteneur sur `app/`, `tools/` et la racine sans héritage (02a73861d), PROUVÉ 13/12 après `--conteneur` (env 95 200, `app` 3 083, `tools` 3 909 fichiers, 0 échec) : depuis l'oracle, `tools/` et `app/` listés, `forge_m2m_protocol` importé, `json`/`sqlite3` OK ; `config/`, `data/`, `machine_vault.dat` PermissionError. Le `/grant` sur la racine (sans `/T`) a REPROPAGÉ l'héritage à tout l'arbre, icacls tué à 120 s → étape retirée (inutile). ÉCART : `import ctypes` échoue dans le conteneur (« DLL load failed while importing _ctypes », routine d'initialisation de DLL), donc tout module qui l'importe (dont `forge_lanceur_conteneur`) ; cause MESURÉE 13/12 : échouent tous les modules qui chargent `user32` (`_ctypes`, `_ssl`, `_hashlib`, `winsound`, `_tkinter`), passent ceux qui ne le chargent pas (`_sqlite3`, `_overlapped`, `_uuid`) ; la station héritée (`Service-0x3-…$`, propre à l'ouverture de session du bac) et son bureau n'accordent que le compte et les Administrateurs (job_0145508cccac). **G5** : le lanceur accorde au SID du conteneur, sur SA station et SON bureau (éphémères), des droits minimaux -- jamais presse-papiers, création de bureau, lecture d'écran, crochet, journal, bascule de bureau ni WRITE_DAC ; un échec se dit (`CONTENEUR_STATION_NON_OUVERTE`) sans jamais faire sortir du conteneur. Critère : `import ctypes` OK depuis l'oracle, coffre toujours refusé -- PROUVÉ 13/12 (379ee9527, sans restart : lanceur relu à chaque appel) : `_ctypes`, `_ssl`, `_hashlib`, `winsound`, `forge_lanceur_conteneur` importés ; `OpenClipboard` = 0 (erreur 5, presse-papiers refusé) ; `machine_vault.dat` PermissionError. WASM (owner 13/12 « couche oracle après mesure ») : `wasmtime` 45.0.2 présent, runner Deno `:7401` vivant, `NokidoPyExec :7402` injoignable, `pyodide.asm.wasm` présent (hôte JS requis) ; CORRECTION 13/12 : « aucun CPython WASI » était FAUX (recherche bornée hors `sandbox\wasm`, job_a641f7a1896c) -- CPython 3.14.7 WASI existe (`sandbox\wasm\cpython-3.14.7`, `forge_sandbox_exec.executer_wasm`, utilisé par `run sandbox=wasm` et les outils forgés), PROUVÉ hors conteneur 1,3 s, `/` absent du FS WASI (job_c95deb753e7c). **G6** (owner 13/12 « CPython WASI existant ») : l'oracle exécute un extrait SANS `forge_*` (WASI ne voit pas le dépôt) par `wasmtime` + `python.wasm` DANS le conteneur (deux barrières : AppContainer + WASI) ; ligne de commande construite par `forge_sandbox_exec.argv_wasm`, partagée avec `executer_wasm` (aucun second moteur) ; montages `/lib` (bibliothèque, lecture) et `/outil` = sous-dossier JETABLE propre à l'appel, purgé au retour ; `cache=n`, mémoire et durée plafonnées, aucun réseau ; un extrait `forge_*` reste en Python natif dans le conteneur ; la réponse dit le moteur. Provisionnement : RX du conteneur sur `cpython-*/lib` et `python.wasm` SEULS (jamais `travail/`), jamais DENY ; `wasmtime.exe` déjà lisible (mesuré depuis le conteneur). Critères : depuis l'oracle, un extrait pur rend `wasi` ; `open` du coffre échoue ; un extrait `forge_*` rend `win32`. **PROUVÉ 13/12 par le chemin réel** (706c6e9e1, `--conteneur` owner : lib WASI 645 fichiers ; hub pid 15440) : extrait pur → `wasi 3.14.7`, `/outil` = `['oracle.py']` seul, coffre par chemin Windows `FileNotFoundError`, évasion `/lib/../../data/…` `PermissionError`, pas de pile réseau ; extrait `forge_m2m_protocol` → `win32`, coffre `PermissionError`. Depuis le conteneur : `python.wasm` et `lib` lus, `travail/` refusé. ; loopback coupé au conteneur ⇒ Pyodide par `:7402` impossible depuis lui. Sortie muette : `run python` annonce son code de sortie (`7c805f839`) -- PROUVÉ 13/12 (hub pid 28056) : `sys.exit(3)` → `[run python : code de sortie 3]`. Reprovisioning : provisionnement complet et `--acls-only` rejouent `preparer_conteneur` si l'interrupteur est posé (`preparer_conteneur_si_actif`) |
| **EXG-C17 (proposée 13/12, owner « passe à la clé Qdrant »)** Qdrant `:6333` (REST) et `:6334` (gRPC) refusent toute requête sans clé. Deux clés au coffre DPAPI (`forge_secrets`), jamais affichées ni écrites dans un fichier versionné : `QDRANT_API_KEY` (écriture : remplissage, synchro) et `QDRANT_READ_ONLY_API_KEY` (recherche, sondes) ; chaque consommateur reçoit la PLUS FAIBLE qui lui suffit. Le serveur reçoit les clés par variables `QDRANT__SERVICE__API_KEY` / `QDRANT__SERVICE__READ_ONLY_API_KEY` au lancement (priment sur `config.yaml`). Déploiement sans coupure : (a) les clients envoient la clé SI elle existe (aucun effet tant qu'absente) ; (b) clés générées au coffre par script, geste owner, valeur jamais affichée ; (c) serveur relancé avec les clés ; (d) mesure. Menaces : page web malveillante ou DNS rebinding vers le loopback (lecture/effacement de la base vectorielle), processus locaux non autorisés, comptes du bac (`OUVERT : … qdrant :6333 répondent 200 au bac`, ligne loopback ci-dessus) -- RÉSERVE : un compte qui LIT le coffre lit aussi la clé (mesure 12/12 : `LaForgeSbxOffline` lit le coffre), la clé ne l'arrête donc pas ; `LaForgeSbxExec` en conteneur n'atteint plus le loopback (G6). Critères : sans clé → 401 (sondes `/healthz` `/livez` `/readyz` : comportement À MESURER) ; clé lecture seule → recherche 200, écriture refusée ; clé d'écriture → écriture 200 ; chaque consommateur listé fonctionne avec sa clé ; NR positif et négatif | serveur `tools/forge_qdrant_server.main` (`env` imposé seulement SANS `config.yaml`) ; clients `QdrantClient` : `app/forge_rag_store.py` (`QdrantConfig.api_key`, prévu pour le cloud), `tools/forge_qdrant_sidecar.get_qdrant_client`, `forge_qdrant_fill`, `forge_qdrant_sync_daemon` (gRPC), `forge_qdrant_parity` ; HTTP direct : `app/forge_epistemic_veille.py`, `tools/forge_veille_moisson.py`, `tools/forge_qdrant_bench.py` ; sondes : `app/forge_organ_afferent.py`, `tools/forge_stack_presence_audit.py`, `tools/forge_epistemic_daemon.py` (`/readyz`), `tools/forge_capability_contracts.py` | MESURE 13/12 (job_f5fe494394cc, compte `LaForgeSbxOffline`) : SANS clé, `/collections`, `/collections/nokido_sovereign_rag`, `/telemetry`, `/readyz`, `/healthz` = 200 (base OUVERTE) ; `C:/tmp/qdrant_bin/config.yaml` sans `api_key` ni `read_only_api_key`, host loopback ; aucune clé au coffre. Étape (a) CODE : `forge_rag_store.cle_qdrant`/`entetes_qdrant` (seule source, lecture seule jamais repliée sur l'écriture, coffre illisible journalisé), 5 `QdrantClient` locaux avec `api_key=` + `https=False`, 3 clients HTTP directs (NR `test_qdrant_cle_nr`, 12 verts). (b)(c) 2472da3e1 : sondes par `requete_qdrant`, clés passées au serveur, `--generer-cles` (NR 18 verts). **PROUVÉ 13/12** (clés posées par l'owner, pile relancée, hub pid 8276 ; job_b9afb89610d7) : SANS clé `/collections`, `/collections/nokido_sovereign_rag`, `/telemetry` = 401, écriture 401 ; `/readyz` `/healthz` `/livez` = 200 (exemptés par Qdrant : aucune sonde ne lit de fausse mort) ; clé LECTURE : lecture 200, création de collection 403 ; clé ÉCRITURE : création puis suppression de `c17_essai_nr` 200 ; sonde `stack_presence_audit` VIVANT. RESTE : voie dense de la recherche RAG non exercée (embedder `:8099` : 0 vecteur au moment de la mesure) -- à constater réveillé ; réserve sur `LaForgeSbxOffline` (lit le coffre) inchangée |
| **EXG-C18 API Docker jamais exposée en TCP (13/12)** | exigence : aucun écouteur ni portproxy sur 2375/2376, quel que soit le backend (VMM aujourd'hui, WSL avant) ; menace : tout compte local (bac Offline/Online compris) pilote Docker = admin machine. MESURÉ 13/12 : portproxy `127.0.0.1:2375 -> IP WSL:2375` (reste du pivot dockerd-WSL 8ef7a38d), svchost en écoute Docker éteint (job_60f1303ce1c5, job_f9336ebc7b45) ; retiré par l'owner (netsh, admin) ; WSL sans 2375 dans /etc/docker, /etc/systemd ; après : 0 écoute, 0 règle, `_portproxy_masque(2375)` None (job_69dc2d73c7fc). Sentinelle `forge_stack_presence_audit.probe_docker_tcp` (liste blanche : FERME seulement si portproxy ET netstat lus vides, sinon INCONNU) ; NR `test_docker_tcp_sentinelle_nr` 6 verts, réel FERME (job_752142051890). Réglage Docker Desktop `exposeDockerAPIOnTCP2375` absent (défaut faux, lu par l'owner) | PROUVÉ |
| **EXG-C19 héritage de handles limité (13/12)** | exigence : tout processus lancé pour un bac n'hérite QUE de ses handles standard ; menace : le hub (SYSTEM) lance des bacs en parallèle avec `bInheritHandles=True` sans liste -> un bac hérite des fichiers de sortie d'un AUTRE bac ou de tout handle rendu héritable à cet instant (fuite de données, écriture croisée). MESURÉ job_1425d936ddeb : sans liste, handle témoin du parent PRÉSENT chez l'enfant ; avec `PROC_THREAD_ATTRIBUTE_HANDLE_LIST`, ABSENT (erreur 6). Code : `forge_sandbox_exec._creer_processus_as_user` / `_creer_processus` (STARTUPINFOEX + HANDLE_LIST des `si.hStd*`), substitués aux 5 appels pywin32 (`spawn_as_sandbox`, `_detached`, `_jobbed`, `spawn_as_interactive_jobbed` ×2) ; `forge_lanceur_conteneur.executer` : HANDLE_LIST à côté de SECURITY_CAPABILITIES. NR `test_heritage_handles_limite_nr` (structure + témoin ABSENT par CreateProcessW et CreateProcessAsUserW). Effet vivant (8589638ec, hub relancé pid 26812) : `run python` (conteneur), oracle (WASI dans le conteneur) et `run_job` (job_4add2508dbd6) lancent sans erreur par le nouveau lanceur | PROUVÉ |
| pas d'exécution dictée par un modèle distant | `tools/ollama_cloud_proxy_agent.py` `run_local_shell` | CODE (refus) ; `nokido_hub_call` reste un courtier gardé par le hub |

**NR.** `test_compte_exec_sans_coffre_nr` (pur). **Preuve d'effet** après provisionnement + restart : depuis
`run python`, `get_secret` des jetons d'agents = illisible ; lecture brute de `data/machine_vault.dat` = refusée.

### 5.6 Contrat `nokido.garde_fou.sante` v1 (revue G4, 12/12)

Un bloc `garde_fou` PRÉSENT ne suffit plus : `PersonaEngine.ecart_garde_fou_sante` exige 15 champs en liste blanche
(approbation owner, cloud et repli cloud interdits, posologie individuelle interdite, 15/112, journal
`metadata_only`, `preuves.sha256_configuration`, résultat des tests). NR `test_garde_fou_sante_contrat_nr`.
RESTE : 90 cas adversariaux sur le vrai chemin de dispatch ; invalidation de la preuve quand la configuration change
(empreinte recalculée, NR-SANTE-09) ; approbation owner SIGNÉE plutôt qu'un booléen du YAML. Les 9 personas restent gelées.

## 6. Ordre de mise en œuvre

1. **L0 — mesure owner.** Refaire l'inventaire avec le bon profil : `hook_integrity_check --detail`
   exporté par le hook de démarrage (il tourne sous l'owner), plus l'existence des configs clients
   du profil owner. Sans L0, EXG-C02/C03/C04 restent `INCONNU`.
2. **L1 — EXG-C01 + EXG-C11 (lecture du mode dev).** Fail-closed du gate sur panne ; vérificateur unique du
   mode dev consulté par les gardes ; `LAFORGE_ENV=dev` ramené au jeton. EXG-C08 (import du socle dans
   `Nokido/CLAUDE.md`) attend une mesure `/context` : risque de double chargement côté owner.
3. **L2 — EXG-C05.** Table des dépendances générées, pre-commit bloquant, `governed_edit` informatif.
4. **L3 — EXG-C06.** Auto-protection étendue.
5. **L4 — EXG-C04 + EXG-C07 + EXG-C12 + EXG-C14.** Registre des surfaces ET des rôles métier (inventaire mesuré
   d'abord), profil d'écrivain dans la trace, NR transversal ; convocation des métiers par les orchestrateurs.
6. **L5 — EXG-C02, C09, C10.** Uniformisation nudge → blocage pour les classes décidées, armement de
   sous-agent non forgeable, lecture par spectre et RBAC hérité ; chaque classe après mesure du bruit
   (gate neuf non bloquant le temps de mesurer).

Chaque lot : worktree `chantier/*`, NR rouge d'abord, intégration par fast-forward, section CHANGELOG,
pré-contrôle `forge_changelog --check` avant toute CI.

## 7. Hors périmètre

- Archivage téléchargeable des artefacts GitHub et chaînage JUnit ↔ SHA-256 : SPEC CI rev5, pas ici.
- Taille des blocs de la suite (`NOKIDO_CI_TAILLE_BLOC=250`, 2 shards maximum) : réglage de la
  prochaine CI, sans lien avec cette SPEC.

## 8. Décisions owner

Prises le 12/12 :

1. SPEC **validée** ; ordre L0 (mesure côté owner) puis L1.
2. EXG-C02 : écriture dans le dépôt et shell Nokido → **bloqués** pour tout client.
3. Sous-agent → EXG-C09 : refusé par défaut, activable à la demande ; la demande est captée
   clairement et n'est pas contournable.
4. Lecture → EXG-C10 : adaptée à l'outil, à la tâche, au spectre investigué et au RBAC de l'appelant
   ou de celui qui hérite légalement de l'autorisation.
5. Mode dev → EXG-C11 : override UNIQUE, lu par tous les gardes, câblé AVANT tout blocage dur
   (« ne pas se retrouver bloqué sur des opérations sensibles ») ; limites constitutionnelles inchangées.
6. Rôles métier → EXG-C12 : chaque rôle porte rôle ET identité ; droits = intersection ; registre existant.
7. Personas santé → **gelées** (audit externe confronté au code) jusqu'à relecture médicale, garde-fou et cadrage
   réglementaire ; levée = geste owner.
8. Agents métiers → EXG-C14 : imbriqués dans swarm, débat, colloque et demandes, convoqués par l'orchestrateur,
   partage de worktree, contexte qui suit l'agent (fiche de mission) ; conception à valider avant code.
9. Secrets → preuve de rotation et `.gitleaksignore` retiré de la publication (EXG-C13).

En attente : canal de capture de la demande de sous-agent (EXG-C09) ; forme de l'héritage
d'autorisation (EXG-C10) — à proposer après la mesure L0.
