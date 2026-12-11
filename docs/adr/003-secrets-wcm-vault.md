# ADR-003 : Gestion des secrets — WCM local + Vault si mise à l'échelle
Date : 2026-04-27 | Statut : Acceptée — amendée 2026-12-10 : coffre machine DPAPI prioritaire puis WCM (actif) ; Vault HashiCorp non câblé (aucune trace de `hvac`)

## Revalidation 2026-12-10 (contre le code)

- Ordre de résolution réel : coffre machine (DPAPI) > WCM (keyring) > `Nokido.env` (réglages seulement) > `os.environ` (`app/forge_secrets.py:5`). Le coffre DPAPI s'est ajouté devant WCM ; le « Actuel » ci-dessous est donc daté.
- Vault HashiCorp : INCONNU / non câblé. `hvac` est absent de `app/`, `tools/`, `config/` ; `app/forge_encrypt.py:283` définit une classe `Vault` locale, sans lien avec HashiCorp.- Voir aussi ADR-008 (jetons au coffre seul).


## Actuel — Windows Credential Manager
- forge_secrets.py : WCM → os.environ → Nokido.env
- 30+ secrets dans WCM (GROQ, GEMINI, MISTRAL, GITHUB...)
- forge_agent_proxy._load_api_key() bypass WCM → à corriger (SecretGuard faux positif)

## Futur — Hashicorp Vault (si multi-machine / compliance / rotation auto)
Vault pertinent quand :
- 2+ machines accèdent aux secrets
- Audit trail obligatoire (SOC2, RGPD)
- Rotation automatique requise
Package : pip install hvac
Migration : migrate_secrets_to_vault.py (à créer)
Ref : https://developer.hashicorp.com/vault/docs/get-started
