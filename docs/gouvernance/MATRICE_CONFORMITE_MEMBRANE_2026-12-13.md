# Matrice de conformité — membrane (tokenisation, coffre, egress) (2026-12-13)

Statut : **SPÉCIFICATION & CONSTAT** (lecture seule du code). Modèle : `docs/gouvernance/MATRICE_CONFORMITE_IDENTITE_2026-12-13.md`.

## 1. Constats vérifiés

- `app/forge_sovereign_membrane.py::_load_or_create_master` (L408-L450) : la clé maîtresse est lue/persistée dans `.membrane_master.key` dans le même répertoire que `membrane.db` (L431) si `LAFORGE_MEMBRANE_MASTER` est absent.
- `app/forge_sovereign_membrane.py::_enc_original` (L453-L463) et `_dec_original` (L466-L474) : chiffrement au repos via `forge_machine_vault._protect` ; en cas d'exception (coffre indisponible), `_enc_original` retourne `s` **en clair** (dégradé silencieux).
- `app/forge_sovereign_membrane.py::_make_alias` (L603-L619) : alias déterministe `SRV_{category}_{sig}` calculé par HMAC-SHA256 tronqué à 12 caractères hexadécimaux (**48 bits**), pas un jeton aléatoire 128 bits.
- `app/forge_sovereign_membrane.py::_restituer_texte` (L719-L730) : restitue tous les alias présents dans `self._reverse_cache` sans liste d'exclusion de catégories sensibles, contrairement à `app/forge_semantic_firewall.py::_NEVER_RESTORE_LABELS` (L406) appliqué par `restore_text` (L409-L420).
- `app/forge_sovereign_membrane.py::replay_wal_to_db` (L545-L599) et `reset_mission` (L975-L981) : `reset_mission` exécute uniquement `DELETE FROM alias_map WHERE mission_id=?` et vide les caches mémoire ; aucune purge des pages libres SQLite (`VACUUM`), ni de `-wal`/`-shm`, ni de `vault_wal.jsonl` / `vault_checkpoint.json`.
- `app/forge_machine_vault.py::_drapeaux_protection` (L109-L112) et `_protect` (L115-L131) : `portee_machine: bool = True` par défaut (`CRYPTPROTECT_LOCAL_MACHINE`) et `pOptionalEntropy = None` dans `CryptProtectData`.
- `app/forge_mcp_registry.py` (L2122-L2145) : le filtrage L1 `redact_tool_output` ne s'applique qu'aux résultats `isinstance(result, str)` (les `dict`/`list` passent sans filtrage récursif) et fonctionne en **fail-open** assumé (L2136-L2144 : log `logger.error` puis retour du résultat brut).

## 2. Matrice

États : `SATISFAIT` (critère vérifié, `fichier:ligne` + `NR` existant) · `PARTIEL` · `NON SATISFAIT` · `INCONNU` (non mesuré).

