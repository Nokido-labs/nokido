# Revue 401 — `test_recon_run_consomme_le_scope_nr.py`

**Date** : 2026-12-13  
**Worktree** : `antigravity_890d7b7117c8`  
**Job rouge (avant correctif)** : `job_c270eecf7977`  
**Job vert (apres correctif)** : `job_eb133a854018`  

## 1. Cause racine du 401

Dans `tools/nokido_hub.py`, la route `recon_run` (L4821-4837) effectue deux controles avant d'atteindre `_portee_suffisante(tok, "rag", "ingest")` :

1. `valid = bool(tok) and tok in set(filter(None, list(_AGENT_TOKENS.values()) + [HUB_TOKEN]))` : le jeton `CapabilityToken` emis par `forge_auth_tokens.login_agent(...)` n'est pas un jeton statique dans `_AGENT_TOKENS`, donc `valid` vaut `False`.
2. `if not valid and (client not in ("[IP_INTERNAL_1]", "[IPV6_INTERNAL_1]", "localhost", "") or not _appelant_loopback_du_proprietaire(request)):` : sous le compte `LaForgeSbxOffline`, `_appelant_loopback_du_proprietaire(request)` retourne `False` (EXG-C15 : pas le compte du bac). La route renvoie alors `401 {"ok": False, "error": "unauthorized"}` avant meme de verifier la portee (`403`).

Le probleme de `forge_videur.py::_hmac_key` / `forge_audit_log.py::init_db` n'etait qu'un effet secondaire lors de la journalisation du refus (`_journaliser_refus_admin`).

## 2. Correctif applique (test uniquement)

Dans `tests/nr/test_recon_run_consomme_le_scope_nr.py`, la fixture `compteurs` substitue desormais `hub._appelant_loopback_du_proprietaire` par `lambda _req: True` via `monkeypatch`, isolant ainsi le test du compte d'execution sans modifier le code de production.
