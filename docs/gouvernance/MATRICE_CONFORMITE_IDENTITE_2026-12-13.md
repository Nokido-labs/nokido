# Matrice de conformité — identité, autorisation, preuve d'origine (2026-12-13)

Statut : **SPÉCIFICATION SEULE** (décision owner 13/12 : « spec seule d'abord »). Aucun code ne s'écrit sur la
cible SPIFFE / JWS M2M avant relecture owner de ce document. Patron : `docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md`
(exigence → critère observable → menace → organe `fichier::fonction` → état → preuve).

Documents d'entrée, non recopiés ici :
- authentification externe OAuth 2.1 (RFC, étapes E0-E5) : `docs/PLAN_OAUTH_MCP_HUB_20261102.md` ;
- inventaire des signatures et clés (TPM, JWS du hub, DPoP) : `docs/securite/pq_l3_chaine_confiance_code_20261208.md` ;
- audit du client OAuth de l'AGY interactif : `docs/audits/AUDIT_IDENTITE_OAUTH_AGY_INTERACTIF_2026-12-13.md` ;
- dette déclarée « identité non attestée (SPIFFE) » : `tools/forge_identity_registry_upgrade.py` L53, L241.

## 1. Séparation des responsabilités (doctrine cible)

| question | réponse normative | porteur existant |
|---|---|---|
| qui es-tu, vu de l'extérieur ? | OAuth 2.1 (client préinscrit ou DCR), jeton at+jwt ES256 du hub | `app/forge_oauth_clients.py`, `app/forge_oauth_http.py` |
| quel workload parle ? | SPIFFE ID **dérivé** de `config/agent_identities.json` (aucun second registre) | INCONNU (à créer comme fonction pure, pas comme registre) |
| que peut-il faire ? | Capability-Based Access Control : ring + scopes + audience + expiration + révocation | `app/forge_integrity.py::CapabilityToken` |
| ce message vient-il de celui qui le signe ? | JWS ES256 sur JSON canonicalisé RFC 8785 | ABSENT : `forge_m2m_protocol.sceller_message` déclare `preuve_origine = False` |

Règle : **une authentification n'accorde jamais un droit.** Un SPIFFE ID valide, un jeton OAuth valide ou une
signature valide disent QUI ; le ring et les scopes ne viennent que du registre et du `CapabilityToken`.

## 2. Gabarit de nommage des clients OAuth préinscrits (décision owner 13/12)

```
nkc_<agent>_<canal>_<flux>_<identite>[_<compte>]
```

| segment | sens | exemple | interdit |
|---|---|---|---|
| `agent` | famille d'agent | `agy` | nom de produit commercial complet |
| `canal` | binaire ou point d'entrée | `cli`, `ide`, `app`, `headless` | — |
| `flux` | flux d'authentification | `oauth` (authorization_code + PKCE S256) | — |
| `identite` | surface (pas l'acteur) | `interactif`, `slot1`, `gcp` | e-mail, identifiant de compte Google |
| `compte` | compte machine Windows qui exécute, quand la gestion de comptes s'ouvre | label du registre des comptes | nom d'utilisateur Windows brut, e-mail, SID |

Registre des comptes : PARTIEL — `app/forge_sandbox_exec.py` L67-L69 (`USER_ONLINE`, `USER_OFFLINE`, `USER_TRUSTED`)
nomme les seuls comptes de bac ; le compte owner n'a AUCUN label stable (à créer avant le premier segment
`<compte>`, sans nom d'utilisateur brut). Constantes de code, pas un registre : à rattacher au registre d'identités.

Correspondance SPIFFE (dérivée, jamais stockée ; forme longue bijective, décision owner 13/12) :
`nkc_<agent>_<canal>_oauth_<identite>[_<compte>]` ↔
`spiffe://nokido/agent/<agent>/channel/<canal>/flow/oauth/identity/<identite>[/machine/<compte>]`,
ex. `nkc_agy_cli_oauth_interactif` ↔ `spiffe://nokido/agent/agy/channel/cli/flow/oauth/identity/interactif`.
`instance_id` et `generation` n'entrent JAMAIS dans l'ID (enveloppe signée seulement) ; `<compte>` = label stable du
registre, jamais un SID ni un nom d'utilisateur.

Clients déjà en service (`nkc_agy_headless_1`, `nkc_agy_headless_gcp`, `nkc_agy_gcp`, `nkc_agy_app`, `nkc_agy_ide`) :
**dérogation datée**, alias vers le gabarit plus tard (décision owner 13/12), aucun jeton invalidé maintenant.

## 3. Matrice

États : `SATISFAIT` (critère vérifié, preuve citée) · `PARTIEL` · `NON SATISFAIT` · `INCONNU` (non mesuré).
Colonne Organe : `fichier::fonction` (Lnn) lu dans le code vivant, sinon `INCONNU`.

| requirement_id | Exigence | Critère d'acceptation observable | Menace couverte | Organe | État | Preuve |
|---|---|---|---|---|---|---|
| IDN-NOM-001 | Tout NOUVEAU client préinscrit MUST suivre le gabarit §2 | NR : chaque clé de `CLIENTS_PREINSCRITS` absente de la liste de dérogation datée correspond à `^nkc_[a-z0-9]+_[a-z0-9]+_oauth_[a-z0-9]+(_[a-z0-9]+)?$` | surfaces confondues ; révocation non unitaire | `app/forge_oauth_clients.py::client_id_conforme`, `DEROGATION_GABARIT_NKC` | SATISFAIT | `tests/nr/test_gabarit_client_oauth_nr.py` (958ef79ef) |
| IDN-NOM-002 | Un client_id MUST NOT contenir d'e-mail, de nom d'utilisateur brut ni de SID | NR : refus de tout client_id contenant `@`, `S-1-` ou le nom du compte courant | fuite d'identité personnelle dans un registre publiable | `app/forge_oauth_clients.py::client_id_conforme` | PARTIEL (`@` et `S-1-` refusés ; nom du compte courant NON vérifié) | `tests/nr/test_gabarit_client_oauth_nr.py` |
| IDN-AGY-001 | L'AGY interactif MUST s'authentifier par le client préinscrit `nkc_agy_cli_oauth_interactif[_<compte>]`, entrée `OAUTH_NKC_*` au registre, ring choisi au tray | après `/mcp auth` du profil interactif : nombre de clients DCR « Google Antigravity » de `sandbox/oauth_clients/clients.json` inchangé, et jeton émis portant ce client_id | 236 inscriptions DCR mesurées le 13/12 (job_9b1abbd812ad), identité jetable à chaque ré-authentification | `app/forge_oauth_clients.py::CLIENTS_PREINSCRITS` (`nkc_agy_cli_oauth_interactif`) ; `config/agent_identities.json` (`OAUTH_NKC_AGY_CLI_OAUTH_INTERACTIF`) | PARTIEL (client et registre en place 958ef79ef ; bascule du profil interactif et comptage DCR après `/mcp auth` À FAIRE) | job_9b1abbd812ad ; `tests/nr/test_gabarit_client_oauth_nr.py` |
| IDN-DCR-001 | Un client DCR obsolète MUST être marqué révoqué (statut + date), jamais supprimé ; aucun jeton ne s'adosse à un client révoqué | NR : jeton d'un client révoqué → 401 à l'appel suivant ; le client reste lisible au registre | identités mortes réutilisables ; perte d'historique | `app/forge_oauth_clients.py::AutoriteClientsHub.revoquer_client` (L805-L832) | PARTIEL | `tests/nr/test_oauth_revoquer_client_nr.py` |
| IDN-DCR-002 | Un client DCR sans jeton émis depuis N jours SHOULD expirer automatiquement (révoqué, conservé) | NR à horloge injectée : N+1 jours sans jeton → révoqué | accumulation indéfinie du registre | INCONNU (cherché : `app/forge_oauth_clients.py::AutoriteClientsHub`) | NON SATISFAIT | — |
| IDN-SSOT-001 | Le SPIFFE ID MUST être une fonction pure de `config/agent_identities.json` ; aucun fichier ne stocke de SPIFFE ID | NR : toute identité du registre → exactement un SPIFFE ID ; grep du dépôt : aucune donnée `spiffe://` hors code de dérivation et doc | second SSoT divergent | INCONNU (cherché : `app/forge_m2m_protocol.py`, `config/agent_identities.json`) | NON SATISFAIT | — |
| IDN-DIST-001 | Identité logique, acteur, surface, incarnation (`instance_id`, `generation`) et processus observé MUST rester des champs distincts dans le jeton et la trace | lecture d'un jeton hub et d'une trace M2M : cinq champs distincts, aucun déduit d'un autre | `SIGNAL` ≠ `PREUVE DE VIE` (constitution) | `app/forge_m2m_protocol.py::sceller_message` (L303-L348, incarnation) ; reste INCONNU | PARTIEL | — |
| IDN-AUTHZ-001 | Une identité authentifiée sans entrée de ring au registre MUST n'obtenir que la lecture (liste blanche) | NR : jeton valide d'un client absent du registre → aucune écriture, aucun `run` | `CONTROL` ≠ `OWNERSHIP` ; élévation par simple authentification | `app/forge_auth_tokens.py::ring_sans_maitre` (L424-L443) | PARTIEL (NR sur `ring_sans_maitre` avec registre INJECTÉ ; le `ring_de` réel du hub n'est pas encore exercé) | `tests/nr/test_identite_signal_jamais_droit_nr.py::test_idn_authz_001` |
| IDN-SIG-001 | PID, chemin de binaire, ligne de commande et `clientInfo.name` MUST NOT accorder ni élever un droit (signal défensif seulement) | NR : PID ou `clientInfo` falsifié → droits inchangés (refus possible, élévation jamais) | usurpation par imitation de processus | `app/forge_oauth_clients.py::lier_identite_surface` (L285-L375, audit AGY) | SATISFAIT (refus de liaison + décision d'accès inchangée + aucune entrée PID/clientInfo dans `verifier_acces`) | `tests/nr/test_identite_signal_jamais_droit_nr.py::test_idn_sig_001_*` |
| IDN-DELEG-001 | Une délégation RFC 8693 MUST réduire les privilèges, jamais les élargir | NR : échange demandant un scope hors du jeton sujet → refus | escalade par délégation | `app/forge_integrity.py::attenuer_ou_refuser` (L220-L244) ; `app/forge_token_exchange.py::echanger` / `emettre_jeton_lie` (`aud` inscrit 13/12) | PARTIEL (voir §3 ter : `may_act`, `act` imbriqué, contrôle `aud` consommateur absents) | `tests/nr/test_echange_audience_inscrite_nr.py` |
| IDN-M2M-001 | Un message M2M MUST porter une preuve d'origine : JWS ES256 sur JSON canonicalisé RFC 8785, avec `iss`, `aud`, `iat`, `exp`, `jti`, `instance_id`, `generation`, `content_fingerprint` | NR : signature forgée, message rejoué (`jti`), mauvaise audience, clé révoquée, identité déclarée sans clé → refus chacun | origine M2M non prouvée (HMAC à secret partagé, aucune non-répudiation) | `app/forge_m2m_protocol.py::sceller_message` (L303-L348, `preuve_origine = False`) | NON SATISFAIT | `tests/nr/test_m2m_sceau_integrite_nr.py` documente la limite |
| IDN-KEY-001 | La spec MUST NOT revendiquer de non-répudiation entre processus d'un même compte : une clé TPM non exportable n'est pas isolée | ce document et toute fiche de conformité énoncent la limite ; aucun verdict « non-répudiation » sans isolement de compte | fausse garantie | `app/forge_persona_tpm.py` | SATISFAIT (limite déclarée ici) | ce document |
| IDN-TRANS-001 | Le transport service à service SHOULD être contraint à l'émetteur (mTLS X.509-SVID ou DPoP) | jeton volé rejoué depuis un autre processus → refus | jeton porteur volé utilisable (dette `forge_identity_registry_upgrade` L53) | `app/forge_dpop.py::verifier` (L392-L504) ; `app/forge_oauth_clients.py::AutoriteClientsHub.verifier_acces` (L837-L887) | PARTIEL | — |
| IDN-ENV-001 | La politique d'environnement MUST être définie PAR PROFIL AGY ; aucune purge globale de `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GOOGLE_GENAI_USE_VERTEXAI` | NR : le profil `ANTIGRAVITY_GCP` garde ses variables quand le profil interactif les retire | casser le profil Vertex en croyant isoler l'abonnement | INCONNU (cherché : `tools/forge_task_executor.py` via rag) | INCONNU | — |
| IDN-PRIV-001 | L'e-mail du compte Google MUST NOT être persisté (quota, statusLine, audit, fixture) | NR : sortie `agy usage --json` ingérée → aucun `@` dans ce qui est écrit | donnée personnelle dans un artefact publiable | INCONNU (cherché : `app/forge_oauth_clients.py`) | PARTIEL (`forge_quota_tracker.lire_agy_usage` ne garde aucune adresse, prouvé avec e-mails en entrée ; aucun ÉMETTEUR ne capture encore `agy usage --json` en production) | `tests/nr/test_agy_usage_quota_nr.py::test_adresse_email_en_entree_jamais_en_sortie` ; fixture `tests/fixtures/agy_usage_1_5_30.json` |
| IDN-SPIRE-001 | SPIRE MUST NOT être installé sans décision owner ; un pilote éventuel mesure le gain d'attestation face aux clés TPM et aux comptes Windows | décision owner datée avant tout service SPIRE | dépendance lourde sans gain mesuré | — | SATISFAIT (hors périmètre) | décision owner 13/12 |

## 3 bis. Page locale « Clients OAuth » (décision owner 13/12)

Demande owner : « une page Nokido qui gère facilement en local l'inscription de client avec son périmètre, branche-toi
à l'existant ». Choix owner 13/12 :
- **stockage = DONNÉE** dans le registre de l'autorité (`sandbox/oauth_clients/clients.json`), origine
  `owner_page`, chaque écriture confirmée au tray ; les clients système restent dans `CLIENTS_PREINSCRITS` (code) ;
- **périmètre** = ring + outils MCP autorisés + chemins d'écriture + expiration ;
- **liste + révocation** (unitaire et par lot, conservée), dont les 235 DCR morts ;
- **toutes les RFC correspondantes**.

Existant à brancher (aucun système parallèle) :

| besoin | organe existant |
|---|---|
| inscrire, lire, révoquer un client | `app/forge_oauth_clients.py::AutoriteClientsHub` (`inscrire`, `client`, `revoquer_client` L805-L832) |
| ring au registre d'identités | `app/forge_ring_admin.py::inscrire_client_oauth` (L66, journal `logs/ring_admin_audit.log`) |
| chemins d'écriture | `config/agent_identities.json` `write_paths`, lu par `forge_mcp_security.get_agent_write_paths` |
| outils autorisés | INCONNU : périmètre d'outils par client (`tool_scope` du hub ; `tools/forge_pair_mcp.py` outils du pair) |
| owner seul, en local | `tools/nokido_hub.py::_appelant_loopback_du_proprietaire` (L1413, EXG-C15) |
| accord owner | INCONNU : mécanisme `confirmer_owner` / fenêtre de consentement du tray (`nokido_hub.py` L7403 `_notifier`) |
| gabarit du client_id | `app/forge_oauth_clients.py::client_id_conforme` (958ef79ef) |
| montage | routes `/admin/*` de `tools/nokido_hub.py` (L7467) |

RFC applicables :

| RFC | ce que la page MUST respecter |
|---|---|
| RFC 7591 (inscription dynamique) | métadonnées de client validées par la MÊME fonction que `/oauth/register` (`valider_inscription`) : `redirect_uris`, `grant_types`, `response_types`, `token_endpoint_auth_method`, `scope`, `client_name` ; `client_id_issued_at` posé |
| RFC 7592 (gestion d'un client inscrit) | lecture, mise à jour et désactivation d'un client inscrit ; ici par l'owner local, jamais par le client lui-même sans `registration_access_token` ; une suppression RFC 7592 se traduit par une révocation CONSERVÉE |
| RFC 6749 §3.3 + RFC 9068 | le périmètre se traduit en `scope` déclaré du client ; un jeton n'obtient jamais un scope hors de ce périmètre ; `scope` présent dans le jeton at+jwt |
| RFC 8707 (indicateurs de ressource) | audience fixée par client ; une ressource non déclarée est refusée |
| RFC 7009 (révocation) | révoquer un client coupe ses jetons d'accès ET de rafraîchissement à l'appel suivant |
| OAuth 2.1 + RFC 7636 (PKCE) | client public : PKCE S256 obligatoire, `token_endpoint_auth_method = none`, aucun secret |
| RFC 8252 (applications natives) + RFC 9700 (BCP sécurité) | redirections : bouclage `127.0.0.1`/`[::1]` à port variable, ou HTTPS de la liste admise ; jamais de joker ; jamais de flux implicite ni de mot de passe |
| RFC 8414 / RFC 9728 | les métadonnées publiées (`scopes_supported`) restent cohérentes avec les périmètres inscrits |

| requirement_id | Exigence | Critère d'acceptation observable | Menace couverte | Organe | État | Preuve |
|---|---|---|---|---|---|---|
| IDN-PAGE-001 | La page et ses routes d'écriture MUST n'être servies qu'à l'owner en local | NR : appel depuis un compte de bac, depuis une origine étrangère, ou sans loopback → 403 ; GET et POST couverts | administration des clients par un processus non owner | `nokido_hub.py::_appelant_loopback_du_proprietaire` | NON SATISFAIT | — |
| IDN-PAGE-002 | Toute écriture (inscrire, modifier le périmètre, révoquer) MUST être confirmée au tray avant effet | NR : écriture sans accord → aucun changement de `clients.json` ni de `agent_identities.json` ; accord refusé → idem | geste d'administration silencieux (CSRF, script) | INCONNU (accord tray) | NON SATISFAIT | — |
| IDN-PAGE-003 | L'inscription MUST passer par `AutoriteClientsHub` et la validation RFC 7591 de `/oauth/register` ; client_id conforme au gabarit (`client_id_conforme`) ; origine `owner_page` | NR : métadonnée invalide (redirection joker, flux implicite, secret sur client public) → refus avec le code RFC 7591 ; client_id hors gabarit → refus | client mal formé ou dangereux inscrit à la main | `AutoriteClientsHub.inscrire` ; `client_id_conforme` | NON SATISFAIT | — |
| IDN-PAGE-004 | Le périmètre (ring, outils, chemins, expiration) MUST s'écrire par les organes existants et se traduire en `scope` RFC 6749 du client ; un jeton n'obtient jamais un scope hors périmètre | NR : demande d'autorisation avec un scope hors périmètre → `invalid_scope` ; jeton émis : `scope` ⊆ périmètre | élévation par jeton plus large que le périmètre | `forge_ring_admin.inscrire_client_oauth` ; reste INCONNU | NON SATISFAIT | — |
| IDN-PAGE-005 | Révocation unitaire et par lot MUST être CONSERVÉE (statut + date + auteur), couper accès et rafraîchissement (RFC 7009), et rester visible dans la liste | NR : client révoqué → 401 à l'appel suivant (accès et rafraîchissement) ; toujours lisible au registre ; lot de N → N révoqués, 0 supprimé | perte d'historique ; jeton survivant à la révocation | `AutoriteClientsHub.revoquer_client` | PARTIEL (unitaire existe) | `tests/nr/test_oauth_revoquer_client_nr.py` |
| IDN-PAGE-006 | La liste MUST classer chaque client par origine (code, DCR, page), état (actif, révoqué, expiré, INCONNU) et dernière émission de jeton ; jamais de secret affiché | NR : client sans trace d'émission → « dernière émission : INCONNU », jamais « jamais » ; aucun jeton ni empreinte de secret dans le HTML | `UNKNOWN` ≠ `NO` ; fuite de secret | INCONNU | NON SATISFAIT | — |
| IDN-PAGE-007 | Expiration : passé `expire_le`, le client MUST être révoqué (conservé) au premier contrôle, sans tâche planifiée nécessaire | NR à horloge injectée : jeton d'un client expiré → refus ; registre : statut expiré, client conservé | client oublié vivant indéfiniment (IDN-DCR-002) | INCONNU | NON SATISFAIT | — |
| IDN-PAGE-008 | Chaque écriture MUST laisser une ligne d'audit (qui, quoi, avant, après, accord tray) sans valeur secrète | NR : inscrire + révoquer → 2 lignes d'audit, aucune valeur de secret | action d'administration non traçable | `logs/ring_admin_audit.log` (ring) ; reste INCONNU | PARTIEL | — |

## 3 ter. Revue pair ChatGPT (13/12, sur 809dd4eef) — confrontée au code

Pair externe = CONTEXTE, pas CAUSE : chaque constat ci-dessous a été revérifié dans le code avant d'entrer ici.

| Point | Proposition du pair | Vérification au code | Statut |
|---|---|---|---|
| Forme SPIFFE ID | `spiffe://nokido/agent/<agent>/channel/<canal>/flow/oauth/identity/<identite>[/machine/<compte>]`, bijection avec le gabarit `nkc_*` (garder `agy`, l'acteur canonique `ANTIGRAVITY` reste au registre) ; `instance_id`/`generation` JAMAIS dans l'ID, seulement dans l'enveloppe signée | aucune dérivation SPIFFE dans le code (confirmé) | ADOPTÉ (owner 13/12), reporté au §2 |
| SVID sans SPIRE | le hub peut être l'autorité locale SEULEMENT s'il implémente émission + validation (clé dédiée publiée, `sub` lié au registre, `aud` exact, `exp`, `kid` + rotation, révocation) ; JWT-SVID ≤ 5 min (politique Nokido) ; `jti` seul n'est pas un anti-rejeu | `forge_dpop.CleTpm` : clés TPM niveau machine, pas d'attestation de processus (confirmé par le commentaire du module) | REPORTÉ tant que l'isolation Windows par slot (compte ou SID dédié + ACL) n'est pas MESURÉE |
| Format M2M | JWS compact complet ES256 + `kid`, charge RFC 8785 ; PAS RFC 7797 (`b64=false`) ; enveloppe signée : `iss aud iat exp jti instance_id generation content_fingerprint` ; SHA-256 complet | **correction du pair** : une canonicalisation RFC 8785 EXISTE (`app/forge_mcp_registry.py::_jcs_encoder` L146, `_jcs_nombre` L121, `sha256_canonique_rfc8785`) → à RÉUTILISER, pas à recréer ; `_empreinte_contenu` (`forge_m2m_protocol` L272) reste un json trié tronqué à 16 car., pas JCS | IDN-M2M-001 NON SATISFAIT inchangé |
| Anti-rejeu M2M | unicité `(iss, jti)` chez le destinataire, transactionnelle, AVANT effet, dans le SQLite de `agent_messages` ; persistance indisponible = REFUS (jamais fail-open) ; `app/web_hub/jti_cache.py` ne convient pas (cache de révocation, persistance asynchrone) | 24 sites d'insertion `agent_messages` documentés dans `forge_m2m_protocol` : le contrôle se raccorde au point commun, pas à un producteur | nouvelle exigence IDN-M2M-002 (à rédiger avec le chantier M2M) |
| RFC 8693 | `subject_token` = autorité déléguée (`CapabilityToken`), `actor_token` = identité (JWT-SVID) ; `may_act` vérifié, `act` imbriqué, seul l'acteur extérieur décide ; scopes ⊆ parent ∩ politique ∩ cible par `attenuer_ou_refuser` ; ring jamais plus privilégié (`ring_sortie ≥ ring_parent`) ; `aud` DANS le jeton émis | **constat confirmé et CORRIGÉ 13/12** : `emettre_jeton_lie` n'inscrivait pas `aud` (NR `tests/nr/test_echange_audience_inscrite_nr.py`) ; `act` = `{"sub":"job:<id>"}` plat ; aucun `may_act` ; sujet de type JOB seulement | IDN-DELEG-001 PARTIEL (audience inscrite ; contrôle `aud` côté consommateur, `may_act`, `act` imbriqué : ABSENTS) |
| RFC 7592 | ne JAMAIS remettre de `registration_access_token` au client ; administration owner-only + tray ; ne PAS revendiquer la conformité complète 7592 (profil propriétaire aligné sur son cycle de vie) | ni `registration_access_token` ni `registration_client_uri` dans le code (confirmé) | owner 13/12 : conformité 7592 COMPLÈTE retenue (contre l'avis du pair), sous les gardes IDN-RAT-001..005 ci-dessous |

### Gestion RFC 7592 complète — gardes (décision owner 13/12)

La page owner reste l'autorité au-dessus du client : le `registration_access_token` (RAT) ne donne au client que sa
propre inscription, et seulement ses MÉTADONNÉES RFC 7591, jamais son périmètre Nokido.

| ID | Exigence | Critère observable | Menace couverte |
|---|---|---|---|
| IDN-RAT-001 | Le périmètre Nokido (ring, outils, `write_paths`, expiration) MUST rester hors des métadonnées modifiables par RAT | `PUT` avec `ring`/`outils` → champs ignorés ou `invalid_client_metadata`, registre inchangé | auto-élévation par le client |
| IDN-RAT-002 | Une modification de `redirect_uris` par RAT MUST passer par l'accord tray (ou n'admettre que des URI loopback RFC 8252) | `PUT` changeant `redirect_uris` → 202 `EN_ATTENTE_ACCORD`, aucune redirection effective avant accord | RAT volé → détournement du code d'autorisation |
| IDN-RAT-003 | Le RAT MUST être stocké haché côté serveur, jamais affiché, et tourné à chaque usage (RFC 7592 §3) | registre : empreinte seule ; un RAT déjà utilisé → 401 | RAT volé rejoué |
| IDN-RAT-004 | `DELETE` par RAT MUST rendre 204 et se traduire par une révocation CONSERVÉE (jetons d'accès et refresh refusés, trace gardée) | après `DELETE` : client `revoque`, toujours listé, émission refusée | suppression de preuve |
| IDN-RAT-005 | La révocation ou modification par l'owner (page) MUST primer et invalider le RAT | révocation owner → RAT du client refusé (401) | client qui se réactive seul |

Clients préinscrits (code, `CLIENTS_PREINSCRITS`) : pas de RAT (pas inscrits par RFC 7591) ; gérés par l'owner seul.

Formulations de garantie autorisées (M2M signé) : aujourd'hui « la signature prouve l'usage de la clé associée à
l'identité Nokido déclarée ; elle ne prouve ni le processus, ni le binaire, ni le profil » ; après isolation mesurée
« attribuable au principal Windows identifié ». « Non-répudiation entre processus » reste INTERDIT.

## 3 quater. Exécuteur Copilot CLI headless (décisions owner 13/12)

Choix owner : offre GRATUITE (non payée) ; exécuteur `copilot -p` par tâche PUIS raccordement ACP ; quota par
DÉCOMPTE LOCAL seul ; agent cloud GitHub par script suivi + accord tray. Patron à étendre, pas à dupliquer :
`tools/forge_task_executor.py::_env_agy` (L3279, profil par slot) et `_delegate_to_agy` (L7924) ; instance déclarée
dans `proxy_deno/core/services.toml` comme les exécuteurs AGY.

| ID | Exigence | Critère observable | Menace couverte | État |
|---|---|---|---|---|
| IDN-COP-001 | Profil Copilot DÉDIÉ par slot sous `sandbox/profils_headless/copilot_<slot>/` ; jamais le profil ni le magasin d'identifiants de l'owner | l'enfant `copilot` voit seulement le dossier du slot (variable de configuration du CLI à MESURER sur la version installée) | réutilisation de la session interactive de l'owner | MESURÉ 13/12 (`copilot help environment|config`, cmd tray owner) : `COPILOT_HOME` déplace settings, `config.json` (comptes connectés), `mcp-config.json`, sessions, journaux ; le CACHE reste sous `COPILOT_CACHE_HOME` ; la mémoire agentique suit le COMPTE GitHub (non isolée par `COPILOT_HOME` ; `-p` démarre sans mémoire, ajouter `--excluded-tools=store_memory,vote_memory`) ; le CLI lit aussi `CLAUDE.md`, `AGENTS.md` et les hooks de `.claude/settings.json` du dépôt de travail (même piège que `--bare` côté Claude) |
| IDN-COP-002 | MCP injecté par `--additional-mcp-config @<fichier du slot>` + `--disable-builtin-mcps` ; un seul serveur : le hub, client OAuth préinscrit `nkc_copilot_cli_oauth_headless1` (gabarit §2) | sortie de `copilot` : seul `nokido-oauth` listé ; jeton hub émis pour ce client | outils intégrés (fetch, playwright, github) hors gouvernance du hub | NON SATISFAIT |
| IDN-COP-003 | Commande bornée : `-p <consigne> -s --no-ask-user --output-format json` et `--allow-tool` nommés ; JAMAIS `--allow-all-tools` | argv journalisé (sans secret) ; un outil non nommé est refusé par le CLI | exécution d'outil non prévu | NON SATISFAIT |
| IDN-COP-004 | Authentification amont sans copie de la session owner : soit jeton au coffre DPAPI (`COPILOT_GITHUB_TOKEN`, injecté dans l'env du SEUL enfant), soit `/login` unique de l'owner DANS le profil du slot | `ps`/journal : aucun jeton en clair ; si l'offre gratuite refuse le PAT fin « Copilot Requests » -> repli `/login` du slot | vol ou fuite du jeton GitHub | PARTIEL MESURÉ 13/12 : le jeton `/login` va par défaut au magasin sécurisé de l'OS (gestionnaire d'identifiants Windows du COMPTE, pas de `COPILOT_HOME`) -> sous le compte owner, un `/login` de slot PARTAGE l'entrée de la session interactive ; seul `storeTokenPlaintext: true` le range dans le slot (en clair). `COPILOT_GITHUB_TOKEN` prime sur `/login`. Acceptation du PAT fin par l'offre gratuite : INCONNU |
| IDN-COP-005 | Quota par décompte local depuis la sortie JSON de chaque tâche ; solde `INCONNU` tant qu'aucune tâche du mois ; erreur de quota -> exclusion DATÉE de la surface (patron AGY), jamais boucle | après une tâche : compteur incrémenté ; erreur quota simulée -> exclusion posée, aucune relance | épuisement silencieux, boucle de relances | NON SATISFAIT |
| IDN-COP-006 | Écriture dans le worktree de provenance `nokido_worktrees/copilot` (branche `agent/copilot`), intégration par `run action=integrer` seulement | commits de l'exécuteur sur `agent/copilot`, jamais sur alpha | écriture directe dans l'arbre partagé | PARTIEL (worktree créé 13/12) |
| IDN-COP-007 | PID, binaire (`copilot.exe` ou `node.exe` + chemin du paquet) et cmdline = SIGNAUX défensifs, jamais source de droit (IDN-SIG-001) | NR IDN-SIG-001 couvre aussi `nkc_copilot_*` | usurpation par un script local | SATISFAIT par construction (`verifier_acces` sans paramètre de processus) |
| IDN-COP-008 | ACP (`copilot --acp --stdio`) raccordé au routeur ACP existant du hub, APRÈS IDN-COP-001..006 | session chaude pilotée par l'outil `acp` du hub | second canal non gouverné | NON SATISFAIT (après) |
| IDN-COP-009 | Agent cloud GitHub : script versionné qui refuse toute consigne non marquée PUBLIABLE, passe le détecteur de sujets privés, ne vise que le dépôt public, puis `gh agent-task create` ; une tâche = un accord tray | consigne non PUBLIABLE -> refus sans appel réseau | fuite de code privé vers le cloud | NON SATISFAIT |

## 3 quinquies. Isolement des exécuteurs délégués (décision owner 13/12)

Décision owner 13/12 : spécification MAINTENANT, code APRÈS le lot C et le `restart-hub` ; enquête étendue à TOUS les
exécuteurs. Cible = profil d'écrivain du 12/12 : worktree + bac + ring + identité. Mesure du 13/12 (lecture AST seule,
jobs `job_6dd606acdad9`, `job_5711777a8e13`, `job_636c0296b6d8`) :

| Exécuteur | Lanceur (code vivant) | Environnement de l'enfant | cwd | Bac au niveau OS |
|---|---|---|---|---|
| OpenCode (GLM, GPTOSS, NEMOTRON…) | `tools/forge_task_executor.py:11750` `ACPClient(cwd=wt, env=env)` -> `tools/forge_acp_client.py:233` `subprocess.Popen` | TOUT `os.environ` de l'exécuteur + jeton d'instance + clé fournisseur (`forge_acp_client.py:225-227`) | worktree de tâche | AUCUN |
| Mammouth | `forge_task_executor.py:12257` `ACPClient(..., cwd=wt, env=env_slot)` -> même `Popen` | TOUT `os.environ` + `env_slot` | worktree | AUCUN |
| AGY | `forge_task_executor.py:8079` `_sp.run(cmd, env=env, cwd=workdir)`, `env = {**os.environ, **env_slot}` (L7985) | TOUT `os.environ` + profil du slot | worktree | `--sandbox` du CLI AGY (AppContainer, `_agy_permission_args` L3405-3432, décision owner 02/10) : ce qu'il restreint n'est PAS mesuré |
| Codex | job harness `forge_task_executor.py:9226` `{cwd: wt, env: env_slot}` -> `app/forge_cli_harness.py:64-66` `Popen(env={**os.environ, **env})` (pty : L134-135) | TOUT `os.environ` du worker + clés de job filtrées par liste blanche (`tools/forge_harness_worker.py:90`) | worktree | AUCUN |
| Vibe, Claude | même voie harness (patron `_attendre_harness`, ligne à citer au chantier) | idem Codex | worktree | AUCUN |
| Copilot (à venir) | §3 quater | IDN-COP-001/004 | IDN-COP-006 | à concevoir ici |

Constat : le worktree est un `cwd`, pas un confinement. Tout enfant écrit partout où le compte de l'exécuteur écrit,
arbre partagé (alpha) compris, et hérite de tout l'environnement de son lanceur. La liste blanche du harness filtre les
clés AJOUTÉES, pas la base héritée. Mesure annexe : le compte de bac `LaForgeSbxExec` ne lit pas `nokido_worktrees`
(« Permission denied », 13/12) : aucun exécuteur n'y tourne aujourd'hui.

Briques existantes à ÉTENDRE (pas de système parallèle) : `app/forge_sandbox_exec.py` (comptes `USER_ONLINE`,
`USER_OFFLINE`, `USER_TRUSTED`), `tools/forge_worktree.py` (`cible_ecriture`, `borne_ecriture`, `portee_lecture` : portée
appliquée aux outils du hub seulement, pas au système de fichiers de l'enfant), liste blanche de
`tools/forge_harness_worker.py:90`. Une ACL se pose sur UN fichier mesuré puis sur le consommateur sondé, jamais par
environnement entier (incident du 12/12, envs conda).

| ID | Exigence | Critère observable | Menace couverte | État |
|---|---|---|---|---|
| IDN-EXE-001 | Environnement de l'enfant par LISTE BLANCHE (variables système nécessaires + jeton d'instance + clé de SON fournisseur), jamais `{**os.environ, ...}` ; un seul constructeur partagé par les 3 lanceurs (ACP, harness, AGY) | NR : un enfant factice écrit son environnement ; aucune clé hors liste, aucun `FORGE_TOKEN_*` d'une autre instance | fuite des jetons et clés du lanceur vers un modèle tiers | NON SATISFAIT (`forge_acp_client.py:225`, `forge_cli_harness.py:66`, `forge_task_executor.py:7985`) |
| IDN-EXE-002 | Écriture bornée par l'OS au worktree de la tâche : compte d'exécution dédié (étendre `forge_sandbox_exec`), écriture sur `nokido_worktrees/taches/<tâche>` seulement, dépôt partagé en lecture | NR positif : écriture dans le worktree OK ; NR négatif : l'enfant tente d'écrire dans alpha -> refus de l'OS, rien d'écrit | écriture directe dans l'arbre partagé, contournement de `integrer` | NON SATISFAIT (cwd seul) |
| IDN-EXE-003 | Compte d'exécution de chaque enfant journalisé sous un LABEL du registre des comptes (§2, segment `<compte>`), illisible -> `INCONNU`, jamais déduit | journal de délégation : label par tâche | attribution impossible d'une écriture ou d'un appel | INCONNU (compte de l'exécuteur non mesuré : `tasklist` refusé au client) |
| IDN-EXE-004 | Jeton propre de l'exécuteur jamais transmis à un enfant | NR : variable portant le jeton du lanceur absente de l'environnement servi | élévation de l'enfant au ring du lanceur | INCONNU (présence du jeton dans `os.environ` du lanceur non mesurée) |
| IDN-EXE-005 | `--sandbox` d'AGY mesuré (fichiers, réseau, processus) avant d'être compté comme confinement ; tant que non mesuré, AGY relève d'IDN-EXE-001/002 comme les autres | rapport de mesure : écriture hors worktree tentée sous `--sandbox` | faux sentiment d'isolement | INCONNU |
| IDN-EXE-006 | Arbre de processus de l'enfant borné (Job Object : mémoire, tué avec le lanceur, sans orphelin) | NR : enfant qui fork puis lanceur tué -> aucun survivant | orphelins, détresse RAM | INCONNU (aucun Job Object trouvé dans les 3 lanceurs ; harness non relu sur ce point) |
| IDN-EXE-007 | Réseau sortant de l'enfant limité au hub et à SON fournisseur | mesure par sonde d'egress depuis l'enfant | exfiltration directe hors membrane | NON SATISFAIT (APRÈS 001-004) |
| IDN-EXE-008 | Copilot headless (§3 quater) naît conforme à IDN-EXE-001..004 | NR d'IDN-EXE-001/002 appliqués à l'instance Copilot | dette reproduite sur un nouvel exécuteur | NON SATISFAIT (exécuteur à construire) |
| IDN-EXE-009 | Docker porte SA capacité de bac pour son propre travail, autogérée : il se réveille sur intention déclarée (`docker.wanted`, consommateur déclaré, `tools/forge_docker_keeper.py`), confine ses conteneurs, puis se rendort ; COUPÉ par défaut (économie RAM, décision owner 13/12) | NR : Docker endormi + intention -> réveil, exécution confinée, retour au sommeil au TTL ; sans intention -> Docker reste éteint | RAM consommée par un Docker allumé sans demande ; conteneur hors confinement | PARTIEL (cycle intention/sommeil `a6d73097a` ; confinement de ses conteneurs non spécifié) |
| IDN-EXE-010 | Bac Docker PARAMÉTRABLE par exécuteur, au besoin, jamais par défaut : option déclarée dans l'instance (`proxy_deno/core/services.toml`) ; l'exécuteur qui l'a pose l'intention Docker avant le lancement ; conteneur `--rm`, worktree seul monté en écriture, dépôt en lecture, env IDN-EXE-001, aucun `docker.sock` monté ; Docker indisponible -> refus ou repli DIT, jamais de lancement nu silencieux. Étend `tools/forge_exec_tier.py` (niveau 2) et `tools/forge_rsp_gate.py` (docker = 2), pas de système parallèle | NR : instance sans l'option -> aucun réveil de Docker ; instance avec l'option -> écriture hors `/work` refusée par le conteneur ; Docker KO -> verdict dit | confinement d'un exécuteur à risque sans payer Docker pour tous | NON SATISFAIT |

Ordre de code (après lot C et `restart-hub`) : IDN-EXE-001 et 004 (constructeur d'env unique, sans privilège), puis 003
(label de compte), puis 002 (compte dédié + ACL sur un worktree mesuré, accord owner pour toute ACL), puis 005/006, 007.

## 4. Ordre de travail (après relecture owner)

1. Correspondance code complète de la matrice (colonne Organe, lignes) : lecture seule.
2. IDN-NOM-001/002 + IDN-AGY-001 : préinscription `nkc_agy_cli_oauth_interactif` (accordée par l'owner le 13/12) + NR.
3. IDN-DCR-001 : révocation conservatoire des 235 DCR morts (accordée le 13/12), APRÈS bascule de l'interactif.
4. IDN-SSOT-001, IDN-AUTHZ-001, IDN-SIG-001 : NR sur l'existant.
5. IDN-M2M-001 : chantier de code, sur GO owner seulement.
6. IDN-PAGE-001 à 008 (§3 bis) : lot A = routes d'administration et NR (owner local, accord tray, RFC 7591/7592/7009,
   scope, expiration, audit) ; lot B = page HTML branchée sur le lot A ; la révocation des 235 DCR morts passe par
   la page une fois le lot A intégré.