| ID | Exigence (MUST/SHOULD) | Critère observable | Menace couverte | Organe (fichier::fonction Lx-Ly) | État | NR |
|---|---|---|---|---|---|---|
| MEM-CRYPTO-001 | Si le coffre DPAPI est indisponible, aucun original MUST n'être stocké en clair | NR : `_enc_original` avec coffre en échec → lève une erreur ou refuse la persistance ; zéro valeur en clair écrite en base | fuite des originaux au repos en mode dégradé | `app/forge_sovereign_membrane.py::_enc_original` (L453-L463), `_dec_original` (L466-L474) | NON SATISFAIT | — |
| MEM-CRYPTO-002 | La clé de mission MUST être aléatoire et destructible, avec sous-clés HKDF (RFC 5869) `idx`/`enc`/`audit`, chiffrement AES-GCM avec AAD (`mission_id`, `token_id`, `category`, `key_version`, `schema_version`) et nonce 96 bits jamais réutilisé ; un échange de blobs entre missions MUST échouer au déchiffrement AEAD | NR : déchiffrement d'un blob d'une mission A avec la clé/AAD d'une mission B → échec AEAD ; unicité des nonces 96 bits vérifiée | réutilisation de clé, déplacement inter-missions de blobs chiffrés | `app/forge_sovereign_membrane.py` (HMAC-SHA256 + DPAPI sans HKDF ni AES-GCM) | NON SATISFAIT | — |
| MEM-CRYPTO-003 | Une fois la clé de mission détruite, aucun original MUST n'être récupérable (DB, WAL, sauvegardes) | NR : après destruction de la clé de mission, aucune lecture DB/WAL/sauvegarde ne permet de retrouver l'original | récupération post-clôture d'originaux sensibles | `app/forge_sovereign_membrane.py::reset_mission` (L975-L981) | NON SATISFAIT | — |
| MEM-KEY-001 | La clé maîtresse MUST NOT résider dans le dossier de la base `membrane.db` | NR : aucune création/lecture de `.membrane_master.key` dans `Path(self._db).parent` | compromission simultanée de la base et de sa clé de dérivation | `app/forge_sovereign_membrane.py::_load_or_create_master` (L408-L450, L431) | NON SATISFAIT | — |
| MEM-DPAPI-001 | Le scellement DPAPI MUST utiliser la portée utilisateur (`portee_machine=False`) et une entropie supplémentaire (`pOptionalEntropy`) | NR : appel à `CryptProtectData` sans `CRYPTPROTECT_LOCAL_MACHINE` et avec entropie non nulle | déchiffrement par un autre compte local sur la même machine | `app/forge_machine_vault.py::_drapeaux_protection` (L109-L112), `_protect` (L115-L131) | NON SATISFAIT | — |
| MEM-TOKEN-001 | Chaque jeton d'alias MUST être opaque, aléatoire sur 128 bits, et unique en base | NR : génération de N jetons → entropie ≥ 128 bits, aucune dérivation déterministe HMAC, contrainte d'unicité en base | prédiction ou corrélation d'alias, collisions (48 bits actuels) | `app/forge_sovereign_membrane.py::_make_alias` (L603-L619) | NON SATISFAIT | — |
| MEM-RESTORE-001 | Les secrets (clés, jetons, mots de passe) MUST NOT être restitués par alias réversible | NR : `restore_text` ET `SovereignMembrane._restituer_texte` refusent de ré-injecter les catégories secrètes | exfiltration de secrets via restitution de réponse LLM | `app/forge_semantic_firewall.py::_NEVER_RESTORE_LABELS` (L406), `restore_text` (L409-L420) ; `app/forge_sovereign_membrane.py::_restituer_texte` (L719-L730) | PARTIEL | — |
| MEM-EGRESS-001 | Toute sortie d'outil (`dict`, `list`, `str`) MUST être filtrée récursivement avant remise au modèle | NR : sortie d'outil `dict`/`list` contenant un secret imbriqué → secret rédigé à tous les niveaux | fuite de secrets dans les retours structurés d'outils MCP | `app/forge_mcp_registry.py` (L2122-L2145) | NON SATISFAIT | — |
| MEM-EGRESS-002 | Si le filtre de sortie est en panne, aucun contenu brut MUST n'être transmis au modèle (fail-closed) | NR : exception dans `redact_tool_output` → sortie bloquée ou erreur générique, jamais le résultat brut | contournement silencieux du pare-feu par panne du filtre | `app/forge_mcp_registry.py` (L2136-L2144) | NON SATISFAIT | — |
| MEM-EGRESS-003 | Une exception d'outil contenant un credential MUST être nettoyée avant le modèle ET avant les journaux (chemin `ERR:`) | NR : exception levant un message avec jeton/mot de passe → ni la réponse modèle ni le journal ne contiennent le secret | fuite de credentials via traces d'erreur (`ERR:`) | INCONNU (cherché : `app/forge_mcp_registry.py` L2146-L2155) | INCONNU | — |
| MEM-EGRESS-004 | Un CLI headless lisant un chemin absolu sensible MUST subir un refus OS | NR : exécution sous compte de bac (`USER_ONLINE`/`USER_OFFLINE`/`USER_TRUSTED`) lisant un chemin sensible → `PermissionError` OS | lecture directe hors workspace par un agent headless | `app/forge_sandbox_exec.py` (non mesuré en exécution OS) | INCONNU | — |
| MEM-COVERAGE-001 | Un PDF ou une image non analysable MUST marquer le scan comme incomplet et refuser l'envoi cloud | NR : document binaire/PDF illisible soumis à la membrane → refus d'envoi cloud | exfiltration de données sensibles dans des pièces jointes opaques | INCONNU (cherché : `app/forge_sovereign_membrane.py`, `app/forge_semantic_firewall.py`) | INCONNU | — |
| MEM-PROVENANCE-001 | Une colonne métier inconnue MUST entraîner le refus d'export brut | NR : enregistrement comportant une colonne hors schéma autorisé → refus d'export brut | fuite de données métier non classifiées | INCONNU (cherché : `app/forge_sovereign_membrane.py`) | INCONNU | — |
| MEM-RETENTION-001 | À la clôture de mission, `membrane.db` (pages libres), `-wal`, `-shm`, `vault_wal.jsonl` et `vault_checkpoint.json` MUST être purgés | NR : après clôture de mission, aucune donnée de la mission ne subsiste dans les pages libres SQLite, `-wal`, `-shm`, `vault_wal.jsonl` ou `vault_checkpoint.json` | persistance résiduelle d'originaux après fin de mission | `app/forge_sovereign_membrane.py::replay_wal_to_db` (L545-L599), `reset_mission` (L975-L981) | NON SATISFAIT | — |

## 3. Ordre P0 → P3

- **P0 (critique — fuite immédiate ou secret en clair)** :
  1. `MEM-CRYPTO-001` : supprimer le repli en clair dans `_enc_original` quand DPAPI est indisponible.
  2. `MEM-EGRESS-001` & `MEM-EGRESS-002` : filtrer récursivement `dict`/`list`/`str` dans `forge_mcp_registry.py` et basculer en fail-closed.
  3. `MEM-RESTORE-001` : aligner `SovereignMembrane._restituer_texte` sur `_NEVER_RESTORE_LABELS`.
- **P1 (élevé — isolation cryptographique et clés)** :
  4. `MEM-KEY-001` : sortir `.membrane_master.key` du dossier de `membrane.db`.
  5. `MEM-DPAPI-001` : passer `_protect` en portée utilisateur (`portee_machine=False`) avec entropie supplémentaire.
  6. `MEM-CRYPTO-002`, `MEM-CRYPTO-003`, `MEM-TOKEN-001` : clé de mission aléatoire destructible, HKDF + AES-GCM avec AAD/nonce 96 bits, jetons aléatoires 128 bits.
- **P2 (moyen — rétention et couverture)** :
  7. `MEM-RETENTION-001` : purge complète à la clôture (`VACUUM`, `-wal`, `-shm`, `vault_wal.jsonl`, `vault_checkpoint.json`).
  8. `MEM-EGRESS-003` : auditer et nettoyer tous les chemins `ERR:` avant modèle et journaux.
- **P3 (mesure et durcissement)** :
  9. `MEM-EGRESS-004` : mesurer le refus OS effectif sur les comptes de bac `forge_sandbox_exec.py`.
  10. `MEM-COVERAGE-001` & `MEM-PROVENANCE-001` : spécifier et tester le refus sur PDF/image non analysable et colonne métier inconnue.
