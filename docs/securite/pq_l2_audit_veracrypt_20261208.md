# PQ L2 — Audit VeraCrypt (lecture seule) — 2026-12-08

Périmètre : worktree de la tâche uniquement. Aucun montage, aucune lecture de contenu de clé, aucun `get_secret`.
Le shell exécuteur refuse tout chemin hors worktree (ex. `C:\LaForge_data`) et `icacls` : ces points sont ILLISIBLES, non contournés.

## 0. Correction du « plan conseillé » reçu
Le tableau joint est **FAUX sur le fond** : fichier, lignes, variable, messages et profils qu'il cite n'existent pas.
- `app/forge_at_rest_veracrypt.py` : **absent** (le module est `tools/forge_at_rest_veracrypt.py`).
- `LEGACY_VC_KEYFILE`, `/opt/legacy/vc.key`, `logger.warning("Using legacy…")`, `ForgeAtRestVeraCrypt.__init__`, `mount_volume` : **inexistants** (module fonctionnel, sans classe, sans `logger`, journal via `_log` = `print`).

## 1. Code — VRAI avec les corrections
`_keyfile()` : `tools/forge_at_rest_veracrypt.py:139-158` (context manager).
- Ordre : (1) coffre réservé `_vault_get("LAFORGE_VC_KEYFILE_B64")` (l.142 ; `VAULT_KEY` l.73 ; `_vault_get` l.119-127 passe par `forge_secrets.get_secret`, `except Exception → None`) ; (2) **repli disque** si le coffre ne rend rien : `KEYFILE_DISK.exists()` (l.153) ; (3) sinon `sys.exit(1)` « aucune clé » (l.157-158).
- Chemin du repli (l.72) : env `LAFORGE_VC_KEYFILE`, défaut `<ROOT>/sandbox/vc_keyfile.bin`.
- Déclenchement : coffre absent, vide, **ou toute exception** de `get_secret` (avalée l.126) + fichier présent. Un coffre cassé/refusé (ex. mauvais compte) bascule donc silencieusement sur le disque.
- Journalisation : `_log("WARN: keyfile sur disque (préférer le vault via --init-key).")` (l.154) — stdout seulement, **aucun chemin, aucun audit**, pas de refus.
- Profils : **aucune notion de profil/production** dans le code ; le repli est actif partout où `_keyfile()` est appelé : `cmd_create` (l.556, 562), `cmd_mount` (l.582, 588), `cmd_expand` (l.780), `cmd_grow` (l.866).
- Matérialisation (branche coffre) : `tempfile.NamedTemporaryFile(delete=False, suffix=".kf")` dans le temp système (l.144), écrit puis fermé ; durée = corps du `with` (montage : quelques s ; `cmd_expand` : jusqu'à fermeture de l'assistant ; `cmd_grow` : toute la copie, timeouts jusqu'à 14400 s) ; effacement `os.remove` en `finally` (l.149-151) avec `suppress(OSError)` — **simple suppression, sans écrasement**, échec silencieux, non garanti si le processus est tué. ACL du dossier temp : ILLISIBLE.
- Branche disque : le fichier d'origine est passé tel quel à VeraCrypt, jamais supprimé.

## 2. Fichier-clé résiduel
- Chemin du code : `<worktree>/sandbox/vc_keyfile.bin` → `Test-Path` = **False** dans ce worktree (non suivi par git). Dépôt de production et éventuel `LAFORGE_VC_KEYFILE` : ILLISIBLE (hors périmètre autorisé). Aucun contenu lu ; ACL sans objet / ILLISIBLE.

## 3. Paramètres du volume (déclarés, non vérifiés sur le volume)
- Création : `/encryption AES /hash sha512 /filesystem NTFS` (l.166, 877-879) ; posix `--encryption AES --hash sha-512 --pim 0`, mot de passe vide + keyfile (l.170-171). En-têtes : PBKDF2 + AES-XTS (l.223-226, 244-245).
- « AES-256-XTS » : l'AES est déclaré ; taille de clé 256 et XTS sont les défauts VeraCrypt, **non lisibles** sans ouvrir l'en-tête → ILLISIBLE sur le volume réel. Conteneur par défaut `C:\LaForge_data\rag_secure_50g.hc` (l.69), lettre V (l.78) : propriétés du volume monté ILLISIBLES (hors périmètre).
- Constat : protection = **keyfile seul + mot de passe vide** → toute lecture du fichier-clé (coffre ou repli disque) ouvre le volume.

## 4. Cloisonnement (SYSTEM / owner / bac à sable / LaForgeTrusted)
ILLISIBLE : `icacls` refusé, chemins hors worktree. Éléments de code : nom réservé (`app/forge_secrets.py:307`), fermé selon `docs/AUDIT_P0_COURTAGE_COFFRE_20261202.md:153` ; NR : `tests/nr/test_fichier_cle_veracrypt_reserve_nr.py`, `test_coffre_reserve_nr.py:452`. À mesurer par l'owner : `icacls` du coffre réservé et de `%NOKIDO_DATA%\`.

## 5. Bases hors de %NOKIDO_DATA%
`git ls-files "*.db" "*.sqlite"` = **aucune base suivie**. Balayage disque (dépôt réel, sandbox) : ILLISIBLE (recherche récursive refusée). `cmd_migrate` (l.612) déplace les bases vers V: par jonction.

## Proposition (NON appliquée) — refus franc du repli en production
Dans `_keyfile()`, remplacer la branche disque par :
```python
if KEYFILE_DISK.exists():
    if os.environ.get("LAFORGE_VC_ALLOW_DISK_KEYFILE") != "1":
        _log("ERREUR: coffre réservé muet ; repli disque REFUSÉ (production).")
        sys.exit(2)
    _log("WARN: repli disque explicitement autorisé (transition).")
    yield str(KEYFILE_DISK); return
```
Aussi : ne plus avaler l'exception de `_vault_get` (distinguer « absent » de « erreur d'accès »), journaliser le motif sans valeur.
- Risque : non-montage au boot (`--mount`) si le coffre ne répond pas à la tâche de démarrage SYSTEM → V: absent, services RAG/bases en échec. Atténuation : `--status`/`--verifier-cle` avant déploiement, repli explicite et daté pour la transition, alerte.
- NR envisagés : coffre vide + fichier disque + flag absent ⇒ exit 2 sans `yield` ; flag=1 ⇒ WARN + yield ; coffre OK ⇒ jamais de lecture disque ; exception de `get_secret` ⇒ pas de repli silencieux ; temp supprimé après exception dans le corps.
- Complément : écraser le temp avant `os.remove`, temp dans un dossier à ACL restreinte.
