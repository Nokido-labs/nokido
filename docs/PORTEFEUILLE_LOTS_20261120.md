# Portefeuille des roadmaps ouvertes — Lots atomiques

- **Date** : 2026-11-20
- **SHA d'alpha** : `63faf731e1d6401d05e13d705bf4dc746914a159`
- **Sources lues** :
  - `docs/roadmap_state.json` (SSoT roadmap, généré le `1795206738`)
  - `sandbox/workspace/roadmap_arbre_plan.json` (arbre du keeper, `2026-11-20T20:33:15+00:00`, 288 items : 194 CLOS, 72 PARTIEL, 17 OUVERT, 1 DECISION_OWNER, 3 OWNER_PLANIFIE, 1 GELE)
  - `docs/ROADMAP.md` du worktree de la tâche `antigravity_91a10112a7a5` (retiré ; historique uniquement)
  - fiche mémoire `feedback_essaim_perception_avant_concurrence_2026-11-20` (règles d'attribution : `code` -> `CLAUDE_HEADLESS_OAUTH`, `analyse`/`doc` -> `ANTIGRAVITY`, `mesure` -> `script run_job`)

---

## P0 — Items ouverts / partiels

### 1. `P0_regles_memoire_vers_corps_distribue_20261022` (PARTIEL — `roadmap_state.json`)
- **P0_regles_memoire_vers_corps_distribue_20261022-L1**
  - **Item parent** : `P0_regles_memoire_vers_corps_distribue_20261022`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `sandbox/workspace/ancrage_memoire.json`, `INCONNU` (juge `--memoire --dist`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Diagnostic des faux positifs du juge (`750/750 ANCRE` sur 6 452 fichiers) et critères stricts de non-ancrage.
  - **Preuve de clôture** : Rapport d'analyse avec cas concrets cités.
  - **Exécutant conseillé** : `ANTIGRAVITY`
- **P0_regles_memoire_vers_corps_distribue_20261022-L2**
  - **Item parent** : `P0_regles_memoire_vers_corps_distribue_20261022`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (outil `--memoire --dist`)
  - **Dépendances** : `P0_regles_memoire_vers_corps_distribue_20261022-L1`
  - **Livrable attendu** : Durcissement du juge pour rejeter les ancrages non prouvés + NR associé.
  - **Preuve de clôture** : NR vert en worktree jetable.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 2. `reprise_session_22_10_matin_pilotage` (PARTIEL — `roadmap_arbre_plan.json`)
- **reprise_session_22_10_matin_pilotage-L1**
  - **Item parent** : `reprise_session_22_10_matin_pilotage`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (keeper `NokidoLlamaReranker`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Ajout d'un log de mesure du temps de relâchement du keeper pour `NokidoLlamaReranker`.
  - **Preuve de clôture** : NR vert + présence du log structuré.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`
- **reprise_session_22_10_matin_pilotage-L2**
  - **Item parent** : `reprise_session_22_10_matin_pilotage`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : `reprise_session_22_10_matin_pilotage-L1`
  - **Livrable attendu** : Mesure horodatée du temps de relâchement en conditions réelles.
  - **Preuve de clôture** : Sortie brute `run_job` archivée.
  - **Exécutant conseillé** : `script run_job`

### 3. `P0_veracrypt_obligatoire_par_defaut_20261020` (PARTIEL — `roadmap_arbre_plan.json`)
- **P0_veracrypt_obligatoire_par_defaut_20261020-L1**
  - **Item parent** : `P0_veracrypt_obligatoire_par_defaut_20261020`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (bilan `refus_consignes`, installateur)
  - **Dépendances** : aucune
  - **Livrable attendu** : Afficher « refus périmé » dans le bilan `refus_consignes` après expiration 30 j et vérifier le montage volume chiffré portant `data/`.
  - **Preuve de clôture** : NR vert.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`
- **P0_veracrypt_obligatoire_par_defaut_20261020-L2**
  - **Item parent** : `P0_veracrypt_obligatoire_par_defaut_20261020`
  - **Nature** : `doc`
  - **Fichiers probables** : `docs/` (installateur public)
  - **Dépendances** : `P0_veracrypt_obligatoire_par_defaut_20261020-L1`
  - **Livrable attendu** : Mise à jour de la documentation d'installation publique sur le chiffrement par défaut.
  - **Preuve de clôture** : Diff doc relu sans contradiction.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 4. `P0_veille_outils_economie_contexte_20261022` (PARTIEL — `roadmap_arbre_plan.json`)
- **P0_veille_outils_economie_contexte_20261022-L1**
  - **Item parent** : `P0_veille_outils_economie_contexte_20261022`
  - **Nature** : `mesure`
  - **Fichiers probables** : `tools/forge_contexte_par_source.py`
  - **Dépendances** : aucune
  - **Livrable attendu** : Rejeu avant/après P1a (et filtre de sortie rtk-like) sur une transcription réelle pour mesurer le gain de tokens.
  - **Preuve de clôture** : Tableau brut de mesure produit par `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 5. `P0_audit_dist_publique_mesure_20261020` (PARTIEL — `roadmap_arbre_plan.json`)
- **P0_audit_dist_publique_mesure_20261020-L1**
  - **Item parent** : `P0_audit_dist_publique_mesure_20261020`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (CI publique, release)
  - **Dépendances** : aucune
  - **Livrable attendu** : Mesure Windows/macOS chiffrement (publication provisionnement CI `e7888a61c`), Docker conteneurs vivants + liaison WSL sous Windows, et étape « RAG livré » (couverture par domaine).
  - **Preuve de clôture** : Rapport de recette `run_job` / CI publique verte.
  - **Exécutant conseillé** : `script run_job`

---

## P1 — Items ouverts / partiels

### 6. `roadmap_crawl4ai_maj_et_doc_20261110` (PARTIEL)
- **roadmap_crawl4ai_maj_et_doc_20261110-L1**
  - **Item parent** : `roadmap_crawl4ai_maj_et_doc_20261110`
  - **Nature** : `code`
  - **Fichiers probables** : `app/forge_crawl_tool.py`, `tools/forge_docker_keeper.py`
  - **Dépendances** : aucune
  - **Livrable attendu** : Jeton au coffre (`forge_secrets`), env du conteneur, en-tête `Authorization` côté client + NR (avec retour arrière sur ancien digest possible).
  - **Preuve de clôture** : NR vert + test réel de crawl.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`
- **roadmap_crawl4ai_maj_et_doc_20261110-L2**
  - **Item parent** : `roadmap_crawl4ai_maj_et_doc_20261110`
  - **Nature** : `doc`
  - **Fichiers probables** : `INCONNU` (docs Crawl4AI)
  - **Dépendances** : `roadmap_crawl4ai_maj_et_doc_20261110-L1`
  - **Livrable attendu** : Ingestion CHANGELOG + docker-deployment + deep-crawling + parameters (veille `job_5ceda7e8ec0f`).
  - **Preuve de clôture** : Fiches ingérées et vérifiées.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 7. `decision_owner_seuils_methodes_20261016` (PARTIEL)
- **decision_owner_seuils_methodes_20261016-L1**
  - **Item parent** : `decision_owner_seuils_methodes_20261016`
  - **Nature** : `mesure`
  - **Fichiers probables** : `tools/forge_kpi_methode.py`
  - **Dépendances** : aucune
  - **Livrable attendu** : Mesure du bruit du garde (part signalée) et remesure des deux seuils sur les 10 prochains lots de CI de référence.
  - **Preuve de clôture** : Tableau brut `run_job` pour décision owner de passage en bloquant.
  - **Exécutant conseillé** : `script run_job`

### 8. `p1_l9_rsi_etat_2026-10-15` (PARTIEL)
- **p1_l9_rsi_etat_2026-10-15-L1**
  - **Item parent** : `p1_l9_rsi_etat_2026-10-15`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (`l1_calibration`, `embed.max_workers`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Constater au passage de `l1_calibration` l'issue `WRITTEN` puis l'acte appliqué et jugé (`post_application`), et remesurer le bruit de `embed.max_workers`.
  - **Preuve de clôture** : Sortie `run_job` + journal d'acte jugé.
  - **Exécutant conseillé** : `script run_job`

### 9. `p1_raffinage_inventaire_2026-10-14` (OUVERT)
- **p1_raffinage_inventaire_2026-10-14-L1**
  - **Item parent** : `p1_raffinage_inventaire_2026-10-14`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Exécution phase 0 sur `E:` avec archive vérifiée (la purge reste une décision owner ultérieure).
  - **Preuve de clôture** : Archive vérifiée + journal `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 10. `p1_raffinage_toute_la_base_2026-10-14` (OUVERT)
- **p1_raffinage_toute_la_base_2026-10-14-L1**
  - **Item parent** : `p1_raffinage_toute_la_base_2026-10-14`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : `p1_raffinage_inventaire_2026-10-14-L1`
  - **Livrable attendu** : Phase 0 sur `E:` (archive vérifiée) étendue à toute la base.
  - **Preuve de clôture** : Archive vérifiée + journal `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 11. `decision_owner_partage_travail_agents_20261016` (PARTIEL)
- **decision_owner_partage_travail_agents_20261016-L1**
  - **Item parent** : `decision_owner_partage_travail_agents_20261016`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: "?"`) — vérifier l'état réel sur le blackboard avant découpage.
  - **Preuve de clôture** : Fiche d'état vérifiée.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 12. `P1_contexte_p1c_instructions_residentes_20261020` (PARTIEL)
- **P1_contexte_p1c_instructions_residentes_20261020-L1**
  - **Item parent** : `P1_contexte_p1c_instructions_residentes_20261020`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: "?"`) — auditer les instructions résidentes après CI de référence verte.
  - **Preuve de clôture** : Rapport d'audit.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 13. `P1_contexte_p1b_hygiene_session_20261020` (PARTIEL)
- **P1_contexte_p1b_hygiene_session_20261020-L1**
  - **Item parent** : `P1_contexte_p1b_hygiene_session_20261020`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: "?"`) — auditer l'hygiène de session après CI de référence verte.
  - **Preuve de clôture** : Rapport d'audit.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 14. `P1_audit_analogie_corps_apres_ci_20261020` (PARTIEL)
- **P1_audit_analogie_corps_apres_ci_20261020-L1**
  - **Item parent** : `P1_audit_analogie_corps_apres_ci_20261020`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: "?"`) — nouvel audit sur l'analogie du corps une fois la passe CI finie.
  - **Preuve de clôture** : Rapport d'audit.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 15. `roadmap_p1_retenu_du_collage_hassabis_lean_20261017` (PARTIEL)
- **roadmap_p1_retenu_du_collage_hassabis_lean_20261017-L1**
  - **Item parent** : `roadmap_p1_retenu_du_collage_hassabis_lean_20261017`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_darwinian_arena.py` (`evaluate`), `INCONNU` (`lean4-repl` absent)
  - **Dépendances** : aucune
  - **Livrable attendu** : Garde d'émission des payloads d'AGENT en mode observer, R3 anti reward-hacking, seuil de signification fixé avant dans `forge_darwinian_arena.evaluate`.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 16. `p1_toute_la_surface_regulable_2026-10-14` (PARTIEL)
- **p1_toute_la_surface_regulable_2026-10-14-L1**
  - **Item parent** : `p1_toute_la_surface_regulable_2026-10-14`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_resource_manager.py` (ligne ~4034)
  - **Dépendances** : aucune
  - **Livrable attendu** : Réponse graduée des `neverSleep` (actuellement exclus des candidats), canal d'acquisition pour `run_job`, politique d'armement pilotée par le corps.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 17. `p1_skills_declenchement_au_moment_2026-10-14` (PARTIEL)
- **p1_skills_declenchement_au_moment_2026-10-14-L1**
  - **Item parent** : `p1_skills_declenchement_au_moment_2026-10-14`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_mcp_registry.py`, `client_configs`, `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Dérogation outil `memory`, `--apply` des 8 autres jetons, `client_configs`, sort de `forge-core`, silos spécialisés.
  - **Preuve de clôture** : NR verts + CI verte.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 18. `p1_digestion_conversations_avancement_2026-10-14` (PARTIEL)
- **p1_digestion_conversations_avancement_2026-10-14-L1**
  - **Item parent** : `p1_digestion_conversations_avancement_2026-10-14`
  - **Nature** : `mesure`
  - **Fichiers probables** : `conv_indexer_dernier.json`, `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Lancer le gel rétroactif sur les sessions encore sur disque (requête par plage de source) et lire la mesure par motif de la tâche 03:00.
  - **Preuve de clôture** : Rapport `run_job` + `conv_indexer_dernier.json`.
  - **Exécutant conseillé** : `script run_job`

### 19. `p1_auto_amelioration_boucle_non_fermee` (PARTIEL)
- **p1_auto_amelioration_boucle_non_fermee-L1**
  - **Item parent** : `p1_auto_amelioration_boucle_non_fermee`
  - **Nature** : `doc`
  - **Fichiers probables** : `docs/`, `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Dater les docs ou lister les modules manquants pour passer les dossiers en `RESOLU` (porte armée + `PARAMS_L1` pour une 1re expérience `PROMUE`).
  - **Preuve de clôture** : Liste des écarts doc/code ou docs datées.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 20. `methodes_adoptees_apres_veille_20261016` (PARTIEL)
- **methodes_adoptees_apres_veille_20261016-L1**
  - **Item parent** : `methodes_adoptees_apres_veille_20261016`
  - **Nature** : `code`
  - **Fichiers probables** : `tests/nr/`, `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Câbler les 3 Amigos/ATDD (critère d'acceptation exécutable minimal avant le code) et traiter le goulot CI/hub lent.
  - **Preuve de clôture** : Test d'acceptation exécutable vert.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 21. `avis_externes_echecs_mesure_convergence_20261024` (PARTIEL)
- **avis_externes_echecs_mesure_convergence_20261024-L1**
  - **Item parent** : `avis_externes_echecs_mesure_convergence_20261024`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Inventorier les 16 échecs de mesure (audit externe) et vérifier les statuts explicites, témoins +/-, `OK_DONE != DELIVERED`.
  - **Preuve de clôture** : Inventaire vérifié fichier:ligne.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 22. `roadmap_organe_recherche_unique_20261110` (OUVERT)
- **roadmap_organe_recherche_unique_20261110-L1**
  - **Item parent** : `roadmap_organe_recherche_unique_20261110`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_web_fallback.py`, `forge_web_search.py`, `forge_web.py`, `forge_watch_agent.py`, `forge_source_discovery.py`
  - **Dépendances** : `job_841d7897` (GLM)
  - **Livrable attendu** : T2a cascade SearXNG -> généralistes cadencés -> Tavily repli budgeté -> GitHub sans jeton/PyPI ; T2b veille branchée sur l'organe ; 4 chemins en façades ; extraction HTTP furtif `curl_cffi` avant Crawl4AI.
  - **Preuve de clôture** : Banc parité 30 cas avant/après + NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 23. `roadmap_next_20261013` (PARTIEL)
- **roadmap_next_20261013-L1**
  - **Item parent** : `roadmap_next_20261013`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU` (`data-Claude-Desktop-03052026/conversations.json`, `SessionGeminiWeb/`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Statut `UNKNOWN` sur les exports statiques Claude Desktop et Gemini Web déplacés/supprimés ; miner les consignes owner.
  - **Preuve de clôture** : Rapport d'inventaire.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 24. `P1_site_utilisateur_masque_env_certifie_20261021` (OUVERT)
- **P1_site_utilisateur_masque_env_certifie_20261021-L1**
  - **Item parent** : `P1_site_utilisateur_masque_env_certifie_20261021`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (`laforge_py314`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Inventaire complet du site utilisateur de `laforge_py314` (77 paquets `ONLY_USER` + 47 versions plus anciennes).
  - **Preuve de clôture** : Sortie `run_job` archivée.
  - **Exécutant conseillé** : `script run_job`

### 25. `P1_modulation_effort_modele_par_palier_20261023` (OUVERT)
- **P1_modulation_effort_modele_par_palier_20261023-L1**
  - **Item parent** : `P1_modulation_effort_modele_par_palier_20261023`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (configs modulation d'effort)
  - **Dépendances** : aucune
  - **Livrable attendu** : Vérifier et mettre à jour les configurations de modulation de l'effort des modèles par palier.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 26. `P1_installeur_cli_gouvernance_propagee_20261024` (OUVERT)
- **P1_installeur_cli_gouvernance_propagee_20261024-L1**
  - **Item parent** : `P1_installeur_cli_gouvernance_propagee_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (installeur Nokido)
  - **Dépendances** : aucune
  - **Livrable attendu** : Vérifier les configurations et mettre à jour l'installeur de Nokido pour inclure les configurations de gouvernance.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 27. `P1_contexte_p0_mesure_p1a_diete_hooks_20261020` (OUVERT)
- **P1_contexte_p0_mesure_p1a_diete_hooks_20261020-L1**
  - **Item parent** : `P1_contexte_p0_mesure_p1a_diete_hooks_20261020`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (hooks)
  - **Dépendances** : aucune
  - **Livrable attendu** : Ajouter des logs de mesure des injections de hooks et réduire les injections superflues.
  - **Preuve de clôture** : NR verts + mesure avant/après.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 28. `P1_conformite_mcp_20260728_identite_standard_20261024` (OUVERT)
- **P1_conformite_mcp_20260728_identite_standard_20261024-L1**
  - **Item parent** : `P1_conformite_mcp_20260728_identite_standard_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (configurations MCP)
  - **Dépendances** : aucune
  - **Livrable attendu** : Vérifier et mettre à jour les configurations de conformité MCP (identité standard).
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 29. `P1_claim_enforce_identite_executeurs` (PARTIEL)
- **P1_claim_enforce_identite_executeurs-L1**
  - **Item parent** : `P1_claim_enforce_identite_executeurs`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (`LAFORGE_CLAIM_ENFORCE`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Vérifier et mettre à jour les configurations de `LAFORGE_CLAIM_ENFORCE`.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 30. `P1_atlas_des_donnees_20261021` (PARTIEL)
- **P1_atlas_des_donnees_20261021-L1**
  - **Item parent** : `P1_atlas_des_donnees_20261021`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (registre des magasins de données)
  - **Dépendances** : aucune
  - **Livrable attendu** : Ajouter des champs de statut et de fraîcheur au registre des magasins de données.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 31. `P1_moelle_usage_optimal_llm_orchestration_20261024` (PARTIEL)
- **P1_moelle_usage_optimal_llm_orchestration_20261024-L1**
  - **Item parent** : `P1_moelle_usage_optimal_llm_orchestration_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `config/profils_usage_llm.json` (absent d'alpha)
  - **Dépendances** : aucune
  - **Livrable attendu** : Phases B (moelle par thème x surface) et C (`config/profils_usage_llm.json` livré sur alpha).
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 32. `P1_harness_worker_relance_nocturne_session_owner_20261027` (PARTIEL)
- **P1_harness_worker_relance_nocturne_session_owner_20261027-L1**
  - **Item parent** : `P1_harness_worker_relance_nocturne_session_owner_20261027`
  - **Nature** : `code`
  - **Fichiers probables** : `app/forge_sandbox_exec.py`
  - **Dépendances** : aucune
  - **Livrable attendu** : Gérer `RESOURCE_UNAVAILABLE` sans spam dans `app/forge_sandbox_exec.py` + mesurer la session 3 la nuit.
  - **Preuve de clôture** : NR vert + mesure nocturne.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 33. `P1_soif_et_auto_amelioration_productives_20261025` (PARTIEL)
- **P1_soif_et_auto_amelioration_productives_20261025-L1**
  - **Item parent** : `P1_soif_et_auto_amelioration_productives_20261025`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (journal du démon, tâches `OPENCODE_GLM`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Observer au prochain cycle les enquêtes de code déposées pour les lacunes internes et leur production.
  - **Preuve de clôture** : Rapport d'observation `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 34. `P1_doc_surfaces_ingeree_et_comprise_20261024` (PARTIEL)
- **P1_doc_surfaces_ingeree_et_comprise_20261024-L1**
  - **Item parent** : `P1_doc_surfaces_ingeree_et_comprise_20261024`
  - **Nature** : `doc`
  - **Fichiers probables** : `INCONNU` (`introspect`, `skills`, `advisor-tool`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Appliquer les réglages prouvés par CLI avec sonde de coût, fiche « quoi / quand / transposition Nokido » branchée à `introspect` et aux skills, dédoublonnage `advisor-tool` (388 morceaux).
  - **Preuve de clôture** : Fiches branchées + vérification `introspect`.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 35. `P1_batch_et_advisor_phases_2_et_3_20261024` (OUVERT)
- **P1_batch_et_advisor_phases_2_et_3_20261024-L1**
  - **Item parent** : `P1_batch_et_advisor_phases_2_et_3_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (advisor SQL, batch processing)
  - **Dépendances** : `DECISION OWNER` (advisor = API Claude payante, à l'arrivée du quota API)
  - **Livrable attendu** : Déployer phases 2 et 3 de l'advisor SQL et du batch processing d'appels (3-5 tâches S).
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 36. `P1_enquete_sans_boucle_agent_20261030` (PARTIEL)
- **P1_enquete_sans_boucle_agent_20261030-L1**
  - **Item parent** : `P1_enquete_sans_boucle_agent_20261030`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (catalogue `nvidia_nemotron_super`, exécuteur mode `enquete`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Réparer `nvidia_nemotron_super` 404 au catalogue, puis brancher un mode `enquete` dans l'exécuteur pour les tâches lecture seule.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 37. `P1_cout_tokens_agents_delegues_20261030` (PARTIEL)
- **P1_cout_tokens_agents_delegues_20261030-L1**
  - **Item parent** : `P1_cout_tokens_agents_delegues_20261030`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (consignes exécuteur, config Gemini CLI)
  - **Dépendances** : aucune
  - **Livrable attendu** : Réduire le nombre de tours (corps de fonctions préchargés dans la consigne) et appliquer les réglages documentés par CLI (`model.maxSessionTurns` / `includeTools`).
  - **Preuve de clôture** : NR verts + sonde de coût.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 38. `P1_tous_cli_execution_supervisee_hub_20261024` (PARTIEL)
- **P1_tous_cli_execution_supervisee_hub_20261024-L1**
  - **Item parent** : `P1_tous_cli_execution_supervisee_hub_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (OpenCode/Codex/Vibe/Claude headless, ACP `session/new` `cwd`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Transposer worktree-de-tâche + modèle/effort par taille à OpenCode/Codex/Vibe/Claude headless, tester `never` en réel sur Vibe, statuer sur Codex/Copilot/Cline.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 39. `roadmap_p1_quatre_correctifs_prets_apres_ci_20261017` (PARTIEL)
- **roadmap_p1_quatre_correctifs_prets_apres_ci_20261017-L1**
  - **Item parent** : `roadmap_p1_quatre_correctifs_prets_apres_ci_20261017`
  - **Nature** : `code`
  - **Fichiers probables** : `app/core/payload_validator.py` (ligne 58), `forge_handoff.py` (`_llm_round`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Brancher `validate_payload(agentique=True)` en `OBSERVER` sur les vrais émetteurs agentiques.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 40. `P1_ponts_web_chatgpt_gemini_20261018` (PARTIEL)
- **P1_ponts_web_chatgpt_gemini_20261018-L1**
  - **Item parent** : `P1_ponts_web_chatgpt_gemini_20261018`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (pont MCP Gemini web)
  - **Dépendances** : Reconnexion de l'extension Chrome par l'owner
  - **Livrable attendu** : Essai Gemini Chrome et validation du pont MCP Gemini web vivant (même contrat que ChatGPT web).
  - **Preuve de clôture** : Sortie `run_job` / capture d'essai.
  - **Exécutant conseillé** : `script run_job`

### 41. `bug_homeostat_freine_au_lieu_de_liberer_20261022` (PARTIEL)
- **bug_homeostat_freine_au_lieu_de_liberer_20261022-L1**
  - **Item parent** : `bug_homeostat_freine_au_lieu_de_liberer_20261022`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (`spawn_as_sandbox`)
  - **Dépendances** : Redémarrage du hub
  - **Livrable attendu** : Observer après redémarrage du hub que sous pression avec `docker_wanted` posé, le message du gate dit « Docker protégé (docker_wanted) ».
  - **Preuve de clôture** : Log du gate capturé par `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 42. `P1_depot_long_securise_des_pairs_20261024` (PARTIEL)
- **P1_depot_long_securise_des_pairs_20261024-L1**
  - **Item parent** : `P1_depot_long_securise_des_pairs_20261024`
  - **Nature** : `doc`
  - **Fichiers probables** : `INCONNU` (rapport des pairs 16 Ko)
  - **Dépendances** : aucune
  - **Livrable attendu** : Verser et sécuriser le dépôt long du rapport des pairs (16 Ko) sur `alpha`.
  - **Preuve de clôture** : Commit sur `alpha` vérifié.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 43. `P1_identites_distinctes_surfaces_claude_20261022` (PARTIEL)
- **P1_identites_distinctes_surfaces_claude_20261022-L1**
  - **Item parent** : `P1_identites_distinctes_surfaces_claude_20261022`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Identité propre par surface Claude Code, boîtes distinctes, migration lecteurs maître-seul, RFC 9068.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 44. `P1_migration_phase_b_primitive_mesure_20261024` (OUVERT)
- **P1_migration_phase_b_primitive_mesure_20261024-L1**
  - **Item parent** : `P1_migration_phase_b_primitive_mesure_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (`census`, `catalogue`, `juge`, `essaim`)
  - **Dépendances** : `P0_primitive_mesure_phase_a2_20261024` (CLOS)
  - **Livrable attendu** : Migrer `census`, `catalogue`, `juge` et `essaim` vers la primitive `Mesure`.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 45. `P1_utilitarisme_hedoniste_recompense_par_resultat_20261018` (PARTIEL)
- **P1_utilitarisme_hedoniste_recompense_par_resultat_20261018-L1**
  - **Item parent** : `P1_utilitarisme_hedoniste_recompense_par_resultat_20261018`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (`tasks.db`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Tracer le rejet en relecture dans `tasks.db` ; réévaluer après 2 semaines.
  - **Preuve de clôture** : NR vert + mesure `run_job`.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 46. `P1_worktree_par_provenance_et_reconciliation_20261018` (PARTIEL)
- **P1_worktree_par_provenance_et_reconciliation_20261018-L1**
  - **Item parent** : `P1_worktree_par_provenance_et_reconciliation_20261018`
  - **Nature** : `code`
  - **Fichiers probables** : `nokido_hub.py`, `INCONNU` (`governed_write`)
  - **Dépendances** : relance du hub
  - **Livrable attendu** : Hub transmet `LaForge-Provenance` à `args._provenance`, paramètre racine de `governed_write`, et constat sur une vraie tâche.
  - **Preuve de clôture** : NR verts + constat en tâche réelle.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 47. `P1_suivi_delegations_tout_cli_20261022` (PARTIEL)
- **P1_suivi_delegations_tout_cli_20261022-L1**
  - **Item parent** : `P1_suivi_delegations_tout_cli_20261022`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (`task action=status`, `job_5e85fccc`)
  - **Dépendances** : aucune
  - **Livrable attendu** : `task action=status` sans id -> même vue (`allow_critical` owner) ; réaffecter `job_5e85fccc` (`OPENCODE`) ; distinguer `reaff=INCONNU` de « aucune ».
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 48. `P1_roadmap_chronologie_20261021` (PARTIEL)
- **P1_roadmap_chronologie_20261021-L1**
  - **Item parent** : `P1_roadmap_chronologie_20261021`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_roadmap_keeper.py` (inféré), `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Héritage priorité/échéance (backward pass CPM), aval sans double compte, empreinte fichiers anti-collision, fusions par fichier, Tarjan.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 49. `roadmap_p1_registre_demandes_owner_20261017` (PARTIEL)
- **roadmap_p1_registre_demandes_owner_20261017-L1**
  - **Item parent** : `roadmap_p1_registre_demandes_owner_20261017`
  - **Nature** : `doc`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Ranger chaque `[A FAIRE]` dans le registre des demandes owner.
  - **Preuve de clôture** : Registre mis à jour.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 50. `roadmap_p1_methode_dev_par_couches_20261016` (PARTIEL)
- **roadmap_p1_methode_dev_par_couches_20261016-L1**
  - **Item parent** : `roadmap_p1_methode_dev_par_couches_20261016`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (retriever réel, instruments couche 2)
  - **Dépendances** : aucune
  - **Livrable attendu** : GREEN, branchement sur le retriever réel (nommé), mesure témoin, 3 mesures espacées de 24 h, NR des instruments couche 2.
  - **Preuve de clôture** : NR verts + 3 mesures espacées.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 51. `P1_audit_pair_efficience_A_G_20261019` (PARTIEL)
- **P1_audit_pair_efficience_A_G_20261019-L1**
  - **Item parent** : `P1_audit_pair_efficience_A_G_20261019`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Compléter l'audit pair efficience : C (autres cas), D (relecture owner), G, 04, 06, 07.
  - **Preuve de clôture** : Rapport d'audit.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 52. `roadmap_p1_parite_capacites_tous_cli_20261017` (PARTIEL)
- **roadmap_p1_parite_capacites_tous_cli_20261017-L1**
  - **Item parent** : `roadmap_p1_parite_capacites_tous_cli_20261017`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Mesures `--help` sur les versions installées (profil owner, hors compte du hub), statut sous-agents Vibe (`INCONNU`), et sondes vivantes.
  - **Preuve de clôture** : Tableau brut `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 53. `roadmap_p1_voie_longue_embedding_20261008` (PARTIEL)
- **roadmap_p1_voie_longue_embedding_20261008-L1**
  - **Item parent** : `roadmap_p1_voie_longue_embedding_20261008`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Étape 2 — revectorisation 2048 à la demande quand la RAM le permet.
  - **Preuve de clôture** : NR vert + mesure RAM.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 54. `roadmap_p1_ci_github_apres_0212_20261015` (PARTIEL)
- **roadmap_p1_ci_github_apres_0212_20261015-L1**
  - **Item parent** : `roadmap_p1_ci_github_apres_0212_20261015`
  - **Nature** : `code`
  - **Fichiers probables** : `.github/workflows/`
  - **Dépendances** : aucune
  - **Livrable attendu** : Fiabilité CI GitHub (ménage-preuves sparse, relance de stack).
  - **Preuve de clôture** : Run CI GitHub vert.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 55. `p1_miroirs_publics_systematiques_ci_dist_2026-10-14` (PARTIEL)
- **p1_miroirs_publics_systematiques_ci_dist_2026-10-14-L1**
  - **Item parent** : `p1_miroirs_publics_systematiques_ci_dist_2026-10-14`
  - **Nature** : `mesure`
  - **Fichiers probables** : `.github/workflows/`
  - **Dépendances** : prochaine publication de version
  - **Livrable attendu** : Constater un 1er run réussi synchronisant les 4 miroirs publics (Codeberg, GitLab, SourceForge, Hugging Face Spaces).
  - **Preuve de clôture** : Run CI vert archivé.
  - **Exécutant conseillé** : `script run_job`

### 56. `p1_wiki_sourceforge_quota` (PARTIEL)
- **p1_wiki_sourceforge_quota-L1**
  - **Item parent** : `p1_wiki_sourceforge_quota`
  - **Nature** : `doc`
  - **Fichiers probables** : `INCONNU` (wiki SourceForge)
  - **Dépendances** : quota Allura disponible
  - **Livrable attendu** : Créations `22-24-fr`, 20 réécritures EN et les 4 pages modifiées par `0.20.12` (`06-Hub-API-Reference`, `20-Modules-Reference`, etc.).
  - **Preuve de clôture** : Pages publiées et vérifiées.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 57. `roadmap_p1_orchestration_par_nokido_20261017` (PARTIEL)
- **roadmap_p1_orchestration_par_nokido_20261017-L1**
  - **Item parent** : `roadmap_p1_orchestration_par_nokido_20261017`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Consignes avec lignes exactes, découpage en tâches < 25 min et routage par fiabilité mesurée.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

---

## P2 — Items ouverts / partiels / planifiés

### 58. `P2_docker_macos_runner_mesure_20261020` (PARTIEL)
- **P2_docker_macos_runner_mesure_20261020-L1**
  - **Item parent** : `P2_docker_macos_runner_mesure_20261020`
  - **Nature** : `doc`
  - **Fichiers probables** : `INCONNU` (`forge_install`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Documenter la mesure sur Mac réel (ne pas mesurer qemu TCG).
  - **Preuve de clôture** : Documentation mise à jour.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 59. `roadmap_p2_priorite_hamilton_deux_boucles` (PARTIEL)
- **roadmap_p2_priorite_hamilton_deux_boucles-L1**
  - **Item parent** : `roadmap_p2_priorite_hamilton_deux_boucles`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (`ByteRouter`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Instrumenter la latence du hot-path `ByteRouter` (base puis flood réel) avant de trancher l'architecture.
  - **Preuve de clôture** : NR vert + métriques de latence.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 60. `roadmap_p2_sources_de_rel_hors_ci_20261026` (PARTIEL)
- **roadmap_p2_sources_de_rel_hors_ci_20261026-L1**
  - **Item parent** : `roadmap_p2_sources_de_rel_hors_ci_20261026`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (`Runtime Shadow REL`, CI baseline `d810283fd`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Mesurer d'abord le débit des REL de la CI baseline avant d'ajouter les nouvelles sources.
  - **Preuve de clôture** : Tableau brut `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 61. `roadmap_p2_convergence_census_matrice_20261015` (PARTIEL)
- **roadmap_p2_convergence_census_matrice_20261015-L1**
  - **Item parent** : `roadmap_p2_convergence_census_matrice_20261015`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_endpoint_profiling.py`, `INCONNU` (matrice)
  - **Dépendances** : `roadmap_p2_convergence_sondes_plan_20261015-L1`
  - **Livrable attendu** : Consommer le profiling (latence/débit de `forge_endpoint_profiling`) par la matrice et re-mesurer.
  - **Preuve de clôture** : NR vert + mesure.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 62. `p2_turbo_worker_mort_sans_trace_2026-10-14` (PARTIEL)
- **p2_turbo_worker_mort_sans_trace_2026-10-14-L1**
  - **Item parent** : `p2_turbo_worker_mort_sans_trace_2026-10-14`
  - **Nature** : `mesure`
  - **Fichiers probables** : `tools/forge_trace_import.py`, `sandbox/trace_import.jsonl`
  - **Dépendances** : aucune
  - **Livrable attendu** : Lancer la prochaine CI de référence avec `--trace-import pyarrow`, lire `sandbox/trace_import.jsonl`, nommer le test fautif, rejouer.
  - **Preuve de clôture** : Sortie `run_job` + nom du test fautif.
  - **Exécutant conseillé** : `script run_job`

### 63. `roadmap_p2_lora_retrieval_2026-09-27` (PARTIEL)
- **roadmap_p2_lora_retrieval_2026-09-27-L1**
  - **Item parent** : `roadmap_p2_lora_retrieval_2026-09-27`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : `lora_signal_usage_cause_2026-10-02-L1`
  - **Livrable attendu** : Accumuler le signal, câbler la vérité terrain (citations), puis reranker, embedder côté requête et routeur dans l'ordre recommandé.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 64. `roadmap_p2_hamilton_suite_mesuree_20261013` (PARTIEL)
- **roadmap_p2_hamilton_suite_mesuree_20261013-L1**
  - **Item parent** : `roadmap_p2_hamilton_suite_mesuree_20261013`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (fiche V9, fiche V8)
  - **Dépendances** : aucune
  - **Livrable attendu** : Implémenter la porte temporelle composable (fiche V9) réutilisant le second observateur RAM, formaliser les tables de reprise par phases (fiche V8), valider le repli LLM.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 65. `roadmap_p2_convergence_sondes_plan_20261015` (PARTIEL)
- **roadmap_p2_convergence_sondes_plan_20261015-L1**
  - **Item parent** : `roadmap_p2_convergence_sondes_plan_20261015`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_provider_catalogue.py`, `forge_tool_call_probe.py`, `forge_free_tier_census.py`, `forge_endpoint_commun.py`
  - **Dépendances** : aucune
  - **Livrable attendu** : Faire converger les 3 sondes vers `forge_endpoint_commun` et poser le cliquet interdisant l'appel direct à `urllib.request.urlopen`.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 66. `roadmap_p2_benchmarks_harness_lift_20261016` (PARTIEL)
- **roadmap_p2_benchmarks_harness_lift_20261016-L1**
  - **Item parent** : `roadmap_p2_benchmarks_harness_lift_20261016`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU` (SCB v2, tâches TB)
  - **Dépendances** : décision owner (coût API)
  - **Livrable attendu** : Identifier le sous-ensemble SCB v2 et vérifier la faisabilité GPU de 2 tâches TB avant première campagne.
  - **Preuve de clôture** : Rapport d'analyse.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 67. `p2_agy_autonome_repond_par_groq_et_relais_hors_sujet_2026-10-14` (PARTIEL)
- **p2_agy_autonome_repond_par_groq_et_relais_hors_sujet_2026-10-14-L1**
  - **Item parent** : `p2_agy_autonome_repond_par_groq_et_relais_hors_sujet_2026-10-14`
  - **Nature** : `code`
  - **Fichiers probables** : `pat_m2m_debate_relay.py`, `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Filtrer le sujet dans `pat_m2m_debate_relay` et éliminer le double consommateur concurrent sur la boîte `ANTIGRAVITY`.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 68. `lora_signal_usage_cause_2026-10-02` (PARTIEL)
- **lora_signal_usage_cause_2026-10-02-L1**
  - **Item parent** : `lora_signal_usage_cause_2026-10-02`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (`marquer_cite`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Écrire l'extracteur de citations qui appelle `marquer_cite` (vérité terrain) et journaliser le repli BM25.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 69. `P2_supersession_rag_dette_60j_20261024` (OUVERT)
- **P2_supersession_rag_dette_60j_20261024-L1**
  - **Item parent** : `P2_supersession_rag_dette_60j_20261024`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (RAG)
  - **Dépendances** : aucune
  - **Livrable attendu** : Purger ou archiver les chunks périmés de plus de 60 jours.
  - **Preuve de clôture** : NR vert + mesure avant/après.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 70. `P2_snn_mesures_20261021` (PARTIEL)
- **P2_snn_mesures_20261021-L1**
  - **Item parent** : `P2_snn_mesures_20261021`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : décision owner (coût API)
  - **Livrable attendu** : Identifier le sous-ensemble SCB v2 et vérifier la faisabilité GPU de 2 tâches TB.
  - **Preuve de clôture** : Rapport de faisabilité.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 71. `P2_rsi_elargissement3_candidats_l1_20261018` (PARTIEL)
- **P2_rsi_elargissement3_candidats_l1_20261018-L1**
  - **Item parent** : `P2_rsi_elargissement3_candidats_l1_20261018`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : `p1_l9_rsi_etat_2026-10-15-L1`
  - **Livrable attendu** : Construire un instrument par réglage avant toute déclaration L1.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 72. `P2_paliers_internes_cli_veille_20261017` (PARTIEL)
- **P2_paliers_internes_cli_veille_20261017-L1**
  - **Item parent** : `P2_paliers_internes_cli_veille_20261017`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : `P1_routage_executeur_par_difficulte_20261017` (CLOS)
  - **Livrable attendu** : Instancier des sous-paliers propres à chaque CLI après validation du routage par difficulté.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 73. `P2_muets_registre_50_sites` (PARTIEL)
- **P2_muets_registre_50_sites-L1**
  - **Item parent** : `P2_muets_registre_50_sites`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Fournir la double preuve (SHA dans `alpha` ET test présent) pour clôture.
  - **Preuve de clôture** : Rapport avec SHA + chemin test.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 74. `P2_distribution_winget_npm_20261021` (OUVERT)
- **P2_distribution_winget_npm_20261021-L1**
  - **Item parent** : `P2_distribution_winget_npm_20261021`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (manifeste `NokidoLabs.Nokido`, amorce npm)
  - **Dépendances** : aucune
  - **Livrable attendu** : Installeur Windows autonome (`winget`) et amorce `npm`.
  - **Preuve de clôture** : Build + test d'installation.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 75. `P2_construire_event_mesh_accelerator_voice_20261019` (PARTIEL)
- **P2_construire_event_mesh_accelerator_voice_20261019-L1**
  - **Item parent** : `P2_construire_event_mesh_accelerator_voice_20261019`
  - **Nature** : `code`
  - **Fichiers probables** : `forge_event_mesh.py`, `forge_accelerator_router.py`, `forge_dispatchers.py`
  - **Dépendances** : aucune
  - **Livrable attendu** : Construire `forge_event_mesh`, `forge_accelerator_router` et `voice_normalize`.
  - **Preuve de clôture** : NR verts.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 76. `roadmap_cli_coder_nokido_deport_local` (OUVERT)
- **roadmap_cli_coder_nokido_deport_local-L1**
  - **Item parent** : `roadmap_cli_coder_nokido_deport_local`
  - **Nature** : `code`
  - **Fichiers probables** : `INCONNU` (lanceur `laforge` -> `nokido`, raccourcis, docs)
  - **Dépendances** : après release / croisement avec branche `nokido-deep-rename`
  - **Livrable attendu** : Renommer la commande `laforge` en `nokido` partout + alias de transition + NR sur les cibles des raccourcis ; renforcer le déport local des tâches S.
  - **Preuve de clôture** : NR verts + mesure taux de réussite par classe de tâche.
  - **Exécutant conseillé** : `CLAUDE_HEADLESS_OAUTH`

### 77. `P2_benchmark_nokido_vs_claude_md_statique_20261026` (OUVERT)
- **P2_benchmark_nokido_vs_claude_md_statique_20261026-L1**
  - **Item parent** : `P2_benchmark_nokido_vs_claude_md_statique_20261026`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : Protocole puis mesure cross-CLI comparant (A) Nokido hub + SSoT et (B) `CLAUDE.md` / `AGENTS.md` statique (tokens, erreurs, rappels, temps).
  - **Preuve de clôture** : Tableau brut `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 78. `P2_pilote_routage_appris_sur_issue_reelle_20261026` (PARTIEL)
- **P2_pilote_routage_appris_sur_issue_reelle_20261026-L1**
  - **Item parent** : `P2_pilote_routage_appris_sur_issue_reelle_20261026`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU` (`scores_hedonistes_mesure`)
  - **Dépendances** : aucune
  - **Livrable attendu** : Évaluer la baseline `scores_hedonistes_mesure` sur holdout temporel 15 % en exploitant les réaffectations.
  - **Preuve de clôture** : Sortie `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 79. `P2_claude_headless_plafond_mesure_20261022` (OWNER_PLANIFIE)
- **P2_claude_headless_plafond_mesure_20261022-L1**
  - **Item parent** : `P2_claude_headless_plafond_mesure_20261022`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: ""`, `OWNER_PLANIFIE`) — attendre déclenchement owner.
  - **Preuve de clôture** : `INCONNU`
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 80. `P2_taux_autonomie_locale_instrument_20261021` (OUVERT)
- **P2_taux_autonomie_locale_instrument_20261021-L1**
  - **Item parent** : `P2_taux_autonomie_locale_instrument_20261021`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: ""`) — définir l'instrument de mesure du taux d'autonomie locale.
  - **Preuve de clôture** : Spécification courte.
  - **Exécutant conseillé** : `ANTIGRAVITY`

### 81. `P2_rag_fts_optimize_mesure_20261021` (OUVERT)
- **P2_rag_fts_optimize_mesure_20261021-L1**
  - **Item parent** : `P2_rag_fts_optimize_mesure_20261021`
  - **Nature** : `mesure`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: ""`) — mesurer l'impact de `FTS optimize` sur la base RAG.
  - **Preuve de clôture** : Tableau brut `run_job`.
  - **Exécutant conseillé** : `script run_job`

### 82. `P2_methode_C_cliquets_hygiene_tests_20261020` (OWNER_PLANIFIE)
- **P2_methode_C_cliquets_hygiene_tests_20261020-L1**
  - **Item parent** : `P2_methode_C_cliquets_hygiene_tests_20261020`
  - **Nature** : `lecture/analyse`
  - **Fichiers probables** : `INCONNU`
  - **Dépendances** : aucune
  - **Livrable attendu** : État `INCONNU` (`reste: ""`, `OWNER_PLANIFIE`).
  - **Preuve de clôture** : `INCONNU`
  - **Exécutant conseillé** : `ANTIGRAVITY`

---

## Autres items non clos (priorité non renseignée / `DECISION_OWNER` / `OWNER_PLANIFIE` / `GELE`)

| Item | État | Nature conseillée | Exécutant | Note |
| :--- | :--- | :--- | :--- | :--- |
| `chantier_jeton_maitre_passe_partout_20261022` | `DECISION_OWNER` | `code` (après GO) | `CLAUDE_HEADLESS_OAUTH` | `app/forge_videur.py:742` (`LAFORGE_MASTER_BORNE`), attente décision owner étapes 1-2 |
| `moisson_veille_relance_accord_owner_2026-09-24` | `PARTIEL` | `mesure` | `script run_job` | Remesurer critère `601/821` pages sans phrase de corps (`cc0f85a01`) |
| `bug_hamilton_oscillation_sleep_wake_20261019` | `PARTIEL` | `mesure` | `script run_job` | Compter corpus physiologie vectorisé par index à 2 instants (`--watch 3600`) |
| `roadmap_next_20261015` | `PARTIEL` | `lecture/analyse` | `ANTIGRAVITY` | Vérifier correctifs workflow AGY (chaînage pipeline, verdicts) |
| `mesure_bancs_proxy_gratuits_20261024` | `PARTIEL` | `mesure` | `script run_job` | Suite assainissement bancs proxy gratuits |
| `mesure_bancs_gratuits_force_specialite_20261024` | `PARTIEL` | `code` | `CLAUDE_HEADLESS_OAUTH` | Table de paliers (`forge_palier_effort`) |
| `bug_file_accepte_executeur_suspendu_20261020` | `PARTIEL` | `lecture/analyse` | `ANTIGRAVITY` | `reste: ""` -> `INCONNU` |
| `bug_skill_curator_quarantaine_faux_crash_20261020` | `PARTIEL` | `lecture/analyse` | `ANTIGRAVITY` | `reste: ""` -> `INCONNU` |
| `bug_docker_stop_moteur_non_atteint_20261020` | `OUVERT` | `lecture/analyse` | `ANTIGRAVITY` | `reste: ""` -> `INCONNU` |
| `P3_analogie_inverse_code_vers_corps_20261020` | `OWNER_PLANIFIE` | `lecture/analyse` | `ANTIGRAVITY` | `reste: ""` -> `INCONNU` |
| `decision_owner_debat_anatomie_A_D_20261015` | `PARTIEL` | `code` | `CLAUDE_HEADLESS_OAUTH` | Relier refus d'admission et routeur (id de corrélation) avant comptage |
| `decision_owner_a_prendre_rejugement_epistemique_20261017` | `PARTIEL` | `mesure` | `script run_job` | Rejouer rejugement qualifié sur paires de sources distinctes |
| `rfc_darwinian_arena` | `GELE` | `INCONNU` | `INCONNU` | Gelé |
