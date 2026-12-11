# Enquête — Exécuteurs muets et endormis (2026-11-19)

> Enquête en lecture seule (aucune correction appliquée). Tout élément non lu directement est explicitement marqué `ILLISIBLE`.

---

## (A) Exécuteurs vivants qui ne réclament plus

### 1. Où la boucle principale réclame-t-elle ?
Dans `tools/forge_task_executor.py`, la boucle principale est `run_loop` (`tools/forge_task_executor.py:8847-9164`) :
- Elle appelle `_fetch_batch(conn, agent_filter)` (`tools/forge_task_executor.py:8951`) pour récupérer les tâches `pending`.
- Pour les exécuteurs dédiés (`_deleguer = _delegation_pour(_agent_dedie)`), elle effectue les gardes suivantes avant d'appeler `_reclamer(conn2, task["id"], _agent_dedie, _ident, enforce=_enforce)` (`tools/forge_task_executor.py:9038`) :
  1. **Quota journalier Codex** : `if _agent_dedie == CODEX_AGENT and _quota_codex() >= CODEX_QUOTA_JOUR:` (`tools/forge_task_executor.py:8997`).
  2. **Registre des surfaces indisponibles** : `_ind = surface_est_indisponible(_agent_dedie)` (`tools/forge_task_executor.py:9010`), qui lit `sandbox/surfaces_indisponibles.json` et le cache mémoire `_SURFACES_INDISPONIBLES` (`tools/forge_task_executor.py:937-966`).
  3. **Capacité autonome** : `_cap, _pq = _capacite_pour(_agent_dedie)()` (`tools/forge_task_executor.py:9016`).
  4. **Coupe-circuit** : `_permis_essai, _raison_essai = autoriser_essai_half_open(_agent_dedie)` (`tools/forge_task_executor.py:9023`).
- Par ailleurs, en tête de boucle, la réclamation est retenue si le palier RAM est `GENE` ou au-delà : `_retenue = not _reclamation_permise(_palier)` (`tools/forge_task_executor.py:8944`).

### 2. Qu'est-ce qui bloque après un redémarrage du hub :8766 ou pour Codex en particulier ?
- **Quota `CODEX` dans `sandbox/surfaces_indisponibles.json`** : l'entrée `"CODEX"` porte `"jusqu_a": 1794919080.0` (17 nov. 2026 13:38). Au 19/11/2026, cette échéance est expirée (`instant < float(d.get("jusqu_a") or 0.0)` est faux dans `surface_est_indisponible`, `tools/forge_task_executor.py:961`). Ce n'est donc **pas** `surfaces_indisponibles.json` qui bloque Codex le 19/11.
- **Logs réels observés (`logs/supervisor/NokidoTaskExecutorCodex.log`)** :
  - Après la relance à `18:02:20` (`NokidoTaskExecutorCodex.log:34565-34606`), Codex démarre avec `palier RAM RALENTISSEMENT` et logue `Aucune tâche pending — attente` (`18:02:21` à `18:17:42`, lignes `34606-34619`).
  - À `18:19:35`, il réclame et délègue `job_5a96119c_1795108773_` (`NokidoTaskExecutorCodex.log:34627-34663` : `DELEGATE job_5a96119c_1795108773_ -> CODEX via harness (codex_job_5a96119c_1795108773_oauth_nkc_nb_cvt_task_assign, 9/10 aujourd'hui)`).
  - La raison pour laquelle `job_39a24b7e_1795107088...` (pending depuis `17:51:35`) n'a pas été reprise avant `18:02` : le processus précédent de `NokidoTaskExecutorCodex` a été endormi à `17:56:31` (`laforge-master.log:4073-4074`) puis redémarré à `18:01:16` et `18:02:19` (`laforge-master.log:4080, 4119-4127`). L'état exact de `job_39a24b7e_1795107088...` en base SQLite n'est pas lu directement (`ILLISIBLE`).

---

## (B) Exécuteurs endormis avec une tâche `pending`

### 1. Extraits réels de `logs/supervisor/laforge-master.log`
- `laforge-master.log:4055-4057` :
  ```
  [2026-11-19 17:48:18.398] [SUPERVISOR] [trace 4a21507c] POST /supervisor/sleep/NokidoTaskExecutorOpencodeGptoss parent=40b04e47
  [2026-11-19 17:48:18.528] [SUPERVISOR] NokidoTaskExecutorOpencodeGptoss: exited code=1 after 4995s (restart #0)
  [2026-11-19 17:48:18.530] [SUPERVISOR] NokidoTaskExecutorOpencodeGptoss: restart in 1000ms (attempt 1)
  ```
- `laforge-master.log:4073-4075` :
  ```
  [2026-11-19 17:56:31.729] [SUPERVISOR] [trace dd9904f9] POST /supervisor/sleep/NokidoTaskExecutorCodex parent=99bb6347
  [2026-11-19 17:56:31.837] [SUPERVISOR] NokidoTaskExecutorCodex: exited code=1 after 5489s (restart #0)
  [2026-11-19 17:56:31.839] [SUPERVISOR] NokidoTaskExecutorCodex: restart in 1000ms (attempt 1)
  ```
- Recherche des identifiants `parent=40b04e47` et `parent=99bb6347` dans les autres journaux sous `logs/` : `ILLISIBLE` (aucune commande shell autorisée pour balayer `logs/`).

### 2. Chemins dans `app/` qui postent `/supervisor/sleep/` sans consulter `_taches_de_l_agent`
Dans `app/forge_resource_manager.py` :
1. **`_supervisor_sleep_non_essential` (`app/forge_resource_manager.py:1516-1533`)** : poste `POST {_SUPERVISOR_URL}/sleep/{svc}` pour chaque service de `_non_essential_sains()` (`app/forge_resource_manager.py:1233-1286`), sans jamais appeler `_taches_de_l_agent` ni `_sleep_service_verdict`.
2. **`_ordre_superviseur` (`app/forge_resource_manager.py:5870-5891`)** : lorsque `geste == "SUSPENDRE"`, poste `POST {_SUPERVISOR_URL}/sleep/{svc}` sans consulter `_taches_de_l_agent`.
3. *(Pour référence)* `_sleep_service_verdict` (`app/forge_resource_manager.py:4553-4601`) consulte bien `_taches_de_l_agent(_ag)` (`L4577`), sauf si `_ram_libre_gb() < _EVICT_SEUIL_VITAL_GB` (urgence vitale).
