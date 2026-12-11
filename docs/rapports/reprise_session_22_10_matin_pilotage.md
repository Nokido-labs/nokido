# Reprise session 22/10 matin — pilotage (clôture roadmap)

Source : blackboard `architecture_rules` / clé `reprise_session_22_10_matin_pilotage`
Tri déjà fait : `docs/roadmap_tri/qualifier_01.json` (verdict `RESTE_REEL`, reste_exact = « mesurer le temps de relachement du keeper pour NokidoLlamaReranker »).
Mandat owner 13/11 : clôturer les roadmaps. Aucune modification de code. Vérification par `git log --oneline --grep` / `git grep` dans le dépôt (worktree `opencode_gptoss_54c9127f17b0`).

## Tableau action | fait/non | preuve | item de roadmap qui porte le reste

| # | Action (fiche 22/10) | Fait ? | Preuve (sha + test) | Item de roadmap qui porte le reste |
|---|----------------------|--------|---------------------|-----------------------------------|
| 1 | Autoregulation au rang du réflexe (ajout à `bug_homeostat_freine_au_lieu_de_liberer_20261022`) | Oui | `b4ba9ec14` fix(homeostat): un reveil Docker seul ne bloque plus l'eviction (libere au lieu de freiner) | — |
| 2 | Quota session interactive préservé (moniteur `--delegations` arrêté, réveillait la session toutes les 30 s) | Non vérifié | action opérationnelle, aucun commit retrouvé | `reprise_session_22_10_matin_pilotage` |
| 3 | AGY `job_c251dd10` (consignes d'usage + auth MCP `claude -p`) | Non | aucun commit référençant `c251dd10` | `reprise_session_22_10_matin_pilotage` |
| 4 | GPTOSS (`delivery_integrity`, `autonomous_loops`, expiration des surfaces) | Partiel | `79a3ed928` fix(delivery_integrity) ; `b092826ec` perf(autonomous_loops) ; expiration des surfaces : aucun commit | `reprise_session_22_10_matin_pilotage` |
| 5 | GLM `job_260f64bf` (surcharge, fournisseur saturé 3×) | Non (échec) | `07ddcc6ac` chore(OPENCODE_GLM): INACHEVE a relire, tache job_260f64bf | à relancer |
| 6 | WORKER_CODE `job_618d3404` (enquête homeostat) | Non | aucun commit référençant `618d3404` | `reprise_session_22_10_matin_pilotage` |
| 7 | `job_e77133bf` (constat OAuth) | Non | aucun commit référençant `e77133bf` | `reprise_session_22_10_matin_pilotage` |
| 8 | `sandbox/llama.wanted.retire_20261022_perime` | Oui | `de850a6b1` perf(ram): boot-trim embed/rerank/graph + dense deporte sur sidecar | — |
| 9 | `sandbox/rerank.wanted.retire_20261022_perime` — mesurer le temps de relachement du keeper `NokidoLlamaReranker` (1,6 Go) | Non | aucun log de mesure dans `tools/forge_llama_keeper.py` ; reste_exact du tri | `reprise_session_22_10_matin_pilotage` |
| 10 | Rouge `test_m2m_hors_embeddings_nr` — `forge_intent_verifier.py:_enonces_captures` ouvre `agent_messages` via `cli_capture_lib.DB` au lieu de `forge_db_path.open_m2m` | Oui | `656602f3d` fix(intent_verifier): agent_messages resolu par forge_db_path.m2m_path | — |
| 11 | Proprioception :312 à redonner | Oui | `29376019c` fix(proprioception): mesure directe RAM et rejet des bilans STALE post-reboot | — |
| 12 | `COUNT agent_messages` à mesurer | Oui | `1c50935ef` integre(CLAUDE_HEADLESS): sante -- COUNT agent_messages borne a une fenetre de rowid ; `b092826ec` perf(autonomous_loops): fenetre rowid sur agent_messages | — |
| 13 | Sauvegardes en clair (CLOS) | Oui (probable) | `a8a1b87c6` fix(secrets): un mot de passe en clair ne passe plus aucun point de sortie ; `1b7659688` feat(sauvegarde): copie verifiee de tasks.db | — |
| 14 | Juge sur artefact | Oui | `00b8b5170` fix(juge): faux SUCCESS de livraison, artefact absent et recopie de la consigne | — |
| 15 | Double `None` | Oui | `3951f4593` integre(CLAUDE_HEADLESS): un double None du conftest leve bien ImportError | — |
| 16 | 2 sites P0 santé | Oui | `bfc744b78` perf(sante): audit_tables_empty sonde 5 lignes ; `47c8e32b7` perf(sante): audit_messages estime par MAX(rowid) | — |
| 17 | Suivi des délégations | Oui | `4a360888f` feat(suivi): suivi des delegations visible de tout CLI (--delegations, transitions, gels) ; test `7332e24ec` | — |
| 18 | `claude -p` (crédits API, 0,032 $) | Oui (partiel) | `1a169dfd4` feat(harness): CLAUDE_HEADLESS sur la connexion Max ; `0e12b831c` fix(executeur): ne plus deleguer a Vibe / claude -p quand le harness worker est mort | — |
| 19 | Fédération GitHub → Claude (CLOS) | Oui | `eafda4973` feat(hub): souverainete MESUREE, et Federation qui se monte enfin ; `c2f360e39` ci(wif): test de federation | — |
| 20 | NEMOTRON suspendu | Oui | `d43daad60` config(executeurs): OPENCODE_NEMOTRON suspendu au registre | — |

## Ce que je n'ai pas pu vérifier

- Action 2 (quota session interactive / moniteur `--delegations`) : action opérationnelle, aucun commit retrouvé dans le dépôt ; non vérifiable par `git log`.
- Actions 3, 6, 7 (jobs `c251dd10`, `618d3404`, `e77133bf`) : aucun commit ne référence ces identifiants de job ; statut inconnu (probablement non livré / non committé).
- Action 4, sous-item « expiration des surfaces » : aucun commit direct retrouvé ; non vérifié.
- Action 9 (mesure du temps de relachement du keeper `NokidoLlamaReranker`) : c'est le `reste_exact` du tri (`qualifier_01.json`) ; non fait, à porter par cet item de roadmap (`reprise_session_22_10_matin_pilotage`).
- Action 13 (« sauvegardes en clair ») : association au commit `a8a1b87c6` / `1b7659688` par proximité sémantique, non confirmée par message de commit exact ; à valider.

## Conclusion

Sur 20 actions listées dans la fiche du 22/10, 14 sont faites/vraisemblablement faites, 1 partiellement faite (GPTOSS, expiration des surfaces non vérifiée), 5 non faites/non vérifiées (dont 3 jobs sans trace dans le dépôt, 1 action opérationnelle, 1 mesure de relachement restante). Le reste effectif à porter est l'item unique identifié par le tri : mesurer le temps de relachement du keeper pour `NokidoLlamaReranker` (ajouter un log de mesure).
