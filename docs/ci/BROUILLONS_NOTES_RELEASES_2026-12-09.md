Brouillons — non publiés ; à relire par l'owner

## v0.20.10

### Highlights
- Supervisor services (runAs, AGY, CI runner) now start — or stay silent when appropriate — on a fresh machine.
- The full organism locates its paths on a bare machine: machine variables, Deno verification, llama.cpp on macOS.
- Full organism distribution measured on a bare Windows, Linux, and macOS machine.
- Embedder endpoint :8099 is no longer excluded for long text; the limit is learned from the embedder, batch of 1024.
- Hub lexical search no longer crashes on a question; packs feed rag_fts.

### Fixes
- RAG import overwrites its rag_fts entry via purger_fts instead of a sweeping index purge.
- Hub lexical search crash on a question fixed.
- Organism measurement now reports incomplete service shutdown.

### Security
- None known.

### Compatibility
- None known.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.9...v0.20.10

## v0.20.11

### Highlights
- Public stats pipeline added (GitHub workflow stats-publiques.yml) and GitLab CI configuration (.gitlab-ci.yml).
- Hub hotpath probe tool added (app/forge_hotpath_probe.py).
- Organism dependency manifest added (requirements-organisme.txt).
- Pip audit history snapshot recorded for delivered dependencies (sandbox/pip_audit_history/pip_audit_2026-10-13.json).
- NR test coverage extended across AGY fusion, blackboard zones, bootstrap, Deno access, Docker/WSL integration, DSPy cache, PDF enrichment, hooks, and related areas.

### Fixes
- None itemized in the release material.

### Security
- Dependency audit snapshot recorded (pip audit history); no vulnerability identifiers in the material.

### Compatibility
- None known.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.10...v0.20.11

## v0.20.14

### Highlights
- Encrypted database backups: --chiffrer produces the NKBK1 archive (zstd + AES-256-GCM per block, dedicated key NOKIDO_BACKUP_KEY), with the plaintext copy erased.
- Swarm census: --essaim writes swarm_membres_vivants.json, read by forge_cli_swarm.
- Release promotion reuses the candidate pack with an identical git tree (pack_reutilisable), reviewed by the distribution importer.
- build_rag_pack resolves the candidate from the --pack-seul folder (DOSSIERS_PACK_CANDIDAT), then copies and re-reads it.
- TestPyPI delivery waits for the delivered-dependency audit before publishing (needs: [build, audit-deps]).

### Fixes
- dspy disk-cache cut reviewed and its failure reported (MITIGATION_CACHE_DISQUE).
- SkillCurator returns contract exit code 75 (not 0) when facing an already-live instance.
- dspy subprocess output decoded with errors=replace for the firehose gate.

### Security
- Encrypted backup archive with dedicated key NOKIDO_BACKUP_KEY (db_backup --chiffrer).
- dspy disk-cache cut reviewed; failure reported (MITIGATION_CACHE_DISQUE).
- TestPyPI gate waits for the dependency audit before delivery.
No CVE identifiers in the material.

### Compatibility
- SkillCurator contract exit code changed to 75 for the live-instance case (previously 0).
- macOS acceptance marked NOT_TESTED, pinned to the kern.hv_support=0 probe.
No other known breakage.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.12...v0.20.14

## v0.20.15

### Highlights
- Isolated vault module added (app/forge_coffre_cloisonne.py); client-tokens-vault-only plan (docs/P0_JETONS_CLIENTS_COFFRE_SEUL.md).
- OAuth route added (app/forge_oauth_route.py), with token cache and token exchange modules.
- RAG SQL module added (app/forge_rag_sql.py).
- Web hub: ACP harness and views, body-size middleware, WebSocket origin guard.
- Run output and measurement modules added (app/forge_run_sortie.py, app/forge_mesure.py).
- Interception endpoints plan and full README documentation added.

### Fixes
- None itemized in the release material.

### Security
- Isolated vault for client tokens (coffre cloisonne); related audit AUDIT_COFFRE_CLOISONNE_20261029.
- OAuth route added; related audit AUDIT_OAUTH_ROUTE_20261029.
- ACP hub audit recorded (AUDIT_ACP_HUB_20261029).
No CVE identifiers in the material.

### Compatibility
- None known.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.14...v0.20.15

## v0.20.16

### Highlights
- Maintenance release published the same day as v0.20.15; no separate changelog — sticking to the diff.
- Circuit-breaker delegation covered: three-state delegation circuit breaker, single-consumption test circuit, blackboard without an index key.
- Readme compliance tool added (tools/forge_readme_conformite.py).
- Git command quoting for the compactor (cmd_compactor_git_quote).
- Superrepo head bumped ahead; run output capped by return code.

### Fixes
- Governed edit fields deduplicated (governed_edit_champs_dedoublonnees).

### Security
- None known.

### Compatibility
- None known.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.15...v0.20.16

## v0.20.17

### Highlights
- Maintenance release published the same day as v0.20.15; no separate changelog — sticking to the diff.
- Pack tests added: lazy cache pack, pack without translations, sdist propagation.

### Fixes
- None itemized in the release material.

### Security
- None known.

### Compatibility
- None known.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.16...v0.20.17

## v0.21.0

### Highlights
- OAuth client and HTTP modules added (app/forge_oauth_clients.py, app/forge_oauth_http.py).
- Hub signature, hub threads, listening ports, and whoami states modules added (forge_signature_hub.py, forge_fils_hub.py, forge_ports_ecoute.py, forge_whoami_etats.py).
- Context ledger, shapes, and git shell guard modules added (forge_context_ledger.py, forge_formes.py, forge_git_shell_guard.py).
- Web hub forms added: ACP, AGY (add directory, config, run), dynamic métier dispatch, GitHub, introspect, memory, tool scope.
- Configuration added: gordon_cagent_config.yaml, profil_ring1_parite.json, roadmap_alias.json.

### Fixes
- None itemized in the release material.

### Security
- Git shell guard added (forge_git_shell_guard.py); OAuth client and HTTP modules added.
No CVE identifiers in the material.

### Compatibility
- None known.

### Traceability
Full diff: https://github.com/Nokido-labs/nokido/compare/v0.20.17...v0.21.0
