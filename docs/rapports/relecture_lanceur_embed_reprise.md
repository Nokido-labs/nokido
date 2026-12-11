# Relecture croisée : lanceur session, alerte d'embedding, reprise de tâche

- **Lot A (Lanceur `_session_avec_jeton` dans `app/forge_sandbox_exec.py:1086-1139`) : FINDING**
  - *Filtre compte* : Bien appliqué avant `WTSQueryUserToken` (lignes 1123-1134 : `WTSQuerySessionInformation` vérifie que `compte.casefold() == owner.casefold()` avant d'appeler le jeton). Aucun risque de fuite de session inter-comptes.
  - *Défaut session déconnectée* : Une session déconnectée (état `WTSDisconnected = 4`) n'a pas de bureau interactif attaché (`winsta0\default` non disponible ou verrouillé). Un processus graphique ou CLI attendant une console interactive échouera ou bloquera.
- **Lot B (Alerte d'embedding `check_embed_backlog` et `_pouls_drain_embed` dans `app/forge_remediation.py:56-113`) : FINDING**
  - *mtime du log (`_pouls_drain_embed:109`)* : `mtime` prouve seulement qu'un processus a écrit dans `NokidoDeportEmbed.log`. Il ne distingue pas des boucles d'erreurs (Tracebacks répétitifs) d'un drain effectif des chunks.
  - *Visibilité état INCONNU (`check_embed_backlog:67,73,81`)* : Le statut renvoie `{"etat": "INCONNU", ...}` mais aucun signal n'est émis (`_signal` n'est pas appelé). Le capteur devient muet vers l'opérateur en cas de vieillissement de la mesure ou d'indisponibilité du producteur.
- **Lot C (Reprise `_sales_avant_de`, `_WT_REPRIS` dans `tools/forge_task_executor.py:1843-1855, 4165`) : FINDING**
  - *Fichiers sales hors tâche* : Quand `wt in _WT_REPRIS`, `_sales_avant_de` renvoie un `frozenset()` vide. Dans `_committer_pour_agent` (ligne 4165), tous les fichiers sales du worktree (y compris ceux d'avant la tâche ou orphelins non nettoyés) se retrouvent éligibles au commit automatique s'ils ne sont pas déclarés dans `_jamais_livre`.
  - *Détection mention positive* : `_chemins_declares` (`tools/forge_task_executor.py:1291-1302`) filtre via `_RE_NEGATION` et `_RE_PRODUCTION` puis extrait les chemins via regex. Une mention positive valide est correctement détectée.

*Tests NR rejoués* : `tests/nr/test_lanceur_session_avec_jeton_nr.py` et `tests/nr/test_reprise_commit_et_faux_signal_nr.py` passent (15 passed via `forge_nr_worktree.py`).
