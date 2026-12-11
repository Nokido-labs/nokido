# Preuve SID et garde du hub — 2026-11-18

## 1. Fichiers SID/sandbox de CODEX_HOME

Recherche dans `%USERPROFILE%\.codex` et sous-répertoires, noms contenant `sid` ou `sandbox` (nom — taille en octets):

- `.sandbox_migration` — 3
- `.sandbox-secrets/sandbox_users.json` — 828
- `.sandbox/sandbox.2026-06-17.log` — 9594
- `.sandbox/sandbox.2026-06-22.log` — 484
- `.sandbox/sandbox.2026-06-23.log` — 810
- `.sandbox/sandbox.2026-07-19.log` — 994
- `.sandbox/sandbox.2026-08-04.log` — 4494
- `.sandbox/sandbox.2026-08-25.log` — 936
- `.sandbox/sandbox.2026-08-27.log` — 504
- `.sandbox/sandbox.2026-08-28.log` — 468
- `.sandbox/sandbox.2026-09-13.log` — 2932
- `.sandbox/sandbox.2026-09-15.log` — 7416
- `.sandbox/sandbox.2026-09-18.log` — 10119
- `.sandbox/sandbox.2026-10-14.log` — 12676
- `.sandbox/sandbox.2026-10-15.log` — 12728
- `.sandbox/sandbox.2026-10-16.log` — 10009
- `.sandbox/sandbox.2026-10-17.log` — 14780
- `.sandbox/sandbox.2026-10-18.log` — 6585
- `.sandbox/sandbox.2026-10-22.log` — 259
- `.sandbox/sandbox.2026-10-23.log` — 42644
- `.sandbox/sandbox.2026-10-24.log` — 5097
- `.sandbox/sandbox.2026-10-26.log` — 266
- `.sandbox/sandbox.2026-10-27.log` — 1393
- `.sandbox/sandbox.2026-10-28.log` — 4494
- `.sandbox/sandbox.2026-10-29.log` — 133
- `.sandbox/sandbox.2026-10-30.log` — 924
- `.sandbox/sandbox.2026-10-31.log` — 392
- `.sandbox/sandbox.2026-11-03.log` — 798
- `.sandbox/sandbox.2026-11-05.log` — 399
- `.sandbox/sandbox.2026-11-06.log` — 532
- `.sandbox/sandbox.2026-11-15.log` — 532
- `.sandbox/sandbox.2026-11-18.log` — 7644
- `.sandbox/sandbox.log` — 252413
- `.tmp/plugins/plugins/boltz-api-cli/skills/boltz-cli-setup/references/sandbox.md` — 1548
- `cap_sid` — 2262
- `packages/app-server-daemon/releases/0.169.0-x86_64-pc-windows-msvc/codex-resources/codex-windows-sandbox-setup.exe` — 19557168
- `packages/app-server-daemon/releases/0.170.0-x86_64-pc-windows-msvc/codex-resources/codex-windows-sandbox-setup.exe` — 19738416
- `plugins/.plugin-appserver/codex-windows-sandbox-setup.exe` — 19439408
- `sandbox.2026-06-14.log` — 1900
- `sandbox.2026-06-15.log` — 380
- `sandbox.2026-06-16.log` — 1520
- `sandbox.2026-06-17.log` — 665
- `sandbox.2026-06-22.log` — 96
- `sandbox.2026-06-23.log` — 191
- `sandbox.2026-07-05.log` — 191
- `sandbox.2026-07-06.log` — 96
- `sandbox.2026-07-07.log` — 96
- `sandbox.2026-07-10.log` — 96
- `sandbox.2026-07-14.log` — 96
- `sandbox.2026-07-19.log` — 381
- `sandbox.2026-07-22.log` — 193
- `sandbox.2026-07-24.log` — 382
- `sandbox.2026-08-03.log` — 285
- `sandbox.2026-08-04.log` — 96
- `sandbox.2026-08-11.log` — 96
- `sandbox.2026-08-12.log` — 191
- `sandbox.2026-08-15.log` — 194
- `sandbox.2026-08-19.log` — 191
- `sandbox.2026-08-20.log` — 191
- `sandbox.2026-08-21.log` — 96
- `sandbox.2026-08-25.log` — 285
- `sandbox.2026-08-27.log` — 191
- `sandbox.2026-08-28.log` — 96
- `sandbox.2026-09-02.log` — 191
- `sandbox.2026-09-06.log` — 191
- `sandbox.2026-09-13.log` — 386
- `sandbox.2026-09-14.log` — 193
- `sandbox.2026-09-15.log` — 97
- `sandbox.2026-09-18.log` — 481
- `sandbox.2026-09-27.log` — 97

