# Audit P0 — Courtage de secrets (Lot 1 : audit mesuré, sans modification)

**Date** : 2026-12-02  
**Périmètre** : lot 1 d'audit mesuré préparant la fermeture par lots (lots 2 à 4). Aucun code ni fichier de configuration modifié ; aucune valeur de secret ni empreinte affichée.

---

## 1. Chaîne réelle `get_secret → sources` et lisibilité DPAPI dans les bacs

> Note de rectification : l'architecture réelle repose sur `app/forge_secrets.py` et `app/forge_machine_vault.py` (aucun module `coffre_machine`, `coffre_reserve`, `env_loader` ni `wcm_loader` n'existe dans le dépôt).

### 1.1 Preuve mesurée sur un vrai `run_job`

Dans `sandbox/jobs/job_847ed0b532c7.log` (compte `LaForgeSbxOnline`, PID `14444`, `sandbox/echange_jeton_job.switch` `PRESENT`, `NOKIDO_OAUTH_ENFORCE` non défini, seul `NOKIDO_JOB_SUBJECT_TOKEN` hérité dans l'environnement), un job lit **26/26** secrets demandés via `get_secret()` avec **`0` refus (`REFUSES (0)`)**, tous servis par la source **`coffre`** (`data/machine_vault.dat`) :
- 10 identités (`FORGE_MCP_TOKEN`, `FORGE_TOKEN_BRIDGE`, `CLAUDE`, `CLINE`, `GEMINI`, `GEMINI_HEADLESS`, `NETCFG`, `SERVICES`, `TRAY`, `ZCODE`) ;
- 2 secrets réservés d'administration/dev (`LAFORGE_ADMIN_TOKEN`, `MCP_DEV_SECRET`) ;
- 3 secrets de forge/signature Git (`GITHUB_TOKEN`, `CODEBERG_TOKEN`, `NOKIDO_AGENT_APP_PRIVATE_KEY`) ;
- 11 clés fournisseurs/services (`COHERE_API_KEY`, `DEEPSEEK_API_KEY`, `GEMINI_API_KEY`, `GITHUB_MODELS_TOKEN`, `GROQ_API_KEY`, `HF_TOKEN`, `KAGGLE_API_TOKEN`, `MISTRAL_API_KEY`, `OPENROUTER_API_KEY`, `SMITHERY_API`, `XAI_API_KEY`).

### 1.2 Ordre réel de résolution dans `app/forge_secrets.py::get_secret` (L785–L981)

1. **Garde politique Claude API** : `ANTHROPIC_API_KEY` / `ANTHROPIC_API_KEY_ORG` lèvent `PolicyDisabledError` si `api_claude_interdite()` est vrai.
2. **Coffre de test isolé (`_coffre_test`)** : sous `pytest` uniquement, jamais mémorisé.
3. **Hook d'observation (`app/forge_secrets.py::observer_lecture_cloisonnee`, L738–L763)** : enveloppé dans `try ... except Exception`, enregistre uniquement et ne bloque jamais.
4. **Bascules de politique (`_BASCULES_DE_POLITIQUE = frozenset({"LAFORGE_ALLOW_SECRETS_READ"})`, L177)** : relues à chaque appel sur `("environ", "coffre", "wcm", "dotenv")`, jamais mises en cache.
5. **Cache mémoire (`_cache`, TTL `_CACHE_TTL_S`) et `_cache_miss`** : un échec préalable relit quand même `os.environ.get(key)` avant péremption.
6. **Coffre réservé (`coffre_reserve`)** : sondé uniquement si `key in NOMS_RESERVES` via `app/forge_secrets.py::_coffre_reserve` → `app/forge_machine_vault.py::reserve_lire` → `_lire_store_reserve`. Lit `C:\ProgramData\NokidoCoffre\coffre_reserve.dat` (Windows), chiffré par DPAPI en portée utilisateur (`portee_machine=False`), scellé sous `SYSTEM` avec ACL `SYSTEM + Administrateurs`. Pour `LaForgeSbxOnline` / `LaForgeSbxOffline` (et tout compte hors `SYSTEM`), l'accès lève `PermissionError` (`ACCES_REFUSE` / `INDECHIFFRABLE`) : la source est marquée **`ILLISIBLE`** (jamais absente) et la chaîne continue.
7. **Coffre machine (`coffre`)** : sondé si `not _ferme`, où `_ferme = key in NOMS_RESERVES and key not in RESERVES_EN_TRANSITION`, via `app/forge_secrets.py::_machine_vault` → `app/forge_machine_vault.py::vault_get` → `_vault_get_brut` → `_load()` (`chemin_coffre()` → `data/machine_vault.dat` ou `LAFORGE_VAULT_PATH`) → `_unprotect()`.
8. **WCM (`wcm`)** : `app/forge_secrets.py::_wcm` → `keyring.get_password(SERVICE, key)`. Magasin personnel par profil Windows : inaccessible entre comptes ou depuis un bac sans profil utilisateur.
9. **Fichier `.env` (`dotenv` → `Nokido.env`)** : sondé uniquement si `not _ferme` via `app/forge_secrets.py::_dotenv`. Pour les clés reconnues par `est_un_secret(key)`, la lecture est fermée par défaut (`LAFORGE_DOTENV_MODE="ferme"`), sauf si `LAFORGE_DOTENV_MODE == "observe"` (lu à chaque appel). Les réglages (`not est_un_secret`) restent servis depuis `Nokido.env`. En parallèle, `tools/nokido_hub.py::_load_dotenv` appelle `app/forge_secrets.py::injecter_env_depuis_coffre` (prend les *noms* dans `Nokido.env` mais résout les *valeurs* depuis coffre/WCM).
10. **Environnement (`os.environ.get(key)`, L941)** : dernier recours explicite avec `logger.warning(...)` — **exécuté même lorsque `_ferme` est vrai**. Si `_ferme` et toujours vide, l'issue est `FERME`.

### 1.3 Pourquoi `data/machine_vault.dat` (DPAPI `LOCAL_MACHINE`) est lisible par `LaForgeSbxOnline`

Dans `app/forge_machine_vault.py::_drapeaux_protection` (L109–L112) et `vault_set`, l'écriture du coffre machine avec `portee_machine=True` passe les drapeaux Windows `CRYPTPROTECT_LOCAL_MACHINE | CRYPTPROTECT_UI_FORBIDDEN` (`0x04 | 0x01`), et `app/forge_machine_vault.py::_unprotect` (L134–L147) appelle `ctypes.windll.crypt32.CryptUnprotectData`.

Sous Windows, DPAPI en portée `LOCAL_MACHINE` lie le chiffrement à l'hôte, **non au SID du compte utilisateur** : **tout compte local sur la machine** (`LaForgeSbxOnline`, `LaForgeSbxOffline`, `bacuser`, `LaForgeTrusted`, `user`, `SYSTEM`) ayant un accès en lecture au fichier `data/machine_vault.dat` peut déchiffrer tous les secrets qui y résident.

À cela s'ajoute le fait que **6 noms de `NOMS_RESERVES` figurent encore dans `RESERVES_EN_TRANSITION`** (`app/forge_secrets.py`, L641–L657 : `FORGE_MCP_TOKEN`, `LAFORGE_ADMIN_TOKEN`, `LAFORGE_JWT_SECRET`, `MCP_DEV_SECRET`, `LAFORGE_PRIV_BRIDGE_HMAC`, `LAFORGE_SUPERVISOR_TOKEN`). Pour ces 6 clés, `_ferme` vaut `False` : un bac qui essuie `ILLISIBLE` sur `coffre_reserve.dat` se rabat donc immédiatement sur `data/machine_vault.dat`.

---

## 2. Journal d'observation du cloisonnement et lecteurs réels

### 2.1 Chemins et état des journaux réels

Les journaux vivent dans le dépôt principal (absents du worktree de travail) :

| Journal | Fonction productrice / état | Chemin réel observé | Volume observé |
|---|---|---|---|
| **Observations cloisonnement** | `app/forge_secrets.py::_journaliser_observation` (L682–L705), `_JOURNAL_OBSERVATIONS` (L659) | `sandbox/logs/coffre_cloisonne_observations.jsonl` (dépôt principal) | **5 665 lignes** |
| **Lectures clés réservées** | `app/forge_secrets.py::_journaliser_reserve` (L379–L412), `etat_journal_reserves` (L447–L452), `_JOURNAL_RESERVES` (L346) | `sandbox/secrets_reserves_lectures.jsonl` (dépôt principal) | **24 202 lignes** |

> Portée de l'observation : déduplication par processus dans `_journaliser_observation` sur `("observation", key, module, str(_JOURNAL_OBSERVATIONS))` (`_DEJA_JOURNALISE`), sans valeur ni empreinte. L'analyse ci-dessous s'appuie sur des lectures fenêtrées de tranches couvrant le début, le milieu et la fin des deux journaux (L1–1000, 1000–1100, 1500–1600, 1800–2292, 2500–2991, 3200–3300, 3500–3590, 3900–4890, 4891–5665 pour `coffre_cloisonne_observations.jsonl` ; L1–100 et L24050–24202 pour `secrets_reserves_lectures.jsonl`). Les volumes par ligne non lues ne sont pas extrapolés.

### 2.2 Table des lecteurs réels (`secret × module appelant × compte`)

#### A. Lecteurs de production / hooks / daemons dans `sandbox/logs/coffre_cloisonne_observations.jsonl` (tous en `aurait_refuse:bac_ring_le_3`)

| Secret | Module appelant (et point d'appel `pile` / `script`) | Compte | Rôle & dépendance à préserver avant blocage |
|---|---|---|---|
| `FORGE_TOKEN_POST_COMMIT` | `forge_post_commit.py::_hub_token` (`script: forge_post_commit.py`) | `LaForgeSbxOffline` | Hook git post-commit (`vectorise_file`) : tourne hors `run_job`, donc **sans `NOKIDO_JOB_SUBJECT_TOKEN`**. |
| `FORGE_TOKEN_SUPERVISOR_CTL`, `FORGE_TOKEN_SERVICES` | `forge_hub_client.py:_resoudre_jeton` + `forge_agent_credential.py:_statique` ← `forge_supervisor_ctl.py:_via_hub` | `LaForgeSbxOffline`, `LaForgeSbxOnline` | Appels très fréquents à `nokido_ensure_service` (parfois hors `run_job` ou après échec d'échange RFC 8693, aussi vu dans `echange_replis_portee.jsonl`). |
| `FORGE_TOKEN_SERVICES`, `FORGE_TOKEN_RSS_WATCHER` | `forge_hub_client.py:_resolution_au_chargement` (à l'import!) + `forge_agent_credential.py:_statique` ← `forge_rss_watcher.py:_ingest` | `LaForgeSbxOnline` | Veille RSS : sans jeton de job (ou à l'import), lit `FORGE_TOKEN_SERVICES` puis se rabat sur `FORGE_TOKEN_RSS_WATCHER`. |
| `FORGE_TOKEN_SELF_PATCHER`, `FORGE_TOKEN_SERVICES` | `forge_hub_client.py:_resoudre_jeton` + `forge_agent_credential.py:_statique` ← `forge_self_patcher.py:_hub_call` (`forge_banc_amelioration.py`, `boucle_takehome_975_20261102.py`) | `LaForgeSbxOnline` | Auto-patch / banc d'amélioration lorsque l'échange est absent ou échoue. |
| `FORGE_TOKEN_CI_REFERENCE` | `forge_hub_client.py:entetes_organe` ← `forge_resource_manager.py:demander_bail` ← `ci_local.py:_prendre_bail` | `LaForgeSbxOffline` | Prise de bail ressource par la CI locale (processus hors `run_job`). |
| `FORGE_TOKEN_ANTIGRAVITY` | `forge_hub_client.py:entetes_organe` ← `forge_resource_manager.py:demander_bail` (`script: run_mesure_canal_memoire.py`) | `LaForgeSbxOffline` | Demande de bail ressource en script local hors `run_job`. |
| `FORGE_TOKEN_PUCT_ALLOCATION`, `FORGE_TOKEN_SERVICES` | `forge_hub_client.py` / `forge_agent_credential.py` ← `forge_roadmap_keeper.py:_creer_tache_hub` | `LaForgeSbxOffline` | Création de tâche hub par le mainteneur de roadmap. |
| `FORGE_TOKEN_TASK_EXECUTOR` | `forge_agent_credential.py:_statique` ← `forge_task_executor.py` (`forge_task_executor.py`, `forge_enquete_sans_boucle.py`) | `LaForgeSbxOnline` | Exécuteur de tâches appelant `jeton_pour`. |
| `FORGE_TOKEN_LMSTUDIO`, `FORGE_TOKEN_CLINE_PLAN`, `FORGE_TOKEN_CLINE_ACT`, `FORGE_TOKEN_VSCODE` | `mcp_stdio_bridge.py:_choisir_jeton` | `LaForgeSbxOffline`, `LaForgeSbxOnline` | Pont STDIO MCP lancé depuis les bacs. |
| `FORGE_TOKEN_CLAUDE` | Scripts d'outillage (`appel_reel_profil_laforge_20261116.py`, `couverture_doc_briques_20261116.py`, `docker_mcp_find_doc_antigravity_20261121.py`) | `LaForgeSbxOnline`, `LaForgeSbxOffline` | Scripts ponctuels hors voie d'échange. |
| `FORGE_TOKEN_*` (tous agents) | `forge_hub_token_rotation.py:_vault_tokens` (`inventory`) | `LaForgeSbxOnline` | Inventaire/audit de rotation lancé en bac. |
| `FORGE_MCP_TOKEN` | `forge_process_inventory.py:_coffre_lisible` ← `forge_free_tier_census.py` | `LaForgeSbxOffline` | Sonde directe du coffre maître depuis le banc free-tier. |

#### B. Bruit `pytest`, sondes et scripts jetables dans `sandbox/logs/coffre_cloisonne_observations.jsonl`

- `FORGE_TOKEN_*` (catalogue complet de `config/agent_identities.json`) × `nokido_hub.py:_load_agent_tokens` (`script: __main__.py`) × `LaForgeSbxOffline` : rafales générées par `pytest` à l'import/exécution sans coffre de test factice sur tout le cycle.
- `FORGE_MCP_TOKEN`, `FORGE_TOKEN_OWNER_TUI` × `nokido_tui.py:load_token`, `nokido_hub.py:_jeton_maitre`, `forge_llm_format_bridge.py:load_token`, `forge_openai_proxy.py`, `forge_mpc_executor.py`, `forge_rbac.py:_load_breakglass_tokens`, `nokido_core.py:hub_status` (`script: __main__.py`, `-c`, `nokido_tui.py`) × `LaForgeSbxOffline` : lectures déclenchées au chargement de modules ou par des tests NR.
- Sondes/tests dédiés : `FORGE_TOKEN_SWARM_LANCEUR` × `test_forge_oauth_route.py` (`bacuser`), `FORGE_TOKEN_AGENT_QUI_NEXISTE_ABSOLUMENT_PAS` × `mcp_stdio_bridge.py` (`LaForgeSbxOffline`), `FORGE_TOKEN_TEMOIN_COF1` (`temoin_observateur_cof1.py`), `_run_*.py`, `audit_p0_bac_lit_coffre_20261202.py`.

#### C. Clés réservées dans `sandbox/secrets_reserves_lectures.jsonl` (tranches L1–100 et L24050–24202)

- `LAFORGE_SUPERVISOR_TOKEN` × `forge_resource_manager.py:_supervisor_auth_headers` × `LaForgeSbxOnline` (`veille_ci_durcissement_20261202.py`, `relancer_veilles_repli_tavily_20261201.py`) et `forge_supervisor_ctl.py` × `LaForgeTrusted` / `user`, `nokido_launcher.py` × `user` : `coffre_reserve` échoue (`ILLISIBLE`), puis **`coffre` (`machine_vault.dat`) sert la clé** grâce à `RESERVES_EN_TRANSITION`.
- `LAFORGE_ADMIN_TOKEN`, `LAFORGE_JWT_SECRET`, `FORGE_MCP_TOKEN`, `MCP_DEV_SECRET` × `nokido_web_hub.py`, `forge_ui_campaign.py`, `pytest` (`__main__.py`) × `LaForgeSbxOffline`, `user` : servis par `coffre` via `RESERVES_EN_TRANSITION`.
- `HUB_JWT_SECRET` (hors transition) × `LaForgeSbxOffline` : rendu en `issue: "FERME"`.

---

## 3. Interrupteur bloquant de `forge_coffre_cloisonne`

- **Emplacement du mode** : `app/forge_coffre_cloisonne.py::decision_lecture(compte, genre, ring, bacs, mode="observation", principal_exempte=None)` (L21–L34) implémente la logique `"observation"` (`aurait_refuse:...`, `ok=True`) vs `"enforce"` (`ok=False`).
- **État effectif aujourd'hui** : **`"observation"` est codé en dur** dans `app/forge_secrets.py::observer_lecture_cloisonnee` (L750). Il n'existe **aucune** variable d'environnement, fichier `.switch` ni configuration lue pour basculer `decision_lecture` en mode bloquant. De surcroît, `app/forge_secrets.py::get_secret` (L819–L824) appelle `observer_lecture_cloisonnee(key)` dans un bloc `try/except Exception` qui en ignore la valeur de retour booléenne (`OBSERVATION seulement (suite 3), ne refuse rien`).
- **Moment de lecture** :
  - `observer_lecture_cloisonnee(key)` s'exécute à **chaque appel `get_secret(key)`** (avant `_cache`), mais uniquement en mode figé `"observation"`.
  - L'exemption du hub (`_principal_exempte()`, L717–L735, `PRINCIPAUX_EXEMPTES` autorisant uniquement `NokidoMCP` à profondeur `0` via `forge_process_inventory.service_porteur`) est mise en cache **une fois au démarrage du processus** dans `_PRINCIPAL_MEMO["v"]`.
- **Autres interrupteurs existants (à ne pas confondre avec le cloisonnement coffre)** :
  - `NOKIDO_OAUTH_ENFORCE` (`app/forge_oauth_route.py::enforcement_arme()`, L49, lu à chaque appel) : gouverne uniquement `verifier_appel` HTTP DPoP/scope, **sans effet sur `get_secret`**.
  - `sandbox/echange_jeton_job.switch` (`app/forge_hub_client.py::_echange_arme()`) : active la voie client RFC 8693 (lu à l'import / `__init__` / `entetes_organe`).
  - `LAFORGE_DOTENV_MODE` (`app/forge_secrets.py::get_secret`, L924, lu à chaque appel) : ferme `Nokido.env` pour les secrets (`"ferme"` par défaut).
  - `RESERVES_EN_TRANSITION` (`app/forge_secrets.py`, L641–L657) : constante Python figée en dur au chargement du module.

---

## 4. Replis (`HubClient`, `forge_agent_proxy`, autres `get_secret`)

### 4.1 `HubClient` (`app/forge_hub_client.py`)

Quand l'échange RFC 8693/DPoP est refusé (`HTTP 400 invalid_scope`, etc.), expiré, que le hub est injoignable, que l'outil est `hors_outil`, ou que `NOKIDO_JOB_SUBJECT_TOKEN` / `NOKIDO_JOB_ID` manquent :
1. **Au chargement du module** (`_resolution_au_chargement`) : sauf si `(NOKIDO_JOB_SUBJECT_TOKEN and NOKIDO_JOB_ID and _echange_arme())` ou `_identite_injectee()`, résout immédiatement `_resoudre_jeton(_AGENT)` depuis le coffre (`get_secret`).
2. **À l'appel HTTP (`HubClient._req` → `_entetes_echange` → `_echanger_portee`)** : en cas de refus ou d'échec, l'incident est journalisé une fois dans `sandbox/logs/echange_replis_portee.jsonl` (9 entrées observées dans le journal réel, ex. `SUPERVISOR_CTL` avec `nokido_ensure_service:appel`, `CLIENT`), `_entetes_echange` renvoie `None`, et **`_req` bascule sur `self._jeton_courant()`**.
3. **Dans `_jeton_courant()`** :
   - Si `_echange_job` était armé et `not self.token`, résout en paresseux `_resoudre_jeton(self.agent)` : `FORGE_TOKEN_<AGENT>` → `FORGE_TOKEN_SERVICES` → `FORGE_MCP_TOKEN` via `get_secret`, avec repli final `_ENV_TOKENS` (lecture dans `Nokido.env`!).
   - Sauf si `LAFORGE_HUB_CLIENT_JETON_COURT == "0"`, appelle `app/forge_agent_credential.py::jeton_pour(agent)`. En cas d'échec du endpoint hub `/oauth`, **`jeton_pour` se rabat sur `_statique(agent)`** (lit `get_secret("FORGE_TOKEN_<AGENT>")` et renvoie un jeton statique marqué `STATIQUE_REPLI`).
4. **Repli final** : `HubClient.entetes_repli_env` complète encore par `os.environ.get("LAFORGE_HUB_TOKEN", "")`.
5. **`entetes_organe(agent, methode, uri, portee)`** : tente l'échange uniquement si jeton de job + switch présents ; sinon journalise dans `echange_replis_portee.jsonl` et lit `get_secret("FORGE_TOKEN_%s")` puis `get_secret("FORGE_TOKEN_SERVICES")`.

### 4.2 `forge_agent_proxy` (`app/forge_agent_proxy.py::_load_api_key`, L132–L177)

- **Chaîne à 5 étages** pour obtenir une clé fournisseur :
  1. `app/forge_key_rotation.py::resolve(name)` → `_pool` sur `_SUFFIXES = ["", "_2", "_3", "_4", "_5"]` → `_secret` appelle `forge_secrets.get_secret(name)` avec repli `os.environ.get(name)` ;
  2. Cache mémoire `_API_KEYS[name]` ;
  3. Appel direct `forge_secrets.get_secret(name)` ;
  4. `os.environ.get(name, "")` ;
  5. **Lecture directe et manuelle de `ROOT / "Nokido.env"`** (L155–L166), qui **contourne la fermeture `LAFORGE_DOTENV_MODE="ferme"`** de `forge_secrets.get_secret()`.
- **Compte d'exécution** : `forge_agent_proxy` s'exécute **dans le compte du processus qui l'importe** — donc sous `SYSTEM` dans le hub, mais tout aussi bien sous **`LaForgeSbxOnline`** ou **`LaForgeSbxOffline`** lors d'un `run_job`, CLI ou test, avec plein accès à `data/machine_vault.dat` (et à `Nokido.env` si lisible).

### 4.3 Autres replis notables (`get_secret`, maître ou `.env` direct)

- `tools/precautionary_pr_controller.py::_gh_token` (L82–L91) : `get_secret("GITHUB_TOKEN")`, sinon parsing manuel direct de `Nokido.env`.
- `tools/nokido_stdio_bridge.py` (L36–L42) : lecture directe de `FORGE_MCP_TOKEN` dans `Nokido.env` au chargement.
- `tools/forge_post_commit.py::_hub_token` (L194–L236) : `get_secret("FORGE_TOKEN_POST_COMMIT")`, sinon repli sur le maître **`get_secret("FORGE_MCP_TOKEN")`**.
- `app/forge_resource_manager.py::_supervisor_auth_headers` (L1740–L1767) : `get_secret("LAFORGE_SUPERVISOR_TOKEN")`, sinon repli **`get_secret("FORGE_MCP_TOKEN")`**, sinon `os.environ`.
- `app/forge_secrets.py::cle_integrite_hmac` (L318–L345) : `get_secret("NOKIDO_HMAC_KEY")`, sinon repli en transition sur **`get_secret("FORGE_MCP_TOKEN")`**.
- `tools/forge_secours_lanceur.py::_session_pour` (L51–L96) : lit `get_secret("FORGE_TOKEN_SWARM_LANCEUR")`, tente `_echange_job()`, sinon `login_agent` avec le secret statique.
- `app/forge_rss_watcher.py::_ingest` (L411–L522) : sans voie d'échange, tente `jeton_pour`, sinon `get_secret("FORGE_TOKEN_RSS_WATCHER")`, et si hub injoignable écrit directement en base RAG (`store_chunks`).
- `app/forge_mcp_registry.py::ToolRegistry.dispatch` (`act == "github"`, L6017–L6036) : `get_secret("GITHUB_TOKEN")` puis repli `os.environ.get("GITHUB_TOKEN", "")`.
- `tools/forge_push_sovereign.py::_cred_args` (L70–L100) : `get_secret("GITHUB_TOKEN")` / `get_secret("CODEBERG_TOKEN")`, sinon auth native git.

---

## 5. Classement actuel par genre vs genre réel

Aujourd'hui, **deux classements coexistent et sont tous deux incomplets** :
1. **Runtime (`app/forge_secrets.py::observer_lecture_cloisonnee`, L748)** : binaire — `"identite"` si `key.startswith("FORGE_TOKEN_") or key == "FORGE_MCP_TOKEN"`, sinon **`"autre"`** pour tout le reste.
2. **Audit statique (`tools/forge_secret_source_audit.py::nature`, L185–L225)** : sépare `CONFIG`, `INDETERMINE`, `CREDENTIAL_INTERNE` (`^(FORGE_TOKEN_|LAFORGE_)|_(ADMIN|SUPERVISOR|HUB|MCP|BRIDGE)_TOKEN$`) et `SECRET_EXTERNE` (le reste correspondant à `NOM_SECRET`).

| Secrets (exemples mesurés) | Runtime (`observer_lecture_cloisonnee`) | Réservé (`NOMS_RESERVES`) | Statique (`nature()`) | **Genre réel** | **Écart mesuré** |
|---|---|---|---|---|---|
| `FORGE_TOKEN_*` (tous agents) | `identite` | Non | `CREDENTIAL_INTERNE` | `identite` | Classé identité, mais **non bloqué** (`"observation"` en dur) et lisible en `machine_vault.dat`. |
| `FORGE_MCP_TOKEN` | `identite` | Oui (**en transition**) | `CREDENTIAL_INTERNE` | `identite` (maître) | Encore dans `RESERVES_EN_TRANSITION` : reste lisible par les bacs via `machine_vault.dat`. |
| `LAFORGE_ADMIN_TOKEN`, `LAFORGE_SUPERVISOR_TOKEN` | **`autre`** | Oui (**en transition**) | `CREDENTIAL_INTERNE` | **`identite`** (admin/superviseur) | Classés `"autre"` au runtime ET encore en transition : lus par les bacs (`job_847ed0b532c7.log`, `secrets_reserves_lectures.jsonl`). |
| `MCP_DEV_SECRET`, `LAFORGE_JWT_SECRET`, `LAFORGE_PRIV_BRIDGE_HMAC` | **`autre`** | Oui (**en transition**) | `SECRET_EXTERNE` (pour `MCP_DEV_SECRET` !) / `CREDENTIAL_INTERNE` | **`autre`** (auth/JWT/HMAC interne) | `MCP_DEV_SECRET` mal classé `SECRET_EXTERNE` en statique ; tous 3 encore lisibles par les bacs via `RESERVES_EN_TRANSITION`. |
| `HUB_JWT_SECRET`, `LAFORGE_JWT_ED25519_PRIVE`, `LAFORGE_DB_KEY`, `FORGE_ENCRYPT_KEY`, `FORGE_PERSONA_HMAC_KEY`, `firewall_log_hmac`, `LAFORGE_VC_KEYFILE_B64` | **`autre`** | Oui (**fermés**) | `CREDENTIAL_INTERNE` / `SECRET_EXTERNE` / `INDETERMINE` (`firewall_log_hmac`) | **`autre`** (crypto/intégrité hôte) | Fermés en `coffre_reserve`, mais `os.environ` reste ouvert et classement statique hétérogène. |
| `NOKIDO_AGENT_APP_PRIVATE_KEY` | **`autre`** | **Non** | `SECRET_EXTERNE` | **`signature-push`** (clé RSA GitHub App bot) | Ni réservé ni typé `signature-push` : déchiffrable par tout bac via `machine_vault.dat`. |
| `GITHUB_TOKEN`, `CODEBERG_TOKEN`, `GITLAB_TOKEN`, `SOURCEFORGE_SSH_PASSKEY` | **`autre`** | **Non** | `SECRET_EXTERNE` | **`signature-push`** (push/écriture forge) | Mélangés avec les clés LLM/services, exposés à tous les bacs en `machine_vault.dat`. |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY`, `DEEPSEEK_API_KEY`, `XAI_API_KEY`, `COHERE_API_KEY`, `HF_TOKEN`, `CEREBRAS_API_KEY`, `TOGETHER_API_KEY`, `NVIDIA_API_KEY`, `SAMBANOVA_API_KEY`, `GITHUB_MODELS_TOKEN`, etc. (+ pools `_2.._5`) | **`autre`** | **Non** | `SECRET_EXTERNE` | **`fournisseur`** (LLM) | Aucun genre `fournisseur` ni isolation : lisibles par tous les bacs (`job_847ed0b532c7.log`). |
| `SMITHERY_API`, `KAGGLE_API_TOKEN`, `TAVILY_API_KEY`, `WOODPECKER_TOKEN`, `NOKIDO_HMAC_KEY`, `FREEBOX_APP_TOKEN`, `PCVL_CLOUD_TOKEN`, `QUANDELA_TOKEN` | **`autre`** | Non | `SECRET_EXTERNE` (sauf `NOKIDO_HMAC_KEY`: interne HMAC) | **`autre`** / **`fournisseur`** (services tiers / intégrité) | Mélangés en `"autre"` au runtime. |

---

## 6. Plan des lots 2 à 4

### Lot 2 — Fermeture des `identite` et `signature-push` depuis les bacs

- **Objectif** : empêcher tout bac (`LaForgeSbxOnline`, `LaForgeSbxOffline`, `bacuser`) de lire les clés de genre `identite` (y compris `LAFORGE_ADMIN_TOKEN`, `LAFORGE_SUPERVISOR_TOKEN`) et `signature-push` (`GITHUB_TOKEN`, `CODEBERG_TOKEN`, `GITLAB_TOKEN`, `NOKIDO_AGENT_APP_PRIVATE_KEY`), tout en laissant le genre `fournisseur` ouvert jusqu'au Lot 4.
- **Fichiers à modifier** :
  - `app/forge_coffre_cloisonne.py` : ajouter le genre `signature-push` et le refus ciblé par ensemble de genres bloqués.
  - `app/forge_secrets.py` : typer `identite` (incluant `LAFORGE_ADMIN_TOKEN`, `LAFORGE_SUPERVISOR_TOKEN`) et `signature-push` dans `observer_lecture_cloisonnee` (et retirer le bloc `try` silencieux pour appliquer réellement le refus quand l'interrupteur est armé) ; sortir `FORGE_MCP_TOKEN`, `LAFORGE_ADMIN_TOKEN`, `LAFORGE_JWT_SECRET`, `MCP_DEV_SECRET`, `LAFORGE_PRIV_BRIDGE_HMAC`, `LAFORGE_SUPERVISOR_TOKEN` de `RESERVES_EN_TRANSITION` (après migration des lecteurs hôtes vers `coffre_reserve` / WCM) ; introduire un interrupteur bloquant ciblé par genre lu à chaque appel.
  - Migrer/adapter les lecteurs légitimes hors `run_job` : `tools/forge_post_commit.py`, `app/forge_resource_manager.py` (`demander_bail`, `_supervisor_auth_headers`), `tools/forge_supervisor_ctl.py`, `app/forge_rss_watcher.py` (supprimer la lecture `get_secret` à l'import dans `forge_hub_client._resolution_au_chargement` quand en bac, et couvrir `nokido_ensure_service:appel` / `rag:ingest`), `tools/forge_roadmap_keeper.py`, `tools/mcp_stdio_bridge.py`.
- **Risques de casse (d'après le Point 2)** :
  - **Élevé** : `tools/forge_post_commit.py` (hook git sous `LaForgeSbxOffline` sans `NOKIDO_JOB_SUBJECT_TOKEN` → rupture d'indexation post-commit) ; `app/forge_resource_manager.py::demander_bail` dans `ci_local.py` (`LaForgeSbxOffline`) et `_supervisor_auth_headers` (`LAFORGE_SUPERVISOR_TOKEN` sous `LaForgeSbxOnline`) ; `tools/forge_supervisor_ctl.py` hors `run_job` ; `app/forge_rss_watcher.py` si importé/lancé hors `run_job`.
  - **Moyen** : `pytest` exécutant `nokido_hub.py`, `forge_openai_proxy.py`, `forge_llm_format_bridge.py`, `forge_rbac.py`, `nokido_tui.py` sous `LaForgeSbxOffline` si le coffre de test factice n'est pas actif dès l'import.
  - **Attendu (volontaire)** : tout script `push`/GitHub (`forge_push_sovereign.py`, `publish_multi.py`, `forge_codeberg_sync.py`, `precautionary_pr_controller.py`) lancé depuis un bac échouera sur `GITHUB_TOKEN`/`CODEBERG_TOKEN` et devra s'exécuter côté hôte (`user`/`SYSTEM`) ou via le hub.
- **NR exigés** :
  - NR exécutant le **VRAI chemin `run_job`** (`app/forge_job_runner.py` / `app/forge_sandbox_exec.py` sous `LaForgeSbxOnline` et `LaForgeSbxOffline`, sans mock de `get_secret`) : vérifier le refus réel des `FORGE_TOKEN_*`, `FORGE_MCP_TOKEN`, `LAFORGE_ADMIN_TOKEN`, `LAFORGE_SUPERVISOR_TOKEN`, `GITHUB_TOKEN`, `CODEBERG_TOKEN`, `NOKIDO_AGENT_APP_PRIVATE_KEY` ; vérifier l'exemption conservée pour `NokidoMCP` à profondeur `0` ; vérifier que les jobs légitimes (`SELF_PATCHER`, `RSS_WATCHER`, `JOB`) passent uniquement par échange RFC 8693 DPoP et que `forge_post_commit.py` reste opérationnel.

### Lot 3 — Actions du bot GitHub (`commit_signe` / `creer_ref` / `publier_arbre_signe`) côté hôte

- **Objectif** : sortir `NOKIDO_AGENT_APP_PRIVATE_KEY` des bacs et exécuter toutes les opérations signées du bot côté hôte via une action gouvernée du hub, le bac ne recevant qu'une capacité DPoP à portée dédiée.
- **Fichiers à modifier** :
  - `app/forge_secrets.py` : ajouter `NOKIDO_AGENT_APP_PRIVATE_KEY` à `NOMS_RESERVES` (hors `RESERVES_EN_TRANSITION`), scellée dans `coffre_reserve.dat` (`SYSTEM` seul).
  - `app/forge_mcp_registry.py` (aujourd'hui `ToolRegistry.dispatch` L6006–L6080 ne gère que la lecture API REST dans `act == "github"`) + `app/forge_oauth_route.py` : ajouter l'action hub côté `SYSTEM` encapsulant `commit_signe`, `creer_ref` et `publier_arbre_signe` de `app/forge_github_app.py`, protégée par ring/portées OAuth dédiées (`github_bot:...`) et la politique de `config/nokido_bot.json`.
  - `app/forge_github_app.py` et `tools/forge_dist_publish.py` (`push_remotes`) : appeler l'action hub au lieu de charger la clé RSA localement depuis un bac.
- **Risques de casse** :
  - `tools/forge_dist_publish.py` est aujourd'hui le seul appelant identifié de `publier_arbre_signe` / `creer_ref` : s'il tourne depuis un compte non-`SYSTEM` (bac ou opérateur sans relais hub), la lecture directe de `NOKIDO_AGENT_APP_PRIVATE_KEY` cassera dès mise en réserve.
- **NR exigés** :
  - Bac tentant `get_secret("NOKIDO_AGENT_APP_PRIVATE_KEY")` → refusé (`PermissionError`/`FERME`).
  - Job bac muni d'une capacité RFC 8693 DPoP sans portée `github_bot:*` → `403 insufficient_scope`.
  - Job bac avec portée autorisée appelant l'action hub → succès sur dépôt/branche autorisés dans `config/nokido_bot.json`, refus sur branche protégée ou hors politique, sans jamais exposer la clé RSA ni le JWT d'installation au bac.

### Lot 4 — Clés fournisseurs via `forge_agent_proxy` et suppression du repli statique `HubClient`

- **Objectif** : retirer aux bacs l'accès aux clés `fournisseur` (tous appels LLM routés par le hub / `forge_agent_proxy` sous `SYSTEM`) et supprimer les replis statiques de `HubClient` et lectures directes de `Nokido.env`.
- **Fichiers à modifier** :
  - `app/forge_secrets.py` & `app/forge_coffre_cloisonne.py` : activer le blocage pour le genre `fournisseur` (et/ou déplacer les clés fournisseurs et pools `_2.._5` vers `coffre_reserve.dat` sous `SYSTEM`).
  - `app/forge_agent_proxy.py::_load_api_key` (L132–L177) & `app/forge_key_rotation.py` : supprimer le parsing direct de `Nokido.env` (L155–L166) et restreindre l'appel direct aux API fournisseurs au processus hôte du hub ; côté bac, router `ask()` via le hub.
  - `tools/precautionary_pr_controller.py::_gh_token` & `tools/nokido_stdio_bridge.py` : supprimer le parsing direct de `Nokido.env`.
  - `app/forge_hub_client.py` (`_resolution_au_chargement`, `_jeton_courant`, `_resoudre_jeton`, `_ENV_TOKENS`, `entetes_repli_env`), `app/forge_agent_credential.py::_statique`, `tools/forge_secours_lanceur.py` : supprimer le repli statique `FORGE_TOKEN_*` / `FORGE_TOKEN_SERVICES` / `FORGE_MCP_TOKEN` / `.env` quand la voie d'échange est active ou en contexte bac (échec explicite *fail-closed* si l'échange RFC 8693/DPoP échoue).
- **Risques de casse** :
  - Scripts d'audit ou bancs lancés en bac qui interrogent directement les fournisseurs (`tools/forge_provider_catalogue.py`, `tools/forge_free_tier_census.py`, `forge_endpoint_monitor`) ou importent `forge_agent_proxy` sans passer par le hub : devront passer par le hub ou tourner hors bac.
  - Tout job dont la portée manque dans `POLITIQUE_DEFAUT` / `IDENTITES_PAR_SCRIPT` (`app/forge_oauth_route.py`, ex. les 9 replis vus dans `sandbox/logs/echange_replis_portee.jsonl`) cassera au lieu de retomber silencieusement sur `FORGE_TOKEN_*` tant que sa portée n'est pas déclarée.
- **NR exigés** :
  - Bac lisant une clé fournisseur (`GROQ_API_KEY`, `GEMINI_API_KEY`, etc.) via `get_secret` ou `forge_agent_proxy._load_api_key` (y compris avec clé présente dans `Nokido.env`) → refusé.
  - Bac appelant `ask` via le hub avec jeton échangé DPoP → succès (clé fournisseur lue uniquement côté `SYSTEM` dans le hub).
  - `HubClient` sous échange refusé (`invalid_scope`), expiré ou hub muet → erreur explicite, **zéro lecture de `FORGE_TOKEN_*` au coffre ni de `Nokido.env`**, zéro envoi d'un jeton statique sur le fil.
