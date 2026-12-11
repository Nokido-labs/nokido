# Alignement Codex sur le worktree — 2026-11-18

Constat établi depuis cette session. Les éléments non observables sont marqués `ILLISIBLE`.

## 1. Comptes Windows

- `whoami` dans le shell : `desktop-xxxx\user`.
- Compte exécutant les commandes : `user` (déduit du résultat `whoami`).
- Compte effectuant l’écriture par `apply_patch` : `ILLISIBLE` ; aucun relevé de compte propre à l’outil n’est disponible.
- Passage de `CodexSandboxOffline` à `CodexSandboxOnline` : `ILLISIBLE` ; aucun changement de mode n’a été mesuré dans cette session.
- `icacls .` (lignes Codex seulement) : `DESKTOP-XXXX\CodexSandboxUsers:(I)(OI)(CI)(RX)`.
- Droits comparés Offline/Online sur ce worktree : `ILLISIBLE` ; l’ACL agrégée ne mesure pas séparément les deux comptes.

## 2. Configuration du bac Windows

- Mode elevated/unelevated et clé de configuration exacte : `ILLISIBLE`.
- Racines inscriptibles effectivement appliquées : le contexte d’exécution déclare le worktree courant comme racine writable ; aucune autre racine n’est établie par une mesure de cette session.

## 3. Serveur MCP Nokido

- Nom du serveur exposé par les outils : `nokido-oauth`.
- Classe d’authentification : `OAuth` (outil identifié comme `nokido_oauth`). Noms de clés d’authentification observables dans la consigne : `LaForge-Provenance`, `LaForge-Tache`. Aucune valeur de secret ou de jeton n’est incluse.
- Identité renvoyée par `hub action=whoami` : `ILLISIBLE` ; aucun outil `whoami` du hub n’a été invoqué avec preuve de résultat.

## 4. Marquage de la session comme exécuteur

- Acceptation de `-c mcp_servers.nokido-oauth.http_headers={"LaForge-Provenance"="TASK_EXECUTOR","LaForge-Tache"="<id court>"}` par Codex 0.166 en complément OAuth : `ILLISIBLE` ; ni documentation ni code source vérifié ici.
- Proposition mesurable : tester la configuration dans une session dédiée et vérifier ensuite l’identité/provenance reçue par le hub, sans exposer les valeurs OAuth.

## 5. Dérive observée

La consigne mesurée indique que l’ACL `CodexSandboxUsers` sur `nokido_worktrees\codex` est RX, tandis que le contexte de cette session déclare le worktree de tâche writable. Le `whoami` du shell est `user`, donc il ne permet pas d’attribuer l’écriture native à l’un des deux comptes Codex. Cette session n’a pas mesuré séparément les droits Offline et Online ni l’identité effective d’`apply_patch` ; toute comparaison supplémentaire est `ILLISIBLE`.
