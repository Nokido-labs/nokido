# Audit lecture seule — Identité OAuth du CLI AGY interactif (2026-12-13)

## 1. `client_id` réellement vu pour l'AGY interactif

- **Journaux du hub (`logs/` et `logs/supervisor/`)** : **ILLISIBLE** — l'appel `read(action="tail_logs")` avec les motifs `nkc_|client_id|dcr` et `OAUTH_NKC|oauth-s1|verifier_acces` (200 lignes) n'a retourné aucun fichier `.log` correspondant.
- **Table des clients pré-inscrits (`app/forge_oauth_clients.py`, `CLIENTS_PREINSCRITS`, L62–L126)** : **PROUVE** — les seuls clients pré-inscrits pour Antigravity / AGY sont :
  - `nkc_agy_headless_1` (L88–L93) — slot headless 1 ;
  - `nkc_agy_headless_gcp` (L97–L102) — slot headless GCP ;
  - `nkc_agy_gcp` (L106–L111) — CLI Vertex `agy-gcp` (crédits GCP) ;
  - `nkc_agy_app` (L115–L120) — Antigravity App ;
  - `nkc_agy_ide` (L121–L126) — Antigravity IDE.
  - Aucun client pré-inscrit `nkc_agy_cli` n'existe pour le CLI AGY interactif standard. Celui-ci passe donc par l'inscription dynamique (DCR) via `AutoriteClientsHub.inscrire` (`app/forge_oauth_clients.py`, L498–L505), ce que confirme également la note L103–L104 (« `agy-gcp` [...] partageait le client DCR d'`agy` (abonnement) »).

## 2. Stabilité entre sessions

- **PROUVE** : un client en inscription dynamique (DCR) reçoit un `client_id` aléatoire qui **change à chaque ré-inscription / ré-authentification** (`app/forge_oauth_clients.py`, L53–L54 et L76–L77 : « un client à inscription dynamique change d'identifiant à chaque ré-authentification, donc le ring inscrit au registre pour CET identifiant ne tient pas »).

## 3. Identité dérivée, ring et périmètre accordés

- **Dérivation et vérification du jeton** (`app/forge_oauth_http.py`, `verifier_requete_client` L87–L127 et `verifier_jeton_client` L130–L143 ; `app/forge_oauth_clients.py`, `verifier_acces` L837–L887) : le jeton JWS ES256 est vérifié (signature, `iss`, `aud`, `exp`, `jti`, `fam`, DPoP si exigé) et le `client_id` est lu depuis `charge.get("client_id")` (L879).
- **Ring et périmètre** (`config/agent_identities.json`) :
  - Les entrées `ANTIGRAVITY` / `AGY` (ring 1) et `AGY_HEADLESS` (ring 1, répondant postal sur `NokidoGeminiAutonomous`) ne portent pas l'identité OAuth DCR du processus `agy` interactif.
  - Les clients OAuth pré-inscrits `OAUTH_NKC_AGY_HEADLESS_1` et `OAUTH_NKC_AGY_HEADLESS_GCP` disposent d'une entrée dédiée en `ring: 1` (`surface: "headless"`).
  - Un client DCR non inscrit dans `config/agent_identities.json` (car son `client_id` aléatoire change à chaque ré-inscription) ne bénéficie pas d'une entrée `OAUTH_NKC_*` stable en `ring: 1` et retombe sur le ring par défaut (hors `ring: 1`).
- **Garde-fou `clientInfo.name` / PID / ligne de commande** : **PROUVE** — `lier_identite_surface` (`app/forge_oauth_clients.py`, L285–L375) utilise `clientInfo.name` uniquement comme signal de défense en profondeur (refus si surface différente), et ne l'utilise jamais pour accorder ou élever des droits (« Aucun droit n'est élevé sur sa foi »).

## 4. Recommandation chiffrée : pré-inscrire `nkc_agy_cli`

- **Recommandation : OUI, pré-inscrire `nkc_agy_cli`.**
- **Spécification cible** (alignée sur `nkc_agy_gcp`, `nkc_agy_app` et `nkc_agy_ide` dans `CLIENTS_PREINSCRITS`) :
  - `client_id` : `nkc_agy_cli` (client public, `token_endpoint_auth_method: "none"`, `grant_types: ["authorization_code", "refresh_token"]`, PKCE S256, `redirect_uris: ["https://antigravity.google/oauth-callback"]`).
  - Entrée correspondante dans `config/agent_identities.json` : `OAUTH_NKC_AGY_CLI` (`ring: 1`, `surface: "interactive"`), activée après consentement owner au tray.
- **Justification** :
  1. **1 identifiant stable** au lieu d'un `client_id` DCR jetable à chaque ré-authentification ;
  2. **Séparation stricte** entre le CLI AGY interactif (abonnement), `nkc_agy_gcp` (Vertex ADC), `nkc_agy_headless_1` / `nkc_agy_headless_gcp` (daemons), `nkc_agy_app` et `nkc_agy_ide` ;
  3. **Révocation unitaire** possible au tray sans impacter les autres surfaces.