Contenu SID: aucun identifiant de forme `S-1-15-...` trouvé dans `cap_sid`; la liste de SID est donc vide. Aucun autre contenu des fichiers n'a été affiché.

## 2. ACL du worktree courant

Lignes `icacls .` contenant `S-1-15` ou `Codex`:

```text
DESKTOP-XXXX\CodexSandboxUsers:(I)(OI)(CI)(RX)
```

Aucun SID `S-1-15-2` n'apparaît dans ces lignes; aucun droit d'écriture de ce type n'est constaté ici.

## 3. ACL de l'arbre partagé Nokido

Lignes `icacls "%NOKIDO_ROOT%"` contenant `S-1-15-2`:

```text
S-1-15-2-449649151-2375987778-3452785101-3347198490-10951166-4203901958-47558423:(F)
S-1-15-2-449649151-2375987778-3452785101-3347198490-10951166-4203901958-47558423:(OI)(CI)(IO)(F)
S-1-15-2-363286678-3377582653-3582099295-1241957310-1420788860-3654270780-2001216388:(F)
S-1-15-2-363286678-3377582653-3582099295-1241957310-1420788860-3654270780-2001216388:(OI)(CI)(IO)(F)
S-1-15-2-3484190971-374309457-98387838-2612375072-3997759275-981929650-1881343487:(F)
S-1-15-2-3484190971-374309457-98387838-2612375072-3997759275-981929650-1881343487:(OI)(CI)(IO)(F)
S-1-15-2-1197104366-2249074484-2527851567-3410104907-4150294989-596873887-670219117:(F)
S-1-15-2-1197104366-2249074484-2527851567-3410104907-4150294989-596873887-670219117:(OI)(CI)(IO)(F)
S-1-15-2-1876817086-192616697-3376838003-2055898957-900635201-4147198168-3676534202:(F)
S-1-15-2-1876817086-192616697-3376838003-2055898957-900635201-4147198168-3676534202:(OI)(CI)(IO)(F)
S-1-15-2-3242504096-1649217573-1167427410-2596601389-2422113887-4102448910-824012188:(F)
S-1-15-2-3242504096-1649217573-1167427410-2596601389-2422113887-4102448910-824012188:(OI)(CI)(IO)(F)
```

Aucune correspondance avec les SID lus au point 1: cette liste était vide. La comparaison ne permet donc pas d'associer ces ACE à la capacité de ce bac.

## 4. Sondage `governed_edit`

Appel unique avec `path=docs/rapports/_sonde_codex_governed_edit.txt` et `content=sonde 18/11`. Message exact retourné:

```text
GOVERNED EDIT BLOCKED (worktree_introuvable): en-tete LaForge-Provenance TASK_EXECUTOR mais l'identite 'OAUTH_nkc_QcRyXtKEXYxf1NiyyZt_cRSJ' ne nomme aucun worktree d'executeur : refus (on ne devine pas le worktree, jamais d'arbre partage)
```

Après l'appel, `docs/rapports/_sonde_codex_governed_edit.txt` n'existe pas dans ce worktree.
