"""tools/ci_local.py — miroir LOCAL COMPLET des GitHub Actions.

Rejoue en local TOUS les gates des workflows .github/workflows/* pour ne pas
pousser à l'aveugle. Les workflows GitHub-hosted (ci, eco-shield, gitleaks) sont
en workflow_dispatch (quota payant) ; le CI auto = ci-selfhosted.yml (runner
local gratuit) qui lance CE script. Best-effort : outil/fichier absent = SKIP.

Miroir des jobs :
  ci.yml         : lint (flake8 crit BLOQUANT + style WARN), unit-tests (pytest pur
                   BLOQUANT), secrets-scan (gitleaks), license-scan
                   (forge_license_guard BLOQUANT), archi-lint (forge_archi_lint WARN).
  eco-shield.yml : fast-audit (ruff crit BLOQUANT + style + bandit), ast-bunker (BLOQUANT).
  gitleaks.yml   : gitleaks delta (WARN).
  docker-publish : docker build (WARN, --docker).
  release.yml    : uv build + twine check (WARN, --release-build).
  ci-selfhosted  : integration (--integration WARN), build-dist (--build-dist WARN).
  cla.yml        : bot CLA — N/A local.

Usage :
    LAFORGE_PYTHON tools/ci_local.py              # tous les gates always-on
    LAFORGE_PYTHON tools/ci_local.py --fast       # flake8+ruff critique seuls
    LAFORGE_PYTHON tools/ci_local.py --no-tests   # saute pytest
    LAFORGE_PYTHON tools/ci_local.py --integration --build-dist --docker --release-build
    LAFORGE_PYTHON tools/ci_local.py --all        # tout (opt-in inclus)

Exit code = 1 si un gate BLOQUANT échoue. WARN n'échoue jamais le run (comme en CI).

Câblage pre-push (optionnel) :
    # dans .githooks/pre-push :  LAFORGE_PYTHON tools/ci_local.py --fast
"""

# nokido-compte: hors_ligne  -- la CI a besoin des droits git du depot, pas du reseau (11/09 : online = 11 failures git)
from __future__ import annotations

import argparse
import ast
import contextlib
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date
from pathlib import Path
from shutil import which

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

# Windows (runner GHA) = stdout cp1252 -> box/emoji/ANSI crash print(). Force UTF-8.
# JAMAIS sous pytest : `sys.stdout` y est le flux de CAPTURE, et le reconfigurer le
# referme pour les tests SUIVANTS du meme worker xdist (mesure 2026-09-04 :
# « ValueError: I/O operation on closed file » au setup de tests parfaitement sains).
# Le `try/except` ne protege pas de ce cas -- l'appel REUSSIT, c'est son effet qui
# casse. En sequentiel la CI passe `--capture=no` : il n'y a pas de capture a casser,
# donc le defaut n'apparait qu'en parallele.
if "pytest" not in sys.modules:
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # muet-ok : flux non reconfigurable (pipe, redirection)
            # Journaliser ici exigerait le flux qu'on vient d'echouer a preparer.
            pass

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
EXCLUDE = "Nokido.py,legacy,_attic,sandbox,inspirations,_mcp_repos,tmp_*.py"

# Whitelist pytest "pure" (zero service externe).
#
# CETTE LISTE EST LA SOURCE DE VERITE de la CI qui tourne. Le CI auto sur push est
# .github/workflows/ci-selfhosted.yml, qui appelle CE fichier ; ci.yml (GitHub-hosted)
# est passe en workflow_dispatch — fallback MANUEL, pour ne pas cramer le quota.
#
# Le commentaire disait « miroir exact de ci.yml job unit-tests ». Ce n'est plus vrai
# depuis le 20/08 : ci.yml cite 17 fichiers et ignore les quatre ajoutes ce jour-la.
# L'ecart est sans effet tant que ci.yml reste manuel, mais la phrase, elle, envoyait
# chercher la liste au mauvais endroit. Un commentaire perime coute une enquete.
PURE_TESTS = [
    # 16/12 gate workflows (actionlint + zizmor) dans la CI primaire : ILLISIBLE bloquant, cible .github, diagnostics. Pur : mocks, aucun binaire reel.
    "tests/nr/test_ci_gate_workflows_nr.py",
    # 13/12 Lot 1 CI ressources (EXG-12, EXG-13) : bail unique renouvelable, shards bornes, Job Object rss_cap_mb. Pur : horloge/RAM/Job Object simules, aucun reseau ni sous-processus reel.
    "tests/nr/test_ci_lot1_ressources_nr.py",
    # 13/12 lot membrane P0 : 4 fuites fail-closed (MEM-CRYPTO-001, MEM-EGRESS-001/002, MEM-RESTORE-001). Pur : tmp_path + faux DPAPI.
    "tests/nr/test_membrane_p0_nr.py",
    # 11/12 lot ui-acceptance mesurable : /reports borne, tokenize incomplet, gate budget vs injoignable.
    "tests/nr/test_ui_acceptance_mesurable_nr.py",
    # 08/12 embolie :7400 (lag 24 s) : ui_generate_route n'appelle la cascade LLM que hors boucle.
    "tests/nr/test_ui_generate_hors_boucle_nr.py",
    "tests/nr/test_capacites_providers_aligne_nr.py",  # 08/12 CI 48078755048 : famille cloudflare, faux DIVERGE
    # 26/11 (T3 Lot 4, 23e0721fa) : parite ConsolePolicy / codex-rs (SandboxMode x ApprovalPolicy).
    "tests/nr/test_console_policy_parite_codex_nr.py",
    # 23/11 (section B) : style :8766 sur toutes les pages + 0 debordement horizontal des cellules.
    "tests/nr/test_style_8766_pages_execute_nr.py",
    # 21/11 consigne P : un profil OAuth par slot headless (Mammouth) + debug MCP par tache (Claude), hors ligne.
    "tests/nr/test_headless_mammouth_profil_par_slot_nr.py",
    "tests/nr/test_claude_headless_debug_par_tache_nr.py",
    # 21/11 (consigne P) : profil headless AGY isole par slot (sandbox/profils_headless/agy_<slot>/), zero repli owner.
    "tests/nr/test_headless_agy_profil_par_slot_nr.py",
    # 11/11 : 3 defauts de portabilite vus par la SEULE CI GitHub (requests, tasklist, relpath) -- run 42930679070.
    "tests/nr/test_portabilite_ci_github_nr.py",
    # 11/11 : gate anatomie rouge sur le runner, vert en local (classe par imports seuls) -- run 42929942758.
    "tests/nr/test_anatomie_sans_filet_imports_nr.py",
    # 11/11 : ajoute sans etre declare, refuse au push (garde-pure RED) ; vert seul hors ligne (job_6b0d6935348c).
    "tests/nr/test_search_guard_plage_bornee_nr.py",
    # 10/11 nuit-2 : suite figee par un worker xdist mort -> arretee et coupable nomme.
    "tests/nr/test_ci_local_suite_figee_worker_mort_nr.py",
    # 10/11 nuit-2 : faux agents faux.py tues au teardown (24 fuites, job_b486a06b80ae).
    "tests/nr/test_conftest_faux_orphelins_nr.py",
    # 10/11 nuit : 13 NR orphelins (cliquet suite pure rouge), verts seuls en bac HORS LIGNE ~1,5 s chacun (job_e9e497026456).
    "tests/nr/test_borne_socket_tests_nr.py",
    "tests/nr/test_docker_arret_volontaire_pas_vie_courte_nr.py",
    "tests/nr/test_docker_relache_respecte_demande_anonyme_nr.py",
    "tests/nr/test_ensure_docker_garde_battement_perime_nr.py",
    "tests/nr/test_impacte_moteur_testmon_nr.py",
    "tests/nr/test_opencode_acp_config_option_nr.py",
    "tests/nr/test_searxng_reveil_par_capacite_servie_nr.py",
    "tests/nr/test_t2b_aggregate_facade_nr.py",
    "tests/nr/test_watch_hub_restart_journal_nr.py",
    "tests/nr/test_web_it_sans_bruit_docker_hub_nr.py",
    "tests/nr/test_web_reveil_froid_en_fond_nr.py",
    "tests/nr/test_web_reveil_searxng_nr.py",
    "tests/nr/test_web_search_rendu_repli_nr.py",
    "tests/nr/test_stop_decision_owner_en_attente_nr.py",   # 10/11 : 4e recidive decisions owner en prose
    # 10/11 : 21 NR purs (processus, delegation, bus, RAM, post-commit, reconcilier, repli, rotation, vibe). Purs : mocks, unitaires.
    "tests/nr/test_audit_processus_etat_hors_paquet_nr.py",
    "tests/nr/test_avertissement_executeur_desactive_nr.py",
    "tests/nr/test_bash_guard_monitor_hub_restart_nr.py",
    "tests/nr/test_bus_resume_caviarde_nr.py",
    "tests/nr/test_consigne_longue_jamais_coupee_en_silence_nr.py",
    "tests/nr/test_delegation_sert_documents_cites_nr.py",
    "tests/nr/test_documents_servis_prives_caviardes_nr.py",
    "tests/nr/test_formulaires_index_suivis_nr.py",
    "tests/nr/test_garde_livraison_contexte_modele_nr.py",
    "tests/nr/test_inventaire_doublons_par_service_nr.py",
    "tests/nr/test_liberer_ram_hub_nr.py",
    "tests/nr/test_mint_sans_empreinte_nr.py",
    "tests/nr/test_orphelin_prouve_par_battement_nr.py",
    "tests/nr/test_post_commit_worktree_lie_nr.py",
    "tests/nr/test_reconcilier_livraison_entiere_nr.py",
    "tests/nr/test_refus_ram_nomme_les_organes_nr.py",
    "tests/nr/test_repli_opencode_jamais_payant_nr.py",
    "tests/nr/test_reprise_procedure_ecrite_nr.py",
    "tests/nr/test_rotation_402_budget_epuise_nr.py",
    "tests/nr/test_veille_restart_hub_nr.py",
    "tests/nr/test_vibe_cle_de_portee_vibe_nr.py",
    # 9/11 : refus des pointeurs de consigne sans empreinte a l'assignation. Pur : monkeypatch, tmp_path.
    "tests/nr/test_pointeur_consigne_sans_empreinte_nr.py",
    # 9/11 : git diff/show nus refuses, formes bornees permises (brique partagee hub + bash_guard). Pur : chaines.
    "tests/nr/test_git_diff_borne_nr.py",
    # 9/11 : CLI par defaut derives du registre (jamais gemini_cli), refus de solde nommes. Pur : registre injecte.
    "tests/nr/test_matrice_cli_et_mammouth_nr.py",
    # 9/11 : profil public bloque les journaux d'agents de tout role, skills publies. Pur : manifeste du depot.
    "tests/nr/test_export_public_journaux_agents_nr.py",
    # (test_search_guard_plage_bornee_nr reste LOCAL : chemins Windows C:/tmp et detection /nokido/ du poste.)
    # 8/11 : context ledger (pointeurs sans copie, rejeu, confinement des URI, purge). Pur : tmp_path, git local.
    "tests/nr/test_context_ledger_nr.py",
    # 8/11 : phase 1, le ledger observe CCR et borner (interrupteur, panne sans effet). Pur : NOKIDO_DATA_DIR en tmp.
    "tests/nr/test_context_ledger_observation_nr.py",
    # 8/11 : P1 -- essence enrichie caviardee (fail-closed), arcs, FTS5 + PPR x scorecard. Pur : tmp_path.
    "tests/nr/test_context_ledger_p1_nr.py",
    # 8/11 : essence CCR = outil + args de l'appel, rc/statut jamais tronques, fail-closed. Pur : tmp_path.
    "tests/nr/test_context_ledger_essence_appel_nr.py",
    # 8/11 : garde CRITICAL_FILE a l'entree dans alpha, commit refuse jamais reaffecte. Pur : depots jetables.
    "tests/nr/test_critical_file_garde_a_l_integration_nr.py",
    # 9/11 : gate [untested] honnete (avertit, trace, strip jamais saute) ; constat d'attestation resolu par
    # requalification. Purs : tmp_path, monkeypatch.
    "tests/nr/test_gate_untested_honnete_nr.py",
    "tests/nr/test_delivery_integrity_requalifiee_nr.py",
    # 8/11 : run shell filtre git push / gh hors lecture / injection ; verdict cognitif hors boucle ; WAL soigne. Purs.
    "tests/nr/test_run_shell_git_gh_souverain_nr.py",
    "tests/nr/test_governed_edit_verdict_hors_boucle_nr.py",
    "tests/nr/test_organ_pulse_wal_soigne_nr.py",
    # 9/11 nuit : NR des 4 livraisons securite integrees (d408aec8e c673ec57d 085b234a9 38d71129f).
    "tests/nr/test_embolie_absence_soignee_nr.py",
    "tests/nr/test_llm_dashboard_acces_ssh_nr.py",
    "tests/nr/test_hamilton_detresse_non_soi_nr.py",
    "tests/nr/test_prompt_guard_mode_developpeur_nr.py",
    # 9/11 nuit : golden_rappel, FileLock + refus de balayage par defaut (e9f63f69a). Pur : tmp_path, sqlite bloque.
    "tests/nr/test_golden_rappel_verrou_nr.py",
    # 9/11 nuit : depot long du pair, scanner de secrets (casse mixte, document invalide). Fixtures factices.
    "tests/nr/test_pair_depot_secrets_nr.py",
    "tests/nr/test_gate_assign_arme_monitor_nr.py",
    # 8/11 : P2 -- le reconciliateur clot a mort PROUVEE (STALE != DEAD), scorecard de livraison. Pur : tasks.db en tmp.
    "tests/nr/test_reconciliateur_cloture_mort_prouvee_nr.py",
    # 8/11 : trace SESSION_PERDUE dans la charge emise ; manifeste non-dict saute sans casser le balayage. Purs (tmp).
    "tests/nr/test_reconciliateur_emission_garde_trace_nr.py",
    "tests/nr/test_reconciliateur_manifeste_non_dict_nr.py",
    # 8/11 : git/gh par run shell -- le gate rappelle la forme souveraine (safe.directory, push souverain). Pur.
    "tests/nr/test_gate_git_gh_par_le_hub_nr.py",
    # 8/11 : debat -- panel frais (repli sonder_panel), reponse vide = echec, passeport en repli sandbox. Purs.
    "tests/nr/test_debat_panel_frais_nr.py",
    "tests/nr/test_swarm_debate_sujet_et_vides_nr.py",
    "tests/nr/test_passeport_compte_job_nr.py",
    # 8/11 : modele AGY force indisponible (quota Argon) -> repli auto gemini-3.8-flash au meme niveau. Pur.
    "tests/nr/test_agy_repli_modele_force_indisponible_nr.py",
    # 8/11 : geste Z3 (audit Z.ai) -- forge_provider_watcher passe par forge_db_path. Pur : monkeypatch, :memory:.
    "tests/nr/test_provider_watcher_db_path_nr.py",
    # 8/11 : geste 3 (revues externes) -- unicite des pipelines d'ingestion et audit des organes candidats. Pur.
    "tests/nr/test_unicite_pipelines_et_organes_nr.py",
    # 8/11 : geste neuf 2 audit Z.AI — pre_flight fail-closed vers cloud (is_network_kill / detect_injection)
    # et _cloud_slots de call_cascade filtres sur PROVIDERS. Pur : monkeypatch.
    "tests/nr/test_firewall_preflight_fail_closed_nr.py",
    # 8/11 : geste owner 1, dist public sans journaux d'agents ni brouillons (vraies regles, vrai _path_blocked). Pur.
    "tests/nr/test_hygiene_publique_blocked_paths_nr.py",
    # 8/11 : Ollama Cloud epuise -> plus de repli silencieux sur qwen3:8b LOCAL (GPU) ; opt-in explicite. Pur.
    "tests/nr/test_repli_local_opencode_gpu_nr.py",
    # 8/11 : la sauvegarde couvre swarm.db et _memory_ledger.db ; cmd_status ne dit jamais saine
    # une source illisible ou sans generation < 7 j. Pur : tmp_path, diskpart mocke.
    "tests/nr/test_backup_sources_cognition_nr.py",
    # 8/11 : geste 2b cognition — introspect porte memoire_active (projeter/rendre) et
    # lit les fiches memory: via find_fiches (rag_chunks_fts). Pur : monkeypatch, base RAG jetable.
    "tests/nr/test_introspect_memoire_active_nr.py",
    # 8/11 : generateurs deterministes des specs 03_APPFLOW, 04_PRD, 05_UX_AX (statique/dynamique, ILLISIBLE). Pur.
    "tests/nr/test_spec_extractor_generateurs_nr.py",
    # 8/11 : --ecrire garde un doc complet face a un rendu ILLISIBLE ; --verifier dit ILLISIBLE, pas PERIME. Pur.
    "tests/nr/test_spec_extractor_ecrire_illisible_nr.py",
    # 8/11 : gate separe statique/dynamique (DYNAMIQUE_BOUGE rc=0), CHIFFRE_DYNAMIQUE_NU et _premiere_phrase. Pur.
    "tests/nr/test_spec_extractor_statique_dynamique_nr.py",
    # 8/11 : la tache deleguee recoit la memoire de travail (geste 2a cognition), bornee a 1200 car. Pur : faux
    # modules projeter/rendre injectes dans sys.modules, worktree factice tmp_path.
    "tests/nr/test_memoire_active_tache_deleguee_nr.py",
    # 8/11 : la checklist lit genere_le ISO (age -1.0 h fabrique par une sentinelle). Pur : fonction pure.
    "tests/nr/test_checklist_age_iso_nr.py",
    # 8/11 : effort AGY = niveau du modele force (argon-medium refusait --effort=low). Pur : env monkeypatch.
    "tests/nr/test_agy_effort_suit_niveau_modele_force_nr.py",
    # 8/11 : `nokido --help` rc=1 hors paquet : import forge_secrets en double forme (paquet / repli checkout).
    "tests/nr/test_llama_cli_import_nr.py",
    # 8/11 : Fausse alerte RAM dans memoire proprioceptive : relire en direct, detecter bilan stale post-reboot.
    "tests/nr/test_ram_bilan_stale_proprioception_nr.py",
    # 7/11 : garde anti-recidive CI GitHub au push : NR ajoutes dans PURE_TESTS. Pur : AST et mocks git.
    "tests/nr/test_garde_pure_tests_push_nr.py",
    # 7/11 : safe.directory et diagnostic dubious ownership dans forge_git_egress. Pur : mocks subprocess/sys.
    "tests/nr/test_git_egress_proprietaire_nr.py",
    # 7/11 : mode barriere job_watch_cli : pas de stdout avant la fin, 1 ligne JSON finale
    "tests/nr/test_job_watch_barriere_nr.py",
    # 7/11 : trois breches de tokens du client Claude (hook stop barriere/geste owner, alarme contexte, ventilation cout).
    "tests/nr/test_breches_tokens_client_nr.py",
    # 7/11 : sauvegarde coherente de sandbox/tasks.db (API backup mode=ro, verification avant
    # rotation a 7, motif trop parle jamais retire, rc 2 nomme). Pur : bases factices tmp_path.
    "tests/nr/test_tasks_sauvegarde_nr.py",
    "tests/nr/test_critical_file_executoire_commit_nr.py",
    # 7/11 : sortie harness `error_max_turns`/`is_error` jamais SUCCESS (job_342863a9) : A_REVOIR si commits,
    # FAILURE nomme sinon, cause LIMITE_TOURS. Pur : depot git jetable, harness et base simules.
    "tests/nr/test_limite_tours_jamais_success_nr.py",
    # 7/11 : migration d'un secret .env vers le coffre : guillemets retires, relecture au coffre SEUL,
    # PermissionError nommee (rc 4). Pur : fichier temporaire et coffre factice mockes.
    "tests/nr/test_forge_migrate_env_secret_nr.py",
    "tests/nr/test_armement_limite_integrite_et_query_lectures_nr.py",
    "tests/nr/test_decompte_roadmap_complet_nr.py",
    "tests/nr/test_juge_livraison_worktree_et_marqueurs_nr.py",
    # 7/11 : NR des lots de la nuit, commites sans inscription (cliquet test_suite_pure_ratchet rouge en CI
    # job_d9e2c3a3500b). Tous purs : superviseur, horloge, git et bases simules ou jetables ; 61/61 verts.
    "tests/nr/test_ctl_relance_atteinte_nr.py",
    "tests/nr/test_embed_pouls_et_inconnu_nr.py",
    "tests/nr/test_garde_ragengine_chargement_complet_nr.py",
    "tests/nr/test_health_pouls_orphelin_nr.py",
    "tests/nr/test_identite_slot_api_nr.py",
    "tests/nr/test_nom_lisible_agent_nr.py",
    "tests/nr/test_oscillation_sommeil_reveil_nr.py",
    "tests/nr/test_repli_quota_ollama_cloud_connu_nr.py",
    "tests/nr/test_repli_respecte_registre_nr.py",
    "tests/nr/test_reprise_commit_et_faux_signal_nr.py",
    "tests/nr/test_rien_produit_jamais_success_nr.py",
    "tests/nr/test_sales_avant_reprise_nr.py",
    # 6/11 : Quota AGY par modele, lecture resets in et repli intelligent de la table
    "tests/nr/test_quota_agy_par_modele_nr.py",
    # 7/11 : prechargement des corps de fonctions dans la consigne deleguee. Pur.
    "tests/nr/test_prechargement_corps_consigne_nr.py",
    # 7/11 : boucle du reconciliateur, coupee par defaut ; agent a plusieurs mots et capteur expire. Pur : git jetable.
    "tests/nr/test_reconciliateur_boucle_nr.py",
    "tests/nr/test_reconciliateur_cadence_partagee_nr.py",
    "tests/nr/test_oo_lire_serie_etiquettes_nr.py",
    "tests/nr/test_sonde_ui_navigateur_perdu_illisible_nr.py",
    "tests/nr/test_reconciliateur_nom_et_capteur_nr.py",
    # 7/11 : census en Mesure typee, point d'entree script et sortie JSON prouves. Pur.
    "tests/nr/test_savoir_census_primitive_mesure_nr.py",
    # 7/11 : governed_edit d'un executeur va au worktree de sa tache. Pur : base et arbres jetables.
    "tests/nr/test_cible_ecriture_worktree_de_tache_nr.py",
    # 7/11 : forge_spawn_swarm d'un appelant lie a une tache reste dans son worktree (job_36d79edd). Pur : depot jetable.
    "tests/nr/test_spawn_swarm_confinement_tache_nr.py",
    # 7/11 : le controle du profil agy lit .gemini/antigravity-cli, l'ancienne forme reste acceptee. Pur.
    "tests/nr/test_peut_lancer_agy_profil_nr.py",
    # 7/11 : isolation du profil AGY de l'executeur via LAFORGE_AGY_HOME (SECURITE / CORRECTION lot 02). Pur.
    "tests/nr/test_agy_profil_executeur_distinct_nr.py",
    # 7/11 : vidage de Qdrant sans refractaire au-dela de 85 %, voie sterile exclue. Pur.
    "tests/nr/test_keeper_vidage_urgence_qdrant_nr.py",
    # 6/11 : worker harness endormi nomme, pas de reaffectation vers une voie au pouls non prouve. Pur.
    "tests/nr/test_harness_endormi_cause_et_reaffectation_nr.py",
    # 6/11 : le cwd de CLAUDE_HEADLESS atteint le lanceur, sans option CLI. Pur.
    "tests/nr/test_claude_headless_worktree_de_tache_nr.py",
    # 6/11 : claude-lf et gemini-lf presentent un jeton court, jamais laforge-local ni MASTER_TOKEN. Pur.
    "tests/nr/test_cli_route_jeton_reel_nr.py",
    "tests/nr/test_cli_route_sans_master_nr.py",
    # 6/11 : garde des decisions owner en prose, vouvoiement compris. Pur.
    "tests/nr/test_stop_decision_owner_vouvoiement_nr.py",
    # 6/11 : ACL de traversee des worktrees, sans recursion, tracee. Pur : icacls simule.
    "tests/nr/test_worktree_acl_tracee_nr.py",
    # 6/11 : proxys Anthropic et Gemini, jeton obligatoire, refus explicite de tools. Pur : TestClient, sans reseau.
    "tests/nr/test_ingress_auth_tools_nr.py",
    # 6/11 : un daemon endormi par delestage n'est pas mort ; superviseur illisible = reste perime. Pur : simule.
    "tests/nr/test_pulse_dormeurs_ne_sont_pas_morts_nr.py",
    # 6/11 : rejeu RED de l'executeur, crash distingue du rouge et stderr garde. Pur : depot git jetable.
    "tests/nr/test_rejeu_red_crash_ou_rouge_nr.py",
    # 6/11 : observateur de payload aux 3 sorties LLM ; n'empeche jamais l'envoi. Pur.
    "tests/nr/test_validate_payload_observateurs_nr.py",
    # 6/11 : Qdrant meurt avec son lanceur (Job Object), plus d'orphelin. Pur : simule.
    "tests/nr/test_qdrant_meurt_avec_son_lanceur_nr.py",
    # 6/11 : migration des capteurs de ports vers ecouteurs_tcp (listeners purs, pas de faux LISTEN). Pur : simule.
    "tests/nr/test_ports_ecoute_migration_nr.py",
    # 6/11 : audit des processus gouverne ; etat atteint relu, tueur nomme ou dit INCONNU. Pur.
    "tests/nr/test_audit_processus_nr.py",
    # 6/11 : alerte lisible, sans ancien crash re-emis ni panne deja disparue ; sondes simulees.
    "tests/nr/test_coagulation_alerte_lisible_nr.py",
    # 6/11 : route gouvernee de lancement CI (demande par agent, validation tray, hub declenche). Pur : simule.
    "tests/nr/test_ordre_ci_lancer_nr.py",
    "tests/nr/test_ordre_release_chaine_nr.py",
    "tests/nr/test_promotion_transmet_cache_pack_nr.py",
    # 6/11 : un port absent de netstat n'est pas DOWN ; l'inspecteur relancait nssm sur un hub vivant.
    "tests/nr/test_inspector_sonde_port_nr.py",
    # 6/11 : une consigne qui nomme son fichier ne sort pas SUCCESS sans effet. Pur : fonction seule.
    "tests/nr/test_juge_artefact_exige_par_consigne_nr.py",
    # 6/11 : un nom d'executeur reste lisible, une charge base64 reste masquee. Pur : regex seule.
    "tests/nr/test_firewall_nom_executeur_nr.py",
    # 6/11 : git push direct, --no-verify et gh hors lecture sont refuses. Pur : hook lance seul.
    "tests/nr/test_bash_guard_git_gh_central_nr.py",
    # 6/11 : un refus de l'executeur ne renouvelle pas un blocage de quota. Pur : registre simule.
    "tests/nr/test_blocage_quota_non_renouvele_nr.py",
    # 6/11 : repli cloud du rerank sous membrane et par provenance ; vectorisation Modal non bloquee. Pur : reseau simule.
    "tests/nr/test_rerank_cloud_par_membrane_nr.py",
    # 6/11 : un mot de passe en clair ne passe plus, une definition pour tous les points de sortie. Pur : valeurs fictives.
    "tests/nr/test_mots_de_passe_en_clair_nr.py",
    # 6/11 : le prive ne sort pas vers les agents exposes, par la membrane. Pur : sujets fictifs, base tmp.
    "tests/nr/test_membrane_sujets_prives_nr.py",
    # 18/11 : lire_vivant (ring 2) ne sert ni la liste des sujets prives ni un contenu prive ; journal = chemin + issue.
    "tests/nr/test_pair_vivant_sujets_prives_nr.py",
    # 18/11 : le ring 2 decouvre l'architecture (carte_organes, chercher_code) sans rien de prive.
    "tests/nr/test_pair_decouverte_carte_code_nr.py",
    # 18/11 (B1a) : releve endocrinien en lecture seule, emis-non-declare visible, servi au pair par etat_corps.
    "tests/nr/test_endocrine_releve_lecture_seule_nr.py",
    # 18/11 (B1b) : le recepteur du palier de pression RAM declare lectures et transductions au capteur de couplage.
    "tests/nr/test_pression_ram_recepteur_declare_nr.py",
    # 21/11 : consommateur distinct de reward_salience (forge_motivation.reward), chaine complete et couplage.
    "tests/nr/test_reward_salience_consommateur_distinct_nr.py",
    # 6/11 : une perte du hub par un agent se voit (alerte a la revocation, marque [HUB ABSENT]). Pur : magasin OAuth tmp.
    "tests/nr/test_hub_absent_signale_nr.py",
    # 6/11 : faux succes de livraison (artefact ABSENT, recopie de la consigne, vrai succes inchange). Pur : depot git tmp.
    "tests/nr/test_faux_succes_livraison_nr.py",
    "tests/nr/test_rel_depuis_junit_nr.py",
    # Lot du 24-25/10 (cliquet suite pure, CI de reference 50221f9ca) : regulation RAM a 4 paliers, veto de sommeil
    # pendant la delegation, juge [COMMIT REFUSE], bail rafraichi a la reclamation, rotation (Copilot/Cline), README
    # traduits, livraisons CLAUDE_HEADLESS integrees, audit des manifestes, moelle, routeur, SDK. Purs : doublures,
    # bases temporaires / temoin, sous-interpreteur local ; aucune base vivante, aucun reseau.
    "tests/nr/test_regulation_graduee_intention_nr.py",
    "tests/nr/test_delegation_pose_un_veto_de_sommeil_nr.py",
    "tests/nr/test_juge_commit_refuse_par_le_depot_nr.py",
    "tests/nr/test_reclamation_rafraichit_le_bail_nr.py",
    "tests/nr/test_rotation_inventorie_copilot_et_cline_vscode_nr.py",
    "tests/nr/test_readme_traductions_ram_disque_nr.py",
    "tests/nr/test_sante_agent_messages_plan_nr.py",
    "tests/nr/test_soin_cible_et_cliquet_count_nr.py",
    "tests/nr/test_capture_agy_verif_nr.py",
    "tests/nr/test_balayages_periodiques_bornes_nr.py",
    "tests/nr/test_lecon_quality_gate_chemin_complet_nr.py",
    "tests/nr/test_audit_manifestes_cache_dir_nr.py",
    "tests/nr/test_llm_router_import_sans_racine_nr.py",
    "tests/nr/test_moelle_llm_nr.py",
    "tests/nr/test_sdk_anthropic_present_nr.py",
    "tests/nr/test_forge_mesure_adhoc_gate_nr.py",
    "tests/nr/test_cache_tiktoken_depuis_worktree_nr.py",
    # P0 jetons clients au coffre seul, phase 2 (25/10) : verdict de la mesure en profil jetable. Pur.
    "tests/nr/test_p0_mesure_entetes_verdict_nr.py",
    # Soif epistemique interne -> enquete de code (25/10, job_4b3bbd10) : depot injecte. Pur.
    "tests/nr/test_soif_interne_depose_enquete_code_nr.py",
    # Objectif d'amelioration eval_fitness (25/10, job_3fc66b08) : scores et sandbox injectes. Pur.
    "tests/nr/test_eval_fitness_objectif_amelioration_nr.py",
    # Reforme forge_auto_evolution_loop (25/10, job_825ad1a4) : aucun redemarrage, erreurs dedoublonnees. Pur.
    "tests/nr/test_auto_evolution_reforme_nr.py",
    # P0 lanceur Codex coffre seul (25/10, job_95ab7a13) : coffre et subprocess injectes. Pur.
    "tests/nr/test_nokido_codex_coffre_seul_nr.py",
    "tests/nr/test_self_patcher_dry_run_nr.py",
    "tests/nr/test_blackboard_read_zone_cle_nr.py",
    "tests/nr/test_decision_integrateur_prime_nr.py",
    "tests/nr/test_self_patcher_appel_hub_nr.py",
    "tests/nr/test_web_repli_ollama_cloud_nr.py",
    "tests/nr/test_eval_fitness_mesure_valide_nr.py",
    "tests/nr/test_bfcl_erreur_fournisseur_n_est_pas_no_parse_nr.py",
    "tests/nr/test_rotation_historique_git_en_flux_nr.py",
    "tests/nr/test_ci_emet_rel_sur_echec_nr.py",
    "tests/nr/test_cognitif_emis_chaque_jour_nr.py",
    "tests/nr/test_rel_localise_les_assertions_nr.py",
    "tests/nr/test_bfcl_modele_groq_actuel_nr.py",
    "tests/nr/test_bfcl_canari_nr.py",
    "tests/nr/test_humaneval_canari_nr.py",
    "tests/nr/test_spec_extractor_nr.py",
    "tests/nr/test_firehose_ignore_markdown_nr.py",
    "tests/nr/test_firehose_tables_purgees_ailleurs_nr.py",
    "tests/nr/test_comm_watch_serveur_nomme_nr.py",
    "tests/nr/test_contexte_facture_segments_nr.py",
    "tests/nr/test_regle_d_or_tools_agentique_nr.py",
    "tests/nr/test_census_couvre_tous_les_fournisseurs_nr.py",
    "tests/nr/test_commercial_archive_liens_nr.py",
    "tests/nr/test_task_status_sans_id_delegations_nr.py",
    "tests/nr/test_watchdog_ne_relance_pas_gemini_poll_nr.py",
    "tests/nr/test_hub_provenance_vers_governed_edit_nr.py",
    "tests/nr/test_gate_jetons_caviardage_nr.py",
    "tests/nr/test_juge_lecture_seule_contrainte_de_conception_nr.py",
    "tests/nr/test_repli_sur_solde_epuise_nr.py",
    "tests/nr/test_palier_inclut_toutes_les_instances_opencode_nr.py",
    "tests/nr/test_livrable_juge_sur_le_commit_nr.py",
    "tests/nr/test_census_base_sans_double_models_nr.py",
    "tests/nr/test_session_anchor_ne_relance_pas_gemini_nr.py",
    "tests/nr/test_harness_worker_vivant_avant_delegation_nr.py",
    "tests/nr/test_harness_worker_bat_pendant_un_job_nr.py",
    "tests/nr/test_harness_job_abandonne_retire_de_la_file_nr.py",
    "tests/nr/test_self_patcher_generateur_fort_nr.py",
    "tests/nr/test_self_patcher_f2p_nr.py",
    "tests/nr/test_bump_superrepo_ne_balaie_pas_l_index_nr.py",
    "tests/nr/test_pertinence_par_organe_nr.py",
    # Eviction cumulee > 90 % (25/10, job_2cdb6a3f) et predicat transitoires de l'executeur (25/10). Purs.
    "tests/nr/test_eviction_cumule_jusqu_au_manque_nr.py",
    "tests/nr/test_executeur_ecarte_transitoires_du_gate_nr.py",
    # Homeostat libere au lieu de freiner (docker_wanted seul : Docker protege, autres residents evinces). Pur.
    "tests/nr/test_homeostat_libere_au_lieu_de_freiner_nr.py",
    # Allegement des schemas MCP + palier d'effort : bascules du 24/10, etaient hors CI. Purs.
    "tests/test_allegement_schemas_mcp.py",
    "tests/nr/test_palier_effort_nr.py",
    # Colonnes dediees de tasks (taille/modele/effort/cout_usd/cout_etat/verdict_effet) : migration additive, MESURE|FORFAIT|INCONNU. Pur : sqlite tmp.
    "tests/nr/test_colonnes_tasks_trace_nr.py",
    # Census : dimensions specialite/force/effort distinctes, OBSERVE|DECLARE|UNKNOWN (23/10). Pur : aucun reseau.
    "tests/nr/test_census_dimensions_nr.py",
    "tests/nr/test_bench_takehome_juge_nr.py",
    # Quality gate CLOS cote serveur : pas de CLOS sans sha existant + NR/livrable (24/10). Pur : depot git tmp.
    "tests/nr/test_roadmap_clos_exige_preuve_nr.py",
    "tests/nr/test_blackboard_roadmap_clos_observation_nr.py",
    # Cle Mistral de Vibe injectee depuis le coffre au lancement (decision owner 24/10, voie hybride).
    "tests/nr/test_vibe_cle_mistral_injectee_nr.py",
    "tests/nr/test_vibe_cle_trousseau_nr.py",
    "tests/nr/test_readme_stats_marqueurs_nr.py",
    "tests/nr/test_llama_server_non_justifie_regule_nr.py",
    "tests/nr/test_installeur_agy_deny_ecriture_nr.py",
    "tests/nr/test_docker_arret_effectif_nr.py",
    "tests/nr/test_executeur_coupe_circuit_opencode_nr.py",
    "tests/nr/test_coupe_circuit_chemin_reel_nr.py",
    "tests/nr/test_garde_balayage_rag_nr.py",
    "tests/nr/test_rag_search_plan_sans_scan_nr.py",
    "tests/nr/test_verdict_fonctionnel_hors_organe_nr.py",
    "tests/nr/test_matrice_quota_journalier_nr.py",
    "tests/nr/test_backfill_curseur_persistant_nr.py",
    "tests/nr/test_index_travail_embed_nr.py",
    "tests/nr/test_ollama_cloud_palier_free_nr.py",
    "tests/nr/test_catalogue_matrice_gel_nr.py",
    "tests/nr/test_rag_warmup_spawn_existe_nr.py",
    "tests/nr/test_opencode_quota_bascule_ollama_cloud_nr.py",
    "tests/nr/test_verdict_effet_rien_produit_toutes_voies_nr.py",
    "tests/nr/test_statusline_delegations_nr.py",
    # 1/11 : economie de contexte (etapes 1-3, P0, compacteur git), bump, coupe-circuit AGY -- zero service externe
    "tests/nr/test_blackboard_sans_cle_index_nr.py",
    "tests/nr/test_bump_superrepo_head_en_avance_nr.py",
    "tests/nr/test_cmd_compactor_git_quote_nr.py",
    "tests/nr/test_coupe_circuit_essai_consomme_une_fois_nr.py",
    "tests/nr/test_delegation_coupe_circuit_3_etats_nr.py",
    "tests/nr/test_governed_edit_champs_dedoublonnes_nr.py",
    "tests/nr/test_plafond_sortie_run_selon_rc_nr.py",
    "tests/nr/test_statusline_tours_outils_nr.py",
    "tests/nr/test_executeur_commit_sans_transitoires_nr.py",
    "tests/nr/test_scope_defaut_preserve_deep_explore_nr.py",
    "tests/nr/test_fast_test_runner_interpreteur_nr.py",
    "tests/nr/test_skill_curator_pidfile_recycle_nr.py",
    "tests/nr/test_searxng_keeper_prothese_retiree_nr.py",
    "tests/nr/test_embed_router_tient_intention_au_travail_nr.py",
    "tests/nr/test_kaggle_import_porte_souveraine_nr.py",
    "tests/nr/test_contrat_fichier_worktree_de_tache_nr.py",
    "tests/nr/test_executeur_requalifie_orphelines_running_nr.py",
    "tests/nr/test_reaffectation_charge_des_files_nr.py",
    "tests/nr/test_ci_local_basetemp_verrou_nr.py",
    "tests/nr/test_veilles_etalees_une_seule_running_nr.py",
    "tests/nr/test_conseiller_souverain_escalade_nr.py",
    "tests/nr/test_forge_inventaire_docs_rag.py",
    "tests/nr/test_conseiller_executeur_gratuits_nr.py",
    "tests/nr/test_red_obligatoire_observe_nr.py",
    "tests/nr/test_couverture_veilles_nr.py",
    "tests/nr/test_census_echantillon_chat_nr.py",
    "tests/nr/test_loops_m2m_plan_borne_nr.py",
    "tests/nr/test_llama_liste_blanche_cliquet_nr.py",
    "tests/nr/test_roadmap_item_m2m_nr.py",
    "tests/nr/test_tokenizer_mistral_tekken_nr.py",
    "tests/nr/test_token_usage_palier_free_nr.py",
    "tests/nr/test_free_tier_census_injoginable_ne_donne_pas_zero_nr.py",
    "tests/nr/test_admission_deux_observateurs_nr.py",
    "tests/nr/test_veille_fin_libere_docker_et_zero_resultat_nr.py",
    "tests/nr/test_essaim_par_force_nr.py",
    "tests/nr/test_mesure_prequalifier_nr.py",
    "tests/nr/test_juge_contrat_livrable_mutants_nr.py",
    "tests/nr/test_reverification_sans_ecriture_nr.py",
    "tests/nr/test_classer_espace_invisible_nr.py",
    "tests/nr/test_guetteur_vraie_panne_connexion_nr.py",
    "tests/nr/test_otlp_sans_collecteur_nr.py",
    "tests/nr/test_mesure_primitive_statuts_nr.py",
    "tests/nr/test_mesure_legere_nr.py",
    "tests/nr/test_pair_depot_long_securise_nr.py",
    "tests/nr/test_contexte_execution_rapports_nr.py",
    "tests/nr/test_juge_livrable_obligatoire_nr.py",
    "tests/nr/test_transport_signale_vs_registre_nr.py",
    "tests/nr/test_catalogue_voies_cloud_nr.py",
    "tests/nr/test_mcp_20260728_lot5_nr.py",
    "tests/nr/test_swarm_membres_defaut_gratuits_nr.py",
    "tests/nr/test_agent_egale_principal_nr.py",
    "tests/nr/test_installeur_vibe_home_nr.py",
    "tests/nr/test_mcp_20260728_lot3_nr.py",
    "tests/nr/test_mcp_20260728_lot2_nr.py",
    "tests/nr/test_connect_clients_home_owner_nr.py",
    "tests/nr/test_census_proxy_erreur_pas_echec_nr.py",
    "tests/nr/test_installeur_gouvernance_cli_nr.py",
    "tests/nr/test_mcp_20260728_lot1_nr.py",
    # Verse le 2026-10-24 : bancs -- persistance au census, chemins depuis la racine, banc code durci, vibe nomme, cible local:ollama. Pur.
    "tests/nr/test_census_bancs_suites_nr.py",
    # Verse le 2026-10-24 : _identite_inbox reconnait un bail signe (sujet prouve) au lieu de l'etiqueter bad_token. Pur.
    "tests/nr/test_identite_inbox_bail_nr.py",
    # Verse le 2026-10-24 : juge -- tache TDD dont les tests sont deja verts sur le commit RED = PARTIEL (RED_NON_OBSERVE). Pur.
    "tests/nr/test_red_non_observe_executeur_nr.py",
    # Verse le 2026-10-24 : bancs -- sortie CLI cp1252 decodee sans exception, remplacement signale (decodage_remplace). Pur.
    "tests/nr/test_free_tier_census_decodage_nr.py",
    # Verse le 2026-10-24 : bancs du proxy -- payants, abonnements, client mort, meta-routeurs exclus ; cout inconnu jamais 0. Pur.
    "tests/nr/test_census_proxy_gratuits_nr.py",
    # Verse le 2026-10-24 : indexeur AGY -- echec non masque par le delai de 24 h, roles USER_EXPLICIT/MODEL/SYSTEM. Pur.
    "tests/nr/test_index_agy_rag_nr.py",
    # Verse le 2026-10-24 : scope de role desarme sans snapshot d'usage, echappatoire = liste pleine (chemin reel get_tool_list). Pur.
    "tests/nr/test_scope_role_regression_reel_nr.py",
    # Verse le 2026-10-24 (integration de la nuit) : NR pur, fixtures, aucun reseau.
    "tests/nr/test_capture_agy_nr.py",
    # Verse le 2026-10-24 (integration de la nuit) : NR pur, fixtures, aucun reseau.
    "tests/nr/test_commit_deux_temps_red_green_nr.py",
    # Verse le 2026-10-24 (integration de la nuit) : NR pur, fixtures, aucun reseau.
    "tests/nr/test_import_palier_paquet_nr.py",
    # Verse le 2026-10-24 (integration de la nuit) : NR pur, fixtures, aucun reseau.
    "tests/nr/test_juge_livrable_exige_nr.py",
    # Verse le 2026-10-24 (integration de la nuit) : NR pur, fixtures, aucun reseau.
    "tests/nr/test_scope_role_defaut_nr.py",
    # Verse le 2026-10-24 (integration de la nuit) : NR pur, fixtures, aucun reseau.
    "tests/nr/test_scope_role_mesure_nr.py",
    # Census : bancs (juges deterministes, dry-run, 429 nomme, budget, PAUSE_S), fournisseur factice. Pur : aucun reseau.
    "tests/nr/test_census_bancs_nr.py",
    # Proprioception : pas de COUNT(*) massif (MAX(rowid) = estimation), inconnu jamais 0. Pur : sqlite tmp.
    "tests/nr/test_proprioception_sans_count_massif_nr.py",
    "tests/nr/test_trace_viz_list_traces_borne_nr.py",
    "tests/nr/test_trace_viz_sans_count_massif_nr.py",
    # Etape 3 jeton maitre : lecteurs GOAP/ORCHESTRATE/SELF_PATCHER/MULTI_LLM = jeton propre d'abord, repli maitre dit. Pur : coffre simule.
    "tests/nr/test_lecteurs_jeton_propre_dabord_nr.py",
    # Hub : bearer JWT standard (h.p.s, payload parts[1]) vs format maison ; mal forme = refus explicite. Pur : jetons fabriques.
    "tests/nr/test_hub_jwt_parts_nr.py",
    # Repli legacy du hub : meme borne du jeton maitre que le videur (parite). Pur : jetons factices, videur force en echec.
    "tests/nr/test_repli_hub_borne_maitre_nr.py",
    # Identites phase 5 : resolve_identity emet un evenement d'authentification JSONL par decision. Pur : tmp_path.
    "tests/nr/test_videur_evenements_auth_nr.py",
    # Facade headless unique claude/agy/opencode/vibe : provenance validee (rc 2), reutilise l'executeur. Pur : harness simule.
    "tests/nr/test_nokido_headless_facade_nr.py",
    # Compteurs de cache inconnus = None, transmis a log_call (forge_agent_proxy). Pur : faux client, log_call monkeypatche.
    "tests/nr/test_prompt_cache_inconnu_nr.py",
    # Identites phase 2 : une seule variable d'identite LAFORGE_AGENT (provision, connect, bridge). Pur : lecture de sources.
    "tests/nr/test_identite_variable_unique_nr.py",
    # Identites phase 2 : l'audit MCP journalise le transport MESURE (X-Transport) a cote du canal declare. Pur : requetes simulees.
    "tests/nr/test_canal_mesure_vs_declare_nr.py",
    # Le transport signale (meta) est place tot dans l'audit : il survit a la troncature reelle. Pur : tmp_path.
    "tests/nr/test_audit_meta_survit_troncature_nr.py",
    # Identites phase 2 : la synchro Claude Desktop pose/conserve LAFORGE_AGENT=CLAUDE_DESKTOP (pas BRIDGE). Pur : tmp_path.
    "tests/nr/test_claude_desktop_sync_identite_nr.py",
    # Verse le 2026-10-18 : test_hub_n vert (13/13) -- jeton seme dans un coffre de TEST isole (pytest seul).
    "tests/nr/test_hub_n.py",
    "tests/nr/test_coffre_test_isole_nr.py",
    # Verse le 2026-10-18 : test_hub_l vert (14/14) depuis l'Option L reimplementee (9679f9505, decision owner).
    "tests/nr/test_hub_l.py",
    # Verse le 2026-10-18 : test_hub_web aligne sur la page ACTUELLE (decision owner) -- /dashboard sonde par
    # refreshAll/pollStatus 15 s, ctf extrait, tooltips et tui retires ; contrat garde : chaque tuile a sa cle /status.
    "tests/nr/test_hub_web.py",
    # Verse le 2026-10-18 : test_hub_o repare -- il cherchait le module `recon`, retire du launcher le 2026-05-03
    # (884374b3f) ; assertions conservees sur les modules surveilles reels (tui_bridge, graph). Pur.
    "tests/nr/test_hub_o.py",
    # Verse le 2026-10-18 : garde anti faux-calme -- le profileur MCP ne classe pas de « resultats vides » tant que
    # result_bytes n'est pas mesure (erreur du jour, revenue). Pur : base SQLite jetable sous tmp_path.
    "tests/nr/test_promcp_vides_lents_nr.py",
    # Verse le 2026-10-18 : CSP du hub web centralisee dans app/web_hub/csp.py. Pur : module pur
    # build_csp() sans IO + client TestClient de l'app. Snapshot mis a jour (offline souverain,
    # CDN vendorés) et host reel 127.0.0.1 au lieu du placeholder d'affichage.
    "tests/nr/test_hub_csp.py",
    # Verse le 2026-10-18 : callers/definitions servis par un index par fichier en cache, resultats identiques a
    # l'ancien algorithme. Pur : depot git jetable sous tmp_path, compteur de parses.
    "tests/nr/test_callgraph_index_nr.py",
    # Verse le 2026-10-18 : introspect ne relit plus tout le depot a chaque appel (grep natif git grep, cache
    # d'imports par mtime). Pur : depot git jetable et app/ sous tmp_path, compteurs de lectures et de parses.
    "tests/nr/test_introspect_rapide_nr.py",
    # Verse le 2026-10-18 : le pre-controle DIT qu'un temoin pip-audit non versionne echappera a la CI de
    # reference (recidives 26/09 et 14/10). Pur : temoin sous tmp_path, module de selection double.
    "tests/nr/test_temoin_pip_audit_versionne_nr.py",
    # Verses le 2026-10-18 (guet unique des exports de conversations, livraison OPENCODE_GPTOSS c489a3c2a relue) :
    # lecture au fil de l'eau, fragments stables quand un export grandit, rien de tronque ; zips reconnus par le
    # CONTENU, ecartes ET DITS, idempotence. Purs : exports synthetiques sous tmp_path, insertion injectee.
    "tests/nr/test_conv_exports_nr.py",
    "tests/nr/test_guet_exports_nr.py",
    # Verse le 2026-10-18 : le guetteur de tache lit le POULS de l'executeur (surveillance muette 30 min
    # pendant un travail reel, mesure du jour). Pur : tasks.db et pouls sous tmp_path, horloge injectee.
    "tests/nr/test_job_watch_pouls_executeur_nr.py",
    # Verses le 2026-10-18 : blocs ISOLES qui ne tournaient NULLE PART (declares dans BLOCS_ISOLES, absents
    # d'ici). Mesures verts seuls (job_c7171b3e5c60) : 12 + 2 + 6 + 4 + 8 tests.
    "tests/nr/test_inbox_ownership_route_nr.py",
    "tests/nr/test_recon_run_consomme_le_scope_nr.py",
    "tests/nr/test_hub_sse.py",
    "tests/test_forge_openai_proxy_firewall.py",
    "tests/test_rbac_views.py",
    # Verse le 2026-10-18 : un bloc ISOLE hors PURE_TESTS ne tournait nulle part (10 sur 22, dont 5 rouges
    # invisibles). Pur : lecture AST de ce fichier.
    "tests/nr/test_blocs_isoles_dans_la_suite_pure_nr.py",
    # Verse le 2026-10-17 : suite pure PORTABLE sur runner GitHub heberge (meme liste lue par AST,
    # ecarts « poste » nommes, observation). Pur : tmp_path, aucun reseau, aucun service.
    "tests/nr/test_suite_pure_portable_nr.py",
    "tests/nr/test_suite_pure_retraits_publication_nr.py",
    # 19/12 : cliquets de la premiere analyse CodeQL publique (docs/ci/TRIAGE_CODEQL_PUBLIC_2026-12-19.md)
    "tests/nr/test_web_hub_relais_hub_ssrf_nr.py",
    "tests/nr/test_extraction_archives_filtree_nr.py",
    "tests/nr/test_regex_sans_redos_nr.py",
    "tests/nr/test_logboot_journal_prive_nr.py",
    "tests/nr/test_provision_clients_emission_explicite_nr.py",
    "tests/nr/test_aucun_fragment_de_secret_affiche_nr.py",
    "tests/nr/test_ordre_ci_lancer_depot_prefixe_nr.py",
    "tests/nr/test_deno_reponses_sans_trace_nr.py",
    "tests/nr/test_reponse_ok_sans_message_exception_nr.py",
    "tests/nr/test_journal_sans_injection_nr.py",
    # Verse le 2026-10-17 : l'outillage du reseau de l'owner (forge_vm_dns, forge_swarm_team,
    # nokido_netmap) lit ses adresses depuis la config, jamais en dur (P1 dist sans IP). Pur : AST.
    "tests/nr/test_reseau_owner_lu_depuis_config_nr.py",
    # Verse le 2026-10-17 : banc RED retroactif du garde TDD -- rouge sur HEAD (module HEAD precharge
    # en memoire), vert sur l'arbre. Pur : depot git temporaire hermetique (config globale/systeme
    # neutralisee), sous-processus Python local, aucun reseau, aucun service.
    "tests/nr/test_red_retroactif_nr.py",
    # Verse le 2026-10-17 : alerte locale owner au boot -- une PR Dependabot MERGEABLE est nommee au
    # demarrage de session ; sortie illisible ou gh absent = ILLISIBLE DIT, jamais « aucune ». Pur :
    # doublures `executer` + `_gh` monkeypatche, aucun vrai `gh`, aucun reseau, aucun service.
    "tests/nr/test_alerte_pr_dependabot_prete_nr.py",
    # Verse le 2026-10-17 : le superviseur journalise ses refus d'authentification 401. Pur.
    "tests/nr/test_superviseur_journalise_ses_refus_nr.py",
    # Verse le 2026-10-13 : classement secret/config du migrateur de coffre (_PASSKEY, _API). Pur.
    "tests/nr/test_vault_migrate_classement_nr.py",
    "tests/nr/test_miroirs_depot_public_nr.py",
    "tests/nr/test_parcours_paquet_nr.py",
    "tests/nr/test_installeur_modeles_connaissances_nr.py",
    "tests/nr/test_bootstrap_interrupteurs_nr.py",
    "tests/nr/test_relais_owner_portail_nr.py",
    "tests/nr/test_racine_donnees_nr.py",
    "tests/nr/test_hook_stop_attente_passive_nr.py",
    "tests/nr/test_veille_cloture_store_nr.py",
    "tests/nr/test_churn_hors_suivi_nr.py",
    "tests/test_forge_ui_campaign.py",
    "tests/nr/test_part_locale_et_muets_critiques_nr.py",
    # Verse le 2026-10-13 (lot L9, RSI, debat swarm Q1) : held-out disjoint et deterministe du juge.
    "tests/nr/test_juge_held_out_nr.py",
    # Verse le 2026-10-13 (lot L9, RSI, debat swarm Q2) : l'ecrivain de contournement du juge est gele.
    "tests/nr/test_ecrivain_contournement_gele_nr.py",
    # Verse le 2026-10-13 (lot L9, RSI) : une surcharge de modele dans ask() ne fuit plus vers un appel
    # concurrent (copie par appel). Pur : fournisseur factice, aucun reseau.
    "tests/nr/test_ask_modele_par_appel_sans_course_nr.py",
    # Verse le 2026-10-23 (temoin CODEX) : texte provider vide = echec explicite, acteur resolu
    # jusqu'aux journaux cloud et au moniteur de tokens. Pur : fournisseur factice, aucun reseau.
    "tests/nr/test_ask_vide_identite_nr.py",
    # Verse le 2026-10-13 (lot L9, RSI) : la cause d'un echec fournisseur (402/403/429/timeout) entre dans
    # le statut de la trace. Pur : net_log doublé, sidecar lu sur une ligne fixe.
    "tests/nr/test_cause_echec_fournisseur_dans_le_statut_nr.py",
    # Verse le 2026-10-13 (lot L1 cloture des roadmaps, AGY + integration) : surfaces de conv_indexer
    # (Gemini .jsonl, Codex au format reel). Pur : tout sous tmp_path, aucune lecture du profil reel.
    "tests/nr/test_conv_indexer_surfaces_nr.py",
    "tests/nr/test_conv_digestion_nr.py",
    "tests/nr/test_mem_watchdog_rss_courante_nr.py",
    "tests/nr/test_workflow_miroirs_publics_nr.py",
    "tests/nr/test_rescue_ne_se_notifie_pas_lui_meme_nr.py",
    "tests/nr/test_dependabot_verdict_nr.py",
    "tests/nr/test_reprise_preuve_suite_pure_nr.py",
    "tests/nr/test_reprise_preuve_par_arbre_nr.py",
    "tests/nr/test_reprise_runner_env_racine_nr.py",   # 11/12 lot 2 bis : racine de l'env du lock declaree au runner
    "tests/nr/test_suite_non_rejouee_nr.py",           # 12/12 R13 : push non certifie -> SUITE_NON_REJOUEE, rouge
    "tests/nr/test_release_notes_bot_nr.py",           # 12/12 : notes de release par nokido-agent[bot], en processus
    "tests/nr/test_coffre_importer_cle_bot_nr.py",     # 12/12 : --importer scelle la cle du bot au coffre reserve
    "tests/nr/test_ci_public_main_nr.py",              # 12/12 CI-PUBLIC-MAIN-001 : suite pure bloquante sur main public
    "tests/nr/test_hybrid_cortex_imports_reels_nr.py", # 12/12 pair : import fantome du Fork 2, etat NON_CABLE avoue
    "tests/nr/test_wip_rescue_comportement_nr.py",     # 12/12 pair : rescue portable worktree, jamais d'ecrasement
    "tests/nr/test_generation_stable_exige_arbre_propre_nr.py",  # 12/12 owner : STABLE exige un arbre propre
    "tests/nr/test_promotion_certifie_canonique_nr.py",  # 12/12 P0 : la promotion juge par certifie() (dependency_match)
    "tests/nr/test_otel_parente_spans_nr.py",            # 12/12 : export OTLP porte span_id/parent Nokido ; forge_span
    "tests/nr/test_reprise_runner_env_lock_nr.py",   # 11/12 voie a : le runner reprend sous le lock de la suite
    "tests/nr/test_gordon_conseiller_lecture_nr.py",
    "tests/nr/test_gordon_operateur_lecture_nr.py",
    "tests/nr/test_docker_desktop_reglages_nr.py",
    "tests/nr/test_crawl4ai_jeton_bearer_nr.py",
    "tests/nr/test_crawl4ai_jeton_et_compose_nr.py",
    "tests/nr/test_crawl4ai_keeper_cible_compose_nr.py",
    "tests/nr/test_keeper_vidage_non_journalise_nr.py",
    "tests/nr/test_organe_recherche_cascade_nr.py",
    # Verse le 2026-09-20 EN MEME TEMPS que le test : un NR commite mais non
    # declare ici ne tourne dans AUCUNE des deux CI (defaut paye le 19/09). Il
    # est pur : quatre racines de skills factices sous `tmp_path`, aucun service.
    "tests/nr/test_context_budget_portee_skills_nr.py",
    # Verses le 2026-09-20, et c'est `test_suite_pure_ratchet_nr` qui les a
    # reclames : les trois avaient ete commites sans etre declares ici. Le meme
    # defaut que celui corrige le matin meme, pris par l'autre bout — la preuve
    # que le cliquet mord, y compris sur celui qui venait de le citer.
    #
    # Purs, tous les trois : ils substituent le point d'injection (`_lire_racine`,
    # `_jeton_github`) ou rechargent un module sous un environnement modifie.
    # Aucun service, aucun reseau, aucun secret.
    "tests/nr/test_agent_proxy_timeout_reglable_nr.py",
    "tests/nr/test_budget_skills_reproductible_nr.py",
    "tests/nr/test_pip_audit_nomme_son_interpreteur_nr.py",
    # Verse le 2026-09-20 avec son correctif : health_check consultait la
    # politique nulle part, et 92 % du ledger d'evolution etait un faux positif
    # DISABLED_BY_POLICY. Pur : un services.toml fixture sous `tmp_path`, le
    # socket monkeypatche, aucun service externe.
    "tests/nr/test_health_check_politique_avant_panne_nr.py",
    # Verses le 2026-09-17 apres que `test_suite_pure_ratchet_nr` a mordu sur
    # MOI : `test_trace_sidecar_import_inerte_nr.py` avait ete cree sans etre
    # inscrit ici, donc il ne tournait dans AUCUNE CI et ne protegeait rien.
    # Les trois respectent « zero service externe » : AST, fichiers, fixtures.
    "tests/nr/test_trace_sidecar_import_inerte_nr.py",
    "tests/nr/test_wiki_origine_et_peremption_nr.py",
    "tests/nr/test_wiki_modules_bilingue_nr.py",
    "tests/nr/test_licences_embarquees_nr.py",
    "tests/nr/test_license_guard_declarees_nr.py",
    "tests/nr/test_db_sanitize_verdict_nr.py",
    "tests/nr/test_mcp_http_identite_nr.py",
    "tests/nr/test_docstrings_trois_lecteurs_nr.py",
    "tests/nr/test_handlers_loop_merge_checkpoint_nr.py",
    "tests/nr/test_docstring_ratchet_nr.py",
    "tests/nr/test_circadien_producteur_pip_audit_nr.py",
    "tests/nr/test_ui_widgets_repli_immediat_nr.py",
    "tests/nr/test_docs_chemins_morts_nr.py",
    "tests/nr/test_docs_datation_nr.py",
    # Verses le 2026-09-17, DEUXIEME morsure du meme cliquet le meme jour : les
    # NR de la campagne transient (GEN-1..GEN-6) etaient VERSIONNES mais hors
    # suite pure, donc ils ne tournaient dans AUCUNE CI et ne protegeaient rien.
    # Purete VERIFIEE AVANT inscription, poste par poste : `subprocess` et
    # `urllib` n'y apparaissent que comme espions `monkeypatch` qui COUPENT la
    # sortie (`lambda *a, **k: ... or None`), jamais comme appels ; gen3 et
    # test_gate_forme_m2m n'en portent aucun.
    # RESERVE NOMMEE sur gen6 : son espion RELAIE vers la vraie `urlopen` pour
    # les adresses locales. Le relais n'est jamais atteint (`etat_llm_local` y
    # est patche a `port_ouvert: False`, le chemin coupe en amont) et le test
    # passe, mais il n'est pas pur PAR CONSTRUCTION comme les six autres. Ecrit
    # ici plutot que corrige a chaud : on ne modifie pas une preuve pour un
    # risque non realise -- si la CI mord la-dessus, la cause est deja nommee.
    "tests/nr/test_gate_forme_m2m_et_cles_nr.py",
    "tests/nr/test_gate_grep_memoire_sans_glob_nr.py",
    "tests/nr/test_memory_audit_index_nr.py",
    "tests/nr/test_rag_places_reservees_memoire_nr.py",
    "tests/nr/test_memory_reingestion_fiches_changees_nr.py",
    "tests/nr/test_memoire_active_format_compact_nr.py",
    "tests/nr/test_memoire_longue_panne_et_fiches_nr.py",
    "tests/nr/test_transient_gen1_observation_nr.py",
    "tests/nr/test_transient_gen2_cablage_nr.py",
    "tests/nr/test_transient_gen3_admission_nr.py",
    "tests/nr/test_transient_gen4_execution_nr.py",
    "tests/nr/test_transient_gen5_seconde_capacite_nr.py",
    "tests/nr/test_transient_gen6_llm_local_nr.py",
    # Contrat de vitalite des tuiles : PAS MESURE -> unknown, JAMAIS live.
    # Pur : charge `dashboard_html` par son FICHIER (pas le portail), et toute
    # sonde reelle est monkeypatchee. Les 7 formes de cible non sondable ne
    # touchent jamais le reseau -- elles sortent avant.
    "tests/nr/test_probe_service_trois_etats_nr.py",
    "tests/nr/test_webhub_veilleur_de_gel_nr.py",
    "tests/nr/test_webhub_logging_non_bloquant_nr.py",
    # Audit securite du 2026-09-18, finding #6 : la provenance de faible confiance
    # (veille web) doit survivre jusqu'au prompt SYSTEME, sinon une page crawlee
    # entre au niveau d'autorite maximal sans rien qui la distingue d'une consigne.
    "tests/nr/test_provenance_veille_dans_prompt_nr.py",
    # Meme jour : quatre livrables de tache faisaient EXACTEMENT 8000 caracteres.
    # Une borne qui ne dit pas combien elle jette fabrique des resultats faux.
    "tests/nr/test_borne_qui_se_nomme_nr.py",
    # Meme audit, finding #11 : le texte de resultat d'une tache declenchait
    # `pip install` dans l'environnement du hub, sans allowlist.
    "tests/nr/test_dep_manager_allowlist_nr.py",
    # Mort du hub le 2026-09-18 a 18:25:17 (WEDGE KILL, boucle gelee 60 s) : un
    # `print(flush=True)` de decoration TUI dans forge_byte_router:133, sur un
    # stdout draine avec 7 min de retard. Meme cause que le gel du webhub.
    "tests/nr/test_sortie_console_non_bloquante_nr.py",
    # 2026-09-18 : 23 decisions de tri ecrites au registre et restees INERTES,
    # parce que sa consultation etait gardee par `verdict == "open"` seule.
    "tests/nr/test_registre_instruction_portee_nr.py",
    # 2026-09-18 : la file de taches ecrivait dans la base RAG de 25 Go — meme
    # fichier physique (`V:` = lecteur substitue), donc meme verrou d'ecriture.
    "tests/nr/test_task_queue_db_isolee_nr.py",
    # 2026-09-18 : l'organe sensoriel doit PROUVER sa lecture seule, pas la
    # declarer dans un dictionnaire. Relecture AST + execution du contrat.
    "tests/nr/test_runtime_observer_lecture_seule_nr.py",
    # 2026-09-18 : la portee du pont est verifiee A LA PORTE, pas par outil.
    # Sain tant qu'il n'y en a qu'une ; une seconde ouvrirait les outils de l'une
    # a un jeton de l'autre. Fil de detente, pas veto.
    "tests/nr/test_pont_portee_par_outil_nr.py",
    # Exige par le cliquet de couverture : un rapport, c'est son CONTENU.
    # Verifie l'EFFET -- voit-il un alias ? -- pas l'import.
    "tests/nr/test_db_contention_report_nr.py",
    # Audit securite 2026-09-18, findings #1 et #3. `forge_docker_agent.decide`
    # est cite par 7 modules et n'avait AUCUN test : le premier a trouve trois
    # defauts preexistants, dont un qui rendait toute detection de bind-mount
    # Windows inoperante.
    "tests/nr/test_audit_findings_1_et_3_nr.py",
    # Audit securite 2026-09-18, finding #9 : la branche `task.review` du garde
    # de separation n'avait aucun appelant parce que la revue ne portait AUCUNE
    # identite. Le NR verifie que le garde REFUSE, pas qu'il existe.
    "tests/nr/test_revue_identite_et_separation_nr.py",
    # Audit securite 2026-09-18, finding #10 : le dispatcher Go etait le SEUL
    # service a ecouter hors de la boucle locale, par un hote OMIS.
    "tests/nr/test_dispatcher_go_boucle_locale_nr.py",
    "tests/nr/test_events_publish_autorite_resolue_nr.py",
    "tests/nr/test_secret_guard_ecriture_table_sensible_nr.py",
    "tests/nr/test_refus_du_modele_pas_un_travail_fait_nr.py",
    "tests/nr/test_cookie_session_exposition_declaree_nr.py",
    "tests/nr/test_webhub_porte_son_propre_credential_nr.py",
    "tests/nr/test_audience_jeton_webhub_nr.py",
    "tests/nr/test_ui_serve_confinement_racine_nr.py",
    "tests/nr/test_fail_closed_sur_le_privilege_nr.py",
    "tests/nr/test_actions_ci_epinglees_nr.py",
    "tests/nr/test_memoire_enquete_partagee_nr.py",
    "tests/nr/test_sentinel_alias_bypass_nr.py",
    "tests/nr/test_pont_runtime_read_nr.py",
    "tests/nr/test_capacite_livree_est_declaree_nr.py",
    "tests/nr/test_prerequis_surface_complete_nr.py",
    # Declares le 2026-09-19. `test_appui_forge_dev_mode_nr` existait depuis le
    # matin SANS etre declare ici : il ne tournait donc NI en CI locale NI en CI
    # GitHub, et les deux gardes dev-mode qu'il protege etaient a nu.
    "tests/nr/test_appui_forge_dev_mode_nr.py",
    "tests/nr/test_hook_integrity_doublon_nr.py",
    "tests/nr/test_deport_regles_sans_perte_nr.py",
    "tests/nr/test_hub_memory_probe_trois_etats_nr.py",
    "tests/nr/test_dist_publish_orphelin_et_verdict_nr.py",
    "tests/nr/test_journaux_hors_verrou_rag_nr.py",
    "tests/nr/test_journaux_ecrivains_migres_nr.py",
    "tests/nr/test_ci_selection_partielle_nr.py",
    "tests/nr/test_gate_impossibilite_mesuree_nr.py",
    "tests/nr/test_bump_superrepo_ordre_nr.py",
    "tests/nr/test_ci_proof_manifeste_nr.py",
    # Reprise de preuve : contexte d'env HORS compte exige des deux cotes, absent = NON_MESURE (SPEC CI l.104, 14/12).
    "tests/nr/test_reprise_contexte_hors_compte_nr.py",
    "tests/nr/test_ci_proof_cable_nr.py",
    "tests/nr/test_ci_proof_reachability_nr.py",
    "tests/nr/test_ci_lock_reconciliation_nr.py",
    "tests/nr/test_runtime_smoke_etats_nr.py",
    # Campagne securite + memoire du 2026-09-19. Declares ICI parce qu'un NR
    # hors PURE_TESTS ne tourne pas en CI : il ne protege donc AUCUNE surface,
    # et le cliquet `test_suite_pure_ratchet_nr` a eu raison de le refuser.
    "tests/nr/test_redaction_reponses_erreur_nr.py",
    "tests/nr/test_exec_dynamique_orphelins_nr.py",
    "tests/nr/test_log_redact_porteur_nr.py",
    "tests/nr/test_facade_web_service_gelee_nr.py",
    "tests/nr/test_ssrf_backends_crawl_nr.py",
    "tests/nr/test_deserialisation_gouvernee_nr.py",
    "tests/nr/test_registre_audit_tenu_nr.py",
    "tests/nr/test_ui_campaign_preflight_borne_nr.py",
    "tests/nr/test_precompact_herite_de_l_etat_nr.py",
    "tests/nr/test_continuite_inter_compactions_nr.py",
    "tests/nr/test_outils_publication_effet_nr.py",
    "tests/nr/test_ui_campaign_classes_boutons_nr.py",
    "tests/nr/test_rbac_creation_entite_nr.py",
    "tests/nr/test_rbac_alias_registre_nr.py",  # 10/11 : garde RBAC suit l'alias -> cle du registre (72f412e20)
    "tests/nr/test_veille_bloque_par_dependance_nr.py",  # 10/11 : P1 veille, plus de faux vert academique
    "tests/nr/test_provider_admin_ring_nr.py",
    "tests/nr/test_provider_views_auth_nr.py",
    "tests/nr/test_proxy_delie_ressources_tierces_nr.py",
    "tests/nr/test_anatomy_contrat_et_faux_zero_nr.py",
    "tests/nr/test_services_declares_au_boot_nr.py",
    "tests/nr/test_pouls_service_http_nr.py",
    "tests/nr/test_ui_hub_rebuild_garde_nr.py",
    "tests/nr/test_services_ondemand_nr.py",
    "tests/nr/test_providers_fusion_rubriques_nr.py",
    "tests/nr/test_souverainete_reelle_nr.py",
    "tests/nr/test_vues_hub_etats_null_gardes_nr.py",
    "tests/nr/test_introspect_serie_tendance_nr.py",
    "tests/nr/test_directive_audit_volumetrie_nr.py",
    "tests/nr/test_recurrence_audit_suppleant_nr.py",
    "tests/nr/test_roadmap_verify_formes_non_module_nr.py",
    "tests/nr/test_roadmap_verify_gel_instruit_nr.py",
    "tests/nr/test_acp_resolution_binaire_nr.py",
    "tests/nr/test_agy_lot_continu_nr.py",
    "tests/nr/test_acp_drapeau_deprecie_nr.py",
    "tests/nr/test_roadmap_bruit_lexical_nr.py",
    "tests/nr/test_roadmap_instruits_nr.py",
    "tests/nr/test_llm_dashboard_catalogue_complet_nr.py",
    "tests/nr/test_webhub_routes_sans_balayage_nr.py",
    "tests/nr/test_persona_directives_owner_nr.py",
    "tests/nr/test_ui_generate_borne_charge_nr.py",
    "tests/nr/test_hub_vocabulaire_statut_nr.py",
    "tests/nr/test_anatomy_rag_stats_sans_scan_nr.py",
    "tests/nr/test_parietal_percept_trait_unique_nr.py",
    "tests/test_forge_scorecard.py",
    "tests/test_forge_scorecard_symbolic.py",
    "tests/test_forge_scorecard_evaluate_patch.py",
    "tests/test_forge_goap_scorecard_routing.py",
    "tests/test_forge_scorecard_refine_judge.py",
    "tests/test_forge_repo_map.py",
    "tests/test_forge_repo_map_tools.py",
    "tests/test_forge_lats.py",
    "tests/test_forge_pydantic_tools.py",
    "tests/test_forge_circadian.py",
    # Suite NR (2026-08-14). Fichiers CITES UN A UN, jamais le repertoire :
    # 2026-09-03 : ajoute apres que le cliquet `test_suite_pure_ratchet_nr` l'a
    # attrape — ecrit le matin, il n'etait declare nulle part, donc il ne tournait
    # PAS en CI et ne protegeait rien. Un test hors de cette liste est un test qui
    # rassure sans garder.
    "tests/nr/test_provenance_note_agent_nr.py",
    "tests/nr/test_agy_lock_ressource_reelle_nr.py",
    "tests/nr/test_secret_source_cliquet_nr.py",
    # Phase 1 du mandat « organe de secretion » : le guichet doit distinguer
    # ABSENT d'ILLISIBLE, et l'audit du coffre ne plus se borner a sa propre
    # liste codee en dur (26 connues / 78 demandees, mesure du 2026-09-20).
    "tests/nr/test_secrets_illisible_nest_pas_absent_nr.py",
    "tests/nr/test_inventaire_cles_demandees_nr.py",
    # Le breakglass exige desormais une ATTESTATION (jeton signe, TTL, admin)
    # au lieu d'une variable d'environnement. Directive owner 2026-09-20.
    "tests/nr/test_breakglass_exige_une_preuve_nr.py",
    # Phase 3 : chaque cle nomme son organe proprietaire, ou dit pourquoi elle
    # ne peut pas -- et une carte illisible ne fabrique pas des orphelins.
    "tests/nr/test_provenance_proprietaire_par_cle_nr.py",
    # Phase 4 : la nature COMMANDE le masquage. Mesure avant ce maillon : les
    # natures etaient consultees par 0 site hors des modules qui les
    # definissent -- une etiquette, pas une politique.
    "tests/nr/test_la_nature_commande_le_masquage_nr.py",
    # Directive owner 2026-09-21 : « ne casse pas les bascules sur le mode dev
    # en cas de gros debug ». Verrouille AUSSI qu'un refus n'annonce jamais une
    # commande inoperante -- j'avais ecrit `--arm` la ou le CLI prend `arm`.
    "tests/nr/test_la_bascule_dev_reste_utilisable_nr.py",
    # Phase 5/11 : la fenetre de contournement d'une revocation etait INFINIE
    # (cache sans expiration). Elle est desormais bornee ET observable.
    "tests/nr/test_un_secret_revoque_cesse_d_etre_servi_nr.py",
    # Phase 6 : le guichet sait POUR QUI il delivre. Prealable strict a toute
    # politique -- une politique branchee sur un demandeur inconnu ne decide rien.
    "tests/nr/test_le_guichet_sait_pour_qui_il_delivre_nr.py",
    "tests/nr/test_secrets_reserves_recensement_nr.py",
    "tests/nr/test_maitre_decouple_des_cles_nr.py",
    "tests/nr/test_coffre_reserve_nr.py",
    # Etape 2b-1 (2026-09-28) : cle persona fail-closed et reservee, HMAC persona refuse
    # aux rings <= DEV, le maitre n'est plus l'identite de l'owner / MASTER_TOKEN.
    "tests/nr/test_connexion_persona_et_maitre_2b1_nr.py",
    # Etape 2b-2 lot B1 (2026-09-28) : quatre noms reserves de plus, lecteurs au guichet,
    # hub en transition journalisee ; cliquet des lectures hors guichet ; trace critique de
    # governed_edit hors stderr (elle gelait la boucle du hub : 3 WEDGE KILL ce jour-la).
    "tests/nr/test_guichet_seul_2b2_nr.py",
    "tests/nr/test_lectures_reservees_hors_guichet_cliquet_nr.py",
    "tests/nr/test_governed_edit_trace_non_bloquante_nr.py",
    # 2b-2 lot B2 : un jeton d'une famille ne passe jamais dans une autre (aud rejete par
    # le hub, proxy MCP sur son jeton propre).
    "tests/nr/test_familles_de_jetons_2b2_nr.py",
    # 2b-3 : JWT du hub en EdDSA (cle privee reservee), HS256 en transition fermable.
    "tests/nr/test_jwt_hub_ed25519_2b3_nr.py",
    # 2b-4 : hors SYSTEM, le jeton court est emis par le hub (loopback), plus signe sur place.
    "tests/nr/test_jeton_court_emis_par_le_hub_2b4_nr.py",
    # 2b-5 : le pont stdio presente l'identite PROPRE de chaque client, plus le maitre.
    "tests/nr/test_pont_stdio_identite_propre_2b5_nr.py",
    # 2b-5 : brique jeton_hub (identite propre, sinon maitre en transition dite), TUI branchee.
    "tests/nr/test_jeton_hub_identite_ou_transition_2b5_nr.py",
    # 2b-5 : forge_supervisor_ctl -- jeton au guichet, mutations via le hub hors SYSTEM.
    "tests/nr/test_supervisor_ctl_via_hub_2b5_nr.py",
    # Cle d'integrite partagee (decision owner 2026-09-28) : hors noms reserves, source
    # unique cle_integrite_hmac, plus jamais de cle devinable.
    "tests/nr/test_cle_integrite_partagee_nr.py",
    # Registre des cles publiques d'agents hors sandbox/ (dossier owner, jamais cree).
    "tests/nr/test_registre_cles_hors_sandbox_nr.py",
    # Sessions du portail en EdDSA, verifiees par la cle ENREGISTREE de WEBHUB.
    "tests/nr/test_portail_eddsa_nr.py",
    "tests/nr/test_fermeture_replis_reserves_2b6_nr.py",
    "tests/nr/test_lecteurs_directs_reserves_2b6_nr.py",
    "tests/nr/test_renouvellement_jeton_court_nr.py",
    "tests/nr/test_jeton_injecte_par_le_lanceur_nr.py",
    "tests/nr/test_jeton_lanceur_auxiliaire_nr.py",
    "tests/nr/test_lanceur_runas_environnement_nr.py",
    "tests/nr/test_ctl_sans_boucle_par_le_hub_nr.py",
    "tests/nr/test_pas_de_cle_derivee_du_maitre_nr.py",
    "tests/nr/test_jeton_projete_nr.py",
    "tests/nr/test_task_executor_jeton_par_appel_nr.py",
    "tests/nr/test_fichier_cle_veracrypt_reserve_nr.py",
    "tests/nr/test_capsule_cognitive_nr.py",
    "tests/nr/test_vc_rekey_nr.py",
    "tests/nr/test_superviseur_bilan_coffre_nr.py",
    "tests/nr/test_coffre_rotation_nr.py",
    "tests/nr/test_mcp_json_sync_portees_claude_nr.py",
    "tests/nr/test_vc_entete_hors_veracrypt_nr.py",
    "tests/nr/test_vc_rekey_scripte_nr.py",
    "tests/nr/test_demarrage_monte_v_par_system_nr.py",
    "tests/nr/test_semeur_relit_la_valeur_nr.py",
    "tests/nr/test_provision_source_retiree_nr.py",
    "tests/nr/test_mcp_json_sync_clients_http_nr.py",
    "tests/nr/test_oauth_par_passerelle_nr.py",
    "tests/nr/test_oauth_authorize_journalise_refus_nr.py",
    "tests/nr/test_pair_mcp_nr.py",
    "tests/nr/test_pair_liste_blanche_huggingchat_nr.py",
    "tests/nr/test_pair_quarantaine_nr.py",
    "tests/nr/test_lanceur_profil_pair_nr.py",
    "tests/nr/test_pair_mcp_hote_public_nr.py",
    "tests/nr/test_pair_quarantaine_geste_owner_nr.py",
    "tests/nr/test_note_apres_frontmatter_nr.py",
    "tests/nr/test_wiki_align_commandes_nr.py",
    "tests/nr/test_empreinte_stable_interpreteur_nr.py",
    "tests/nr/test_docstring_masquee_nr.py",
    "tests/nr/test_changelog_nr.py",
    "tests/nr/test_pair_tache_dit_sa_route_nr.py",
    "tests/nr/test_tokens_coherence_nr.py",
    "tests/nr/test_pair_repondre_texte_nr.py",
    "tests/nr/test_demander_ordre_nr.py",
    "tests/nr/test_oauth_renouvellement_survit_nr.py",
    "tests/nr/test_pair_reponses_meme_pair_nr.py",
    "tests/nr/test_pair_accuses_nr.py",
    # Phase 7 niveau C : le guichet respecte la quarantaine du rotateur, et
    # REVOQUE n'est pas ABSENT. Declare dans le commit SUIVANT le sien -- un
    # test non declare ne tourne nulle part, lecon re-payee le 2026-09-21.
    "tests/nr/test_le_guichet_respecte_la_quarantaine_nr.py",
    # V9 phase 3 : la revocation MORD sur la chaine REELLE -- le vrai mark()
    # ecrit un vrai ledger (isole en tmp_path) et get_secret refuse. Il a
    # revele un SECOND cache (_health_cache, 60 s) : la fenetre vaut 360 s,
    # pas 300.
    "tests/nr/test_revocation_secret_chaine_reelle_nr.py",
    # V9 phase 4 : identite revoquee = DENY, et SEULE l'identite change.
    # Mesure aussi la limite : la revocation vit en memoire, donc elle ne
    # survit pas a un redemarrage de process.
    "tests/nr/test_revocation_identite_isole_la_cause_nr.py",
    # V9 P0 : une preuve cryptographiquement VALIDE n'est pas une preuve LIEE.
    # Verrouille aussi le volet symetrique de RFC 9449 §7.1 -- un jeton porteur
    # d'un cnf.jkt ne passe plus sans preuve.
    "tests/nr/test_pop_preuve_liee_a_la_bonne_cle_nr.py",
    # V9 P1 : un certificat VALIDE n'est pas le certificat ATTENDU (RFC 8705).
    # Verrouille le volet symetrique -- un jeton lie a un cert ne passe plus
    # sur un canal qui n'en presente aucun.
    "tests/nr/test_cert_binding_adversarial_nr.py",
    # Dette du 2026-09-20 soldee : forge_tpm_agent_keys avait ete cree sans
    # aucun NR, et le cliquet de couverture l'a refuse 24 h plus tard.
    "tests/nr/test_tpm_agent_keys_outil_nr.py",
    # Maillon 1 du V8 : ce que /admin/run_job doit TRANSMETTRE au runner,
    # prouve par comportement (le NR voisin ne verifie que le texte).
    "tests/nr/test_admin_run_job_comportement_nr.py",
    # Etait hors PURE_TESTS parce qu'il etait ROUGE (3 echecs) : la route ne
    # passait pas par le runner gouverne. Le defaut est corrige, donc il entre
    # -- c'est ainsi qu'un cliquet se solde, en reparant ce qu'il denonce.
    "tests/nr/test_admin_run_job_observable_nr.py",
    # Le lanceur de campagne est ORPHELIN : son organe a ete supprime sur
    # decision owner (fab6fcca5) et lui est reste. Le NR ne celebre pas ce
    # defaut -- il empeche son echec de devenir SILENCIEUX, ce qui ferait
    # rendre « ok » a un job qui meurt a l'import sans rien produire.
    "tests/nr/test_veille_campagne_run_nr.py",
    # Decision owner 2026-09-21 option B : le rythme n'appelle plus
    # NokidoAutoCompact, dans AUCUN des deux runtimes. Ces trois NR etaient
    # ROUGES parce que le defaut existait ; il est corrige, donc ils entrent.
    "tests/nr/test_autocompact_hors_du_rythme_nr.py",
    "tests/nr/test_amorce_namespace_daemons_nr.py",
    "tests/nr/test_circadien_chemin_reel_nr.py",
    # Ce fichier existait depuis longtemps HORS de PURE_TESTS : il ne tournait
    # donc en CI nulle part, et son `test_breakglass` etait rouge sans que
    # personne le voie. Un test non declare ne protege aucune surface.
    "tests/test_secret_guard_nr.py",
    # 2026-09-15 : gate de publication (profil egress public + miroir). Hermetiques --
    # ils lisent .git-publish-rules.json du depot et monkeypatchent `_git`/`lire_blobs` ;
    # aucun port, aucun service, aucune base. Attrapes par test_suite_pure_ratchet_nr :
    # ecrits ce jour, ils n'etaient declares nulle part et ne tournaient donc pas en CI.
    "tests/nr/test_egress_profil_public_atteignable_nr.py",
    "tests/nr/test_miroir_public_lit_la_politique_nr.py",
    # 2026-09-15 : chantier pont ChatGPT (14/09) sans NR declares. Hermetiques --
    # base_publique/reglages sur env monkeypatche, et les fonctions pures du
    # lanceur (decider_lancement/environnement/commande) sur dicts en argument ;
    # aucun coffre, port, service ni reseau. Attrapes par les deux cliquets sur la
    # CI de reference de c96778770.
    "tests/nr/test_bridge_base_publique_nr.py",
    "tests/nr/test_bridge_launch_effet_nr.py",
    # 2026-09-15 : l'assemblage du dist applique blocked_paths (son push contourne
    # le gate egress). Hermetique : arbre en tmp, load_manifest monkeypatche, aucun git.
    "tests/nr/test_dist_publish_politique_nr.py",
    "tests/nr/test_dist_generisation_owner_path_nr.py",
    "tests/nr/test_lane_admission_ip007_nr.py",
    "tests/nr/test_ci_debug_tools_nr.py",
    "tests/nr/test_publication_gate_nr.py",
    "tests/nr/test_esoleau_empreintes_nr.py",
    # 2026-09-13 : tout chemin `github` du registre MCP lit le jeton au COFFRE avant
    # l'environnement. Defaut paye DEUX FOIS sur le meme fichier -- `run action=github`
    # corrige le 03/09, `handle_github` oublie jusqu'au 13/09 -- d'ou un NR qui balaie
    # TOUS les chemins construisant une URL de l'API, pas seulement celui du jour.
    # Hermetique : AST sur la source du depot, aucun reseau, aucune base.
    "tests/nr/test_github_jeton_du_coffre_nr.py",
    # 2026-09-13 : la passerelle GitHub read-only. Hermetique -- l'appel sortant est
    # remplace par une sonde, et les NR verifient AUSSI ce qui n'est PAS appele quand
    # la passerelle refuse. Le module est charge par son CHEMIN (tools/ n'est pas dans
    # le sys.path des tests, et un import par nom pourrait resoudre un homonyme).
    "tests/nr/test_github_bridge_nr.py",
    # 2026-09-14 : l'emetteur d'habilitation. Reclame par le cliquet de couverture,
    # qui a fait rougir la CI parce que le module avait ete livre sans aucun test.
    # Hermetique : coffre double, fichier de sortie detourne vers un tmp -- sans quoi
    # un simple `pytest` ecraserait l'habilitation reellement en service.
    "tests/nr/test_bridge_habilitation_nr.py",
    # 2026-09-14 : l'adaptateur MCP (stdio) des cinq operations. Il ne verifie RIEN --
    # toute l'autorite reste dans `traiter()` -- et les NR verifient precisement cette
    # absence : ni signature, ni liste de depots, ni appel sortant chez lui. Le test du
    # chemin reel construit le serveur et compte ses outils : sans lui, l'adaptateur
    # pourrait passer ses tests et ne pas demarrer du tout.
    "tests/nr/test_github_bridge_mcp_nr.py",
    "tests/nr/test_bridge_oauth_nr.py",
    "tests/nr/test_generation_trois_etats_nr.py",
    "tests/nr/test_m2m_bridge_nr.py",
    # 2026-09-03 (soir) : les deux gardes du retrieval. Hermetiques — le premier
    # ne touche aucun disque (verdicts calcules), le second construit sa base
    # SQLite en memoire et monkeypatche l'amont IETF.
    "tests/nr/test_retrieval_sweep_et_rfc_freshness_nr.py",
    "tests/nr/test_savoir_census_et_comptes_nr.py",
    # Les trois outils d'indexation du 2026-09-03 : advisor, trigram, fingerprint.
    # Hermetiques (base SQLite temporaire, aucun disque de prod touche).
    "tests/nr/test_indexation_gardes_nr.py",
    # NPSC (2026-09-04) : le moteur de conformite normative multi-autorite.
    # Hermetique — registre factice en memoire, aucun reseau, aucune base.
    "tests/nr/test_npsc_nr.py",
    "tests/nr/test_npsc_decouverte_nr.py",
    # RFC 7518 3.2 : longueur minimale de la cle HMAC (2026-09-04, ANTIGRAVITY).
    # Inscrit UNE fois : la livraison M2M l'avait ajoute a deux endroits, ce qui
    # aurait fait tourner le fichier deux fois par run.
    "tests/nr/test_jwt_longueur_cle_nr.py",
    # RFC 9309 : le crawl demande la permission et s'identifie (2026-09-04).
    # Hermetique — urlopen remplace dans chaque cas, aucun reseau.
    "tests/nr/test_robots_rfc9309_nr.py",
    # OpenAPI 3.x 4.8.10 : operationId unique (2026-09-04). Monte l'app web.
    "tests/nr/test_openapi_operationid_unique_nr.py",
    # L'audit de conformite tourne SANS agent, et jamais depuis un test.
    "tests/nr/test_npsc_circadien_nr.py",
    # Le cout des requetes est OBSERVE, et le rapport de sante ne balaie plus
    # 24,9 Go toutes les 7 min (2026-09-04). Hermetique : base en memoire.
    "tests/nr/test_db_observatoire_nr.py",
    # La migration de la memoire episodique ne peut pas la perdre : droits
    # eprouves avant de bouger, copie prouvee, source renommee jamais supprimee.
    "tests/nr/test_memory_junction_nr.py",
    # Les fiches entrent dans un palier VECTORISABLE, et le plan de dedup est
    # verifie avant une passe de masse (sinon 24,9 Go lus par document).
    "tests/nr/test_memory_ingest_nr.py",
    "tests/nr/test_memory_ingest_volatil_nr.py",
    "tests/nr/test_memory_moc_nr.py",
    "tests/nr/test_memory_compactor_reingest_nr.py",
    # Hook SessionStart mort 24 h EN SILENCE (2026-09-11) : l'amorce `sys.path` etait
    # posee APRES l'import du namespace qu'elle repare, donc inoperante. Le premier
    # verrouille le lancement PAR CHEMIN ABSOLU (le mode qui a casse, et que le NR
    # d'appui ne pouvait pas voir puisqu'il posait lui-meme l'amorce) ; le second, le
    # desarmement de la compaction decide par l'owner le meme jour.
    "tests/nr/test_point_entree_par_chemin_nr.py",
    "tests/nr/test_entry_points_synchrones_nr.py",
    "tests/nr/test_gate_ci_online_change_de_compte_nr.py",
    "tests/nr/test_memory_compactor_sans_compaction_nr.py",
    # Le meme hook TUE a 8 s a chaque demarrage (2026-09-26, 47/47) : le ledger
    # balayait sa table une fois par fichier memoire, faute d'index sur `fname`.
    "tests/nr/test_memory_ledger_index_fname_nr.py",
    # ENCORE tue a 8 s apres l'index : sync() ouvrait les 975 fiches, 6 s a froid.
    "tests/nr/test_memory_ledger_sync_rapide_nr.py",
    # Le chemin NON RETENU (export d'index) : conserve comme repli, donc teste.
    # Un repli non teste trahit le jour ou on s'en sert.
    "tests/nr/test_memory_index_export_nr.py",
    # Un 403 imputable au MODELE ne doit pas degrader la CLE (2026-09-03).
    "tests/nr/test_rotation_403_modele_nr.py",
    # Ledger de sante des cles : 6 ecrivains concurrents perdaient 100 marques sur
    # 150, et le 23/09 le fichier est devenu illisible (temporaire FIXE partage).
    # Verrou inter-processus (FileLock) + temporaire unique (veilles B_31/B_32).
    "tests/nr/test_key_rotation_ledger_concurrent_nr.py",
    # La campagne qui pose l'observation du routeur sur son canal reel.
    "tests/nr/test_patch_router_observation_nr.py",
    # P1 de fondation : l'etat de deliberation ne detruit plus son antecedent.
    "tests/nr/test_deliberation_non_destructive_nr.py",
    # A2A Tier 1 : securite fail-closed, cycle de vie, carte honnete.
    "tests/nr/test_a2a_tier1_nr.py",
    # ACP bout en bout : conditionnel (SKIP si le service n'ecoute pas), mais
    # exigences PLEINES quand il tourne. C'est ce test qui autorise la carte a
    # publier `acp.session`.
    "tests/nr/test_acp_session_e2e_nr.py",
    # `tests/nr/` en bloc a fait entrer `test_core_nr.py`, qui interroge la vraie
    # base RAG (1,15 M chunks) et depasse le timeout de 30 s — et qui echouerait
    # de toute facon sur GitHub, ou la base n'est pas versionnee. La whitelist se
    # definit par « zero service externe » : elle ne peut pas s'etendre par
    # repertoire sans trahir sa propre regle.
    # Ceux-ci ne lisent que des fichiers du depot.
    "tests/nr/test_tous_modules_nr.py",
    "tests/nr/test_antiregression_outils_nr.py",
    "tests/nr/test_regulation_catalogue_nr.py",
    "tests/nr/test_nr_coverage_ratchet_nr.py",
    "tests/nr/test_qa_checklist_matrix_nr.py",
    "tests/nr/test_m2m_resonde_wiki_align_nr.py",
    "tests/nr/test_self_correction_roundtrip_nr.py",
    "tests/nr/test_mutation_gain_nr.py",
    # Reparations du 2026-08-28. Inscrits ici parce que le cliquet de purete l'a
    # exige, et il avait raison : ces quatre fichiers passaient en local et ne
    # tournaient PAS en CI -- ils ne gardaient donc rien. Zero service externe :
    # AST, lecture de fichiers du depot, urlopen et _feed remplaces, ecritures
    # confinees a tmp_path.
    "tests/nr/test_sonde_cles_nr.py",
    "tests/nr/test_router_slots_nr.py",
    # Arbitrage des piliers (2026-09-01). Inscrit dans le MEME commit que le code
    # qu'il garde : un test NR hors PURE_TESTS ne protege AUCUNE surface. Zero
    # service externe -- politique jetable en tmp_path, urlopen remplace.
    "tests/nr/test_pillar_arbiter_nr.py",
    # Rattrapage lexical incremental (2026-09-01). Zero service externe : base
    # SQLite jetable en tmp_path, open_writer detourne.
    "tests/nr/test_fts_rattrapage_incremental_nr.py",
    # CA cliente mTLS (2026-09-02) — RFC 8705 / PKIX. Garde surtout qu'un certificat
    # client ne porte QUE `clientAuth` : avec `serverAuth` il pourrait authentifier
    # un faux hub. Signature verifiee cryptographiquement, pas seulement l'emetteur
    # declare. Zero service externe : toute la PKI est redirigee en tmp_path.
    "tests/nr/test_mtls_ca_nr.py",
    # Audience du CapabilityToken (2026-09-02) — RFC 8707 / 9068 / MCP 2026-07-28.
    # Garde surtout qu'une ABSENCE d'audience ne vaut pas correspondance, et que le
    # champ est reellement EMIS : une verification sans emetteur ne garde rien.
    # Zero service externe : secret local, aucun TPM, aucun reseau.
    "tests/nr/test_capability_audience_nr.py",
    # Outils du chantier retrieval (2026-09-01) : reponse au cliquet de couverture,
    # qui a fait rougir la CI du checkpoint 35c992a4b. Les trois modules etaient
    # livres sans qu'aucun test ne les nomme. Zero service externe : journal
    # jetable en tmp_path, routeur d'embedding remplace, depot lu seulement.
    "tests/nr/test_outils_chantier_retrieval_nr.py",
    # Conformite M2M (2026-09-01) : le bus publiait 2836 violations sur deux mois
    # et zero conforme, donc un numerateur sans denominateur. Ce test garde le
    # compteur ET son CABLAGE au point de controle -- un compteur non appele
    # compte zero et se lit comme un trafic parfait. Zero service externe :
    # etat redirige en tmp_path.
    "tests/nr/test_m2m_conformance_nr.py",
    # Noeud sinusal (2026-09-03) : le rythme du corps emane d'un organe unique et
    # les autres s'y accordent. Ce test garde surtout que « denerve » rende le
    # rythme PROPRE et non une extremite -- rendre 0.0 ferait d'une absence de
    # commande une bradycardie decidee -- et que la bradycardie maximale reste sous
    # le seuil du superviseur : au-dela, tous les organes perfuses seraient declares
    # figes D'UN COUP. Zero service externe : pouls jetable en tmp_path (jamais le
    # pouls de production, qui pilote des organes vivants), endocrine injecte.
    "tests/nr/test_cycle_cardiaque_nr.py",
    # Qualification d'activite (2026-09-03), meme commit que le code corrige. Garde
    # l'invariant que le module entier defend : une E/S illisible ne vaut PAS une
    # inertie mesuree. Le defaut existait et rendait `False` sur une demi-mesure ;
    # la branche fautive n'avait jamais ete parcourue. Zero service externe : psutil
    # remplace par un process synthetique, aucun pid reel interroge.
    "tests/nr/test_qualification_activite_nr.py",
    # Temps mort canonique (2026-09-03), meme commit que le module. Garde surtout
    # qu'un cycle INCONNU ne durcisse personne : la premiere version rendait le
    # plancher faute de cycle, ce qui aurait fait passer 24 services sur 36 de 600 s
    # a 90 s d'un coup, le hub compris. Zero service externe : registre synthetique
    # passe en argument, aucun fichier lu.
    "tests/nr/test_temps_mort_canonique_nr.py",
    # Gate world-model etendu au RESTART (2026-09-01), meme commit que le code.
    # Le garde vit dans le CORPS (tools/forge_ensure_service.py), pas dans un
    # hook client : il filtre donc pour Claude, Gemini, Codex et agy a la fois.
    # Zero service externe : world-model remplace, admission et sonde
    # d'installation neutralisees, aucun service reel touche.
    "tests/nr/test_ensure_service_restart_gate_nr.py",
    # Vue d'audit du videur (2026-09-02), meme commit que app/forge_videur_audit.py.
    # Le temoin a preserver est `master_token + X-Agent-Name=VIBE -> impersonation=1` :
    # il mesurera l'effet du futur durcissement du token maitre. Hermetique -- la vue
    # ET le journal sont rediriges en tmp_path, aucun DPAPI, aucun secret lu.
    "tests/nr/test_videur_audit_view_nr.py",
    # Handshake mTLS (2026-09-02). HERMETIQUE : le test fabrique sa propre CA en
    # tmp_path et n'ouvre qu'un port EPHEMERE sur le loopback -- il ne lit jamais
    # sandbox/tls/, sinon il passerait au vert sur une machine sans mTLS. Ce sont
    # les trois REFUS qui protegent (sans cert, autre CA, cert sans sa cle).
    "tests/nr/test_mtls_handshake_nr.py",
    # Liaison certificat <-> token (2026-09-02, RFC 8705 §3.1). Hermetique : CA,
    # certificats et tokens fabriques en memoire. Ce qui protege, ce sont les refus :
    # token non lie, token lie a un AUTRE certificat, sub != agent du certificat,
    # mauvaise audience, EKU serveur, certificat expire ou revoque.
    "tests/nr/test_cert_binding_nr.py",
    # Age des runs CI (2026-09-02) : le calcul melangeait heure locale et UTC et
    # annoncait « queued depuis 3605s, rien ne demarre » sur un run cree a l'instant
    # -- une panne INVENTEE, qui envoie relancer un runner sain. Pur calcul de date,
    # aucun appel reseau : le module est importe, jamais joint a GitHub.
    "tests/nr/test_ci_check_age_fuseau_nr.py",
    # Vocabulaire de REVUE M2M (2026-09-02) : REVIEW_OK / _FINDING / _UNKNOWN, pour
    # que plusieurs agents puissent se contredire utilement. Garde principal :
    # UNKNOWN n'est pas SAFE. Verifie aussi que RULES_SHARED.md suit le dictionnaire
    # -- sans reemanation, les agents lisent un vocabulaire perime. Pur JSON + regex.
    "tests/nr/test_m2m_review_vocabulaire_nr.py",
    # Silence d'un provider (2026-09-02) : un tour de debat sortait ok=True avec un
    # texte VIDE, le drapeau venant du TRANSPORT et non du CONTENU. Un routeur qui
    # choisit ses cerveaux sur ce taux prefererait un provider muet a un provider
    # lent. Hermetique : `_one` est double, aucun appel cloud.
    "tests/nr/test_debat_silence_nr.py",
    # Politique de PARTAGE / egress (2026-09-02) : « ai-je le droit de donner CETTE
    # information a CE cerveau ? ». Invariant teste : la collaboration n'efface
    # jamais la sensibilite (CONFIDENTIAL + SWARM reste local). Le cablage REEL est
    # prouve, pas suppose : en mode error, `router_call` n'est jamais atteint.
    # Hermetique : authorize et router_call sont doubles, aucun appel provider.
    "tests/nr/test_share_policy_nr.py",
    # COUVERTURE du preflight de partage (2026-09-02) : la politique garde UN chemin
    # sur six -- `router_call` est atteint par forge_handoff, forge_internal_sampling,
    # forge_router_gateway et le tool MCP llm_router_call, qui ne la consultent pas.
    # Ce test ne corrige rien : il FIGE la liste et echoue si un nouvel appel direct
    # apparait, pour que la couverture ne se degrade pas en silence. Pure lecture AST.
    "tests/nr/test_share_policy_couverture_nr.py",
    # PREUVE PAR EFFET (2026-09-02) : les 5 chemins sont EXECUTES pour de vrai, seul
    # le fournisseur est double -- le contexte traverse donc tout le code qui le
    # transporte. Complementaire de la preuve structurelle (AST) : un `context=`
    # present dans la source pourrait etre ecrase par une couche intermediaire.
    "tests/nr/test_share_policy_effet_nr.py",
    # Inventaire des ROUTES HTTP et de leurs gardes (2026-09-02). 81 routes, 27
    # gardees ; 19 sensibles (ADMIN/MUTANTE) sans garde detectee sont FIGEES ici.
    # Une route sensible nouvelle sans authentification fait rougir la CI au lieu
    # de s'ajouter en silence. Statique et hermetique : aucune sonde reseau.
    "tests/nr/test_route_authz_inventaire_nr.py",
    # GARDE D'EXPOSITION (2026-09-02) : le hub verifiait HUB_HOST, c'est-a-dire
    # l'INTENTION. Ce garde constate l'EFFET (mapping de conteneur, proxy, socket
    # herite exposent sans toucher la variable). Invariant teste : une sonde
    # aveugle rend INCONNU, jamais « sain ». Hermetique : psutil est double.
    "tests/nr/test_bind_guard_nr.py",
    # Chaine des credentials (2026-09-02). Ces huit fichiers existaient,
    # passaient en local et n'etaient executes NULLE PART : absents de cette
    # liste, ils n'ont jamais tourne dans le gate -- mesure faite ce jour,
    # zero ligne d'execution dans deux logs de CI. Des gardes ecrits, verts
    # chez leur auteur, dormants la ou ils comptent : exactement le motif que
    # plusieurs d'entre eux documentent. Aucun ne charge la pile ML.
    "tests/nr/test_authz_shadow_nr.py",
    "tests/nr/test_cycle_de_vie_jetons_nr.py",
    "tests/nr/test_porteur_capability_nr.py",
    "tests/nr/test_hub_client_jeton_a_bail_nr.py",
    "tests/nr/test_dpop_rfc9449_nr.py",
    "tests/nr/test_jeton_lie_au_porteur_nr.py",
    "tests/nr/test_tpm_trois_etats_nr.py",
    "tests/nr/test_drapeau_env_nr.py",
    # Phase C (2026-09-02) : dix fichiers ecrits ce jour-la, orphelins depuis
    # leur naissance. Le cliquet `test_suite_pure_ratchet_nr` les signalait
    # deja -- son verdict etait MASQUE par le crash de la suite, qui rendait
    # tout le gate sans verdict. Chacun a ete execute SEUL avec la commande
    # exacte du gate avant d'entrer ici, comme le socle l'impose : 192 tests,
    # tous verts. (« Passe seul » autorise le rapatriement, il ne le garantit
    # pas -- cf. l'angle mort consigne au socle le 2026-08-20.)
    "tests/nr/test_authz_axes_separes_nr.py",
    "tests/nr/test_authz_capability_mesuree_nr.py",
    "tests/nr/test_delegation_act_as_nr.py",
    "tests/nr/test_identite_organe_nr.py",
    "tests/nr/test_pair_local_nr.py",
    "tests/nr/test_proxy_identite_prouvee_nr.py",
    "tests/nr/test_route_authz_sonde_nr.py",
    "tests/nr/test_supervisor_authz_contrat_nr.py",
    "tests/nr/test_supervisor_sante_applicative_nr.py",
    "tests/nr/test_tool_annotations_nr.py",
    "tests/nr/test_tool_scope_repli_lexical_nr.py",
    "tests/nr/test_scripts_de_patch_nr.py",
    "tests/nr/test_backlog_qualifie_nr.py",
    "tests/nr/test_organ_demand_nr.py",
    "tests/nr/test_protection_coder_nr.py",
    # BREAKGLASS (2026-09-02) : LAFORGE_AUTHORITY_BYPASS rendait `ok` SANS TRACE,
    # decouvert par audit donc trop tard. Il journalise desormais a chaque appel,
    # est REFUSE si le hub ecoute hors loopback, et ne franchit QUE
    # `_check_authority` -- la capability HMAC reste exigee. Doubles poses sur les
    # modules SOURCES : `_check_authority` importe dans sa fonction, et le vrai
    # chemin FIGE sur un verrou de production (dette consignee).
    # tests/nr/test_breakglass_bruyant_nr.py -- RETIRE de la suite PURE le
    # 2026-09-02, apres l'y avoir ajoute le meme jour (commit 57e9b461f).
    #
    # MESURE, deux runs sur deux sha : arrive a ce fichier, son 7e cas importe
    # `forge_agent_authority`, qui tire `bootstrap` -> `forge_cascade_oracle`
    # -> `sentence_transformers` -> torch. L'interpreteur meurt alors en
    # 0xC0000005 (violation d'acces) AVANT que pytest ecrive son JUnit : la
    # suite entiere devient donc SANS VERDICT, pas rouge -- 6913 tests perdus
    # pour un seul fichier. Sur le sha publie, ou ce fichier n'etait pas
    # declare, la suite va au bout et rend son rapport.
    #
    # Ce n'est PAS le test qui est casse : lance seul avec la commande exacte
    # du gate, il passe 9/9 en 9,8 s. Et l'import de `mcp_server_tools` n'est
    # pas fatal en soi -- quatre autres fichiers de cette liste le font et
    # passent, dont trois juste avant lui. Ce qui tue, c'est de charger la pile
    # ML APRES des milliers de tests, avec l'etat natif deja accumule.
    #
    # D'ou le retrait plutot qu'un correctif : une suite qui s'appelle PURE
    # n'est pas l'endroit ou charger torch, et je ne sais pas reparer un
    # conflit de bibliotheques natives en fin de parcours. A executer
    # separement tant que ce fichier tire la pile ML.
    # REGISTRE UNIQUE (2026-09-02) : quatre registres de fournisseurs coexistent,
    # et les deux principaux ont 3 noms communs sur 39 et 33 -- ils sont quasi
    # DISJOINTS (nommage par famille contre nommage par modele). Cinq passes
    # d'arene perdues a interroger le mauvais. Ce garde exige que le mapping reste
    # COMPLET : une entree ajoutee d'un cote sans alias fait rougir la CI.
    "tests/nr/test_provider_alias_nr.py",
    "tests/nr/test_fts_triggers_source_unique_nr.py",
    "tests/nr/test_memory_availability_nr.py",
    "tests/nr/test_nrem_scheduler_nr.py",
    # P0 securite 2026-09-01 : fail-closed du dispatch sandbox. Importe le registre
    # (0,14 s mesure, imports lazy) et n'instancie pas -- zero service externe.
    "tests/nr/test_sandbox_dispatch_failclosed_nr.py",
    "tests/nr/test_tool_gate_armement_failclosed_nr.py",
    # ─────────────────────────────────────────────────────────────────────────
    # SORTIS DU CANDIDAT le 2026-09-13 — COMPOSITION, pas qualite.
    # Chacun de ces NR teste un module dont des modifications ne sont PAS
    # versionnees (chantiers M0.1 / ACP / autres, ouverts ailleurs). En local ils
    # voient le code modifie ; dans un worktree bati depuis le sha, ils voient la
    # version ANTERIEURE. Mesure : certification d49653340, 33 cas en echec pour
    # ce seul motif, alors que 9596 tests passaient.
    # Le critere est la COHERENCE test <-> code teste <-> candidat, JAMAIS la
    # couleur : quatre d'entre eux etaient VERTS et sortent quand meme, sinon on
    # adopterait la regle « une dependance non versionnee est acceptable si le
    # test passe » -- exactement l'inverse de ce que cette certification a montre.
    # Ils reviennent quand leur chantier versionne son module.
    # 2026-09-13, CORRIGE LE SOIR MEME. J'avais reintegre huit NR apres avoir verifie
    # que leurs IMPORTS etaient tous versionnes et qu'ils passaient en local (87 verts).
    # La CI de reference les a rendus ROUGES : 29 echecs, tous dans ces fichiers. Cause
    # MESUREE : ils visent des ATTRIBUTS (PROMOTION_SEUIL, _classer_routes, mode_valide,
    # _identite_prouvee...) presents sur le DISQUE et absents a HEAD -- 252 fichiers du
    # chantier M0.1 ne sont pas commites. Le module s'importe, donc un controle d'imports
    # est AVEUGLE : c'est l'attribut qui manque. Le controle qui tranche est de rejouer
    # sur `git show HEAD:<module>`, jamais sur l'arbre de travail.
    # Les sept sont au socle (`_rouges_sur_arbre_detache_2026_09_13`) et reviendront ici
    # quand M0.1 sera commite : ils sont justes, c'est leur code qui manque.
    # Seul `test_rbac_indisponible_failclosed_nr` passe sur arbre detache -- il RESTE.
    # "tests/nr/test_capability_gate_promotion_nr.py",
    # NR du chantier M0.1 (autorite / surface d'effet), ecrits le 2026-09-12 et
    # jamais inscrits : le cliquet `test_suite_pure_ratchet_nr` les a nommes le
    # 2026-09-13. Un test hors PURE_TESTS ne tourne pas en CI -- il ne protege
    # aucune surface, quelle que soit sa qualite. Mesure avant inscription :
    # 33 tests, 3,43 s, aucun service externe.
    "tests/nr/test_authority_db_hors_sandbox_nr.py",
    "tests/nr/test_authority_split_refuse_bascule_nr.py",
    "tests/nr/test_gardes_sans_passe_droit_nr.py",
    "tests/nr/test_job_watch_cli_et_verif_restart_nr.py",
    "tests/nr/test_purge_journaux_opsec_nr.py",
    "tests/nr/test_trust_domains_acl_mesuree_nr.py",
    "tests/nr/test_acp_toolcallid_canonique_nr.py",
    "tests/nr/test_acp_authenticate_sans_ceremonie_nr.py",
    "tests/nr/test_acp_selftest_sans_adaptateur_nr.py",
    "tests/nr/test_ui_campaign_login_non_juge_nr.py",  #      (forge_ui_campaign)
    # RETIRE du candidat le 2026-09-13 -- et le motif compte plus que le retrait :
    # ce NR importe `forge_effect_surface`, module PRESENT dans tools/ de l'arbre
    # partage mais NON VERSIONNE. Il passe donc en local et rend la certification
    # de reference IMPOSSIBLE : sur un worktree bati depuis le sha, l'import echoue
    # et pytest s'interrompt A LA COLLECTE -- 1 erreur, ZERO test execute, soit un
    # verdict UNKNOWN et non un echec (mesure : 217 s de machine pour ne rien juger).
    # Un test versionne dont le module teste ne l'est pas est increcertifiable.
    # Il revient ici le jour ou son chantier (surface d'effet) versionne son module.
    # HORS SUITE, et c'est MESURE, pas un oubli : ce test importe
    # tools/forge_effect_surface.py, qui n'est pas suivi par git. La CI de reference
    # tourne sur un worktree DETACHE ou l'untracked est ABSENT -- l'activer ici le
    # ferait passer en local et mourir sur le worktree. Inscrit dans
    # tests/nr/_socle_suite_pure.json (`_exclusion_2026_09_13`), a solder en
    # versionnant le module avec le chantier M0.1.
    # "tests/nr/test_effect_surface_protected_derive_nr.py",
    "tests/nr/test_trust_domains_m01_nr.py",
    # "tests/nr/test_ps_sandbox_mode_inconnu_failclosed_nr.py",  # (forge_ps_sandbox)
    "tests/nr/test_ps_clm_exige_attestation_dev_nr.py",
    "tests/nr/test_rbac_indisponible_failclosed_nr.py",  #    (forge_mcp_rbac) VERT
    # "tests/nr/test_corrigibilite_failclosed_nr.py",  #        (forge_corrigibility)
    # "tests/nr/test_critical_files_suit_l_autorite_nr.py",  #  (5 modules d'autorite)
    # TESTS DE COMPORTEMENT (skill forge-tdd), pas des NR : ils empruntent le
    # CHEMIN REEL (`ToolRegistry.dispatch`, coroutine de 481 lignes) au lieu
    # d'asserter sur le texte source. Les deux familles sont necessaires — un NR
    # vert sur du texte ne dit rien du comportement, un comportement vert ne
    # verrouille pas l'invariant contre une reecriture. N'executent RIEN :
    # outil inexistant, ou `code` vide qui court-circuite avant tout lancement.
    # "tests/test_dispatch_garde_indisponible.py",           (forge_mcp_rbac) VERT
    # "tests/test_plafond_capacite_ps_side_doors.py",        (forge_mcp_rbac) VERT
    "tests/test_bareme_ring_is_active.py",
    # "tests/test_outil_natif_non_declare.py",               (forge_mcp_rbac)
    # "tests/test_preuve_du_verdict_m01.py",                 (forge_effect_surface) VERT
    "tests/test_ps_clm_plancher_de_ring.py",
    "tests/test_delegation_porte_l_autorite.py",
    # "tests/test_antispoof_survit_a_l_elevation.py",        (forge_videur)
    "tests/test_ensure_service_plancher_ring.py",
    # "tests/nr/test_plancher_antispoof_est_terminal_nr.py",  # (forge_videur)
    "tests/nr/test_autorite_absente_ne_privilegie_pas_nr.py",
    "tests/nr/test_bacs_privilegies_ring_gates_nr.py",
    "tests/nr/test_sentinelle_de_blocage_nr.py",
    # "tests/nr/test_completude_declaration_outils_nr.py",  #   (forge_mcp_rbac)
    # Contrat du tool run (2026-09-01) : `network` declare, `sandbox` ne reintroduit
    # jamais online/trusted. Lit le catalogue declare, zero service externe.
    "tests/nr/test_run_contrat_network_nr.py",
    # Routeur en SHADOW (2026-09-01) : prouve par identite d'objet qu'il ne peut pas
    # modifier le ranking. Zero service externe, aucun import du moteur.
    "tests/nr/test_retrieval_router_shadow_nr.py",
    "tests/nr/test_bascule_routeur_soudee_nr.py",
    "tests/nr/test_journal_shadow_observable_nr.py",
    "tests/nr/test_router_impact_nr.py",
    "tests/nr/test_veille_u1_boucle_nr.py",
    "tests/nr/test_veille_depouillement_nr.py",
    # Moisson : corps des pages de doc (73,2 % de menus mesures le 24/09) et
    # exclusion des sources de l'owner (veilles lot_C_09 / lot_C_05).
    "tests/nr/test_moisson_page_corps_et_sources_propres_nr.py",
    # CVE : forge_cve_rag_ingest GELE (flux NVD 1.1 -> 403, mesure 27/09) ; refus dit avant
    # reseau et base, successeur nomme (forge_cve_nvd_download, API 2.0), __main__ compris.
    "tests/nr/test_cve_ingest_nvd11_gele_nr.py",
    # Joint capability-graph : actions_prouvees croise crosswalk (preuve d'usage) x ALLOWED_METHODS
    # (planifiable) ; DECLARE != INVOCABLE, prouve-hors-whitelist nomme, pre/effet UNKNOWN jamais fabrique.
    "tests/nr/test_capability_graph_joint_nr.py",
    # Vascularisation joint->GOAP : annotation_preference marque au planificateur les methodes
    # EPROUVEES par l'usage en trajectoire (succes effectifs) ; advisory, jamais restrictif.
    "tests/nr/test_goap_preuve_annote_nr.py",
    # Preuve != parole : un OK_DONE/task_result n'est accepte qu'apres resolution+verification de son
    # pointer_ref (verdict_livrable federe arbitrer) ; sans artefact resolu, on s'abstient (cas GEMINI 27/09).
    "tests/nr/test_effet_verifie_avant_ok_done_nr.py",
    # Contrat d'etape de la facade harness : douze colonnes, UNKNOWN dit et jamais fabrique ; liste
    # BLANCHE (ACHIEVED = ALLOW+EFFECT_OBSERVED+preuve accept+effet attendu) ; completed GOAP = ACCEPTED.
    "tests/nr/test_harness_contract_nr.py",
    # Vascularisation GOAP->MCP fail-closed : un intent sans outil MCP homonyme (14/23 mesures) rend
    # "Outil inconnu" -> ERREUR, jamais `completed` ; chemin reel handle_execute + handle_plan.
    "tests/nr/test_goap_outil_inconnu_failclosed_nr.py",
    # Avertissement d'invariant : un test cite par le commit PROUVE mais disparu du depot n'est jamais
    # propose a rejouer ; il est DIT dans tests_absents (cas test_forge_veille_campagne_nr, 27/09).
    "tests/nr/test_capacites_touchees_tests_absents_nr.py",
    # SWE-bench HORS de RAG/ (decision owner 27/09) : un resolveur unique, chaque runner le prend par
    # son point d'entree ; aucun site ne reconstruit "RAG" / "swebench".
    "tests/nr/test_swebench_hors_rag_nr.py",
    # Chantier LoRA retrieval (27/09) : triplets tires du journal des succes -- INFIRME jamais positif,
    # split temporel sans fuite vers le train, ecarts COMPTES ; le mode traces reste le defaut.
    "tests/nr/test_jepa_dataset_oplog_nr.py",
    # Runner CI endormi par la rafale RAM EN PLEIN JOB (27/09, deux runs cancelled) : neverSleep
    # verifie par la cle TOML, sa lecture par le chargeur Deno et la condition de la rafale.
    "tests/nr/test_runner_ci_pas_endormi_nr.py",
    # Noeud edge deploye sur le LAN (27/09, VM DNS) : OTA fermee sans jeton, corps bornes (413),
    # codec importable hors paquet -- par le point d'entree --serve et la disposition deux fichiers.
    "tests/nr/test_edge_node_durci_nr.py",
    # Flotte edge (27/09) : pick_best_edge / contract_net ne choisissent qu'un noeud PROUVE servir le
    # chat (liste blanche) ; heartbeat TIRE des noeuds passifs, un noeud muet vieillit sans mourir.
    "tests/nr/test_edge_fleet_liste_blanche_nr.py",
    # Hub « instable » (27/09) : 1 257 s de boucle figee -- profileur par tool et journal d'intentions
    # ecrivaient embeddings.db DEPUIS la boucle (verrou 5-10 s). Ecrivain differe + schema pose une fois.
    "tests/nr/test_hub_boucle_jamais_figee_par_ecriture_nr.py",
    # Detenteur du verrou RAG a 22 h (27/09) : l'audit NREM1 purgeait rag_fts par
    # `DELETE ... WHERE chunk_id=?` (UNINDEXED = SCAN complet), 17 fois ; purge par MATCH.
    "tests/nr/test_audit_regulation_fts_sans_scan_nr.py",
    # Cliquet DEPOT (27/09) : aucune purge rag_fts par colonne UNINDEXED (chunk_id/source/id)
    # nulle part -- 11 sites trouves, le motif revenait apres chaque correction locale.
    "tests/nr/test_fts_jamais_purge_par_colonne_unindexed_nr.py",
    # Homeostat (28/09) : attribution SOI/NON_SOI/NOYAU de la pression (registre superviseur),
    # refus de sommeil du superviseur NOMME au lieu d'un `['noop']` muet.
    "tests/nr/test_homeostat_soi_non_soi_nr.py",
    # Garde action=python (28/09) : sous-processus a parite avec `run shell` sous le compte
    # bac a sable (decide cote hub), os.system n'est plus une porte ouverte, zones figees.
    "tests/nr/test_garde_python_parite_shell_nr.py",
    # Delegation (28/09) : sans jeton superviseur, un processus DECLARE son besoin de RAM au hub
    # (POST /api/resource/request, identite d'organe, ring <= 3 pour evincer, 403/429 RFC).
    "tests/nr/test_delegation_ressources_hub_nr.py",
    # Registre des dispatchers = coeur DEFENSIF : tout register_dispatcher non garde vise une methode du
    # coeur ; les handlers offensifs (ring>=3) ne se cablent que sous garde ALLOWED_METHODS (charge redteam).
    "tests/nr/test_dispatchers_coeur_defensif_nr.py",
    # Surface MCP presentee au client : la capacite deportee (lab borne) n'est PAS dans le
    # catalogue list_tools par defaut ; le lab explicitement active la re-expose (gel, pas suppression).
    "tests/nr/test_mcp_surface_lab_deportee_gatee_nr.py",
    # Taxonomies/routage du cœur : plus de domaine 'exploit' (silo), catégorie renommee
    # security_audit (configurator), sous-arbre pentest gate (skilltree) ; détection défensive gardée.
    "tests/nr/test_taxonomie_sans_routage_offensif_nr.py",
    # Gabarits de prompt `.format()` : la classe du digest muet du 22/07 (veille lot_B_09).
    "tests/nr/test_gabarits_prompt_format_nr.py",
    # Hub MCP : version negociee (plus d'echo aveugle), consignes serveur courtes,
    # decisions de chemin sur scope["path"] (CVE-2026-48710) — veilles B_15/B_20/B_33.
    "tests/nr/test_mcp_protocole_nr.py",
    "tests/nr/test_mcp_elicitation_nr.py",
    # 09/12 (option 1 owner) : remplace les NR des migrations du 26/09 (test_patch_hub_elicitation_nr,
    # test_patch_hub_ordres_bureau_nr), devenus inapplicables depuis ad3608cbd ; garantie comportementale + preuve negative.
    "tests/nr/test_cablage_hub_accord_owner_et_ordres_nr.py",
    "tests/nr/test_hook_instructions_loaded_nr.py",
    "tests/nr/test_ci_rouges_couverts_nr.py",
    "tests/nr/test_ordres_bureau_nr.py",
    "tests/nr/test_tray_calque_sur_le_panneau_nr.py",
    "tests/nr/test_hub_sse_jsonrpc_conforme_nr.py",
    "tests/nr/test_restart_garde_le_hub_nr.py",
    "tests/nr/test_stop_epargne_les_jobs_detaches_nr.py",
    # Ollama : cloud coupe a la source (le pare-feu le classe LOCAL, sans DLP) — veille B_23.
    "tests/nr/test_ollama_cloud_coupe_nr.py",
    # Applicateur de propositions : barriere avant armement (reward hacking, veille C_12).
    "tests/nr/test_applicateur_ne_touche_pas_aux_gardes_nr.py",
    # Memoire episodique : copie RAG des tours masquee par la DLP, fail-closed (veille B_05).
    "tests/nr/test_conversation_log_dlp_rag_nr.py",
    # CVE-2026-48710 : aucune decision sur le url.path de la requete (contournement d'auth MESURE
    # sous Starlette 0.52.1 sur le webhub et le graph explorer, 24/09).
    "tests/nr/test_decisions_de_chemin_sur_scope_nr.py",
    # Veille des CLI : la doc de CLAUDE CODE (code.claude.com) est surveillee, pas
    # seulement celle de l'API — elle n'avait plus tourne depuis le 20/08 (24/09).
    "tests/nr/test_veille_cli_couvre_claude_code_nr.py",
    # [HOOK:INBOX] : un signal ne se repete pas tant qu'il n'a pas change (524 lignes
    # du meme bloc dans un seul transcript, mesure du 24/09).
    "tests/nr/test_inbox_hook_sans_repetition_nr.py",
    # Strates [memoire:*] du hook de debut de tour : meme regle (58 blocs identiques, 24/09).
    "tests/nr/test_memoire_hook_sans_repetition_nr.py",
    # Ingestion llms.txt : une validation par page, le verrou RAG n'est plus tenu
    # sur tout un site (24/09, avant d'ingerer 208 + 638 pages).
    "tests/nr/test_ingest_llms_txt_valide_par_page_nr.py",
    # Delegation AGY : plus d'approbation totale par defaut (veille lot_B_12, 24/09).
    "tests/nr/test_agy_delegation_sans_approbation_totale_nr.py",
    # Authentification P0 (AUTH-2) : le hook post-commit porte SON jeton (24/09).
    "tests/nr/test_post_commit_jeton_propre_nr.py",
    # Scorecard : un echec n'est plus note OPTIMAL 1.0 (veille lot_B_33 ; patch du module
    # juge pose par l'owner le 24/09, registre branche dessus).
    "tests/nr/test_scorecard_echec_pas_optimal_nr.py",
    # Reglage (c) : le jeton du hub fourni a la connexion (headersHelper), jamais le
    # maitre en repli, jamais reecrit en clair par la synchro (24/09).
    "tests/nr/test_mcp_headers_helper_nr.py",
    # AUTH-1/2/4 : le lanceur du bureau ne parle au hub ni sans jeton ni sous un nom
    # d'emprunt (set_mode partait anonyme, 24/09).
    "tests/nr/test_lanceur_appels_hub_authentifies_nr.py",
    # #9 / AUTH-6 : revue anonyme, auto-revue, executant inconnu -> REFUS (24/09).
    "tests/nr/test_revue_fail_closed_nr.py",
    # Preuve DPoP adossee au TPM : signature seulement pour le porteur du credential
    # propre ; preuve runtime TPM reel 6/6 le 24/09.
    "tests/nr/test_dpop_tpm_autorisation_nr.py",
    # Routes admin : preuve TPM d'un organe (observation -> applique par geste owner).
    "tests/nr/test_admin_preuve_tpm_nr.py",
    # Mutations d'interface : session UI du portail + origine locale, ou jeton admin (AUTH-3/6).
    "tests/nr/test_garde_ui_mutation_nr.py",
    # Cloture des routes d'organes : identite prouvee, porteur sans maitre, publiques sans effet.
    "tests/nr/test_routes_organes_authentifiees_nr.py",
    # 2026-09-20 : RETIRE avec `forge_veille_github_direct`, supprime sur decision
    # owner (« aucune plus value si il ne prend que les titres »). Ce NR gardait un
    # contrat de DOCTRINE et non d'implementation -- « un echec reseau est ILLISIBLE,
    # jamais ABSENT », « le cas MIXTE ne prouve pas l'absence » -- et ce contrat
    # reste A RE-GARDER sur `forge_veille_clone_ingest`, dont le registre porte deja
    # les etats ABSENT / READY / STALE. Ce n'est pas une dette effacee : c'est une
    # dette DITE, qui attend son nouveau sujet.
    "tests/nr/test_AF1_declaration_vs_comportement_nr.py",
    "tests/nr/test_AB4_garde_injection_mord_nr.py",
    "tests/nr/test_AH1_recidive_par_motif_nr.py",
    "tests/nr/test_V1_confiance_etat_nomme_nr.py",
    "tests/nr/test_B4_dense_et_lexical_concurrents_nr.py",
    "tests/nr/test_AK3_baseline_lexicale_chiffrable_nr.py",
    "tests/nr/test_AH4_adaptation_mesuree_nr.py",
    "tests/nr/test_V3_phases_du_cycle_declarees_nr.py",
    # Ecrit plus tot dans cette meme session et JAMAIS inscrit — c'est le cliquet
    # de suite pure qui l'a trouve, en CI de reference, apres les huit livraisons.
    # Deuxieme fois dans la journee que mon propre NR n'est pas inscrit : ecrire
    # le test ne suffit pas, il faut l'INSCRIRE. Garde deja present cote fichier
    # (`pytest.importorskip("hypothesis")`) : un env sans la dependance SKIPPE
    # proprement au lieu d'echouer a la collecte.
    "tests/nr/test_proprietes_generatives_nr.py",
    # Les deux gardes de la PREUVE PAR BLOC, poses le 2026-09-14 apres que ce
    # fichier-la, juste au-dessus, a emporte le rapport JUnit des 9560 autres tests
    # (run 34784517659). Le premier eprouve la classification en cinq etats, le
    # second le mecanisme lui-meme sur de vrais processus -- ils ne se remplacent
    # pas : une classification juste sur un mecanisme absent ne protege rien.
    "tests/nr/test_ci_preuve_par_bloc_nr.py",
    "tests/nr/test_ci_bloc_isole_chemin_reel_nr.py",
    # Le decoupage de la suite pure en blocs (14/11) : un bloc tue n'emporte plus la
    # preuve des autres, et le JUnit unique est reconstitue par fusion. Attention : ce
    # NR lance deux vrais sous-processus pytest (dont un tue a 2 s) -- il est lent.
    "tests/nr/test_suite_pure_par_blocs_nr.py",
    # 09/12 lot CI-3 : cliquet d'hermetisme des tests (AST pur, aucun etat vivant lu hors tests/).
    "tests/nr/test_hermetisme_tests_cliquet_nr.py",
    # Ce qui n'est pas dans le commit et entre pourtant dans le verdict : deux
    # runs du sha 714f2694a ont rendu 2 echecs puis 0, pour un `MEMORY.md`
    # reecrit entre les deux. L'empreinte rend la divergence lisible en une diff.
    "tests/nr/test_ci_empreinte_contexte_nr.py",
    # Le garde refuse TOUJOURS un sous-processus -- ces NR le prouvent d'abord,
    # et verifient ensuite que le refus nomme les chemins gouvernes. Un refus qui
    # ne dit pas par ou passer se lit « le systeme ne peut pas » : paye le 14/09.
    "tests/nr/test_workspace_guard_message_nr.py",
    # Le resume ne se contredit plus : un gate NON JUGE ne s'affiche pas vert, et
    # la ligne finale compte les suppleants au lieu de les affirmer. Paye le 14/09
    # sur ma propre certification -- « tous supplees » trois lignes sous « aucun
    # supplement declare ».
    "tests/nr/test_ci_resume_dit_vrai_nr.py",
    # L'arbre est VIVANT pendant le run : l'empreinte des fichiers a fermer est
    # figee au depart et relue avant le `git add`. Sans ce temoin, « on ne commit
    # que ce qui a ete mesure » ne tenait que tant que personne n'ecrivait.
    "tests/nr/test_ci_arbre_fige_pendant_le_run_nr.py",
    # Integrer le distant avant de publier : `git merge` echoue sous le compte
    # sandbox (lecture seule sur l'arbre), le privilege passe par un script revu.
    "tests/nr/test_sync_branche_nr.py",
    "tests/nr/test_sweep_terme_a_tiret_nr.py",
    "tests/nr/test_budget_contexte_nr.py",
    "tests/nr/test_skill_catalogue_canonique_nr.py",
    "tests/nr/test_skill_retrieval_nr.py",
    "tests/nr/test_skill_capability_graph_nr.py",
    "tests/nr/test_skill_execution_nr.py",
    "tests/nr/test_skill_execution_reel_nr.py",
    "tests/nr/test_skill_delegation_retour_nr.py",
    "tests/nr/test_F1_liveness_readiness_nr.py",
    "tests/nr/test_L1_filtrage_sortie_outil_nr.py",
    "tests/nr/test_L4_repli_dlp_sans_local_nr.py",
    "tests/nr/test_router_call_pare_feu_nr.py",
    "tests/nr/test_crawl_sans_troncature_amont_nr.py",
    "tests/nr/test_ingestion_sans_troncature_muette_nr.py",
    "tests/nr/test_intent_multi_verbe_nr.py",
    "tests/nr/test_router_observation_deux_chemins_nr.py",
    # Journal d'usage du RAG HORS base (LoRA retrieval, 2026-10-02) : triplets, rotation, appel
    # unique et garde dans le registre ; le chemin reel saute sans torch, en le disant.
    "tests/nr/test_journal_usage_rag_nr.py",
    "tests/nr/test_job_watch_bilan_gradue_nr.py",
    "tests/nr/test_rag_lexical_exclut_inactifs_nr.py",
    "tests/nr/test_post_commit_sans_scan_nr.py",
    "tests/nr/test_module_cards_sans_scan_nr.py",
    "tests/nr/test_health_audit_rag_sans_scan_nr.py",
    "tests/nr/test_backfill_sans_relecture_nr.py",
    "tests/nr/test_sweep_total_jamais_inconnu_nr.py",
    "tests/nr/test_triage_classifieur_reel_nr.py",
    "tests/nr/test_veille_pages_nr.py",
    "tests/nr/test_job_watch_portes_nr.py",
    "tests/nr/test_ci_gate_borne_duree_nr.py",
    "tests/nr/test_login_css_pourcent_nr.py",
    # Pool OpenRouter gratuit (2026-09-01). Zero service externe : catalogue
    # factice, `urlopen` remplace, slot global restaure apres chaque test.
    "tests/nr/test_openrouter_pool_free_nr.py",
    # Purge offensive + tri de la veille (2026-09-01). Zero service externe :
    # le premier opere sur du texte Python en memoire, le second sur une base
    # SQLite en :memory:. Inscrits ici parce que le cliquet de couverture l'a
    # exige (2 modules neufs sans test) et il avait raison.
    "tests/nr/test_purge_redteam_runtime_nr.py",
    "tests/nr/test_veille_triage_nr.py",
    "tests/nr/test_gardes_du_jour_nr.py",
    "tests/nr/test_generation_et_agy_bin_nr.py",
    "tests/nr/test_consolidation_capacites_nr.py",
    # Contrat intention/objectif + nerf afferent (2026-08-25). Inscrit ici parce que
    # le cliquet de purete l'a exige, et il avait raison : un test hors de cette liste
    # ne tourne PAS en CI, donc il ne protege aucune surface. Zero service externe —
    # il lit `services.toml`, evalue des objectifs en memoire, et n'ECRIT nulle part.
    "tests/nr/test_audit_intention_effet_nr.py",
    "tests/nr/test_observabilite_nr.py",
    "tests/nr/test_symbiose_nr.py",
    # Lot d'archeologie/audit du 18/08 : construit ses propres depots git dans
    # tmp_path, ne sonde que des ports fermes. Zero service externe.
    "tests/nr/test_archeologie_outils_nr.py",
    # Lot du 20/08. INSCRITS ICI SINON ILS NE GARDENT RIEN : ecrits le matin, ils
    # n'ont pas tourne une seule fois en CI de la journee -- la suite pure cite
    # ses fichiers UN A UN, et un test hors liste protege exactement zero surface
    # (meme piege que `forge_mutation_ratchet.SURFACES`, deja paye le 18/08).
    # Les trois respectent la regle « zero service externe » : entrees construites
    # en memoire ou dans tmp_path, aucun port ouvert, aucune base du depot lue.
    "tests/nr/test_lot_20260820_outils_nr.py",
    "tests/nr/test_memory_compactor_datation_nr.py",
    "tests/nr/test_capability_audit_nr.py",   # 8/11 : gestes 1 et 4 audit Z.ai (c_env_docker compose reel + dockerfiles, c_env_examples sample.env sans cles en clair)
    "tests/nr/test_readme_pip_nr.py",
    "tests/nr/test_readme_conformite_nr.py",   # owner 1/11 : README conformes en tous points (bloquant)
    "tests/nr/test_miroirs_propagation_pypi_nr.py",   # 1/11 : propagation PyPI, sonde SSH SF, jeton HF
    "tests/nr/test_takehome_variantes_nr.py",         # owner 2/11 : banc hors corpus lot 2 (variantes mutees)
    "tests/nr/test_acceptance_luks_junit_nr.py",      # owner 2/11 : motif LUKS lisible + rapport JUnit de l'acceptation
    "tests/nr/test_keeper_vidage_cache_wsl_nr.py",    # owner 2/11 : levier 1, vidage du cache de la VM Docker
    "tests/nr/test_veille_par_urls_nr.py",            # owner 2/11 : veille sur URL connues par le workflow officiel
    "tests/nr/test_crawl_attend_crawl4ai_nr.py",      # owner 2/11 : l'etape crawl attend crawl4ai (plus de vide aveugle)
    "tests/nr/test_soif_collecteur_manques_nr.py",    # owner 2/11 : la soif se nourrit des manques (bancs, dettes NR)
    "tests/nr/test_refine_ancres_discriminantes_nr.py",  # 2/11 : veto d'ancrage sur les seules ancres du lot
    "tests/nr/test_hot_ingest_garde_injection_nr.py",    # owner 2/11 : depots analyses (injection), ring externe
    "tests/nr/test_ingest_depot_tiers_filtre_nr.py",     # owner 5/11 : depot de tiers filtre avant le RAG
    "tests/nr/test_rappel_sans_contenu_tiers_nr.py",     # owner 5/11 : garde commun, rappel en liste blanche, marquage de la recherche
    "tests/nr/test_voies_ingestion_gardees_nr.py",       # owner 5/11 : toute voie d'ecriture vers le RAG est classee
    "tests/nr/test_sujets_prives_publication_nr.py",     # owner 4/11 : sujets prives bloques sur toutes les sorties publiques
    "tests/nr/test_sujets_publication_seule_nr.py",      # owner 24/11 : sujets_prives = publication seule, exposition explicite
    # 5/11 : 78 NR orphelins depuis le 31/10, chacun vert seul et sans reseau (alerte algedonique : CI rouge depuis 88190d11f).
    "tests/nr/test_admission_critere_disque_nr.py",
    "tests/nr/test_agy_relais_session_nr.py",
    "tests/nr/test_alertes_owner_nr.py",
    "tests/nr/test_alerte_se_clot_au_retablissement_nr.py",   # owner 23/11 §A : alertes 996/997 closes au retablissement
    "tests/nr/test_autoregulation_effecteur_substrat_nr.py",
    "tests/nr/test_cause_echec_et_faux_vert_nr.py",
    "tests/nr/test_crawl_ponctuel_sans_docker_nr.py",
    "tests/nr/test_debit_disque_emetteur_nr.py",
    "tests/nr/test_deep_explore_contrat_nr.py",
    "tests/nr/test_delegation_prevol_lmstudio_nr.py",
    "tests/nr/test_demarrage_une_ligne_nr.py",
    "tests/nr/test_docker_coupure_sans_intention_nr.py",
    "tests/nr/test_docker_relache_retentee_apres_tiers_nr.py",
    "tests/nr/test_fils_hub_nr.py",
    "tests/nr/test_fils_hub_lectures_nr.py",
    "tests/nr/test_gardien_maj_ollama_nr.py",
    "tests/nr/test_generateurs_clients_sans_jeton_nr.py",
    "tests/nr/test_githooks_sans_fenetre_nr.py",
    "tests/nr/test_gpu_pct_sans_powershell_nr.py",
    "tests/nr/test_hamilton_auxiliaire_trace_nr.py",
    "tests/nr/test_hamilton_delestage_auxiliaire_detresse_nr.py",
    "tests/nr/test_held_out_sel_du_coffre_nr.py",
    "tests/nr/test_hook_integrity_args_nr.py",
    "tests/nr/test_hub_io_par_requete_nr.py",
    "tests/nr/test_hub_io_probe_nr.py",
    "tests/nr/test_inbox_demarrage_sans_presence_nr.py",
    "tests/nr/test_inbox_sans_parcours_nr.py",
    "tests/nr/test_inbox_tick_maj_cli_nr.py",
    "tests/nr/test_intention_par_etape_nr.py",
    "tests/nr/test_journaux_dates_bilan_100_nr.py",
    "tests/nr/test_job_watch_resultat_nr.py",
    "tests/nr/test_contexte_volume_par_demande_nr.py",
    "tests/nr/test_budget_volume_par_demande_nr.py",
    "tests/nr/test_keeper_carcasse_sans_intention_nr.py",
    "tests/nr/test_keeper_journal_pas_a_l_import_nr.py",
    "tests/nr/test_lmstudio_arret_verite_nr.py",
    "tests/nr/test_lmstudio_ttl_nr.py",
    "tests/nr/test_mcp_json_sync_auditeur_nr.py",
    "tests/nr/test_oauth_identite_prouvee_nr.py",
    "tests/nr/test_oauth_p1_redirection_https_ressources_nr.py",
    "tests/nr/test_pair_outils_annotes_nr.py",
    "tests/nr/test_patcher_generateur_fort_nr.py",
    "tests/nr/test_physiologie_tour2_nr.py",
    "tests/nr/test_presence_sans_agent_anonyme_nr.py",
    "tests/nr/test_rag_bm25_sans_vecteur_nr.py",
    "tests/nr/test_refractaire_substrat_partage_nr.py",
    "tests/nr/test_regulation_disque_jobs_nr.py",
    "tests/nr/test_rejet_held_out_statut_nr.py",
    "tests/nr/test_routage_capacite_auto_nr.py",
    "tests/nr/test_rsi_ecrit_au_repos_nr.py",
    "tests/nr/test_rsi_interpreteur_existe_nr.py",
    "tests/nr/test_rsi_localisation_par_imports_nr.py",
    "tests/nr/test_rsi_rejeu_illisible_nr.py",
    "tests/nr/test_sante_politique_et_sorties_de_run_nr.py",
    "tests/nr/test_soif_garde_metabolique_nr.py",
    "tests/nr/test_soif_lacune_interne_enquete_code_nr.py",
    "tests/nr/test_soif_physiologie_nr.py",
    "tests/nr/test_statusline_causes_echec_nr.py",
    "tests/nr/test_statusline_delegations_oauth_nr.py",
    "tests/nr/test_swarm_debate_panel_sonde_nr.py",
    "tests/nr/test_symbiose_scout_reparee_nr.py",
    "tests/nr/test_tasks_index_status_nr.py",
    "tests/nr/test_token_monitor_cout_inconnu_nr.py",
    "tests/nr/test_veille_en_file_admissible_nr.py",
    "tests/nr/test_vitals_gpu_npu_nr.py",
    "tests/nr/test_chaine_non_demarree_ne_retient_pas_docker_nr.py",    # 2/11 : satiete RAM x relache Docker
    "tests/nr/test_searxng_disjoncteur_referme_sur_preuve_nr.py",    # 2/11 : veilles du jour sans SearXNG (CB)
    "tests/nr/test_chaine_soldee_relache_docker_nr.py",    # 2/11 : reclamations Docker orphelines (29/10)
    "tests/nr/test_hot_ingest_ocr_repli_nr.py",    # 2/11 : PDF image -> OCR -> memes gardes anti-injection
    "tests/nr/test_depot_surveille_ingere_sans_moteur_nr.py",    # 2/11 : depot muet hors TUI
    "tests/nr/test_depot_surveille_reprise_nr.py",    # 2/11 : depot pendant l'arret, memoire isolee des tests
    "tests/nr/test_service_depot_surveille_nr.py",    # 2/11 : NokidoHotFolder (pouls, OCR annonce)
    "tests/nr/test_keeper_release_at_respecte_chaines_nr.py",    # 2/11 : Docker coupe pendant les veilles
    "tests/nr/test_keeper_vidage_ws_qdrant_nr.py",    # 2/11 : levier working set Qdrant (6,34 -> 0 Go)
    "tests/nr/test_mcp_json_sync_illisible_nr.py",    # 2/11 : PermissionError = ILLISIBLE, jamais « en ordre »
    "tests/nr/test_passerelle_mcp_plafond_memoire_nr.py",  # 2/11 : --memory par serveur MCP (defaut Docker 2 Go)
    "tests/nr/test_hooks_claude_jeton_coffre_seul_nr.py",  # 2/11 : coffre d'abord, jamais le jeton du voisin ni .env
    "tests/nr/test_passerelle_hub_oauth_nr.py",       # 2/11 : E1 OAuth, passerelle du hub (RFC 8707, cloisonnement)
    "tests/nr/test_docker_broker_mcp_limite_nr.py",   # 2/11 : broker docker mcp limite (catalogue nokido, profil laforge)
    "tests/nr/test_oauth_metadonnees_hub_nr.py",      # 2/11 : E2 OAuth, metadonnees RFC 9728/8414 du hub
    "tests/nr/test_signature_hub_es256_nr.py",        # 2/11 : E9 jetons JWS ES256 (TPM ou coffre), alg strict
    "tests/nr/test_oauth_e3_validateurs_nr.py",       # 3/11 : E3 inscription/autorisation/PKCE (RFC 7591/8252/6749/7636/8707)
    "tests/nr/test_oauth_e3_autorite_nr.py",          # 3/11 : E3 autorite clients (code unique, rotation, RFC 7009/9207)
    "tests/nr/test_oauth_identite_deux_surfaces_nr.py",  # 21/11 : S1 meme identite, deux surfaces (signal, pas auth)
    "tests/nr/test_oauth_e3_http_nr.py",             # 3/11 : E3 routes OAuth (interrupteur, consentement, no-store)
    "tests/nr/test_oauth_routes_montees_dans_le_hub_nr.py",  # 3/11 : montage avant l'attrape-tout /.well-known
    "tests/nr/test_ordre_consentement_oauth_nr.py",   # 3/11 : E4 consentement decide par le tray seul
    "tests/nr/test_tray_consentement_oauth_nr.py",    # 3/11 : E4 fenetre du tray, decision renvoyee au hub
    "tests/nr/test_oauth_e5_jeton_sur_mcp_nr.py",     # 3/11 : E5 jeton RFC 9068 sur /mcp, ring plafonne registre
    "tests/nr/test_oauth_e5_defi_401_nr.py",          # 3/11 : E5 defi WWW-Authenticate RFC 9728 du 401 /mcp
    "tests/nr/test_oauth_dpop_jeton_lie_nr.py",       # 21/11 : S2 DPoP RFC 9449 (rebase alpha : S1+S3 conserves)
    "tests/nr/test_tpm_magasin_machine_explicite_nr.py",  # 3/11 : magasin TPM machine par appel (sign_as fige)
    "tests/nr/test_ring_client_oauth_au_registre_nr.py",  # 3/11 : ring OAuth choisi au tray, inscrit au registre
    "tests/nr/test_oauth_revoquer_client_nr.py",  # 3/11 : revocation d'un client OAuth (familles + registre)
    "tests/nr/test_oauth_famille_duree_absolue_nr.py",  # 21/11 : famille de renouvellement a duree absolue (RFC 9700 §4.14.2)
    "tests/nr/test_oauth_s1_chemin_reel_nr.py",        # 21/11 : S1 sur le chemin reel (initialize + lot JSON) + audit /oauth/authorize WARNING
    "tests/nr/test_oauth_identite_par_surface_nr.py",  # 21/11 : identite OAuth par surface (App vs IDE), pre-inscrits HTTPS et surface_attendue
    "tests/nr/test_pack_cache_paresseux_nr.py",   # owner 1/11 : le pack reprend ses vecteurs, embedder si neuf
    "tests/nr/test_release_sdist_propagation_nr.py",   # 1/11 : preuve sdist attend la propagation TestPyPI
    "tests/nr/test_pack_sans_traductions_nr.py",   # 1/11 : docs/i18n hors du Knowledge Pack (rag_direct)
    "tests/nr/test_ui_couleurs_en_dur_nr.py",   # 1/11 : cliquet couleurs en dur du web_hub (plan UI)
    "tests/nr/test_doctor_vivant_nr.py",
    # Ingestion de doc (01/10) : version courante seule a la re-ingestion, agregats
    # `llms-full.txt` ecartes, entree lexicale gardee pour un chunk inchange. Base
    # sqlite EN MEMOIRE aux triggers de prod, reseau simule : aucun service.
    "tests/nr/test_ingest_llms_txt_version_courante_nr.py",
    # Cliquet golden `laforge-insert-or-ignore-rag-chunks` (01/10) : sources en memoire.
    "tests/nr/test_golden_insert_or_ignore_rag_nr.py",
    # Re-ingestion d'un depot (01/10) : le lexical garde les chunks inchanges, chemin
    # reel `ingest_file` sur un dump gitingest, sqlite en memoire aux triggers de prod.
    "tests/nr/test_reingestion_garde_le_lexical_nr.py",
    # Cliquet golden : un fichier ou un dossier NON LU n'est pas un recul (01/10).
    "tests/nr/test_golden_socle_non_lu_nr.py",
    # Superviseur (01/10) : ctl restart attend l'arret effectif et mesure l'etat
    # ATTEINT (superviseur et horloge simules) ; journaux de service hors du pool
    # bloquant (garde textuel sur supervisor.ts). Aucun service, aucun reseau.
    "tests/nr/test_ctl_restart_attend_l_arret_nr.py",
    "tests/nr/test_superviseur_journaux_synchrones_nr.py",
    # Journal sans pipe (01/10) : un vrai process Python lance par tools/forge_logboot.py,
    # journal dans tmp_path ; aucun service, aucun reseau.
    "tests/nr/test_logboot_journal_sans_pipe_nr.py",
    # 2026-10-01 : comm_watch et presence importaient `propose_fact`, ABSENT du blackboard
    # (aucun fait publie) ; le NR traverse _alert / _emit_arrival jusqu'a l'ecriture, base
    # dans tmp_path, evenements et journal d'intentions neutralises.
    "tests/nr/test_blackboard_fait_synchrone_nr.py",
    # 2026-10-01 : la porte d'admission dormait 1 s (cpu_percent(interval=1)) sur la boucle
    # du hub -- 77 % des gels sur 7 jours ; elle lit le CPU du sampler. psutil piege.
    "tests/nr/test_admission_sans_gel_de_boucle_nr.py",
    # 2026-10-01 : EcrivainDiffere perdait une ecriture au premier verrou SQLite.
    "tests/nr/test_ecrivain_differe_reprend_le_verrou_nr.py",
    # 2026-10-01 : gels de boucle mesures par la sentinelle (handle_query, list_providers,
    # _all_tools, ancetres authz) + mesure de saturation du pool to_thread.
    "tests/nr/test_boucle_hub_hors_gels_mesures_nr.py",
    # 2026-10-01 : cliquet des imports internes vers un nom ABSENT (61 mesures, 53 sous un try
    # muet) ; socle tests/nr/imports_morts_socle.json, ne peut que descendre.
    "tests/nr/test_imports_internes_morts_nr.py",
    # 2026-10-01 : ingesteur llms.txt -- GET paralleles, ecrivain unique ordonne (x4,3 mesure).
    "tests/nr/test_ingest_llms_txt_parallele_nr.py",
    # 2026-10-01 (decision owner) : un SECRET de Nokido.env se lit au coffre, jamais dans le
    # fichier ; cliquet des boucles qui recopient un .env dans os.environ.
    "tests/nr/test_secrets_noms_env_valeurs_coffre_nr.py",
    # 2026-10-01 (decision owner) : purge M2M = seulement le TRAITE (liste du postal), base M2M,
    # mode rapport tant que l'owner ne l'arme pas.
    "tests/nr/test_purge_m2m_seulement_traites_nr.py",
    # 2026-10-01 (decision owner) : couche reseau de la securite MCP restauree et corrigee
    # (SSRF precis, loopback structure, sentinelles, bearer au coffre) ; ne crie pas a faux.
    "tests/nr/test_securite_reseau_restauree_nr.py",
    # 2026-10-01 (decision owner) : API reecrites -- pont llama.cpp, keeper au tableau noir,
    # replis forge_ollama, rapport distill honnete.
    "tests/nr/test_api_reecrites_nr.py",
    # 2026-10-01 : forge_env_to_vault --alias (nom generique du .env, valeur au coffre sous
    # son vrai nom ; garde = empreinte exacte).
    "tests/nr/test_env_alias_coffre_nr.py",
    # 2026-10-01 : la rafale RAM du superviseur endormait 43 services d'un coup (regulation
    # comprise) et ne reveillait que sous 72 % -- delestage PAR COUT, reveil par cout estime,
    # quatre regulateurs exemptes. Hermetique : lit supervisor.ts / platform.ts / services.toml.
    "tests/nr/test_delestage_ram_par_cout_nr.py",
    # 2026-10-01 : soif -- lexical classe (0/30 de recouvrement avec les meilleurs sur 9 questions
    # reelles), panne RAG != lacune, un seul instrument juge, escalade sur TRANSITION seulement.
    "tests/nr/test_soif_douleur_transition_nr.py",
    # 2026-10-01 : le merge gate jugeait un candidat avec SES PROPRES tests (cwd=worktree) ; zone de
    # l'evaluateur = regle unique (mutable, merge gate, boucle gardee), self-patcher desarme (push).
    "tests/nr/test_juge_zone_evaluateur_nr.py",
    # 2026-10-01 : l'embedding Modal recevait le texte BRUT du tier chaud (memoire, code) --
    # masquage par redact_tool_output (journal=False en lot), refus sans masqueur.
    "tests/nr/test_modal_envoi_masque_nr.py",
    # 2026-10-01 : porte UNIQUE de l'evolution autonome (verrou humain, frein evolution.halt,
    # armement LAFORGE_EVOLUTION_ARMED) sur soumission, fusion appliquee et boucle gardee.
    "tests/nr/test_porte_evolution_nr.py",
    # 2026-10-01 : quarantaine des pairs entretenue automatiquement au post-commit (cloture par
    # preuve de commit, expiration des orphelins), sans jamais livrer un texte externe.
    "tests/nr/test_pair_quarantaine_entretien_nr.py",
    # 2026-10-01 : premiere CAPACITE mesuree de la fitness -- retrieval dense sur l'examen held-out
    # SCELLE (tests/baselines/retrieval_heldout_v1.json), cle examen + corpus, bruit A/A.
    "tests/nr/test_capacite_retrieval_scellee_nr.py",
    # 2026-10-01 : veille des pairs cloud (forge_job_watch_cli --pair) -- un rendu de claude.ai
    # reveille la boucle du client, metadonnees seules, jamais le texte externe.
    "tests/nr/test_veille_pairs_nr.py",
    # 2026-10-01 : AGY delegue travaille dans SON worktree (fin des invites de sortie de bac a
    # sable chez l'owner) et le resultat porte l'effet git observe, pas seulement SUCCESS.
    "tests/nr/test_agy_worktree_et_effet_nr.py",
    # 2026-10-01 : decodeur de vecteurs TOLERANT au JSON (~20 % des vecteurs en base), regle
    # unique (le doublon de forge_semantic_pressure delegue), jamais un vecteur faux.
    "tests/nr/test_decode_blob_tolerant_nr.py",
    # Routage (21/08). La regle d'abstention de l'etage SNN est testee via la
    # fonction pure decide_from_rates : aucun service, aucun reseau, et les
    # tests qui exigent torch se marquent skip si torch manque -- la CI reste
    # verte sur un runner sans torch au lieu de tomber.
    "tests/nr/test_routing_snn_nr.py",
    # Cliquet du registre d'organes (21/08) : confronte forge_organ_agents au code
    # dans les DEUX sens, et fige le cortisol comme modulateur (jamais veto).
    # Seuls des mocks : get_snapshot et forge_endocrine.read sont monkeypatches,
    # aucune ressource reelle n'est lue.
    "tests/nr/test_organ_registre_nr.py",
    # Endocrinien (21/08) : sommation multi-source ET « release ecrit ou read lit ».
    # Redirige forge_endocrine.DB vers tmp_path ; ne lit aucune base du depot.
    "tests/nr/test_endocrine_multisource_nr.py",
    # Timeout sémantique du RAGManager (21/08) : prouve que le fallback keyword
    # prend le relais SANS réattendre le thread lent. Mocks purs, aucun service.
    "tests/nr/test_rag_timeout_reel_nr.py",
    # Le cliquet qui surveille CETTE liste. S'il n'y figurait pas, il se
    # signalerait lui-meme comme orphelin -- et surtout il ne tournerait pas.
    "tests/nr/test_suite_pure_ratchet_nr.py",
    # RAPATRIEMENT 2026-08-20 : 27 fichiers, 250 tests, sortis de la dette gelee.
    # Methode, en deux temps parce que le premier ne suffit pas :
    #   1. tri STATIQUE (`forge_suite_pure_triage`) -> 39 candidats sans marqueur
    #      d'impurete (reseau, socket, port, vraie base RAG, subprocess, docker).
    #   2. execution de chacun SEUL -> 27 verts, 12 rouges. Lances ENSEMBLE, ces
    #      39 rendaient « 45 failed, 31 errors » : la presomption statique se
    #      serait donc traduite en CI rouge. Un fichier n'entre ici que s'il a
    #      PASSE seul, pas s'il en a l'air.
    "tests/nr/test_agentic_roles_nr.py",
    "tests/nr/test_arbitrage_pression_nr.py",
    "tests/nr/test_archaeology_conversations_nr.py",
    "tests/nr/test_archaeology_enrich_nr.py",
    "tests/nr/test_archaeology_nr.py",
    "tests/nr/test_await_async_nr.py",
    "tests/nr/test_bisect_nr.py",
    "tests/nr/test_capability_lineage_nr.py",
    "tests/nr/test_capability_freshness_nr.py",
    "tests/nr/test_capability_ratchet_nr.py",
    "tests/nr/test_composition_gate_nr.py",
    "tests/nr/test_constituent_archaeology_nr.py",
    "tests/nr/test_dup_detector_nr.py",
    "tests/nr/test_git_egress_protection_branche_nr.py",
    "tests/nr/test_repo_settings_audit_nr.py",
    "tests/nr/test_workflow_refs_nr.py",
    "tests/nr/test_hybrid_cortex_nr.py",
    "tests/nr/test_global_incomplet_nr.py",
    "tests/nr/test_golden_rules_apoptose_nr.py",
    "tests/nr/test_hub_envfile.py",
    "tests/nr/test_intention_non_consommee_nr.py",
    "tests/nr/test_manifest_cards_nr.py",
    "tests/nr/test_patch_crawl_offload_nr.py",
    "tests/nr/test_physiology_nr.py",
    "tests/nr/test_reachability_ledger_nr.py",
    "tests/nr/test_regulation_learner_nr.py",
    "tests/nr/test_regulation_proposer_nr.py",
    "tests/nr/test_release_lock_provenance_nr.py",
    "tests/nr/test_scalene_cmd_interpreteur_nr.py",
    "tests/nr/test_secret_migration_nr.py",
    # `test_ui_manifest_nr` est SORTI le 2026-08-20 : il compare l'etat du
    # manifest a la LIVENESS REELLE des services -- « live » sur une machine ou
    # ils tournent, « degraded » sur un runner nu. Il viole donc « zero service
    # externe », et ma validation locale ne pouvait pas le voir : mes services
    # etaient up. Seul un environnement NU tranche ce cas.
    # Couverture des deux outils de triage, exigee par le cliquet de couverture
    # -- qui a mordu sur eux des leur premier run. Le garde a eu raison.
    "tests/nr/test_suite_pure_triage_nr.py",
    "tests/nr/test_isolation_flow_nr.py",
    "tests/nr/test_generation_oplog_nr.py",
    # Retro-jointure des canaux evenementiels (2026-08-23). Pur par construction :
    # les chemins de la boite noire et de la base sont injectes, donc aucun service,
    # aucun reseau, aucune base reelle. Il protege la regle qui compte pour une
    # jointure — un voisin hors tolerance ne remplit RIEN, et absent n'est pas zero.
    "tests/nr/test_vitals_retro_join_nr.py",
    # Canaux evenementiels de la serie vitals (2026-08-23). Purs : fichiers
    # temporaires seuls. Ils gardent la regle du module — trois etats, jamais deux
    # — et la garde ANTI-FUITE du cycle de vie (seul le domaine `gate` est publie,
    # les actions reactives a la RAM contiendraient l'etiquette a predire).
    "tests/nr/test_vitals_channels_evenementiels_nr.py",
    # Contrat de provenance des traces (2026-08-23). Il grave le piege qui a produit
    # un faux negatif le jour meme : deux sources ISO NAIVES, l'une en UTC l'autre en
    # LOCAL, indistinguables a la lecture, 7200 s d'ecart. Une sonde avait conclu
    # « aucun signal » sur des traits decales de deux heures.
    "tests/nr/test_trace_spine_provenance_nr.py",
    # LOT HUB WEB, 116 tests recuperes le 2026-08-20. Ils echouaient tous en 401
    # non par defaut du code, mais parce qu'ils posaient un admin token dans
    # `os.environ` quand `AuthConfig.from_env()` interroge desormais le coffre :
    # ils se mesuraient contre le VRAI secret de la machine. `tests/nr/
    # conftest.py` rebranche le coffre sur l'environnement pour ces fichiers
    # seulement -- 46 echecs tombes a 9.
    "tests/nr/test_hub_auth.py",
    "tests/nr/test_hub_config.py",
    "tests/nr/test_hub_jti_persistence.py",
    "tests/nr/test_hub_jti_revoke.py",
    "tests/nr/test_hub_jwt_rotation.py",
    "tests/nr/test_hub_login_ui.py",
    # Ancien golden fige devenu FOSSILE (dossier `data_nr/` disparu, fixture
    # absente, .pyc d'un ancien depot). Reecrit sur des invariants CALCULES de
    # l'ordre des rings : reflexivite, transitivite, antisymetrie, sens de la
    # relation. Re-generer un golden aurait fige un etat non observe.
    "tests/nr/test_integrity_golden.py",
    # LOT DU 2026-08-20 SOIR : quatre fichiers instruits un par un, pas ecartes.
    # Aucun n'etait « cassé » -- chacun visait une realite qui avait bouge :
    #   - coverage_boost   : app/LaForge.py renomme, forge_core_agents supprime
    #                        en avril et eclate en trois modules. Il a aussi
    #                        revele un VRAI NameError de production.
    #   - mutation_ratchet : une surface peut nommer PLUSIEURS suites.
    #   - hub_launcher / m : le module `recon` a disparu du registre, et le
    #                        module `hub` porte api_managed=False par conception.
    "tests/nr/test_coverage_boost_nr.py",
    "tests/nr/test_mutation_ratchet_nr.py",
    "tests/nr/test_hub_launcher.py",
    "tests/nr/test_hub_m.py",
    # Dernier de la dette instruite : il exigeait `LocalMutationManager.py` a la
    # racine. Ce fichier a ete BALAYE le 2026-03-26, retrouve par le census
    # Phase 7 et remis en service sous `app/forge_self_mutation.py`. Le test
    # reclamait donc le retour d'un NOM ; la capacite, elle, n'avait pas bouge.
    "tests/nr/test_evolutionary_nr.py",
    # LOT BOUCLE D'ÉVOLUTION (2026-08-22). Zéro service externe : extraction de
    # code objet, monkeypatch, stub sys.modules, tmp_path, ou lecture de fichiers
    # du dépôt (services.toml). Inscrits ici SINON ILS NE GARDENT RIEN (même piège
    # que le lot du 20/08). Le module forge_successor_repr est ancré à predict_impact.
    "tests/test_autonomous_loops_ram_gate.py",
    "tests/test_evolution_cable.py",
    "tests/test_self_patcher_thymus.py",
    "tests/test_forge_successor_repr.py",
    "tests/test_predict_impact_sr.py",
    "tests/nr/test_successor_repr_nr.py",
    # Adapter securite (2026-08-22) : borne offensif/defensif, fail-closed par defaut.
    "tests/nr/test_security_lab_adapter_nr.py",
    # SDR encoder (2026-08-22) : intention neuro tendue, ancree a successor_repr.
    "tests/nr/test_sdr_encoder_nr.py",
    # Gate mode CTF du cerveau (2026-08-22) : DEPLACE le 2026-09-04 vers le depot
    # redteam (decision owner, applique par Antigravity) -- sa densite lexicale
    # declenchait le classifieur cyber cote client. Le garde n'est PAS supprime : il
    # vit et s'execute dans cet autre depot. Il est retire d'ICI parce qu'un test
    # declare et absent du disque faisait crier la CI a chaque run (« 1 test DECLARE
    # mais ABSENT »), et un garde qui crie a faux finit par etre ignore. Ne pas le
    # re-inscrire sans l'avoir rapatrie.
    #
    # Un motif de prefixe en LIKE neutralise l'index de la cle (2026-09-04) : SQLite
    # ne peut pas le reecrire en bornes, faute de sensibilite a la casse, et balaie
    # la table entiere malgre un index present. Mesure a l'origine du garde : 24,9 Go
    # lus a chaque ancrage de lecon, d'ou un timeout qui tuait cette suite SANS
    # verdict. `GLOB` est indexable ; le joker en tete reste hors sujet (remede FTS).
    "tests/nr/test_like_prefixe_indexable_nr.py",
    # Instrument de mesure de la CI elle-meme (profil sequentiel / comparaison
    # xdist). Ses deux gardes d'effet : le mode parallele ne passe jamais
    # `--capture=no` (xdist exige la capture, l'oubli se lirait « xdist casse la
    # suite »), et un rapport JUnit absent rend None et non « 0 echec ».
    "tests/nr/test_ci_profil_nr.py",
    # Liveness des organes (2026-09-04) : trois etats jamais deux, et jamais de
    # verdict sur une provenance inconnue. Fige la distinction entre un organe
    # ETEINT PAR DECISION (`disabled = true`) et un organe en PANNE — la moitie
    # des silences mesures ce jour-la etaient voulus.
    "tests/nr/test_liveness_registre_organes_nr.py",
    # Aucun module ne lance un executable depuis une racine temporaire (2026-09-04).
    # Un tel chemin echappe a git, a la CI, au git-gate et au gate de secrets EN MEME
    # TEMPS. Deux fois paye : copie de 6 semaines le 30/07, puis de 77 jours le 04/09
    # dans un autre module. Detection par AST pour ne pas accuser un commentaire.
    "tests/nr/test_aucun_executable_hors_depot_nr.py",
    # L'outil d'audit lui-meme : un audit qui se trompe de classement fait supprimer
    # ce qui sert ou rassure sur ce qui nuit. Fige la couverture multi-volumes, la
    # distinction ABSENT/ILLISIBLE/DIVERGENTE, et la mise en cache de l'index.
    "tests/nr/test_audit_copies_hors_depot_nr.py",
    # Niveaux de preuve d'un service (2026-09-04) : un socket TCP ouvert ne demarre
    # rien. Formalise la semantique deja ecrite dans forge_capability_contracts le
    # 18/08 (TRANSPORT / APPLICATIF / CAPACITE, un 401 comptant comme VIVANT), que
    # quatre sondes violaient faute de la connaitre. Deux formes de conformite :
    # monter au niveau applicatif, ou declarer honnetement le niveau atteint.
    "tests/nr/test_niveaux_de_preuve_service_nr.py",
    # Pas 1 de l'arbre d'evolution : le garde de mutation precede le juge.
    "tests/nr/test_lats_garde_mutation_nr.py",
    # Cycle complet : garde + bac + juge + selection, sur un vrai depot git
    # construit dans tmp_path. Aucun service externe, aucun reseau -- git et
    # pytest sont locaux, comme pour le lot d'archeologie deja whiteliste.
    "tests/nr/test_lats_cycle_complet_nr.py",
    # Table de verite du verdict CI : quatre etats sur cinq interdisent de
    # conclure. Aucun appel reseau -- les reponses GitHub sont fabriquees.
    "tests/nr/test_ci_verdict_nr.py",
    # Swarm a preuves concurrentes (2026-08-20) : un provider qui tombe ne
    # casse plus la tache, un provider qui repond ne devient plus la verite.
    "tests/nr/test_swarm_evidence_nr.py",
    "tests/nr/test_swarm_router_modes_nr.py",
    # Un argument inconnu de governed_edit doit refuser, pas etre absorbe.
    "tests/nr/test_governed_edit_args_nr.py",
    # Forme intacte, politique inversee : le cas que MutationGuard ne voit pas.
    "tests/nr/test_semantic_invariant_nr.py",
    # Gate « zero tuile orpheline » (doctrine GUI live-only, owner 2026-08-21) :
    # bijection SERVICES <-> catalogue live, etats bornes, cibles reelles, anti-demo.
    "tests/nr/test_tuile_orpheline_nr.py",
    # Effets des modules du 21/08 (cliquet couverture) : couche HTTP bench
    # factorisee + signature d'identite process (phase 1).
    "tests/nr/test_bench_http_nr.py",
    "tests/nr/test_process_identity_nr.py",
    # Sonde tuiles (phase 3 live-only) : healthcheck HTTP -> degraded mesure.
    "tests/nr/test_probe_service_nr.py",
    # Infra navigateur/UI-oracle restauree (separation offensif/defensif 2026-08-22,
    # ex-tools/ctf) : effets purs, zero lancement de navigateur, zero service.
    "tests/nr/test_playwright_browser_nr.py",
    # `test_redteam_link_nr.py` a ete RETIRE le 2026-08-25 : ni le test, ni
    # `forge_redteam_link.py`, ni aucun fichier portant « redteam » ne subsiste dans
    # le depot depuis la separation du lab du 22/08. Il restait declare ici, donc
    # filtre en silence a chaque run -- aucune couverture perdue par ce retrait,
    # elle avait deja disparu trois jours plus tot sans que rien ne le dise.
    # Chargement des tokens PyPI au coffre (2026-08-22) : parse pypirc + set_secret
    # mocke. Effets purs, aucun vrai coffre, aucun reseau.
    "tests/nr/test_load_pypi_creds_nr.py",
    # Gardes du watchdog de daemons (2026-08-25) : etat declare, cooldown persiste,
    # post-condition sur la FRAICHEUR du heartbeat, budget puis quarantaine. Plus le
    # capteur d'interpreteur a trois etats. Popen remplace, etat en tmp_path : aucun
    # process lance, le sandbox vivant n'est pas touche.
    "tests/nr/test_watchdog_gardes_nr.py",
    # Post-condition circadienne (2026-08-25) : une phase n'est soldee que si ses
    # actions ont abouti, et JAMAIS depuis un dry-run. Doublures d'actions et d'etat :
    # aucun service redemarre, circadian_state.json jamais touche.
    "tests/nr/test_circadian_postcondition_nr.py",
    # 2026-09-20 : l'index des symptomes ne doit pas indexer son propre
    # vocabulaire. Ses 4 jetons les plus frequents etaient lui-meme et son
    # garde (826 occurrences), ce qui faisait de toute session editant le garde
    # un faux voisin de toutes les autres -- 4 refus a tort le meme jour.
    # Le NR du chemin REEL du circadien (test_circadien_chemin_reel_nr) n'est
    # deliberement PAS declare ici : il reste ROUGE sur `NokidoAutoCompact`,
    # reference morte assumee dont la correction serait une decision de charge.
    "tests/nr/test_symptom_index_auto_reference_nr.py",
    # 2026-09-20 : /admin/* ne reconnaissait que le master, si bien que le jeton
    # PROPRE du superviseur (seme le 02/09) rendait 401 la ou le master rendait
    # 200 -- et `_hubAuthHeaders()` prefere le propre des qu'il existe. Deux des
    # trois lancements NREM1 en sont morts, snapshot memoire perime de 14,25 j.
    # Ce NR garde l'elargissement ET ses bornes : liste blanche NOMMEE (jamais un
    # seuil de ring, qui ouvrirait /admin a CLAUDE et GEMINI), porteur exige,
    # comparaison en temps constant, master toujours accepte, et 401 conforme
    # RFC 7235 section 4.1 REELLEMENT appele.
    "tests/nr/test_admin_jeton_propre_organe_nr.py",
    # 2026-09-20 — CINQ NR ecrits ce soir etaient sur le disque et INVISIBLES aux
    # deux CI. « Un test commite mais NON declare ne tourne nulle part » (lecon du
    # 2026-09-19) : la faute etait deja consignee, et elle a ete recidivee cinq
    # fois dans la meme session. Le verdict ci-dessous vient d'une EXECUTION, pas
    # d'une lecture du fichier -- une sonde textuelle avait classe « vert » un NR
    # rouge parce que sa justification vivait dans le message de commit.
    "tests/nr/test_generation_differee_reinjecte_nr.py",
    "tests/nr/test_generation_promotion_nr.py",
    "tests/nr/test_declare_wanted_declare_son_emission_nr.py",
    "tests/nr/test_backlog_serie_temporelle_nr.py",
    "tests/nr/test_intention_ecriture_verifiee_nr.py",
    "tests/nr/test_deps_on_demand_ont_un_rallumeur_vivant_nr.py",
    "tests/nr/test_keeper_piliers_only_nr.py",
    "tests/nr/test_piliers_constatent_leur_transduction_nr.py",
    "tests/nr/test_drapeau_corrompu_est_reparable_nr.py",
    "tests/nr/test_differenciation_declare_son_couplage_nr.py",
    "tests/nr/test_preflight_ne_repond_pas_avec_du_code_tiers_nr.py",
    "tests/nr/test_preflight_verbose_priorise_le_corps_nr.py",
    "tests/nr/test_inbox_dit_l_age_et_le_sha_nr.py",
    "tests/nr/test_ami_train_dit_sur_quoi_il_s_entraine_nr.py",
    "tests/nr/test_m2m_identite_et_incarnation_nr.py",
    "tests/nr/test_m2m_sceau_integrite_nr.py",
    "tests/nr/test_tile_state_trois_etats_nr.py",
    "tests/nr/test_tpm_cle_par_agent_nr.py",
    "tests/nr/test_registre_identite_unicite_nr.py",
    # Pur : lit `config/agent_identities.json` et appelle des fonctions de
    # resolution, aucun service, aucun reseau. Adversarial et non census — il
    # attaque la RESOLUTION la ou le voisin ci-dessus verifie la STRUCTURE.
    "tests/nr/test_identite_escalade_par_alias_nr.py",
    # Pur : `_HEALTH` substitue vers `tmp_path`, cache vide, aucune valeur de
    # secret lue ni ecrite — le ledger reel n'est jamais touche.
    "tests/nr/test_revocation_ne_s_efface_pas_nr.py",
    # Pur : ne cree, n'ouvre ni ne supprime AUCUNE cle TPM — il lit des
    # signatures de fonctions et des textes. Passe donc identiquement sur une
    # machine sans TPM et sur un compte sans droits.
    "tests/nr/test_tpm_isolation_nest_pas_non_exportabilite_nr.py",
    # Pur : analyse des chaines et des fichiers de `tmp_path`, aucun secret lu.
    # C'est le NR de l'INSTRUMENT — il prouve les deux bords, qu'il mord et
    # qu'il ne crie pas a faux (3 faux positifs reels verrouilles).
    "tests/nr/test_secret_egress_gate_nr.py",
    # Pur : faux depots sous `tmp_path`, attestation substituee, coffre JAMAIS
    # touche. Il eprouve les REFUS de l'outil, pas son import.
    "tests/nr/test_rotation_proof_garde_nr.py",
    # Pur : `_API_KEYS` et `_HEALTH` substitues, credentials SYNTHETIQUES,
    # `Nokido.env` fabrique dans `tmp_path`. Le cache d'un hub en service n'est
    # jamais touche, aucune vraie cle n'est lue. NR de MESURE : il etablit ce
    # que `_API_KEYS` EST, il ne le corrige pas.
    "tests/nr/test_api_keys_provenance_et_revocation_nr.py",
    # Pur : l'artefact sensible est FABRIQUE dans le test, avec des jetons
    # synthetiques. Aucun fichier d'environnement reel n'est lu ni nomme.
    "tests/nr/test_audit_sortie_bornee_nr.py",
    # Pur : la classification des codes NCrypt est une fonction SANS effet ;
    # la sonde ouvre et referme, ne cree jamais. Passe sur une machine sans TPM
    # (elle rend INDETERMINE) — le NR ne juge jamais la MACHINE.
    "tests/nr/test_tpm_etat_cle_trois_etats_nr.py",
    # Pur : lecture seule d'ACL, aucune cle creee ni modifiee. Sur une machine
    # sans la cle il rend ABSENTE/INDETERMINE et reste vert — il teste LA
    # MESURE, jamais un SDDL particulier, qui serait une sonde sur le POSTE.
    "tests/nr/test_tpm_descripteur_lecture_seule_nr.py",
    # Pur : AUCUNE ecriture d'ACL. Tous les cas passent par le dry-run ou par
    # un refus ; la cle reelle n'est jamais modifiee. Il teste les INVARIANTS
    # (droit borne, etat capture, conservation des ACE), jamais un SDDL.
    "tests/nr/test_tpm_acl_gouvernee_nr.py",
    # Pur : n'ecrit rien, ne cree rien. Si la cle n'est pas ouvrable depuis le
    # compte courant, il se declare skip en DISANT pourquoi — il verrouille le
    # cycle LA OU il est possible, il ne juge jamais la MACHINE.
    "tests/nr/test_tpm_cycle_hub_reel_nr.py",
    # Pur : cle HMAC locale au fichier, aucun secret du corps. N'arme aucun
    # enforcement — il verifie que l'echec de signature TPM est DIT, pas qu'il
    # refuse. Sur une machine ou la signature aboutit, le test de journal se
    # declare skip en le disant (c'est le cas nominal).
    "tests/nr/test_tpm_demande_non_obtenue_nr.py",
    # Pur : formes de jetons FABRIQUEES dans le test, aucun porteur reel,
    # aucune decision d'autorisation touchee. Il verrouille surtout un REFUS —
    # qu'un troisieme segment non verifie ne soit jamais compte comme preuve.
    "tests/nr/test_authz_shadow_axe_tpm_nr.py",
    # HORS CI, DELIBEREMENT, et dit ici pour que l'omission ne passe pas pour un
    # oubli : tests/nr/test_admin_run_job_observable_nr.py (3 failed) et
    # tests/nr/test_circadien_chemin_reel_nr.py (1 failed, NokidoAutoCompact) sont
    # des NR ROUGES en attente de leur correctif. Ils entreront avec lui.
    # Accelerateur de vectorisation (2026-08-25) : le niveau de TSH_VECTORIZATION doit
    # ATTEINDRE le seuil que `forge_rag_warmup` applique reellement (0.4). L'ancienne
    # courbe ne le franchissait qu'en dessous de 48 % de corpus vectorise, et n'emettait
    # RIEN entre 80 et 95 %. `release` est double : aucune ecriture endocrinienne.
    "tests/nr/test_endocrine_vectorisation_nr.py",
    # Cellule vivante / organe mort (2026-08-25) : un keeper qui BAT n'atteste pas que
    # son organe repond, et un organe eteint n'est une panne que si un `.wanted` frais
    # le reclame. Effets purs, SANDBOX redirige vers tmp_path.
    "tests/nr/test_keeper_organe_nr.py",
    # Memoire de travail a strates (2026-08-25) : salience INVERSEE des dettes (une
    # obligation s'aggrave avec l'age, contrairement a une observation), et les trois
    # regles que l'organe s'impose — dire ce qu'on n'a pas vu, compter ce qu'on ecarte,
    # porter sa provenance. Registre double : aucun acces au blackboard reel.
    "tests/nr/test_memoire_active_nr.py",
    # Contrat de donnees RAG -> prompt (2026-08-25) : le chemin principal lisait
    # `text` quand le moteur emet `content`, donc le contexte injecte n'avait QUE des
    # en-tetes depuis le 2026-05-29. Moteur double, aucun index charge.
    "tests/nr/test_rag_contrat_proxy_nr.py",
    # Promotion en memoire globale + date d'origine au rappel (2026-08-25) : une
    # reponse LLM non verifiee n'atteint plus le tier vectorisable, et `recall` cesse
    # d'ecraser `archived_at` par la date du rappel. Connexion doublee, base intacte.
    "tests/nr/test_memoire_promotion_nr.py",
    # Validite temporelle et supersession (2026-08-25) : `valid_from` / `valid_to` /
    # `superseded_by` dans le meta JSON aux cotes de `consensus_level`, predicat
    # as-of, et fermeture d'un fait remplace SANS l'effacer. Base en memoire.
    "tests/nr/test_verite_temporelle_nr.py",
    # Emetteurs de la couche epistemique (2026-08-26) : extraction locale a trois
    # etats, reevaluation qui ECRIT claim_reevaluations, supersession sur contradiction
    # reelle (autorite respectee, colonne + meta), porte draft->verified par
    # corroboration independante, filtre as-of sur le chemin vivant, retention
    # core_memory declaree. LLM double, base temporaire, aucun ecrivain reel.
    "tests/nr/test_epistemique_emetteurs_nr.py",
    # Recensement du cablage des interfaces (2026-08-26) : classifieur pur
    # element -> cible -> verdict (CABLE / CABLE_AUTH / MORT / JS_OPAQUE / VISUEL /
    # CONTROLE), invisibilite agent, rapport. Aucun navigateur.
    "tests/nr/test_ui_nervous_census_nr.py",
    # Liens du dashboard (2026-08-26) : le lien d'une tuile suit ce qui est MONTE puis
    # ce qui est DECLARE, jamais sa cle -- deux tuiles rendaient 404. Fonctions pures +
    # lecture du registre du portail, aucun service.
    "tests/nr/test_dashboard_liens_nr.py",
    # Gain collectif (2026-08-26) : ce que le fanout apporte ET ce qu'il retire,
    # mesure sur ses PROPRES baselines (oracle et moyen) sans appel supplementaire,
    # avec le cout enfin conserve. Tentatives construites en memoire, LLM double.
    "tests/nr/test_gain_collectif_nr.py",
    # UI generee par LLM (2026-08-26) : un widget produit par un modele ne sert plus
    # une route qu'il a INVENTEE (cas reel /alerts, 404 en prod). Fonctions pures.
    "tests/nr/test_ui_generee_cibles_nr.py",
    "tests/nr/test_ui_delier_cdn_nr.py",
    "tests/nr/test_search_replace_zero_bloc_nr.py",
    "tests/nr/test_collective_gain_agregat_nr.py",
    "tests/nr/test_docs_souverains_nr.py",
    "tests/nr/test_import_niveau_module_nr.py",
    "tests/nr/test_ci_verdict_junit_nr.py",
    # Cycle swarm 1 (2026-09-07) : le budget d'attente sur verrou doit tenir SOUS le
    # `--timeout=30` de cette suite. Volontairement ROUGE tant que l'interrupteur
    # `forge_db_path.busy_ms()` n'existe pas -- c'est le signal de completion remis a
    # l'executant, pas un oubli.
    "tests/nr/test_socle_attente_bornee_nr.py",
    # Certificateur du cycle collaboratif : le NR fait foi, pas le rapport de l'agent.
    "tests/nr/test_cycle_verdict_nr.py",
    # Premier test du juge canonique du manifesto. 3 cas en xfail(strict) : la
    # correction est un geste owner, forge_separation interdisant a un agent de
    # modifier son propre juge. La dette est donc portee par la CI, et le jour ou
    # elle est reparee les xpass feront echouer la suite -- ce qui est voulu.
    "tests/nr/test_scorecard_axe_non_mesure_nr.py",
    # Le garde de separation transporte le ring prouve au lieu de le recalculer.
    "tests/nr/test_separation_identite_transportee_nr.py",
    # Un palier de duree ne solde pas ce qui tourne, et un succes efface l'echec
    # precedent : « pas de palier de duree si pas fini » (owner 2026-09-07).
    "tests/nr/test_budget_chaine_ne_solde_pas_le_travail_nr.py",
    # SERVING AUDIT : une veille n'est ingeree que si Nokido sait la RETROUVER.
    # Hermetique -- base fabriquee au schema reel, aucun service externe.
    "tests/nr/test_veille_serving_audit_nr.py",
    # 2026-09-08 : inventaire, completude et moisson du patrimoine de veille.
    # Chaque test encode un defaut PAYE le jour meme (fichiers pris pour des
    # depots, pages web hors inventaire, verdict de troncature indefendable).
    "tests/nr/test_veille_inventaire_nr.py",
    "tests/nr/test_veille_completude_nr.py",
    "tests/nr/test_veille_moisson_nr.py",
    "tests/nr/test_route_async_bloquante_nr.py",
    "tests/nr/test_montage_prefixe_nr.py",
    "tests/nr/test_vitals_cache_nr.py",
    "tests/nr/test_ui_repli_donnees_reelles_nr.py",
    "tests/nr/test_sse_deconnexion_nr.py",
    "tests/nr/test_route_affichage_bornee_nr.py",
    "tests/nr/test_ancrage_sans_redite_nr.py",
    "tests/nr/test_tuile_reveil_ondemand_nr.py",
    "tests/nr/test_hub_journal_de_fin_nr.py",
    "tests/nr/test_debate_providers_reels_nr.py",
    "tests/nr/test_ui_pages_rendent_nr.py",
    "tests/nr/test_epistemic_schema_absent_nr.py",
    "tests/nr/test_ps1_parse_gate_nr.py",
    "tests/nr/test_rag_search_route_nr.py",
    "tests/nr/test_forge_hooks_install.py",
    "tests/nr/test_forge_release_gate_nr.py",
    "tests/nr/test_forge_history_secret_audit_nr.py",
    "tests/nr/test_forge_public_mirror_nr.py",
    "tests/nr/test_forge_secret_rotation_check_nr.py",
    "tests/nr/test_orphan_reaper_refractaire_nr.py",
    "tests/nr/test_forge_patch_lane_auto_nr.py",
    "tests/nr/test_forge_tui_textual_nr.py",
    "tests/nr/test_tui_vitrine_nr.py",
    "tests/nr/test_forge_patch_vitals_sse_nr.py",
    "tests/nr/test_forge_outils_dynamiques_nr.py",
    "tests/nr/test_forge_patch_socle_nr.py",
    "tests/nr/test_webhub_journal_de_vie_nr.py",
    "tests/nr/test_pty_widget_local_nr.py",
    # Semantique d'echec de la veille et du gate (2026-08-30). Tous hermetiques :
    # aucun service externe, aucun modele joint, aucun reseau -- les sources, le
    # crawl et la cascade sont remplaces par des faux, et les bases sont des
    # `tmp_path`. Ils sont declares ICI parce qu'un test hors PURE_TESTS ne tourne
    # PAS en CI et ne protege donc aucune surface : ecrits sans cette ligne, ils
    # donnaient l'illusion d'un filet qui n'existait pas.
    "tests/nr/test_wal_checkpoint_nr.py",
    "tests/nr/test_embed_regulation_campagne_nr.py",
    "tests/nr/test_veille_non_mesuree_nr.py",
    "tests/nr/test_veille_verdict_chaine_nr.py",
    "tests/nr/test_veille_digest_auto_nr.py",
    "tests/nr/test_veille_provider_contrat_nr.py",
    "tests/nr/test_vault_mint_agent_token_nr.py",
    "tests/nr/test_digest_prompt_et_pont_local_nr.py",
    "tests/nr/test_digest_matiere_rag_nr.py",
    "tests/nr/test_digest_parseur_json_nr.py",
    "tests/nr/test_digest_affectation_organe_nr.py",
    "tests/nr/test_veille_github_changement_nr.py",
    "tests/nr/test_veille_github_capteur_nr.py",
    "tests/nr/test_veille_rattachement_dumps_nr.py",
    "tests/nr/test_veille_detecteur_multivoies_nr.py",
    "tests/nr/test_heartbeat_amorce_syspath_nr.py",
    "tests/nr/test_docker_bail_usage_nr.py",
    "tests/nr/test_docker_surface_et_coupure_nr.py",
    "tests/nr/test_veille_e2e_check_nr.py",
    "tests/nr/test_log_surface_nr.py",
    "tests/nr/test_regulation_age_heartbeat_nr.py",
    "tests/nr/test_crawl_tier1_nr.py",
    "tests/nr/test_docker_antiboucle_nr.py",
    "tests/nr/test_coder_liveness_composite_nr.py",
    "tests/nr/test_arbitre_entrees_audit_nr.py",
    "tests/nr/test_backlog_innervation_nr.py",
    "tests/nr/test_disque_occupation_nr.py",
    "tests/nr/test_journal_decision_nr.py",
    "tests/nr/test_association_abstention_detresse_nr.py",
    "tests/nr/test_reflexes_recurrents_nr.py",
    "tests/nr/test_switches_db_isolee_nr.py",
    "tests/nr/test_veille_reflist_et_cap_nr.py",
    "tests/nr/test_loop_kill_seuil_nr.py",
    "tests/nr/test_fts_delete_conditionnel_nr.py",
    "tests/nr/test_veille_github_selection_nr.py",
    "tests/nr/test_veille_backfill_un_chunk_nr.py",
    "tests/nr/test_job_runner_garde_et_pdf_cap_nr.py",
    # Dette D (2026-10-02) : chaque fiche de job porte timed_out (VRAI/FAUX/INCONNU) et sa
    # cause de fin ; compteur des timeouts sur les N derniers jobs par script.
    "tests/nr/test_job_fin_capteur_timeout_nr.py",
    "tests/nr/test_m2m_hors_embeddings_nr.py",
    "tests/nr/test_organ_declare_nr.py",
    # Anatomie 06/09 : le lecteur (census) et l'ecrivain (declare) partagent fenetre et
    # regex ; l'audit de regulation instruit ses zones mortes et lit le systeme a 3
    # etats. tmp_path + monkeypatch (subprocess.run remplace), aucun service.
    "tests/nr/test_census_declaration_fenetre_nr.py",
    "tests/nr/test_body_regulation_instruction_nr.py",
    "tests/nr/test_census_check_gate_nr.py",
    # Balayeurs 06/09 : le drain Qdrant impose l'ordre de boucle (CROSS JOIN) et le NR
    # verifie le PLAN sur une base fabriquee au meme schema. Aucun service.
    "tests/nr/test_qdrant_sync_plan_nr.py",
    "tests/nr/test_balayeurs_lisent_le_producteur_nr.py",
    # Bascule M2M 06/09 : le curseur de l'inbox Claude est lie a sa base (rebase si
    # la base change). sqlite en tmp_path, hook importe sans effet de bord.
    "tests/nr/test_inbox_tick_curseur_par_base_nr.py",
    # Lanceur 06/09 : mode --action non interactif, refus dit des actions Bureau sous
    # un compte de service, repli NSSM retire. Import sans effet de bord, aucun reseau.
    "tests/nr/test_nokido_launcher_cli_nr.py",
    "tests/nr/test_stop_epargne_les_ponts_clients_nr.py",
    "tests/nr/test_effet_reel_audit_nr.py",
    "tests/nr/test_embed_batch_cascade_politique_nr.py",
    "tests/nr/test_embed_drain_garde_ram_nr.py",
    "tests/nr/test_embed_outils_mesure_nr.py",
    "tests/nr/test_raccourcis_cibles_existent_nr.py",
    "tests/nr/test_embed_campagne_suspend_nr.py",
    "tests/nr/test_homeostasis_rythmes_nr.py",
    "tests/nr/test_mcp_lab_amont_muet_nr.py",
    "tests/nr/test_embed_quota_sommeil_nr.py",
    "tests/nr/test_hf_providers_bge_nr.py",
    "tests/nr/test_espace_vectoriel_preuve_nr.py",
    "tests/nr/test_embed_onnx_gate_identite_nr.py",
    "tests/nr/test_webhub_auth_asgi_pur_nr.py",
    "tests/nr/test_env_neutralisation_coffre_nr.py",
    # Inscrits le 2026-09-14 : un NR non declare ici n'est JAMAIS joue, donc il ne
    # garde rien -- c'est le piege que ce fichier documente plus haut, et il a
    # failli me reprendre le jour meme. Le premier verrouille le garde
    # anti-regression du deployeur de bundle (83,6 jours d'ecart mesures, cible
    # maintenue a la main) ; le second verifie que la cle du relais MCP vient du
    # COFFRE et n'apparait jamais dans une ligne de commande.
    "tests/nr/test_deploy_hub_bundle_nr.py",
    "tests/nr/test_tunnel_client_launch_nr.py",
    "tests/nr/test_deps_reconciliation_nr.py",
    "tests/nr/test_job_watch_notify_generique_nr.py",
    "tests/nr/test_sous_agent_deporte_nokido_nr.py",
    "tests/nr/test_wasm_defaut_start_et_motif_nr.py",
    "tests/nr/test_deps_rapport_courant_nr.py",
    "tests/nr/test_litellm_tiktoken_hors_ligne_nr.py",
    "tests/nr/test_license_guard_bsl_homonyme_nr.py",
    "tests/nr/test_generation_capture_untracked_nr.py",
    # Dimension du routeur DT (2026-09-09). Le modele entraine attendait 36 traits
    # quand le source en declarait 35 : l'etage DT ne routait plus, en silence, et
    # l'assert du module ne pouvait pas le voir — il ne compare que le source a
    # lui-meme. Zero service externe : deux fichiers du depot, lecture AST, aucun
    # import du module teste (son extracteur joint des providers a l'instanciation).
    "tests/nr/test_router_dt_dimension_modele_nr.py",
    # Passeur de generations (2026-09-09). La CI mesurait sa generation, la jugeait
    # STABLE, et ne pouvait pas l'inscrire : docs/generations n'est pas inscriptible
    # par les comptes sandbox. Elle deposait donc en attente et le disait -- mais
    # aucun passeur ne venait chercher, la ou la vitalite avait le sien depuis le
    # 2026-09-07. Le garde prouve ici est l'append-only : une generation date un sha
    # et un verdict, elle ne se reecrit pas. Zero service externe : tout en tmp_path.
    "tests/nr/test_generation_inscrire_nr.py",
    # T0, isolation de la preuve (2026-09-09). La CI de reference tenait un ARBRE la
    # ou elle devait tenir un SHA : `git status` etait lu dans le working tree, donc
    # la validite du verdict dependait des trois autres surfaces actives pendant 20
    # minutes. Le NR verrouille les deux pieges du remede : la recursion (le drapeau
    # ne se repasse pas au worktree) et surtout le FAIL-OPEN (un worktree impossible
    # REFUSE en le nommant, au lieu de retomber sur l'arbre partage et de rendre un
    # verdict qui ressemble a un verdict). A SAVOIR : le worktree ne porte que les
    # fichiers TRACKES -- un socle calibre sur l'arbre de travail peut donc y voir un
    # site de moins, et c'est correct : le sha ne contient pas les non-suivis.
    "tests/nr/test_ci_reference_worktree_nr.py",
    # Lecteur JSON a trois etats, factorise le 2026-09-09. Ecrire un passeur « sur le
    # patron » d'un autre voulait dire RECOPIER `_lire` (52 noeuds) : le cliquet de
    # clones l'a vu au premier push et a casse la CI GitHub (run 34342552425, seul
    # gate rouge sur 16). Le remede n'etait pas de regeler son socle. Ce NR est plus
    # STRICT que le cliquet, et c'est voulu : le cliquet compte des PAIRES, donc il
    # se tait des qu'un seul des deux jumeaux disparait, en laissant la copie
    # orpheline prete a re-cloner au passeur suivant.
    "tests/nr/test_lecture_json_trois_etats_nr.py",
    # Suppleance versionnee (2026-09-09). Le verdict vert du matin s'appuyait sur un
    # rapport pip-audit qui n'etait dans AUCUN commit : invisible depuis le worktree
    # de reference, ou le gate a rendu « 1 gate CRITIQUE non mesure ». L'isolation
    # n'a pas casse la preuve, elle a montre qu'elle empruntait une bequille. Second
    # garde du meme NR : un checkout rajeunit tous les mtimes, donc la fraicheur se
    # lit dans le NOM du rapport, jamais sur le fichier.
    "tests/nr/test_mesure_deportee_versionnee_nr.py",
    # Ordre capture-puis-journal (2026-09-09). La CI ecrivait tests/nr/vitalite_
    # gardes.json -- un fichier SUIVI -- avant de tester la proprete de l'arbre :
    # elle se retirait a elle-meme le droit de capturer son sha. Une ACL masquait le
    # defaut dans l'arbre principal ; le worktree de reference, inscriptible, l'a
    # rendu systematique. Un instrument ne modifie pas ce qu'il mesure avant de
    # l'avoir mesure.
    "tests/nr/test_capture_avant_vitalite_nr.py",
    # Boite M2M canonique (2026-09-09). `agent_messages` portait trois espaces de
    # noms pour les memes acteurs (`CLAUDE` a cote de `agt_claude`, `agt_agt_gemini`
    # a double prefixe) : les tick lisent UNE forme exacte, donc ~37 messages non lus
    # dormaient sans lecteur -- pour Gemini et Antigravity autant que pour moi. Le
    # second test pose la FRONTIERE : la normalisation reste mecanique, car le
    # registre du videur fusionne GEMINI et ANTIGRAVITY que RULES_SHARED distingue.
    "tests/nr/test_boite_m2m_canonique_nr.py",
    # Correctifs annonces mais ININSTALLABLES (2026-09-09). Un avis nomme la version qui
    # corrige, pas celle qu'on peut poser. DEUX causes, toutes deux payees : l'interpreteur
    # (litellm 1.84 exige Python <3.14) et le RETRAIT UPSTREAM (transformers 5.10.0 est
    # YANKED par ses auteurs, et c'est pourtant ce que pip-audit ET Dependabot recommandent).
    # Sans borne, une campagne de montee installe une version desavouee par son editeur.
    "tests/nr/test_correctif_hors_de_portee_nr.py",
    # Interface web mesuree des qu'elle repond (2026-09-09). `ui-acceptance` est
    # declare CRITIQUE et etait garde derriere `--ui-gate`, un drapeau que la CI
    # standard ne passe jamais : le domaine le plus visible du systeme n'etait mesure
    # par personne. Un vert par absence ressemble a un verdict. La sonde distingue
    # TRANSPORT et APPLICATIF (un port en LISTEN ne prouve pas qu'une page charge --
    # paye le 2026-09-06), et l'auto-detection reste NON BLOQUANTE : on observe avant
    # d'enforcer, comme pour `anatomie`.
    "tests/nr/test_ui_gate_autodetecte_nr.py",
    # Selecteur `--only` (2026-09-09) — NR COMPORTEMENTAL seul. Il prouve que le
    # predicat est exclusif et ne retombe jamais sur « tout autoriser », y compris sur
    # un nom inconnu. Il ne prouve PAS le cablage : la mesure AST du meme jour dit que
    # 20 producteurs de resultat sur 30 passent par `_run`, et que pytest (suite pure),
    # mutation-ratchet, ast-bunker et pip-audit lui echappent encore. Le selecteur est
    # donc INCOMPLET et le workflow ne doit pas le consommer -- cf. le fait SSoT
    # roadmap_selecteur_only_incomplet_2026_09_09.
    "tests/nr/test_selecteur_only_nr.py",
    # CLIQUET : aucun producteur de resultat n'echappe au selecteur (2026-09-09).
    # Aucune syntaxe Python n'oblige un `results.append` a consulter `--only` : la
    # regle ne peut pas vivre dans le code, elle vit dans ce cliquet -- comme le
    # socle de secrets ou celui des clones. Ne pas l'avoir des le depart a coute un
    # NR vert (7/7 sur le predicat) au-dessus d'un correctif INOPERANT : 10 des 30
    # producteurs echappaient au lanceur commun, dont pytest (suite pure), 542 s.
    "tests/nr/test_tout_gate_est_selectable_nr.py",
    "tests/nr/test_cartouches_concordance_nr.py",
    "tests/nr/test_chemin_erreur_nom_non_lie_nr.py",
    "tests/nr/test_acl_observabilite_nr.py",
    "tests/nr/test_daemon_demarrage_diag_nr.py",
    "tests/nr/test_diag_dead_dit_pourquoi_nr.py",  # 23/11 lot E : chaque DEAD dit sa cause
    "tests/nr/test_patterns_non_bloquants_nr.py",
    "tests/nr/test_crawl_profondeur_nr.py",
    "tests/nr/test_veille_capacite_nr.py",
    "tests/nr/test_veille_reprise_et_budget_nr.py",
    "tests/nr/test_ui_generate_panne_nommee_nr.py",
    "tests/nr/test_release_gate_arbre_nr.py",
    "tests/nr/test_cascade_route_gouvernee_nr.py",
    "tests/nr/test_forge_docs_relink_nr.py",
    "tests/nr/test_provider_catalogue_perime_nr.py",
    "tests/nr/test_forge_docs_port_annotate_nr.py",
    "tests/nr/test_py314t_readiness_parallelisme_nr.py",
    "tests/nr/test_ui_gate_interpreteur_nr.py",
    "tests/nr/test_release_pypi_garde_nr.py",
    "tests/nr/test_capture_sorties_de_preuve_nr.py",
    "tests/nr/test_ui_temoin_nr.py",
    "tests/nr/test_ui_observations_nr.py",
    "tests/nr/test_repro_temoin_nr.py",
    # P4.2a : le README ne promet plus une installation que pip refuse, et le
    # gate capacites lit une declaration STRUCTUREE au lieu d'un marqueur dans
    # une commande d'installation.
    "tests/nr/test_readme_install_vcs_nr.py",
    # Chantier migration `nokido.*` : la carte des `sys.path` par INTENTION.
    # Garde le faux positif mesure le 2026-09-10 (un import TIERS compte pour
    # un module frere migrable) et le vocabulaire de surete (jamais
    # « supprimable » : un rapport qui l'ecrit sera lu comme une autorisation).
    "tests/nr/test_syspath_cartography_nr.py",
    # Chantier PyPI. Le contrat dit ce qu'il faut PROUVER (trois niveaux separes,
    # `pip install` reussi n'etant PAS la preuve finale) ; l'outillage mesure sa
    # propre limite avant de servir ; la baseline fixe le denominateur du delta.
    "tests/nr/test_pypi_contrat_nr.py",
    "tests/nr/test_pypi_chantier_outils_nr.py",
    "tests/nr/test_pypi_baseline_nr.py",
    # Namespace `nokido_agent` : les deux modes (checkout / installe), et le garde
    # de COLLISION — `nokido` etait deja pris par `tools/nokido.py`, ce qui aurait
    # masque le paquet dans tout le corps.
    "tests/nr/test_namespace_nokido_nr.py",
    "tests/nr/test_pypi_codemod_nr.py",
    "tests/nr/test_pypi_wheel_nr.py",
    "tests/nr/test_pypi_amorce_nr.py",
    "tests/nr/test_pypi_patch_tests_nr.py",
    # Verses le 2026-09-10, apres que la CI de reference a signale trois NR hors
    # suite pure. Un NR qui ne tourne pas ici ne protege AUCUNE surface.
    "tests/nr/test_pypi_outils_chantier_nr.py",
    "tests/nr/test_release_pipeline_graphe_nr.py",
    # Manifeste de distribution (P0 installation complete, 2026-10-02) : schema versionne,
    # validateur fail-closed, somme manquante = refus, aucun chemin du checkout dans le lot.
    "tests/nr/test_manifeste_distribution_nr.py",
    "tests/nr/test_wheel_paquets_declares_nr.py",
    "tests/nr/test_version_unique_nr.py",
    "tests/nr/test_ci_dependabot_quarantaine_nr.py",
    # `_sha_courant` appelait un alias importe dans une AUTRE fonction :
    # NameError avale, temoin rendu avec `tested_sha: null`. La fonction ecrite
    # pour empecher les certificats anonymes en produisait un.
    "tests/nr/test_sha_courant_nr.py",
    "tests/nr/test_forge_handoff_worker_nr.py",
    "tests/nr/test_wheel_probe_chemins_nr.py",
    "tests/nr/test_swarm_bus_mirror_nr.py",
    # Famille swarm (2026-10-02) : NR ecrits par ANTIGRAVITY (branche agent/antigravity), relus et
    # corriges (coffre jamais lu, imports canoniques), reportes sur alpha. 12 modules sur 13 ont
    # desormais un NR joue par la CI ; forge_swarm (le module de base) reste sans.
    "tests/nr/test_forge_swarm_patch_comportement_nr.py",
    "tests/nr/test_forge_swarm_validator_comportement_nr.py",
    "tests/nr/test_forge_swarm_context_comportement_nr.py",
    "tests/nr/test_forge_swarm_telemetry_guard_comportement_nr.py",
    "tests/nr/test_forge_swarm_worker_comportement_nr.py",
    "tests/nr/test_forge_swarm_orchestrator_comportement_nr.py",
    "tests/nr/test_forge_swarm_agents_comportement_nr.py",
    "tests/nr/test_forge_swarm_debate_comportement_nr.py",
    "tests/test_forge_swarm_telemetry_guard.py",
    # Cartouches du dist (2026-10-02) : le CI du README pointe le workflow qui EXISTE sur le dist.
    "tests/nr/test_dist_cartouches_nr.py",
    # Bail de priorite (2026-10-06) : la tache prioritaire prend le dessus et rend ce qu'elle a pris.
    "tests/nr/test_bail_priorite_nr.py",
    "tests/nr/test_executif_hamilton_priorites_nr.py",
    "tests/nr/test_executif_hamilton_observation_nr.py",
    # Pression disque regulee (owner 2026-10-19, disque 100 %) : capteur disque.occupation_pct enfin branche.
    "tests/nr/test_regulation_pression_disque_nr.py",
    # Fuite de handles hors corps nommee + remede sans console admin (owner 2026-10-19, audiodg/SwUSB).
    "tests/nr/test_fuite_handles_hors_corps_nr.py",
    # Meta RAG a la demande en mode dense delegue (RCA AGY 6aacc26fe : 7 relectures de 46 Go le 19/10).
    "tests/nr/test_rag_meta_a_la_demande_nr.py",
    # Decision owner crawl4ai 19/10 : restart:no + memoire bornee + image epinglee par empreinte.
    "tests/nr/test_crawl4ai_politique_owner_nr.py",
    # Relecture owner LOCALE du jeu de reference RAG (19/10, portail :7400, rien ne sort de la machine).
    "tests/nr/test_golden_relecture_nr.py",
    # Executif Hamilton ARME pour la RAM (decision owner 19/10) : DIFFERABLE jusqu'au besoin, reprise apres calme.
    "tests/nr/test_hamilton_arme_nr.py",
    # Aucun travail d'executeur perdu : copie de sauvegarde quand aucun commit ne le garde (19/10, 5 livraisons perdues).
    "tests/nr/test_executeur_sauvegarde_tout_travail_nr.py",
    "tests/nr/test_executeur_n_ecrit_pas_l_arbre_partage_nr.py",
    "tests/nr/test_impacte_liste_relative_racine_nr.py",
    "tests/nr/test_sampler_muet_sous_pytest_nr.py",
    "tests/nr/test_merge_gate_abandon_atomique_nr.py",
    # 13/11 : lot des audits externes v0.21.0 (Gemini web, Z.ai). Purs : gabarits lus sur disque,
    # clients HTTP et adb substitues, bases et fichiers sous tmp_path ; aucun reseau, aucun service.
    "tests/nr/test_audit_externe_messages_liens_nr.py",
    "tests/nr/test_audit_externe_pages_nr.py",
    "tests/nr/test_webhub_origine_ecriture_nr.py",
    "tests/nr/test_webhub_origine_retouches_nr.py",
    "tests/nr/test_webhub_surface_publique_nr.py",
    "tests/nr/test_ui_generate_assainissement_nr.py",
    "tests/nr/test_ui_generate_htmx_eval_nr.py",
    "tests/nr/test_dispatch_cout_constant_nr.py",
    "tests/nr/test_secrets_dotenv_ferme_nr.py",
    "tests/nr/test_breakglass_pas_depuis_le_env_nr.py",
    "tests/nr/test_edge_adb_cible_nr.py",
    "tests/nr/test_edge_ota_chemin_defaut_nr.py",
    "tests/nr/test_swarm_page_webhub_nr.py",
    "tests/nr/test_tray_notification_apostrophe_nr.py",
    "tests/nr/test_router_census_cache_nr.py",
    "tests/nr/test_webhub_cout_borne_nr.py",
    "tests/nr/test_roadmap_verif_alias_tri_nr.py",
    "tests/nr/test_roadmap_verif_owner_mandat_nr.py",
    "tests/nr/test_pages_web_hub_echappees_nr.py",
    "tests/nr/test_roadmap_arbre_etat_json_nr.py",
    "tests/nr/test_sync_sans_cible_gemini_cli_morte_nr.py",
    "tests/nr/test_plan_puct_respecte_dependances_nr.py",
    "tests/nr/test_proposer_repropose_triplet_existant_nr.py",
    "tests/nr/test_kpi_methode_lit_le_vocabulaire_reel_nr.py",
    "tests/nr/test_garde_red_post_commit_nr.py",
    "tests/nr/test_launcher_restart_hub_diagnostic_nr.py",
    # 13/11 soir : garde du prechauffage RAG (cause des pre-vols tues), repli de /api/rag/stats, regle TLS unique.
    "tests/nr/test_suite_sans_prechauffage_rag_nr.py",
    "tests/nr/test_rag_stats_repli_sans_mesure_nr.py",
    "tests/nr/test_webhub_schema_ecriture_tls_nr.py",
    "tests/nr/test_opsec_set_session_verifiee_nr.py",
    "tests/nr/test_secrets_diagnostic_observe_nr.py",
    "tests/nr/test_tui_session_webhub_nr.py",
    "tests/nr/test_llm_debate_window_prompt_nr.py",
    "tests/nr/test_ui_generate_assainisseur_revue_nr.py",
    "tests/nr/test_intent_risk_course_cache_nr.py",
    "tests/nr/test_intent_risk_static_embedder_nr.py",
    "tests/nr/test_hub_rag_stats_sans_balayage_nr.py",
    "tests/nr/test_preflight_verbose_dit_ses_pannes_nr.py",
    "tests/nr/test_merge_gate_depuis_sauvegarde_nr.py",
    "tests/nr/test_routage_servi_persiste_nr.py",
    "tests/nr/test_hamilton_classe_chemin_confiance_nr.py",
    "tests/nr/test_blocs_depuis_sauvegarde_nr.py",
    "tests/nr/test_routeur_decide_sur_capacite_observee_nr.py",
    "tests/nr/test_dialogue_expire_repli_tray_nr.py",
    "tests/nr/test_organe_du_corps_gonfle_nr.py",
    "tests/nr/test_arene_observe_les_integrations_nr.py",
    "tests/nr/test_alerte_organe_gonfle_nr.py",
    "tests/nr/test_scorecard_nr_illisibles_inconnu_nr.py",
    "tests/nr/test_inventaire_tout_identifiable_nr.py",
    "tests/nr/test_harness_relance_sans_marqueur_perime_nr.py",
    "tests/nr/test_git_ne_remonte_pas_hors_du_tmp_nr.py",
    "tests/nr/test_arbre_decision_prise_puis_etat_nr.py",
    "tests/nr/test_reaffecter_base_sans_table_nr.py",
    "tests/nr/test_repli_quota_garde_l_etat_d_avant_nr.py",
    "tests/nr/test_trace_import_temoin_d_armement_nr.py",
    "tests/nr/test_gate_run_job_script_args_liste_nr.py",
    "tests/nr/test_vibe_reponse_finale_lue_dans_la_transcription_nr.py",
    "tests/nr/test_sauvegarde_executeur_non_livre_nr.py",
    "tests/nr/test_inventaire_cadence_declaree_nr.py",
    "tests/nr/test_ordres_bureau_cli_pilote_nr.py",
    "tests/nr/test_registre_transmet_la_preuve_au_bureau_nr.py",
    "tests/nr/test_golden_rappel_nr.py",
    "tests/nr/test_golden_rappel_verrou_balayage_nr.py",
    "tests/nr/test_hub_formes_nr.py",
    "tests/nr/test_hub_formes_compact_nr.py",
    "tests/nr/test_whoami_etats_nr.py",
    "tests/nr/test_alerte_cause_et_lecture_nr.py",
    "tests/nr/test_watch_hub_restart_nr.py",
    "tests/nr/test_frictions_vers_requetes_nr.py",
    "tests/nr/test_veille_par_termes_nr.py",
    "tests/nr/test_parite_ring_nr.py",
    "tests/nr/test_parite_ring_vrai_garde_nr.py",
    "tests/nr/test_hook_recon_first_v2_nr.py",
    "tests/nr/test_nr_worktree_nr.py",
    "tests/nr/test_quota_debit_vs_epuisement_nr.py",
    "tests/nr/test_golden_rappel_chemin_du_corps_nr.py",
    "tests/nr/test_tmp_path_sans_balayage_nr.py",
    "tests/nr/test_golden_rappel_point_d_entree_nr.py",
    "tests/nr/test_hamilton_hysteresis_rechute_nr.py",
    "tests/nr/test_attribution_par_identite_nr.py",
    "tests/nr/test_hamilton_arret_reprend_apres_calme_nr.py",
    "tests/nr/test_tache_finie_pas_organe_muet_nr.py",
    "tests/nr/test_routeur_ttft_mesure_nr.py",
    "tests/nr/test_skill_enricher_nom_de_fichier_nr.py",
    # Un sous-processus de test borne SOUS --timeout=30 : un blocage abattait toute la suite (20/10).
    "tests/nr/test_sous_processus_borne_sous_la_suite_nr.py",
    # Le lot du tmp_path O(1) se dit « pytest » : sous --turbo le coffre de test etait refuse (20/10).
    "tests/nr/test_tmp_path_segment_pytest_nr.py",
    # Le dossier d'un tmp_path reste <= 31 car. : la reference profonde passait MAX_PATH (20/10).
    "tests/nr/test_tmp_path_court_nr.py",
    # Le capteur oauth lit le profil OWNER ; illisible n'est jamais un login absent (20/10, faux « gh missing »).
    "tests/nr/test_oauth_illisible_n_est_pas_absent_nr.py",
    # Pouls : un replace refuse est reessaye avant le repli tronquant ; mesurer sans cache pytest (20/10).
    "tests/nr/test_pouls_replace_refuse_reessaye_nr.py",
    # La dette d'embeddings se lit chez le producteur, jamais par COUNT sur rag_chunks (20/10, usure disque).
    "tests/nr/test_remediation_backlog_borne_nr.py",
    # Un pytest imbrique (mesurer) est enracine dans son dossier : la reference 46c8adfa5 tombait sur une course (20/10).
    "tests/nr/test_pytest_imbrique_isole_nr.py",
    # Meme contrat pour le scorecard (module de juge, patch applique par l'owner sur derogation, 20/10).
    "tests/nr/test_scorecard_pytest_isole_nr.py",
    # Coagulation : inhibiteur (signal du soin = pas une lesion) + periode refractaire, fin de la CIVD (20/10).
    "tests/nr/test_coagulation_inhibiteur_refractaire_nr.py",
    # Cliquet : COUNT(*) FROM rag_chunks executes ne grandit pas ; zero dans remediation/coagulation (20/10).
    "tests/nr/test_cliquet_count_rag_chunks_nr.py",
    # Sous Windows la recette mesure Docker Engine dans WSL2 (sonde 39423950182) au lieu de le dire indisponible (20/10).
    "tests/nr/test_docker_wsl2_windows_nr.py",
    # Etape imports : gardes de plateforme, .pth relus, main()/__main__ d'un module importe non executes (20/10).
    "tests/nr/test_imports_garde_plateforme_nr.py",
    # Inventaire par famille de source avant le pack par licence, sans COUNT ni lecture des vecteurs (20/10).
    "tests/nr/test_pack_inventaire_sources_nr.py",
    # Chiffrement at-rest obligatoire par defaut (decision owner 20/10) : registre REQUIS, refus consigne,
    # garde --sans-chiffrement avant tout poseur, etape chiffrement de la recette. Rapatrie du socle avec ce GREEN.
    "tests/nr/test_chiffrement_obligatoire_par_defaut_nr.py",
    "tests/nr/test_composants_installe_chiffrement_opt_in_nr.py",
    # Le refus --sans-chiffrement expire a 30 jours (decision owner 22/10) ; date illisible = perime.
    "tests/nr/test_refus_chiffrement_expire_30j_nr.py",
    # Knowledge Pack par source = par licence : schema, manifeste audite, export liste blanche en tar mmap (20/10).
    "tests/nr/test_pack_par_source_licence_nr.py",
    "tests/nr/test_pack_sources_cli_nr.py",
    # Pack RFC : legende d'origine de chaque RFC jointe, RFC sans legende ecartee (IETF TLP 5.0, 20/10).
    "tests/nr/test_pack_rfc_notice_par_rfc_nr.py",
    # Le hook de chaque tour rappelle en dernier de repondre en francais (owner 20/10, « ancre le »).
    "tests/nr/test_hook_tour_consigne_langue_nr.py",
    # Cliquet : toute RFC citee par le code est dans l'audit RFC ou declaree obsolete avec son successeur (20/10).
    "tests/nr/test_rfc_citees_par_le_code_dans_l_audit_nr.py",
    # L'audit RFC se lance seul hors de la racine (chemin reel ; run_job mort en ModuleNotFoundError le 20/10).
    "tests/nr/test_audit_rfc_lance_seul_nr.py",
    # Le juge refuse une delegation qui ne produit rien : 0 commit, 0 fichier, aucun artefact pointe (20/10).
    "tests/nr/test_juge_rien_produit_nr.py",
    "tests/nr/test_juge_pointer_ref_echappe_nr.py",
    # L'arret gouverne de Docker se juge sur le MOTEUR eteint, attente bornee, sonde illisible = echec (20/10).
    "tests/nr/test_arret_docker_juge_sur_le_moteur_nr.py",
    # Ingestion OpenStax : sections citees au chapitre, CNXML en texte, flux, licence dite en tete (20/10).
    "tests/nr/test_ingest_openstax_cnxml_nr.py",
    "tests/nr/test_ingest_openstax_commit_epingle_nr.py",
    # DeportEmbed selectionne par l'index partiel, jamais par un balayage de la table (cause de l'oscillation, 20/10).
    "tests/nr/test_deport_embed_selection_indexee_nr.py",
    # La CI publique provisionne le chiffrement par OS, sinon refus dit ; PASS Linux sur un vrai volume LUKS (20/10).
    "tests/nr/test_ci_chiffrement_provisionne_nr.py",
    # Un .py livre qui ne compile pas est refuse par le juge, verdict REJETEE (rejeu Vibe 3.0.1, 20/10).
    "tests/nr/test_juge_syntaxe_livree_nr.py",
    # La reclamation crawl4ai se relache, et l'arret gouverne de Docker la relache (GREEN OPENCODE_GLM 79bc9e45f, 20/10).
    "tests/nr/test_crawl4ai_relache_nr.py",
    # Sans commit produit, un pointeur de commit n'est pas une livraison (GREEN MISTRAL 96ff89ec9, codestral durci, 20/10).
    "tests/nr/test_juge_pointeur_commit_sans_commit_nr.py",
    # Vibe codestral durci : search_replace impose, ni todo ni skill, 60 tours (decision owner 20/10).
    "tests/nr/test_vibe_codestral_durci_nr.py",
    # La famille d'une source github: est son depot owner/repo, unite de licence du pack (GREEN MISTRAL d4980130b, 20/10).
    "tests/nr/test_pack_famille_github_par_depot_nr.py",
    # Un pack par source lit le domaine de son composant, index domain garde par +active (GREEN MISTRAL d54955bef, 20/10).
    "tests/nr/test_pack_source_hors_reference_nr.py",
    # macOS arm64 et x64 sont des plateformes de la distribution publique (GREEN MISTRAL ed35d559b, owner 20/10).
    "tests/nr/test_distribution_macos_nr.py",
    # Le manifeste declare les packs RFC (IETF TLP 5.0) et physiologie OpenStax (CC BY 4.0, domaine physiologie), 20/10.
    "tests/nr/test_pack_manifeste_rfc_physiologie_nr.py",
    # Census de l'essaim cloud : membres PROUVES vivants, repli DIT (RED 1da121b2a, GREEN GLM cb9637e1f repris, 20/10).
    "tests/nr/test_census_essaim_cloud_nr.py",
    # Un pack par source (tar) s'importe EN FLUX par la boucle d'ecriture du NPZ (GREEN OPENCODE_GPTOSS ce4a5c0f9, 20/10).
    "tests/nr/test_pack_source_import_en_flux_nr.py",
    # Un commit d'executeur refuse par le scorecard est un echec NOMME, quel que soit le pointer_ref (job_2a6a27b3, 20/10).
    "tests/nr/test_juge_scorecard_refuse_nr.py",
    # MemoryConsolidator : garde cible, pas de cycle au reveil avant l'intervalle (GREEN GPTOSS a030bd496, owner 20/10).
    "tests/nr/test_consolidateur_garde_cible_nr.py",
    # Controle FTS5 de rag_fts sur une COPIE, place exigee sur le volume de la base, nom de table strict (20/10).
    "tests/nr/test_db_backup_controle_fts_nr.py",
    # La sauvegarde de la base va sur E: par defaut, jamais dans le depot (GREEN MISTRAL e560ab5a5 corrige, 20/10).
    "tests/nr/test_db_backup_dossier_par_defaut_nr.py",
    # La coupure reseau du compte offline est reposee a chaque demarrage (systemd/launchd), GREEN GPTOSS 2afd6a9d9.
    "tests/nr/test_pare_feu_offline_repose_au_demarrage_nr.py",
    # La release construit et verifie chaque pack par source obligatoire (GREEN GPTOSS 53f28d7f2 corrige, 20/10).
    "tests/nr/test_release_construit_les_packs_sources_nr.py",
    # Chunks des fichiers de Nokido disparus desactives par la primitive, a blanc par defaut (owner 20/10).
    "tests/nr/test_rag_sources_fantomes_retirees_nr.py",
    # Promotion du dist : certification unique et verte (cible courte admise), scan du tarball par comptes (20/10).
    "tests/nr/test_dist_promotion_gardes_nr.py",
    # Chaque decision de bail (accord, refus, entree invalide) laisse une ligne au journal du hub (20/10).
    "tests/nr/test_bail_journalise_au_hub_nr.py",
    # La recette dit la cause d'un echec ollama (rc du pull, corps HTTP) ; runner macOS sans Docker = NON_TESTE (20/10).
    "tests/nr/test_acceptance_ollama_docker_dit_la_cause_nr.py",
    # Le hook Stop lit la FIN de la transcription (seek, budget) : MemoryError mesure le 20/10, garde desarme.
    "tests/nr/test_hook_stop_transcript_borne_nr.py",
    # Un double de sys.modules tient contre `from paquet import sous_module` (conftest, 20/10 : rouges d'ordre xdist).
    "tests/nr/test_double_module_tient_contre_attribut_nr.py",
    # Un depot de pair coupe a la borne le DIT ; outils pairs : borne + format POINTEURS (owner 19/10).
    "tests/nr/test_pair_depot_tronque_dit_nr.py",
    "tests/nr/test_inventaire_protheses_nr.py",
    "tests/nr/test_inventaire_registre_superviseur_nr.py",
    "tests/nr/test_lanceurs_superviseur_identifies_nr.py",
    "tests/nr/test_keeper_drain_sans_rafale_d_arrets_nr.py",
    "tests/nr/test_tests_du_garde_isolent_son_journal_nr.py",
    "tests/nr/test_gate_impulsion_actes_non_comptes_nr.py",
    "tests/nr/test_gate_journal_cmd_est_sonde_nr.py",
    "tests/nr/test_registre_fragments_tronques_nr.py",
    "tests/nr/test_reaffectation_code_jamais_vers_agy_nr.py",
    "tests/nr/test_file_owner_session_start_nr.py",
    "tests/nr/test_recompense_par_resultat_nr.py",
    "tests/nr/test_recompense_cli_nr.py",
    "tests/nr/test_ecart_doc_code_bornes_de_mot_nr.py",
    "tests/nr/test_gate_conseil_subprocess_exact_nr.py",
    "tests/nr/test_plan_puct_roadmap_nr.py",
    "tests/nr/test_vibe_sans_lecture_de_skills_nr.py",
    "tests/nr/test_jeton_absent_reaffecte_nr.py",
    "tests/nr/test_scorecard_du_diff_nr.py",
    "tests/nr/test_tray_commande_faite_sur_retour_owner_nr.py",
    # Wiki GitHub du depot public (2026-10-07) : construit au commit du dist, clone garde, pages mortes retirees.
    "tests/nr/test_wiki_github_nr.py",
    # Pack RAG (2026-10-07) : la release refuse l'export NON FILTRE (sessions, memoire, veilles).
    "tests/nr/test_pack_rag_non_filtre_refuse_nr.py",
    "tests/nr/test_pack_rag_essentiel_nr.py",
    # Installation complete sur runners vierges (2026-10-07) : etapes, manifeste epingle, runners heberges seuls.
    "tests/nr/test_install_acceptance_nr.py",
    # Amorcage sur machine vierge (2026-10-07) : schema de base, import du pack, index plein texte par triggers.
    "tests/nr/test_db_bootstrap_schema_nr.py",
    # Recherche lexicale du hub (2026-10-07) : jamais la question brute dans MATCH.
    "tests/nr/test_rag_stream_requete_sure_nr.py",
    # Embedder :8099 (2026-10-08) : lot physique = contexte, borne en jetons sur les 3 portes.
    "tests/nr/test_embedder_8099_textes_longs_nr.py",
    # Chemins machine du superviseur (2026-10-08) : 0/60 services sur VM neuve, [vars] generises jamais developpes.
    "tests/nr/test_vars_machine_superviseur_nr.py",
    # Comptes runAs crees par l'installeur (2026-10-09) : f-strings d'icacls cassees, interpreteur hors miniforge,
    # install.ps1 ASCII et delegue a forge_sandbox_setup, organisme installe depuis un clone.
    "tests/nr/test_comptes_installeur_nr.py",
    # Portabiliseur (2026-10-09) : seul un litteral ENTIER est reecrit, jamais un chemin niche dans un autre.
    "tests/nr/test_portabilize_litteraux_nr.py",
    # Installeur produit des composants epingles (2026-10-09) : somme fausse refusee, construction reproductible.
    "tests/nr/test_composants_nr.py",
    # runAs sous Linux / macOS (2026-10-09) : comptes dedies, superviseur root, coffre root 0600, refus dit hors root.
    "tests/nr/test_runas_posix_nr.py",
    # Chemins muets (2026-10-09) : icacls du lanceur en page OEM, fichier illisible du portabiliseur, repli tronque.
    "tests/nr/test_chemins_muets_dits_nr.py",
    # Sommeil RAM (2026-10-11) : RESOURCE_MANAGER endormait NetcfgUI malgre neverSleep (16 ordres en 2 h).
    "tests/nr/test_sommeil_ram_respecte_neversleep_nr.py",
    # Failles du 2026-10-12 : cache disque dspy coupe (diskcache sans correctif) ; verificateur deno sous compte de
    # service (acces refuse, cache deno du profil owner). Faux modules, aucun service.
    "tests/nr/test_dspy_cache_disque_coupe_nr.py",
    "tests/nr/test_skill_curator_instance_vivante_code_dedie_nr.py",
    "tests/nr/test_db_backup_archive_chiffree_nr.py",
    "tests/nr/test_provider_watcher_transport_pas_capacite_nr.py",
    "tests/nr/test_merge_gate_verdict_livraison_nr.py",
    "tests/nr/test_deno_check_acces_refuse_nr.py",
    # 2026-10-13 : audit pip de TOUS les envs (faux poste, pip-audit simule) ; enricher PDF sans PyPDF2
    # (faux modules) ; imports morts d'un fichier non versionne classes hors du corps (faux depot). Aucun service.
    "tests/nr/test_pip_audit_tous_les_envs_nr.py",
    "tests/nr/test_enricher_pdf_sans_pypdf2_nr.py",
    "tests/nr/test_imports_morts_hors_corps_nr.py",
    # Sonde passive du chemin chaud (P2) : vraie file asyncio, interrupteur dans tmp. Aucun service.
    "tests/nr/test_sonde_hotpath_nr.py",
    # Statistique publique de la vitrine (owner 2026-10-13) : API simulee, fichiers dans tmp. Aucun service.
    "tests/nr/test_stats_publiques_nr.py",
    # Lock du runtime certifiant re-fige (2026-10-13) : fausses distributions dans tmp. Aucun service.
    "tests/nr/test_ci_lock_runtime_nr.py",
    # CI-ENV-LOCK-001 : env isole construit depuis le lock, reutilise, divergence nommee. Lanceur factice.
    "tests/nr/test_ci_env_lock_nr.py",
    # Rejeu 4d898603f : clone interne de la publication dist.
    "tests/nr/test_clones_intra_fichier_rejeu_4d89_nr.py",
    # Rejeu 7f0fca394 : verrou d'integration jamais dans l'arbre juge (sous-module, worktree). Aucun service.
    "tests/nr/test_merge_gate_verrou_hors_arbre_nr.py",
    # 10/12 : 55 NR du socle d'attente, jamais joues par la preuve 0b0398f09 (garde-pure du push). Verts ensemble
    # sous l'env isole (job_80c8e775297b).
    "tests/nr/test_accord_cree_par_owner_seul_nr.py",
    "tests/nr/test_accord_lie_au_patch_nr.py",
    "tests/nr/test_agent_pymdp_A_appris_nr.py",
    "tests/nr/test_api_contexte_allege_nr.py",
    "tests/nr/test_bilan_rendu_nr.py",
    "tests/nr/test_budget_api_claude_count_tokens_spend_limit_nr.py",
    "tests/nr/test_chemins_mutes_journalises_nr.py",
    "tests/nr/test_ci_proof_dir_isole_pytest_nr.py",
    "tests/nr/test_ci_proof_test_absent_arbre_nr.py",
    "tests/nr/test_ci_ram_reservation_nr.py",
    "tests/nr/test_cle_hmac_longueur_minimale_nr.py",
    "tests/nr/test_cloture_preuve_commit_pas_une_date_nr.py",
    "tests/nr/test_cloture_propre_delegations_nr.py",
    "tests/nr/test_coffre_obsidian_p1_nr.py",
    "tests/nr/test_coffre_preuve_blob_nr.py",
    "tests/nr/test_coffre_shas_git_safe_directory_nr.py",
    "tests/nr/test_coffre_table_cibles_nr.py",
    "tests/nr/test_contexte_servi_consigne_codex_nr.py",
    "tests/nr/test_cout_reel_otel_claude_code_nr.py",
    "tests/nr/test_deliberation_pair_grand_modele_nr.py",
    "tests/nr/test_docker_keeper_sonde_faux_mort_nr.py",
    "tests/nr/test_embed_intention_bail_nr.py",
    "tests/nr/test_file_owner_ombre_arbitrage_nr.py",
    "tests/nr/test_gardes_tokens_headless_nr.py",
    "tests/nr/test_hook_integrity_tache_voie_officielle_nr.py",
    "tests/nr/test_ingest_github_balise_nr.py",
    "tests/nr/test_ingest_github_notebook_nr.py",
    "tests/nr/test_jeton_maitre_liste_blanche_nr.py",
    "tests/nr/test_keeper_sommeil_non_defait_nr.py",
    "tests/nr/test_livraison_vide_faux_positif_nr.py",
    "tests/nr/test_lmstudio_oauth_preinscrit_nr.py",
    "tests/nr/test_lock_manager_fencing_nr.py",
    "tests/nr/test_log_retention_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_lot_cache_proxy_headless_nr.py",
    "tests/nr/test_m2m_sorties_structurees_nr.py",
    "tests/nr/test_mcp_listen_compteur_flux_nr.py",
    "tests/nr/test_modeles_claude_fin_de_vie_nr.py",
    "tests/nr/test_prepush_gate_cable_nr.py",
    "tests/nr/test_previol_delegation_nr.py",
    "tests/nr/test_promotion_intermediaire_incrementale_nr.py",
    "tests/nr/test_promotion_refuse_chemin_prive_ou_secret_nr.py",
    "tests/nr/test_reaffectation_tache_liee_nr.py",
    "tests/nr/test_refus_contexte_a_l_assignation_nr.py",
    "tests/nr/test_refus_contexte_cable_assignation_nr.py",
    "tests/nr/test_remplacement_arrete_en_vol_nr.py",
    "tests/nr/test_security_lab_adapter_sans_ctf_prompts_nr.py",
    "tests/nr/test_skills_servies_par_hub_nr.py",
    "tests/nr/test_tache_remplacee_ne_livre_pas_nr.py",
    "tests/nr/test_veille_jobs_tests_sans_pollution_nr.py",
    "tests/nr/test_verdict_bloc_isole_du_texte_nr.py",
    "tests/nr/test_verificateur_intentions_jsonl_nr.py",
    "tests/nr/test_videur_cle_dpapi_illisible_nr.py",
    "tests/nr/test_volume_session_deleguee_nr.py",
    "tests/nr/test_workflows_pull_request_target_nr.py",
    # C2 (10/12) : --env-lock certifie avec le lock runtime py314, roles des locks. Lanceur factice.
    "tests/nr/test_env_lock_lock_runtime_nr.py",
    # Matiere de veille non tronquee (owner 2026-10-13) : API GitHub simulee. Aucun service.
    "tests/nr/test_veille_matiere_non_tronquee_nr.py",
    # Cause d'un job en echec rendue par job_status et le guet (owner 2026-10-13). Faux dossier de jobs. Aucun service.
    "tests/nr/test_job_err_visible_nr.py",
    # verify_kw sans doublons (2026-10-13) : LLM simule. Aucun service.
    "tests/nr/test_verify_kw_sans_doublons_nr.py",
    # vue de la veille reparee (2026-10-13) : SearXNG, GitHub, crawl simules. Aucun service ni reseau.
    "tests/nr/test_veille_vue_reparee_nr.py",
    # integration WSL de Docker Desktop (2026-10-13) : journal simule, cycle simule. Aucun Docker.
    "tests/nr/test_docker_integration_wsl_nr.py",
    # drain AGY : fusion exclue de l'effet, NON LIVRE sans commit propre (2026-10-13). Depot git temporaire.
    "tests/nr/test_agy_effet_fusion_non_livre_nr.py",
    # veille automatique : identite propre RSS_WATCHER, SERVICES non releve (2026-10-13). Hub simule.
    "tests/nr/test_rss_watcher_identite_propre_nr.py",
    "tests/nr/test_registre_identites_lecteurs_maitre_nr.py",
    # POST_COMMIT au ring 3 pour indexer les commits, SERVICES non releve (2026-10-18). Registre lu.
    "tests/nr/test_post_commit_indexe_au_ring_3_nr.py",
    # archi-lint juge la mesure DEPORTEE faite sous le compte owner (decision owner 18/10). Dossier temporaire.
    "tests/nr/test_archi_lint_mesure_deportee_nr.py",
    # hook post-commit : journal refuse au compte du hub = repli sandbox/logs DIT, plus d'abandon muet (18/10). Tmp.
    "tests/nr/test_post_commit_hook_journal_repli_nr.py",
    # applicateur de verdicts de roadmap : rapport absent au commit = rc=2 DIT, plus de JSONDecodeError (18/10).
    "tests/nr/test_roadmap_verif_appliquer_rapport_absent_nr.py",
    # CI de reference : bail pris sous l'identite CI_REFERENCE (ring <= 3, sans ecriture), jamais SERVICES (18/10).
    "tests/nr/test_ci_reference_identite_bail_nr.py",
    # cliquet des ecrivains nus du RAG (decision owner C_06, 18/10) : le compte ne fait que descendre.
    "tests/nr/test_cliquet_ecrivains_rag_nus_nr.py",
    # RSI : une reference de mesure vide interdit l'acte L1 (cause de l'arret du 15/10), abstention sans frein (18/10).
    "tests/nr/test_rsi_reference_vide_n_applique_pas_nr.py",
    # reponse graduee : la coagulation differe sa passe lourde pendant un bail prioritaire arme et actif (18/10).
    "tests/nr/test_travail_differe_pendant_un_bail_nr.py",
    # guet des jobs : bilan JSON de l'ingestion GitHub (« inserted ») lu, plus de « sans ligne de bilan » (18/10).
    "tests/nr/test_guet_bilan_json_ingestion_nr.py",
    # C_06c : la veille RSS confronte ses alertes aux imports reels (forge_diff_analyzer), illisible != vide (18/10).
    "tests/nr/test_veille_branche_diff_analyzer_nr.py",
    # boucle A : taux de repli reussi apres refus (domaine executeurs, tasks.db), illisible != 0 (18/10).
    "tests/nr/test_boucle_a_taux_repli_apres_refus_nr.py",
    # circadien : firePhase reveille ses organes a la demande, IngestDaemon/MemoryConsolidator rallumes (owner 18/10).
    "tests/nr/test_circadien_reveille_a_la_demande_nr.py",
    # executeur : chaque commit exclut les fichiers sales d'avant la tache (90bc00bee en balayait 6 de trop, 18/10).
    "tests/nr/test_commit_executeur_exclut_les_sales_d_avant_nr.py",
    # callgraph : index persistant entre processus (cout a froid d'introspect, integre de 332030813, 18/10).
    "tests/nr/test_callgraph_index_cache_disque_nr.py",
    # executeur : git status refuse hors racine de worktree (2 ci_local tues a 6 Go, 18/10) ; palier par taille ;
    # reaffectation apres [NON LIVRE].
    "tests/nr/test_chemins_status_hors_worktree_nr.py",
    "tests/nr/test_palier_executeur_taille_capacite_nr.py",
    "tests/nr/test_reaffectation_apres_non_livre_nr.py",
    # CLI routees : isolation par defaut des surfaces autonomes (audit RSI, 18/10).
    "tests/nr/test_cli_route_isolation_par_defaut_nr.py",
    # RSI L1 : SURVIT sans gain = defait ; memoire de l'oscillateur ; embed.max_workers declare ; repli Ollama ;
    # ledger du juge (cause + origine, banc hors tableau de bord) ; convergence ; pont ombre (selection, liste blanche).
    "tests/nr/test_l1_survit_sans_gain_nr.py",
    "tests/nr/test_l1_calibration_memoire_saturation_nr.py",
    "tests/nr/test_l1_embed_max_workers_declare_nr.py",
    "tests/nr/test_llamacpp_chat_repli_ollama_nr.py",
    "tests/nr/test_ledger_juge_cause_origine_nr.py",
    "tests/nr/test_convergence_rsi_nr.py",
    "tests/nr/test_pont_ombre_selection_nr.py",
    "tests/nr/test_pont_ombre_filtre_machine_nr.py",
    # unmet_intention : un plan marque historique en tete n'est plus une intention (owner 18/10).
    "tests/nr/test_plan_historique_hors_intention_nr.py",
    # integration : reconciliateur du merge gate ; ctl wake sur la route existante ; panorama a froid ; lot 1 ecrivains RAG.
    "tests/nr/test_merge_gate_reconciliation_nr.py",
    "tests/nr/test_ctl_wake_route_existante_nr.py",
    "tests/nr/test_panorama_cache_disque_nr.py",
    "tests/nr/test_panorama_imports_qualifies_nr.py",
    "tests/nr/test_presence_nom_reel_client_oauth_nr.py",
    "tests/nr/test_run_python_bac_reel_nr.py",
    "tests/nr/test_purge_laforge_jobs_rotation_nr.py",
    "tests/nr/test_tronque_journaux_registre_nr.py",
    "tests/nr/test_comm_watch_mcp_seul_nr.py",
    "tests/nr/test_migration_ecrivains_rag_lot1_nr.py",
    "tests/nr/test_migration_ecrivains_rag_lot2_nr.py",
    # roadmaps : arbre d'evolution `--arbre` en liste blanche (marqueur en tete, sans marqueur jamais CLOS ; NEMOTRON).
    "tests/nr/test_roadmap_arbre_nr.py",
    # effort LLM : le routeur EMET token_events a chaque appel reussi (0 ligne, recepteur sans emetteur, 18/10).
    "tests/nr/test_routeur_emet_token_events_nr.py",
    # amorce : tout service ACTIF lance par chemin charge sans la racine (liste derivee de services.toml ;
    # NokidoMemoryConsolidator crashait toutes les 5 min, 18/10).
    "tests/nr/test_amorce_services_actifs_nr.py",
    # swarm : phase REDUCE deterministe (forge_swarm_reducer), branchee sur les 2 sorties de run_forge_swarm (18/10).
    "tests/nr/test_swarm_reducer_nr.py",
    # veille : rejeu des releases perdues C_06b-4 (anti-doublon par phrase FTS, illisible = refus, dry-run sans ecriture).
    "tests/nr/test_rss_rejeu_releases_nr.py",
    "tests/nr/test_veille_pypi_texte_enrichi_nr.py",
    # audit RAM : une entree absente de la derniere passe du capteur de derive est PERIMEE (18/10).
    "tests/nr/test_rss_watch_entree_perimee_nr.py",
    # juge : contrat de metrique {nom, valeur, bruit, sens MIN|MAX}, correction eliminatoire (takehome, chantier 1).
    "tests/nr/test_juge_metrique_contrat_nr.py",
    # L1 : orientation MIN/MAX par dimension (cycles, duree, RAM), inconnue = ecart (takehome, chantier 1 pas 2).
    "tests/nr/test_l1_orientation_min_nr.py",
    # juge : capsule d'autopsie tracable et bornee + extrait des echecs garde par mesurer (takehome, chantier 2).
    "tests/nr/test_capsule_autopsie_nr.py",
    "tests/nr/test_capsule_reinjectee_nr.py",
    # merge gate : oracle gele (worktree isole au SHA, tests proteges, PASS/FAIL/INVALID/UNKNOWN), takehome chantier 5.
    "tests/nr/test_oracle_gele_nr.py",
    # executeur : le travail d'une session en echec est preserve (commit INACHEVE, pas de reaffectation) -- 2
    # livraisons NEMOTRON perdues le 18/10.
    "tests/nr/test_travail_inacheve_preserve_nr.py",
    # RSI : ratio REM (gains valides / kilo-jetons + s CPU), inconnu != 0, ralentir sur 3 fenetres connues (chantier 4b).
    "tests/nr/test_rem_rsi_nr.py",
    # coeur : capteur d'effort LLM relatif a la mediane 24 h, adrenaline graduee TTL 180 s (p1_coeur_suit_effort_llm).
    "tests/nr/test_effort_llm_capteur_nr.py",
    # guet : une archive Takeout mise de cote consigne sa STRUCTURE, jamais son contenu (chemin reel passage()).
    "tests/nr/test_guet_structure_takeout_nr.py",
    # pont pairs : journal du consentement OAuth + etat des demandes, jamais de secret (decision owner 18/10).
    "tests/nr/test_pair_consentement_journal_nr.py",
    # bloc proprioceptif : l'age du bilan sur CHAQUE ligne, un % RAM perime ne se lit plus comme actuel (18/10). Tmp.
    "tests/nr/test_proprioception_age_sur_la_ligne_nr.py",
    # introspect : un seul git grep par symbole, rg absent sonde une fois (passe native, 18/10). Sous-processus simules.
    "tests/nr/test_introspect_un_grep_par_symbole_nr.py",
    # SearXNG : rotation de la secret_key par le keeper, jamais affichee (owner 18/10 : fuite = rotation). Tmp.
    "tests/nr/test_searxng_secret_rotation_nr.py",
    # SearXNG : moteurs a API (github, arxiv, semantic scholar) dans `general` ; general bloque par CAPTCHA (18/10). Tmp.
    "tests/nr/test_searxng_moteurs_api_nr.py",
    # roadmap : applicateur des rapports de verification VERSIONNE (fin du script C:/tmp), cloture sur preuve (18/10). Pur.
    "tests/nr/test_roadmap_verif_appliquer_nr.py",
    # executeurs : toute instance OpenCode a son service et inversement ; >= 4 instances par defaut (owner 18/10).
    "tests/nr/test_instances_opencode_ont_un_service_nr.py",
    # dependances : le lock respecte la contrainte de transformers sur tokenizers (import mort le 18/10). Metadonnees.
    "tests/nr/test_lock_tokenizers_compatible_transformers_nr.py",
    # gate P1 : lecture RAM dementie par la mesure directe = refus annule et dit (2026-10-13). psutil simule.
    "tests/nr/test_p1_ram_second_observateur_nr.py",
    # gardes RAM (should_throttle, admission ensure_service) sur plancher 60 s, bord >= 95 % a l'instant (2026-10-13).
    "tests/nr/test_ram_plancher_fenetre_nr.py",
    # soif : generation des themes de corpus avec repli local quand Cerebras tombe (402 le 13/10). LLM simules.
    "tests/nr/test_soif_repli_llm_nr.py",
    # whoami hors de la boucle du hub + cache 10 min des comptes par domaine (6 gels, 74 s le 13/10). Connexion simulee.
    "tests/nr/test_whoami_hors_boucle_nr.py",
    # leptine : audit_messages hors telemetrie, base M2M isolee (mort en silence depuis la scission M2M, 13/10).
    "tests/test_leptin_mailbox_telemetry.py",
    # egress : exception d'entropie epinglee par VALEUR (sha256), jamais par fichier (tpm_jkt public, 13/10).
    "tests/nr/test_egress_entropie_valeur_epinglee_nr.py",
    # nudge : un port retire par politique (:5557) n'est pas une panne -- INFO + rattrapage (13/10). zmq simule.
    "tests/nr/test_nudge_port_retire_par_politique_nr.py",
    # post-commit : vectorise_file rend la voie empruntee ; rouge hors CI jusqu'au 13/10 (attendait True).
    "tests/test_post_commit_doctrine.py",
    # eviction par capacite : faux registres poses sous les DEUX noms d'import (4 rouges hors CI jusqu'au 13/10).
    "tests/test_eviction_par_capacite.py",
    # gate P1 intent-aware : RAM directe (_free_now) simulee, independant du poste (13/10).
    "tests/test_p1_gate_intent_aware.py",
    # osmoregulation de SessionContext (AGY, agent/antigravity 755424002..90cbf4d34, integre le 13/10 apres 4 revues).
    "tests/nr/test_osmoregulation_digestion_nr.py",
    # tableau noir : zones de gouvernance jamais elaguees (incident du 13/10, 81 faits roadmap restaures). Base tmp.
    "tests/nr/test_blackboard_zones_perennes_nr.py",
    # icones START/Restart/STOP : par le Control Panel (stack + tray verifie), jamais nokido_start.ps1 en direct (13/10).
    "tests/nr/test_raccourcis_lancent_le_tray_nr.py",
    # hormones jetees faute de place : comptees et exposees (2026-10-13). File asyncio locale.
    "tests/nr/test_hormones_jetes_comptes_nr.py",
    # guet de job : l'arbre actif n'est pas un gel, l'illisible est dit (2026-10-13). Activite simulee.
    "tests/nr/test_job_watch_arbre_actif_nr.py",
    # singleton RAG : get_rag() unique, zero constructeur RAGEngine() direct par AST (lot L5, 2026-10-13). Pur.
    "tests/test_rag_singleton.py",
    # couverture modules core (models, dispatch, stack evolutif isole sous tmp_path) (lot L5, 2026-10-13). Pur.
    "tests/nr/test_core_coverage_nr.py",
    # refacto 2026-04 (state, circuit breakers, facade, container DI, invariants structures app/) borne (lot L5, 2026-10-13). Pur.
    "tests/nr/test_refacto_nr.py",
    # chemins d'erreur muets motives de forge_mixin_ui (lot L5, 2026-10-13). Pur.
    "tests/nr/test_mixin_ui_sans_chemins_muets_nr.py",
    "tests/nr/test_capability_gate_sondes_nr.py",
    "tests/nr/test_gate_depense_tokens_nr.py",
    "tests/nr/test_tool_budget_gate_nr.py",
    "tests/nr/test_context_firewall_nr.py",
    "tests/nr/test_llm_usage_adapters_nr.py",
    "tests/nr/test_usage_claude_current_usage_imbrique_nr.py",
    "tests/nr/test_llm_usage_event_contrat_nr.py",
    "tests/nr/test_token_usage_unique_writer_nr.py",
    "tests/nr/test_llm_usage_cout_et_contexte_nr.py",
    "tests/nr/test_usage_schema_provenance_nr.py",
    "tests/nr/test_dup_adaptateur_entree_nr.py",
    # 2026-09-20 : RETIRE avec `forge_veille_github_direct`. Ce NR n'avait pas de
    # portee generale -- il verifiait la liste des onze depots de la campagne de ce
    # script precis -- et sa cible n'existe plus.
    "tests/nr/test_knowledge_overlap_nr.py",
    "tests/nr/test_auto_compact_age_inconnu_nr.py",
    "tests/nr/test_veille_clone_priorite_nr.py",
    "tests/nr/test_bash_guard_substitution_nr.py",
    # Registre de veille : fail-closed, identite stable, lots deterministes,
    # etats de dump. Purs (tmp_path uniquement, ni reseau ni base).
    "tests/nr/test_veille_registre_nr.py",
    # 15/11 : ajout de cibles au registre (DEFAUT2, dece39e85) ; C4 runner ollama
    # orphelin rendu + C5 Hamilton somme les enfants (CLAUDE_HEADLESS, e44fa9239).
    # Etats factices, monkeypatch ; RED/GREEN rejoues job_5a5559c37a2b.
    "tests/nr/test_veille_registre_ajout_cibles_nr.py",
    "tests/nr/test_runner_ollama_orphelin_rendu_nr.py",
    "tests/nr/test_hamilton_somme_les_enfants_nr.py",
    # 15/11 soif epistemique : axes de banc -> sujets, jamais la consigne brute du generateur
    # (CLAUDE_HEADLESS job_0f192b7d + NR chemin reel collecter_bancs). Config lue, monkeypatch.
    "tests/nr/test_veille_bancs_sujets_pas_consignes_nr.py",
    # 15/11 echeance ISO du journal OpenCode retenue (DEFAUT3 banni 6 h au lieu de 17:12). Temps injecte.
    "tests/nr/test_echeance_quota_iso_nr.py",
    # 15/11 limite gratuite Zen PAR MODELE : marque le modele, gratuit suivant, surface seulement si tout epuise
    # (CLAUDE_HEADLESS job_46db0ab4). Registre factice, ACP simule.
    "tests/nr/test_opencode_free_limite_par_modele_nr.py",
    "tests/nr/test_opencode_pool_gratuits_catalogue_nr.py",
    "tests/nr/test_opencode_rotation_sans_boucle_repli_nr.py",
    # 15/11 ajoutes sans inscription, refuses par la garde-pure au push ; verts hors ligne 13/13 (job_5e6e58ff8f7d).
    "tests/nr/test_claude_headless_profil_max_dedie_nr.py",
    # 21/11 consigne P : un profil et un client OAuth par slot Codex headless (CODEX_HOME dedie, jamais l'owner).
    "tests/nr/test_headless_codex_profil_par_slot_nr.py",
    "tests/nr/test_harness_journal_auth_nr.py",
    "tests/nr/test_openrouter_repli_local_nr.py",
    # 15/11 noyau d'orchestration (choix owner tasks.db = noyau) + regulation + publication :
    # verrou agy par lignee (a47ce7db6), dependance en echec / remise en file (afeeb73c0),
    # garde-pack avant PyPI (0766ccadd), executeurs oisifs / tache pending (170ba7ca1).
    "tests/nr/test_agy_verrou_workdir_propre_session_nr.py",
    "tests/nr/test_agy_verrou_rendu_sur_tout_retour_nr.py",
    "tests/nr/test_reaffectation_cible_fiable_et_rapport_invente_nr.py",
    "tests/nr/test_verdict_rapport_creux_nr.py",
    "tests/nr/test_resultat_echec_jamais_reecrit_done_nr.py",
    "tests/nr/test_ssot_roadmap_p0_complet_nr.py",
    "tests/nr/test_garde_clos_perimetre_et_doublon_nr.py",
    "tests/nr/test_delestage_differable_sous_90_nr.py",
    "tests/nr/test_spec_prd_lit_roadmap_commitee_nr.py",
    "tests/nr/test_documents_cites_jamais_prives_nr.py",
    "tests/nr/test_liberer_ram_zone_morte_admission_nr.py",
    "tests/nr/test_searxng_redemarrage_sans_ecouteur_orphelin_nr.py",
    "tests/nr/test_file_sans_monopole_tache_en_attente_nr.py",
    "tests/nr/test_verdict_intent_final_echec_nr.py",
    "tests/nr/test_delestage_epargne_executeur_a_tache_pending_nr.py",
    "tests/nr/test_jobs_state_suit_l_echec_nr.py",
    "tests/nr/test_flap_ignore_sommeil_de_regulation_nr.py",
    "tests/nr/test_noyau_dependance_echec_et_remise_en_file_nr.py",
    "tests/nr/test_publication_refusee_sans_pack_nr.py",
    "tests/nr/test_executeur_endormi_reveille_a_l_assign_nr.py",
    "tests/nr/test_liberer_ram_endort_executeur_inactif_nr.py",
    # 15/11 owner « mets en dur ce qui ne vit que dans les fiches » : murs du garde + regle muette non routee.
    "tests/nr/test_gate_regles_owner_cablees_nr.py",
    "tests/nr/test_hook_integrity_outils_vises_routes_nr.py",
    "tests/nr/test_vector_structure_jaccard_nr.py",
    # Etape 1 du plan « index structurel » : l attribution des appelants
    # declare son incertitude (RESOLU / AMBIGU / ILLISIBLE). Banc hermetique.
    "tests/nr/test_callgraph_ambiguite_nr.py",
    # Etape 2 : verbe unique d introspection, borne et declarant ses angles morts.
    "tests/nr/test_introspect_verbe_unique_nr.py",
    "tests/nr/test_introspect_corps_nr.py",
    "tests/nr/test_contexte_pondere_cache_nr.py",
    "tests/nr/test_contexte_reinjections_nr.py",
    "tests/nr/test_tool_gate_doc_cli_ingeree_nr.py",
    "tests/nr/test_sense_info_pas_une_alerte_nr.py",
    "tests/nr/test_contexte_sorties_par_outil_nr.py",
    "tests/nr/test_introspect_jugeable_nr.py",
    # Etape 3 : memoire des corrections (faits dates, jamais une preuve non mesuree).
    "tests/nr/test_success_oplog_nr.py",
    # Commit 1 du plan reflexes : le verbe doit franchir les DEUX barrieres
    # (allowlist du endpoint + visibilite hors scope declare).
    "tests/nr/test_introspect_atteignable_nr.py",
    # Campagne observabilite du 2026-09-05. Ces trois gardes tiennent dans la suite
    # PURE : ils ne demarrent aucun service et ne touchent pas la base RAG. Leurs
    # cas de logique sont fabriques donc deterministes, et leurs rares assertions
    # sur la flotte vivante sont soit des invariants qui tiennent quel que soit
    # l'etat (aucun organe VIVANT sans porteur, aucun chemin sain sans preuve),
    # soit protegees par un skip explicite quand la source est illisible.
    "tests/nr/test_pouls_canon_nr.py",
    "tests/nr/test_liveness_correlation_nr.py",
    "tests/nr/test_flux_etats_nr.py",
    # Ancrage des memoires (P1 Memory Validity, 2026-09-05). Hermetique : le
    # `dernier_commit` est injecte, donc ni depot git fabrique ni lecture du profil
    # owner — que le compte de la CI ne peut de toute facon pas voir.
    "tests/nr/test_memory_ancrage_nr.py",
    # Jonction debat -> etat rejouable (2026-09-05). Hermetique : aucun appel LLM,
    # la sequence d'appels de run_debate est rejouee a la main et sa source est lue
    # pour verifier que le raccord n'a pas disparu.
    "tests/nr/test_debat_replay_jonction_nr.py",
    # Preflight et quorum du debat (2026-09-05). Hermetique : `_turn` et `_rag_context`
    # sont neutralises ; seule la lecture de `provider_scores` touche du reel, et elle
    # skippe proprement si la table est illisible.
    "tests/nr/test_debat_preflight_quorum_nr.py",
    # Separation identite DECLAREE / AUTORITE (2026-09-07). Hermetique : monkeypatch
    # de `forge_videur.resolve_identity`, aucun service, aucun reseau ; la seule
    # ecriture va dans `sandbox/`, que tous les comptes peuvent ecrire.
    "tests/nr/test_autorite_vs_declare_nr.py",
    # Corpus de classification des signaux d'agent (2026-09-07). Hermetique : lit
    # `forge_swarm_evidence.classer_erreur` sur des chaines constantes, rien d'autre.
    "tests/nr/test_classification_signal_nr.py",
    # Contrat WIT du premier composant wasm (2026-09-07). Hermetique : lit le fichier
    # components/wit/nokido-signal.wit comme un texte, ne compile rien, aucun runtime.
    # Inscrit DANS LA MEME PASSE que sa creation : une heure plus tot, le cliquet de
    # suite pure a rougi parce que deux NR ecrits la nuit meme n'etaient declares nulle
    # part et ne protegeaient donc aucune surface.
    "tests/nr/test_wit_signal_contrat_nr.py",
    # Visibilite du gate de capacites sur les routes gouvernees (2026-09-07).
    # Hermetique : appelle _texte_commande et les regles compilees sur des dicts
    # construits a la main, aucun sous-processus, aucun service.
    "tests/nr/test_gate_voit_les_routes_gouvernees_nr.py",
    # Contrat de la vue federee du cablage (2026-09-07). Hermetique : les deux
    # sources sont rebranchees sur des artefacts fabriques en tmp_path, aucun
    # artefact reel n'est requis, aucun instrument n'est lance.
    "tests/nr/test_wiring_view_nr.py",
    # Lecture des imports qualifies par le capteur de cablage (2026-09-07).
    # Hermetique : appelle _cibles_import sur des chaines constantes, ne scanne rien.
    "tests/nr/test_module_wiring_imports_qualifies_nr.py",
    "tests/nr/test_wiring_identite_noeud_nr.py",
    "tests/nr/test_bump_superrepo_garde_distant_nr.py",
    "tests/nr/test_ci_gate_trois_etats_nr.py",
    "tests/nr/test_vitalite_inscription_nr.py",
    "tests/nr/test_regeneration_commissure_nr.py",
    # Troisieme etat de la confiance d'intuition GOAP (2026-09-08, veille A1).
    # Hermetique : fonction pure, plus deux passages par GOAPPlanner.plan avec
    # intuition_rank et les journaux remplaces par monkeypatch. Aucun reseau,
    # aucun service, aucune ecriture.
    "tests/nr/test_confiance_troisieme_etat_nr.py",
    # Fermeture d'un run vert par un commit (2026-09-08, demande owner).
    # Hermetique : decider_commit est pure, les fichiers vivent en tmp_path,
    # aucun git n'est lance par le test.
    "tests/nr/test_ci_fermeture_par_commit_nr.py",
    # Reprise du rattrapage U1 des depots de veille (2026-09-08).
    # Hermetique : fonctions pures, fichiers en tmp_path, aucun reseau.
    "tests/nr/test_veille_u1_reprise_nr.py",
    # Decidabilite du gain : une absence de mesure n'est pas un gain nul (2026-09-08).
    # Hermetique : verdicts purs + juger_module_avec_gain avec mesure, juge et
    # restauration remplaces par monkeypatch. Aucun test lance, aucun git.
    "tests/nr/test_gain_indecidable_nr.py",
    # Perimetre de mesure partage, extrait de forge_self_mutation (2026-09-08).
    # Hermetique : arborescence fabriquee en tmp_path, racine injectee.
    "tests/nr/test_tests_cibles_nr.py",
    # Perimetre elargi a la detection par IMPORT (2026-09-08) : le capteur par
    # conventions ratait 264 modules. Hermetique : arborescence en tmp_path.
    "tests/nr/test_perimetre_par_import_nr.py",
    # Les DEUX metriques de couverture, jamais fusionnees (2026-09-08).
    # Hermetique : arborescence en tmp_path, aucun scan du depot reel.
    "tests/nr/test_couverture_perimetre_nr.py",
    # Contrat de representation du seuil RAM (2026-09-13) : UNIT + INTEGRATION +
    # SIMULATION. Ne reveille pas le corps -- capteurs injectes, aucun service.
    "tests/nr/test_forge_promotion_queue_nr.py",
    # Generateur de tests d'appui : ne genere que pour ce qui s'importe, et NOMME
    # ce qu'il ne peut pas couvrir (2026-09-08). Hermetique : sonde remplacee.
    "tests/nr/test_generer_appui_nr.py",
    # Regeneration periodique de la couverture de mesure en NREM1 (2026-09-08) :
    # sans elle la mesure est une photo datee. Hermetique : handler appele
    # directement, mesure et generation remplacees par monkeypatch.
    "tests/nr/test_regeneration_perimetre_nr.py",
    # La boucle autonome emprunte le chemin FERME du juge (2026-09-08).
    # Hermetique : le juge est remplace par un double, aucune mutation reelle.
    "tests/nr/test_boucle_raccordee_gain_nr.py",
    # Organe REACTIF : un module neuf est instrumente au commit, pas au sommeil.
    # Hermetique : fonction pure sur des chemins fabriques.
    "tests/nr/test_post_commit_appui_nr.py",
    # Le circadien LIT ce que son ecrivain ECRIT (2026-09-08) : le fichier porte
    # `last_fired`, le lecteur cherchait `last_completed` — dette permanente sur un
    # corps sain. Hermetique : etats fabriques en tmp_path, chemin injecte.
    "tests/nr/test_circadian_etat_lu_nr.py",
    # Le capteur voit les tests d'appui (5e convention) et les imports DYNAMIQUES
    # (2026-09-08) : sans eux, 57 tests generes etaient invisibles a la metrique
    # qu'ils devaient faire monter. Hermetique : arborescence en tmp_path.
    "tests/nr/test_perimetre_appui_et_dynamique_nr.py",
    # La cellule WASM ne meurt plus en silence (2026-09-08) : racine derivee,
    # chemin decode, amorcage FATAL distinct de l'apoptose de cellule.
    # Hermetique : lit la source .ts, ne lance pas deno.
    "tests/nr/test_pyexec_amorcage_nr.py",
    # 2026-09-08. Deux gardes nes du meme incident : un patcheur avait rendu
    # app/forge_mcp_registry.py (CRITICAL_FILE, registre d'outils du hub)
    # NON PARSABLE, et le hub tournait encore sur son code en memoire -- la panne
    # n'aurait eclate qu'au restart suivant, ou la cause aurait ete cherchee dans
    # le restart. Le premier verrouille TOUT app/ et tools/ (~2400 fichiers, 13 s) ;
    # le second un module casse par un decoupage a moitie fait.
    # Purs : ils lisent des sources et parsent, ils n'executent aucun service.
    "tests/nr/test_modules_parsables_nr.py",
    "tests/nr/test_agent_hardware_imports_nr.py",
    # 2026-09-08. sandbox/tasks.db comptait 35 taches « done » dont QUATRE
    # portaient un resultat en echec : l'ecrivain posait le statut des qu'une
    # reponse revenait, sans regarder son contenu. TRANSPORT != APPLICATIF.
    # Pur : la fonction jugee est sans effet de bord et lit le catalogue M2M.
    "tests/nr/test_statut_tache_transport_vs_applicatif_nr.py",
    # 2026-09-08. Le chemin TEMP du sandbox etait calcule en dur sur DEUX sites,
    # et personne ne purgeait la zone (4112 fichiers, 0,55 Go dans le depot).
    # Pur : lecture de sources + AST, aucune ecriture, aucun service.
    "tests/nr/test_tmp_point_unique_nr.py",
    # 2026-09-08. Un refus d'admission annoncait « CPU 100 % » quand la machine
    # tenait 21-26 % : echantillon de 100 ms pris au demarrage d'une CI, et
    # sentinelle de fail-closed indiscernable d'une mesure. Zero trace dans
    # 8736 journaux. Pur : injection de la sante, aucun appel systeme.
    "tests/nr/test_admission_mesure_vs_sentinelle_nr.py",
    # E1 de la roadmap veille (2026-09-08), tire de litellm : un garde n'est
    # PROUVE que par deux assertions symetriques -- il mord sur ce qui doit etre
    # refuse, il laisse passer ce qui doit passer. Le depot porte deux gardes qui
    # n'avaient JAMAIS agi (frein INSULIN sans emetteur, intention du reclaimer :
    # 312,94 Go recharges en 7,6 j). Patron dans tests/nr/_patron_garde.py.
    "tests/nr/test_gardes_mordent_nr.py",
    # 2026-09-08, passe au VERT par l'executeur local WORKER_CODE : 41 symboles
    # metier utilises sans import, restes du decoupage de Nokido.py. Les 38
    # ambigus et 18 introuvables restent HORS contrat -- choisir entre deux
    # definitions ou enqueter sur un symbole absent n'est pas mecanique.
    "tests/nr/test_symboles_source_unique_nr.py",
    # 2026-09-08, defaut revele PAR la parallelisation : l'audit du corps a
    # produit son verdict complet puis l'a PERDU sur « database is locked »
    # pendant qu'une veille ingerait. Pur : base SQLite fabriquee, jamais la
    # vraie -- la premiere version de ce test visait la base de 22,8 Go.
    "tests/nr/test_audit_ingestion_reprise_nr.py",
    # M1 de la roadmap veille (2026-09-08), complement de E1 : E1 prouve qu'un
    # garde MORD, M1 prouve qu'un detecteur DETECTE, en lui injectant un defaut
    # connu. A trouve du premier coup que les gardes de securite tournent en
    # warn-only sous pytest (Nokido.env -> LAFORGE_ENV=dev via tests/conftest).
    "tests/nr/test_detecteurs_detectent_nr.py",
    "tests/nr/test_repli_interactif_meme_session_nr.py",
    # U1.1 (2026-09-11) : tout composant passe a React.createElement depuis `window`
    # doit etre FOURNI par un script que la page charge. Six orphelins cassaient le
    # rendu du Hub apres le HTML statique -- 58 839 caracteres de DOM, 47 ressources,
    # et AUCUN des six fetch /api/hub/* n'etait appele.
    # ⚠️ Ce NR avait ete commite (429a57f2c) SANS etre inscrit ici : il existait et
    # ne gardait rien. Un NR hors de cette liste ne protege aucune surface.
    "tests/nr/test_hub_bundle_window_bindings_nr.py",
    # U1.2 (2026-09-11) : un echec HTTP ne s'ecrit pas dans la valeur du VIDE.
    # Mesure au navigateur (tools/forge_ui_contrat_etats.py) : LOADING, DATA_VIDE et
    # ERROR rendaient UNE SEULE empreinte de DOM sur /api/hub/persona. Le NR juge la
    # source ET l'artefact servi -- le bundle n'est pas regenere depuis la source.
    "tests/nr/test_hub_erreur_distincte_du_vide_nr.py",
    # P0 worktree de preuve (2026-09-11) : un agent qui n'a rien pousse ne doit plus
    # pouvoir empecher de juger un sha deja publie. Mesure du jour : l'arbre partage
    # rendait CAPTURE=False avec 72 entrees bloquantes, le worktree de preuve bati
    # sur le MEME sha rend CAPTURE=True avec 0 entree. Le NR verrouille les DEUX
    # sens -- un arbre d'agent sale n'atteint pas la preuve, ET un intrus depose
    # dans la preuve la bloque -- car le premier sens seul ne distingue pas un
    # garde repare d'un garde desarme.
    "tests/nr/test_worktree_preuve_non_interference_nr.py",
    # Phase 3 (2026-09-11) : le captureur sait juger un worktree de preuve. Le test
    # anti-desarmement est le plus important du lot — il etait DEJA vert avant
    # l'implementation et doit le rester : sur un arbre de travail partage, un
    # fichier inattendu bloque toujours. Un juge devenu permissif n'est pas un juge
    # repare, c'est un garde supprime.
    "tests/nr/test_capture_sur_worktree_de_preuve_nr.py",
    # P0 (2026-09-11) : la destruction de l'environnement de preuve ne detruit pas
    # la preuve. Mesure de la CI de reference complete : GEN-00013.json avait ete
    # ecrit DANS le worktree jetable -- la preuve vivait a l'endroit exact qu'on
    # supprime apres l'avoir produite. Une preuve qui ne survit pas a son propre
    # contexte n'est pas une preuve, c'est une trace d'execution.
    "tests/nr/test_preuve_survit_au_worktree_nr.py",
    # Verse le 2026-09-21 EN MEME TEMPS que le test, apres un incident ou le hub
    # a ete tue DEUX fois par une sonde GET sans jeton : `rag_stats` faisait
    # trois balayages complets de la base de 25 Go en `async def`, donc dans la
    # boucle d'evenements. Le remede existait depuis le 2026-08-26 pour
    # `app/web_hub/app.py` ; `tools/nokido_hub.py` ne l'avait jamais recu.
    # PUR : lit l'AST du depot, n'ouvre aucun service et ne sonde aucun port --
    # sonder est precisement ce qui a couche le hub.
    "tests/nr/test_hub_pas_d_io_bloquante_dans_la_boucle_nr.py",
    # Verses le 2026-09-21, reclames par `test_suite_pure_ratchet_nr` -- qui a
    # mordu sur MON travail du jour : le premier avait ete commite (65ad62093)
    # sans etre declare ici, donc il ne tournait dans AUCUNE des deux CI. Meme
    # defaut que celui cite deux tours plus tot dans la meme session.
    #
    # Purs tous les deux : ils substituent `_CHEMIN` du ledger sur `tmp_path` et
    # n'ouvrent aucun service.
    #
    # Le second SORT du socle (`_exclusion_2026_09_21`), ou il etait inscrit
    # comme « ORPHELIN DE SON CODE » : son module `forge_agent_keys` n'existait
    # pas et il rendait 15 errors. La condition est LEVEE -- le module est livre
    # (4ea9c79ee) et le NR rend 24/24. Une exclusion dont la cause a disparu
    # n'est plus une exclusion, c'est un test qui ne protege rien.
    # test_verify_consulte_le_ledger_de_cles_nr.py RETIRE le 2026-09-21 : le
    # cablage qu'il verrouillait a ete DECABLE apres mesure. `decode` ne
    # consulte plus le ledger pour un `jkt` generique, parce qu'il ne recoit
    # aucune `credential_class` et ne peut donc pas distinguer une preuve de
    # possession EPHEMERE d'une cle d'identite DURABLE. Il passe au socle comme
    # SPECIFICATION PREPARATOIRE -- meme traitement que le contrat du ledger
    # avant que son module existe. 8 de ses 13 tests restent d'ailleurs VRAIS
    # (binding, ordre, bearer, AST) ; ils reviendront avec le rebranchement.
    "tests/nr/test_agent_keys_ledger_nr.py",
    # Verse le 2026-09-21 EN MEME TEMPS que le test. Trois routes faisaient
    # INSERT + commit() dans RAG/embeddings.db SANS authentification -- mesure
    # runtime, sonde non mutante : `POST /ingest/bulk {}` sans jeton rendait
    # 400 « expected array », donc le handler etait ATTEINT. C'etait le NEGATIF
    # de la directive du 19/09 : des ecrivains ANONYMES sur la base qui doit
    # CESSER DE RECEVOIR. Garde `_admin_tok_ok` REUTILISE, pas invente.
    # PUR : lit l'AST du depot, n'ouvre aucun service, ne sonde aucun port.
    "tests/nr/test_ingestion_exige_un_porteur_nr.py",
    # Verse le 2026-09-21 EN MEME TEMPS que le test. Garder /ingest/* ne
    # protege pas le RAG : `/api/watch/create` cree une chaine dont un noeud
    # (`IngestAgent`) y ecrit SANS passer par ces routes. Ce NR inventorie la
    # CAPACITE, pas les URL, et mord dans les deux sens.
    # PUR : lit l'AST du depot, n'ouvre aucun service, ne sonde aucun port.
    "tests/nr/test_ecriture_rag_chemins_connus_nr.py",
    "tests/nr/test_journal_porte_acteur_et_sujet_nr.py",
    "tests/nr/test_maitre_est_attribuable_nr.py",
    "tests/nr/test_trace_refus_admin_ecrit_vraiment_nr.py",
    "tests/nr/test_vue_audit_porte_la_provenance_nr.py",
    "tests/nr/test_gate_borne_dit_combien_nr.py",
    "tests/nr/test_maitre_porte_acteur_et_sujet_nr.py",
    "tests/nr/test_vue_compte_l_ecart_de_ring_nr.py",
    "tests/nr/test_network_history_lecture_bornee_nr.py",
    "tests/nr/test_mcp_servers_ne_relaie_pas_les_preferences_nr.py",
    # 2026-10-02 : importer le registre MCP ne charge plus torch (evaluate_intent -> forge_intent_risk).
    "tests/nr/test_registre_sans_torch_nr.py",
    "tests/nr/test_inbox_liaison_identite_nr.py",
    "tests/nr/test_inbox_ownership_cycle_nr.py",
    "tests/nr/test_contrat_credential_routes_forge_nr.py",
    "tests/nr/test_portee_demandee_et_accordee_nr.py",
    "tests/nr/test_docstring_adossee_a_son_code_nr.py",
    "tests/nr/test_frontmatter_okf_nr.py",
    # Ecrit par la delegation ANTIGRAVITY du 2026-09-22 et commite en 9634f18ba
    # SANS etre declare ici : il ne tournait donc NULLE PART — meme motif que
    # `test_inbox_ownership_route_nr` douze lignes plus bas, le meme jour.
    "tests/nr/test_wiki_openwiki_nr.py",
    # S19 du registre de securite, requalifie `A VERIFIER` -> `INSTRUIT` le
    # 2026-09-22 : la denylist AST n'est PAS la frontiere (4 formes d'aliasing
    # mesurees passantes) ; le confinement reel est le ring 2 + le fait que la
    # FORGE n'est exposee par aucune surface. Ce NR garde les trois portes.
    "tests/nr/test_forge_dynamique_confinement_nr.py",
    # C2.1 du registre : cliquet anti-aggravation sur les `with ThreadPoolExecutor`
    # dont le `.result(timeout=)` est une promesse que `__exit__` ne tient pas.
    "tests/nr/test_pool_timeout_promesse_non_tenue_nr.py",
    # Les artefacts de la campagne d'audit doivent rester conformes au contrat
    # machine du skill Cloudflare. Mesure du 2026-09-22 : aucun run ne l'etait,
    # et run-2 avait ete annonce a 0 erreur quatre jours plus tot.
    "tests/nr/test_audit_findings_conformes_au_skill_nr.py",
    # Un item de roadmap declare son ETAT, et l'absence de marqueur vaut OUVERT.
    # Liste BLANCHE : `[MESURE le ...]` ou `[DIRECTIVE OWNER]` qualifient sans clore.
    "tests/nr/test_roadmap_statut_declare_nr.py",
    # Service d'un harness endormi : la tache attend (pending), elle n'echoue pas.
    "tests/nr/test_harness_dependance_nr.py",
    # ACP : lecture bornee a la session, plus de repli sur le jeton MCP, sessions cloisonnees.
    "tests/nr/test_acp_lecture_bornee_jeton_sessions_nr.py",
    # L'applicateur de roadmap ecrit dans la zone ou vit la cle, valeurs JSON comprises.
    "tests/nr/test_roadmap_verif_appliquer_zones_nr.py",
    # Contrat de livrable a l'assignation ; offset et limit sur read action=file.
    "tests/nr/test_contrat_assign_et_read_fenetre_nr.py",
    # Une entree echouee ne compte plus comme livree pour depend_de.
    "tests/nr/test_dependances_entree_echouee_nr.py",
    # Le corps verifie et soigne ses signaux d'integrite ; l'owner ne recoit que les decisions.
    "tests/nr/test_integrite_attestation_effet_observe_nr.py",
    "tests/nr/test_coagulation_soin_integrite_nr.py",
    # Jeton par tentative et cloture conditionnee : un zombie n'ecrit ni ne clot apres reprise.
    "tests/nr/test_jeton_garde_tentative_nr.py",
    # tests_verts se juge par rejeu reel dans le worktree, plus sur la prose de l'agent.
    "tests/nr/test_juge_tests_verts_rejeu_nr.py",
    # [CLOS ...] nu (sans P0/P1/P2) se lit CLOS ; le prefixe de priorite devient optionnel.
    "tests/nr/test_etat_roadmap_clos_sans_prefixe_nr.py",
    # Finding E1 : la cle Gemini passe par le coffre, a chaque appel, et ne reste
    # pas dans l'environnement du processus apres l'appel.
    "tests/nr/test_cle_gemini_passe_par_le_coffre_nr.py",
    # N0.1 : `test_journaux_hors_verrou_rag_nr` est declare plus haut (bloc du
    # 2026-09-19) -- le redeclarer ici l'avait fait tourner deux fois et rougir
    # `test_PURE_TESTS_n_a_aucun_doublon` (CI 869f9de16).
    # Le GRAPHE entier lecteurs+ecrivains partage-t-il le meme point de bascule ?
    # Recense par ANALYSE du SQL, jamais par liste figee : une liste se perime en
    # silence et le garde se relit alors comme une couverture.
    "tests/nr/test_journaux_graphe_acces_nr.py",
    # L'attente de RAM ARRETE sur un refus d'authentification au lieu de boucler
    # (23 tentatives mesurees le 2026-09-22 sur un `unauthorized`).
    "tests/nr/test_ci_quand_ram_dispo_nr.py",
    # Le recenseur de modeles gratuits resout `nokido_agent` hors du depot (mort en
    # ModuleNotFoundError en job, 2026-09-23) ; le swarm ne compte plus une erreur 401
    # ni un vide comme une reponse, et dit INDETERMINE pour un binaire illisible.
    "tests/nr/test_free_tier_census_importe_ses_cles_nr.py",
    "tests/nr/test_cli_swarm_faux_succes_nr.py",
    # Pousser EXACTEMENT le sha certifie (ancetre de la branche), jamais la tete
    # avancee pendant la CI ni un sha etranger (2026-09-23).
    "tests/nr/test_push_sovereign_sha_certifie_nr.py",
    # Instrument AVANT/APRES du switch journaux : comptage sur fenetre, trois
    # etats (ABSENTE / ILLISIBLE jamais 0), lecture seule (2026-09-23).
    "tests/nr/test_mesure_journaux_nr.py",
    # La veille clone+ingest S'ARRETE (rc=5) sous 30 Go libres sur le volume reel
    # de la base (incident WAL 53 Go du 2026-09-01, decision owner 2026-09-23).
    "tests/nr/test_veille_clone_garde_disque_nr.py",
    # La retention ne purge QUE les veilles prouvees reussies ; une veille ratee
    # (failed, partial, stalled, degraded, empty) attend son rattrapage (2026-09-23).
    "tests/nr/test_purge_veille_epargne_les_ratees_nr.py",
    # conversation_log : surveille, jamais purge tant que rien n'est distille (owner 24/09).
    "tests/nr/test_conversation_log_jamais_purge_nr.py",
    # Worktrees de preuve de la CI : purge quotidienne PAR GIT (garde recents), owner 24/09.
    "tests/nr/test_purge_worktrees_de_preuve_nr.py",
    # Superviseur : jamais un second demarrage d'un service deja en cours (orphelins).
    "tests/nr/test_superviseur_pas_de_double_demarrage_nr.py",
    # Points d'entree des services : racine importable AVANT nokido_agent (6 services morts au boot).
    "tests/nr/test_points_d_entree_racine_avant_nokido_agent_nr.py",
    # Boucle de ressources du superviseur : aucun await non borne (vitalite figee 18 min, pool sature).
    "tests/nr/test_superviseur_boucle_ressources_non_bloquante_nr.py",
    # Service gele (disabled) jamais reveille par la regulation RAM ; QdrantSync gele (owner 24/09).
    "tests/nr/test_service_gele_jamais_reveille_par_la_ram_nr.py",
    # Chemins frequents sans balayage de la base RAG (veille lot_B_34, cause du P0 WAL).
    "tests/nr/test_chemin_chaud_sans_balayage_nr.py",
    # Detecteur de tests instables : N passes, verdict test par test sur JUnit (veille lot_C_01b).
    "tests/nr/test_nr_instables_nr.py",
    # Rappel de skill au moment ou elle s'applique, par les hooks deja cables (owner 14/10).
    "tests/nr/test_skill_hint_nr.py",
    # Le sync ne ressuscite plus une skill retiree et rafraichit ses anciens deploiements (14/10).
    "tests/nr/test_skill_sync_retires_nr.py",
    # M2M autonome hub <-> AGY : une demande de travail atteint l'executeur agy, sans copier-coller (14/10).
    "tests/nr/test_m2m_agy_travail_vers_executeur_nr.py",
    # Le relais du debat anti-regression ne se relance plus sur un courrier hors sujet (14/10).
    "tests/nr/test_m2m_relais_debat_hors_sujet_nr.py",
    # Frontmatters des skills : nom = dossier, pas de name: parasite ni de targets, description <= 350 (15/10).
    "tests/nr/test_skills_frontmatter_nr.py",
    # forge_provision_clients : un mode cible n'ecrit plus les jetons de tous les agents dans C:\tmp (15/10).
    "tests/nr/test_provision_clients_sans_fuite_nr.py",
    # Job harness : le cwd demande atteint le harness (codex lance dans C:\tmp le 15/10).
    "tests/nr/test_harness_job_cwd_nr.py",
    # Rotation des jetons : les variables HKCU existantes suivent le coffre (codex en 401 le 15/10).
    "tests/nr/test_rotation_propage_env_nr.py",
    # Outil memory : schemas reels (search/context/providers/tasks), jamais de LIKE plein-texte (15/10).
    "tests/nr/test_memory_tool_schema_nr.py",
    # Reglage L1 embed.batch_size : consommateur reel, type borne, mesure locale stricte (debat RSI 15/10).
    "tests/nr/test_l1_embed_batch_size_nr.py",
    # Le producteur d'auto-amelioration dit l'issue de chaque cycle (NO_SIGNAL...) dans l'audit (15/10).
    "tests/nr/test_producteur_annonce_son_issue_nr.py",
    # Une seule cle (sandbox/evolution.armed) arme juge ET applicateur ; le frein gagne toujours (15/10).
    "tests/nr/test_armement_cle_unique_nr.py",
    # Plafonds (50/24 h, 30 min) et reprise des actes interrompus de l'auto-amelioration (15/10).
    "tests/nr/test_plafonds_et_reprise_rsi_nr.py",
    # Calibrateur L1 (embed.batch_size) : propose +/-25 % borne, ne mute rien, l'applicateur juge (15/10).
    "tests/nr/test_calibrateur_l1_nr.py",
    # La cle d'armement porte une portee : `l1` n'ouvre que les reglages L1, jamais le code (15/10).
    "tests/nr/test_portee_cle_armement_nr.py",
    # Ouie de la membrane : depot de pair en quarantaine entendu, trie, memorise, signale ; jamais approuve (15/10).
    "tests/nr/test_pair_quarantaine_ecoute_nr.py",
    # 08/12 : audit du partage owner -- RBAC PTY et secret utilisateur fail-closed (F2, F5).
    "tests/nr/test_failles_partage_fail_closed_nr.py",
    # 08/12 : le docteur ne range plus un organe ENDORMI par le superviseur parmi les morts (31/38).
    "tests/nr/test_doctor_endormi_superviseur_nr.py",
    # 08/12 : /forge/doc-organes rend la doc de chaque organe (docstrings + statut superviseur), plus un tally.
    "tests/nr/test_doc_organes_vivante_nr.py",
    # 12/12 : /scan de la TUI dit « retirée » au lieu d'ouvrir la page morte :7400/recon.
    "tests/nr/test_tui_scan_retiree_nr.py",
    "tests/nr/test_postal_session_et_pairs_nr.py",
    "tests/nr/test_ui_campagne_contrats_alignes_nr.py",
    "tests/nr/test_prepush_audit_registre_nr.py",
    "tests/nr/test_admission_refuse_pendant_ci_nr.py",
    "tests/nr/test_ci_local_plafond_silence_nr.py",
    "tests/nr/test_ci_local_arbre_mortel_nr.py",
    "tests/nr/test_gate_run_python_chemin_nr.py",
    "tests/nr/test_hub_run_routes_origine_etrangere_nr.py",
    "tests/nr/test_admin_jwt_portee_obligatoire_nr.py",
    "tests/nr/test_jetons_agents_rafraichis_nr.py",
    "tests/nr/test_takehome_registre_ancre_et_modele_inconnu_nr.py",
    "tests/nr/test_import_sdk_hors_boucle_nr.py",
    "tests/nr/test_job_watch_battement_nr.py",
    "tests/nr/test_job_watch_ligne_a_ligne_nr.py",
    "tests/nr/test_conseil_multi_roles_nr.py",
    "tests/nr/test_pytest_jamais_le_vrai_coffre_identite_nr.py",
    "tests/nr/test_migrer_coffre_machine_vers_wcm_nr.py",
    "tests/nr/test_coffre_utilisateur_windows_nr.py",
    "tests/nr/test_bash_guard_message_commit_nr.py",
    "tests/nr/test_otel_desarme_sous_suite_nr.py",
    "tests/nr/test_trusted_profil_charge_nr.py",
    "tests/nr/test_pdh_sous_verrou_nr.py",
    "tests/nr/test_vectorisation_kaggle_tier_chaud_nr.py",
    # Cliquet de mutation : une surface inchangee reprend son resultat (accelerer la CI, 15/10).
    "tests/nr/test_mutation_ratchet_reprise_nr.py",
    # CI de reference en UN etage par defaut (tools/forge_ci_reference.py, 15/10).
    "tests/nr/test_ci_reference_un_etage_nr.py",
    # Le sens du hub : LENT (delai) n'est pas ABSENT (refus) ; le pouls departage (15/10).
    "tests/nr/test_sense_hub_lent_pas_tombe_nr.py",
    # Recherche web : SearXNG injoignable n'est pas « aucun resultat » (15/10).
    "tests/nr/test_web_search_erreur_n_est_pas_vide_nr.py",
    # Un acte clos n'est jamais lu orphelin, NR sur le chemin reel (1er acte L1, 15/10).
    "tests/nr/test_orphelin_lu_sur_forme_reelle_nr.py",
    # Le digest de veille caviarde sa matiere avant l'envoi cloud (pre_flight est binaire, 15/10).
    "tests/nr/test_digest_caviarde_avant_envoi_nr.py",
    # Fournisseur retire (gpt4o_github) dit sa raison, plus aucune route ; swarm = joignables seuls (15/10).
    "tests/nr/test_fournisseur_retire_et_joignables_nr.py",
    # Un /models PUBLIC (SambaNova, OpenRouter) ne prouve pas une cle et ne la rearme jamais (15/10).
    "tests/nr/test_catalogue_models_public_nr.py",
    # Audit ChatGPT 15/10 : /llm/activate et /service/start partagent la porte d'un service disabled.
    "tests/nr/test_reveil_llm_disabled_nr.py",
    # Audit ChatGPT 15/10 : le routeur rend le modele DEMANDE et le modele SERVI (UNKNOWN sinon).
    "tests/nr/test_router_modele_servi_nr.py",
    # Audit ChatGPT 15/10 : manifeste d'ingestion illisible = INDETERMINE, ecriture atomique, arret si non ecrit.
    "tests/nr/test_ingestion_manifeste_fail_closed_nr.py",
    # Audit ChatGPT 15/10 : un chunk de veille sans ligne rag_fts se compte et leve fts_desync.
    "tests/nr/test_veille_fts_ko_signale_nr.py",
    # Un acte RSI rend son service non evincable jusqu'au verdict (veto de sommeil borne, 15/10).
    "tests/nr/test_veto_sommeil_acte_nr.py",
    # Hooks et veilleur de jobs : sortie UTF-8 stricte, jamais cp1252 (audit des prompts, 15/10).
    "tests/nr/test_hooks_sortie_utf8_nr.py",
    # Le synchroniseur de skills lit le ring des CLI au registre vivant des identites (forge-core, 15/10).
    "tests/nr/test_skill_sync_ring_registre_nr.py",
    # Effecteur de soif : douleur chronique -> enquete bornee, close par le capteur seul (debat tour 3, Q4).
    "tests/nr/test_effecteur_soif_nr.py",
    # Consolidation de nuit : job detache borne, modele reveille puis decharge (debat tour 3, Q5).
    "tests/nr/test_consolidation_nuit_nr.py",
    # La remediation lit l'inventaire ACTUEL du faucheur d'orphelins (import mort depuis c2705bb03, 15/10).
    "tests/nr/test_remediation_orphelins_contrat_nr.py",
    # Audit ChatGPT workflow, corrige par AGY (15/10) : chainage intra-phase du pipeline, verdicts GOAP stricts
    # (ok:false = echec, illisible = UNKNOWN), plan_route raccorde a forge_workflow.ecrire_plan sur la voie DEPORT.
    "tests/nr/test_workflow_pipeline_chaining_nr.py",
    "tests/nr/test_goap_execution_verdicts_nr.py",
    "tests/nr/test_gate_plan_route_deport_nr.py",
    "tests/nr/test_workflow_submit_renomme_ecrire_plan_nr.py",
    # zAI : clef valide SANS solde ecartee des joignables, palier gratuit glm-4.5-flash en slot (15/10).
    "tests/nr/test_zai_palier_gratuit_nr.py",
    # Reprise durable : une activity rappelee avec d'autres entrees leve WorkflowDivergence (audit ChatGPT, 15/10).
    "tests/nr/test_workflow_durable_divergence_nr.py",
    # Instrument du cliquet de capacites : etiquette de journal != objet JSON (1re enquete de soif, AGY, 15/10).
    "tests/nr/test_matrice_forme_etiquette_journal_nr.py",
    # Registre MCP (derogation owner 15/10) : max_steps applique, web_search honnete, rag index lexical.
    "tests/nr/test_registre_contrats_15_10_nr.py",
    # Worktrees de preuve : purge SANS PERTE dans toutes les racines inscrites (owner 15/10).
    "tests/nr/test_worktrees_preuve_sans_perte_nr.py",
    # capacites-cliquet MESURE en CI de reference : matrice partagee transmise par NOKIDO_REGMATRIX (owner 9/11).
    "tests/nr/test_capacites_cliquet_matrice_partagee_nr.py",
    # Matrice modele x fournisseur mesuree par generation, et bascule de la meme famille (owner 15/10).
    "tests/nr/test_matrice_modele_fournisseur_nr.py",
    "tests/nr/test_bascule_par_matrice_nr.py",
    # Services runAs : sorties de l'enfant en UTF-8 (journal de l'executeur AGY illisible, 15/10).
    "tests/nr/test_runas_sorties_utf8_nr.py",
    # Secret migre et relu identique au coffre : la ligne en clair quitte Nokido.env (owner 15/10).
    "tests/nr/test_migration_retire_le_clair_nr.py",
    # Repli LLM local : une reponse VIDE fait passer au fournisseur suivant (curiosite 0 theme, 15/10).
    "tests/nr/test_llm_local_reponse_vide_nr.py",
    # Banc collectif : equipe contre modele seul a budget egal, gain seulement au-dela du bruit (15/10).
    # Decision owner 15/10 : le modele Gemini vient de l'APPELANT ; un GEMINI_MODEL global ne l'ecrase plus.
    "tests/nr/test_gemini_modele_de_l_appelant_nr.py",
    # Owner 16/10 : garde TDD « rouge d'abord » (registre des rouges du conftest + avertissement de governed_edit).
    "tests/nr/test_garde_tdd_rouge_dabord_nr.py",
    # Owner 16/10 (option a) : commandes a taper deposees par le hub, copiees par le tray (demander_ordre).
    "tests/nr/test_commandes_owner_nr.py",
    # Dette ui_audit_webhub_demo_residuelle (3) : postal DIT quand le registre live des agents manque.
    "tests/nr/test_postal_registre_seed_dit_nr.py",
    # Fait keeper_arrete_embedder_en_usage_sans_intention_20261015 (2) : ordres au superviseur attribuables.
    "tests/nr/test_ordres_superviseur_attribuables_nr.py",
    # Attribution complete via nokido_ensure_service : origine>agent + traceparent W3C jusqu'au superviseur.
    "tests/nr/test_ensure_service_ordre_attribue_nr.py",
    # Decision owner 16/10 « la mesure decide » : KPI premier passage de la CI de reference + RED cites.
    "tests/nr/test_kpi_methode_nr.py",
    # bb:active_bugs/tray_jamais_recharge_et_mode_dev_illisible_20261016 : mode DEV lisible, tray recharge.
    "tests/nr/test_mode_dev_lisible_par_le_tray_nr.py",
    "tests/nr/test_tray_se_recharge_sur_code_perime_nr.py",
    # bb:active_bugs/secu_secrets_cloud_lus_dans_env_37_fichiers_geles_20261016 : jeton du hub au coffre d'abord.
    "tests/nr/test_jetons_hub_coffre_d_abord_nr.py",
    # Decision owner 16/10 : juge d'assertions qualifie (routeur, debate), backend inconnu refuse.
    "tests/nr/test_juge_qualifie_nr.py",
    # Owner 16/10 « pas vu les veilles avec crawl4ai » : une veille --urls refuse sans navigateur (Poka-Yoke).
    "tests/nr/test_veille_refuse_sans_navigateur_nr.py",
    # Gate recidive 16/10 : le keeper dit combien de processus il n'a pas pu lire (UNKNOWN != NO).
    "tests/nr/test_keeper_illisibles_dits_nr.py",
    # Essai partage n°2 (16/10) : RED de Claude, code d'AGY -- un juge de code muet rend NON NOTE, jamais 0.5.
    "tests/nr/test_juge_de_code_non_note_nr.py",
    # Essai partage n°3 (16/10) : lot 1, les cles fournisseurs se lisent au coffre d'abord (3003cb6ec).
    "tests/nr/test_cles_fournisseurs_coffre_d_abord_nr.py",
    # Secu 16/10 : une cle geree et morte (resolve -> (True, None)) fait sauter le fournisseur, jamais un repli env.
    "tests/nr/test_rotation_cle_morte_saute_le_fournisseur_nr.py",
    # Mesure 16/10 : PhenomBuffer aveugle se disait « calme » 60/60 cycles (capteurs illisibles = UNKNOWN, pas repos).
    "tests/nr/test_phenom_aveugle_ne_se_dit_pas_calme_nr.py",
    # Owner 16/10 « tu devrais etre sur des identites ? » : tuer exige une propriete prouvee (CONTROL != OWNERSHIP).
    "tests/nr/test_identite_propriete_avant_kill_nr.py",
    # GO owner 16/10 « refus au-dela » : disjoncteur d'impulsion + anti-polling (RED Claude, code AGY 463637989).
    "tests/nr/test_gate_rafale_et_polling_nr.py",
    # 16/10 : le mode observer journalise ce qu'il aurait refuse (RED Claude, code AGY 8f0309407).
    "tests/nr/test_gate_journal_observer_nr.py",
    # 16/10 : executeur Mistral Vibe partie 1 -- arguments bornes, capacite mesuree (RED Claude, code AGY 0a43efdae).
    "tests/nr/test_executeur_vibe_nr.py",
    # 16/10 : Vibe partie 2 -- binaire absolu dans le harness, job harness borne (RED Claude, code AGY bcf91b156).
    "tests/nr/test_executeur_vibe_harness_nr.py",
    # 16/10 : la passe de nuit juge avec le routeur, juge qualifie mesure 42 paires (RED Claude, code AGY 16b2912a2).
    "tests/nr/test_consolidation_nuit_juge_routeur_nr.py",
    # 16/10 : Vibe partie 3 -- plancher MISTRAL, aiguillage par helpers (refactor du clone), service coupe.
    "tests/nr/test_executeur_vibe_aiguillage_nr.py",
    # 16/10 : une seule admission pour MCP run_job ET POST /admin/run_job (trou signale par claude.ai).
    "tests/nr/test_admission_job_deux_voies_nr.py",
    # 16/10 : la CI de reference joue ses etages sous bail de priorite, identite CI_REFERENCE ring 2 (forme a).
    "tests/nr/test_ci_reference_sous_bail_nr.py",
    # 16/10 : commande owner intacte au presse-papier (journal local, jamais caviardee) et prete pour PowerShell.
    "tests/nr/test_commandes_owner_texte_intact_nr.py",
    # 16/10 : Vibe parle au hub MCP sous VIBE_HEADLESS, jeton injecte par le harness, config sans jeton (owner).
    "tests/nr/test_vibe_authentifie_mcp_nr.py",
    # 16/10 : lanceur owner nokido_vibe (VIBE_CLI, jeton au seul processus) + config utilisateur sans jeton.
    "tests/nr/test_lanceur_vibe_nokido_nr.py",
    # 16/10 : le hub se presente aux clients MCP sous le nom Nokido-Hub (Vibe affichait LaForge-Hub).
    "tests/nr/test_hub_se_presente_sous_le_nom_nokido_nr.py",
    # 16/10 : le recenseur des offres gratuites sonde des modeles NOMMES (--cible), trois etats.
    "tests/nr/test_census_cible_nr.py",
    # 16/10 : un cache non inscriptible ne jette plus la reponse d'Artificial Analysis (cause des « 0 modele »).
    "tests/nr/test_aa_cache_illisible_ne_jette_pas_les_donnees_nr.py",
    "tests/nr/test_routeur_ecarte_injoignables_prouves_nr.py",
    "tests/nr/test_lifecycle_ecriture_authentifiee_nr.py",
    "tests/nr/test_executeur_part_d_alpha_nr.py",
    "tests/nr/test_verdict_automatique_nr.py",
    "tests/nr/test_hub_impulsion_par_est_sonde_nr.py",
    "tests/nr/test_roadmap_arbre_page_nr.py",
    "tests/nr/test_plan_puct_v2_nr.py",
    "tests/nr/test_process_inventory_perdus_comptes_nr.py",
    "tests/nr/test_pointeur_fichier_symbole_nr.py",
    "tests/nr/test_acp_veille_de_silence_nr.py",
    "tests/nr/test_proxy_tools_intacts_nr.py",
    "tests/nr/test_executeur_emet_transient_nr.py",
    "tests/nr/test_hamilton_pause_avant_arret_nr.py",
    "tests/nr/test_circadien_tir_par_fenetre_nr.py",
    "tests/nr/test_jeton_jamais_journalise_nr.py",
    "tests/nr/test_offline_trainer_pont_py314t_nr.py",
    "tests/nr/test_free_tier_429_persistant_nr.py",
    "tests/nr/test_harness_resultat_caviarde_nr.py",
    "tests/nr/test_agy_reponse_vide_nr.py",
    "tests/nr/test_ci_resume_ruff_nr.py",
    "tests/nr/test_requetes_directes_8099_bornees_nr.py",
    "tests/nr/test_swarm_graphe_nr.py",
    "tests/nr/test_bus_taches_publiees_nr.py",
    "tests/nr/test_bus_m2m_frame_nr.py",
    "tests/nr/test_registre_unifie_free_tier_nr.py",
    "tests/nr/test_roadmap_arbre_hors_etats_globaux_nr.py",
    "tests/nr/test_archive_chiffree_flux_nr.py",
    "tests/nr/test_graph_viz_lisible_nr.py",
    "tests/nr/test_archive_tables_ombre_fts_nr.py",
    "tests/nr/test_dependance_py7zr_declaree_nr.py",
    "tests/nr/test_roadmap_arbre_dependances_nr.py",
    "tests/nr/test_roadmap_carte_dependances_nr.py",
    "tests/nr/test_arene_chemin_promotion_nr.py",
    "tests/nr/test_crawl4ai_a_la_demande_nr.py",
    "tests/nr/test_reaffectation_hedoniste_observee_nr.py",
    # Ordre hedoniste ARME sur la mesure tasks.db (14 j, panne fournisseur neutre). Pur : tasks.db temporaire.
    "tests/nr/test_ordre_hedoniste_arme_mesure_nr.py",
    "tests/nr/test_hamilton_classe_spawn_nr.py",
    "tests/nr/test_hamilton_reconcile_classe_nr.py",
    "tests/nr/test_cliquet_racine_donnees_nr.py",
    "tests/nr/test_hamilton_job_classe_differable_nr.py",
    "tests/nr/test_matrice_consomme_census_nr.py",
    "tests/nr/test_codemod_muets_nr.py",
    "tests/nr/test_hamilton_reconcile_au_boot_nr.py",
    "tests/nr/test_lora_extracteur_citations_nr.py",
    "tests/nr/test_lora_citations_ask_nr.py",
    "tests/nr/test_roadmap_portes_groupees_nr.py",
    "tests/nr/test_trace_import_nr.py",
    "tests/nr/test_faux_succes_livraison_sans_pollution_nr.py",
    "tests/nr/test_garde_threads_fuyants_nr.py",
    "tests/nr/test_dist_promotion_sans_pollution_nr.py",
    "tests/nr/test_budget_interne_couvert_nr.py",
    "tests/nr/test_port_reconcile_signal_traite_nr.py",
    "tests/nr/test_docker_agent_conteneurs_projet_laforge_nr.py",
    "tests/nr/test_post_commit_etapes_survivent_nr.py",
    "tests/nr/test_cliquet_cartes_derivees_nr.py",
    "tests/nr/test_lora_palier2_registre_nr.py",
    "tests/nr/test_executeur_panne_cli_nr.py",
    "tests/nr/test_vibe_modele_census_nr.py",
    "tests/nr/test_active_inference_lecture_unique_nr.py",
    "tests/nr/test_preflight_panne_n_est_pas_feu_vert_nr.py",
    "tests/nr/test_pair_boite_au_nom_nr.py",
    "tests/nr/test_curiosite_capteur_illisible_nr.py",
    "tests/nr/test_eval_fitness_baseline_inconnue_nr.py",
    "tests/nr/test_metacognition_mention_n_est_pas_echec_nr.py",
    "tests/nr/test_transient_caviarde_et_vide_cite_429_nr.py",
    "tests/nr/test_reconcile_sans_effet_de_bord_nr.py",
    "tests/nr/test_pages_ui_sans_jeton_nr.py",
    "tests/nr/test_regulation_journal_et_stabilite_nr.py",
    "tests/nr/test_write_retry_compte_les_verrous_nr.py",
    "tests/nr/test_differable_sans_mesure_prouvee_nr.py",
    "tests/nr/test_stop_decision_owner_prose_nr.py",
    # test_census_essaim_cloud_nr.py : RED 1da121b2a sans GREEN -- inscrit au GREEN (CI de reference e6642dcf1 : 5 rouges).
    "tests/nr/test_provenance_des_reveils_nr.py",
    "tests/nr/test_provenance_registres_nr.py",
    "tests/nr/test_isolation_reveils_et_registres_nr.py",
    "tests/nr/test_executeur_reaffecte_nr.py",
    "tests/nr/test_gardes_hub_phase2_nr.py",
    "tests/nr/test_introspect_consultation_par_domaine_nr.py",
    "tests/nr/test_veille_composants_declenchee_nr.py",
    "tests/nr/test_demandes_owner_jamais_perdues_nr.py",
    "tests/nr/test_juge_lit_le_contenu_livre_nr.py",
    "tests/nr/test_juge_artefact_workdir_nr.py",
    "tests/nr/test_lanceur_session_avec_jeton_nr.py",
    "tests/nr/test_capture_sans_perte_nr.py",
    "tests/nr/test_regle_d_or_tools_nr.py",
    "tests/nr/test_whoami_scores_vivants_nr.py",
    "tests/nr/test_quarantaine_levee_relance_nr.py",
    "tests/nr/test_cle_de_garde_identite_prouvee_nr.py",
    "tests/nr/test_worktree_marqueur_identite_dit_nr.py",
    "tests/nr/test_contention_workdir_reporte_nr.py",
    "tests/nr/test_harness_delai_depuis_le_demarrage_nr.py",
    "tests/nr/test_vibe_mode_programmatique_nr.py",
    "tests/nr/test_executeur_opencode_instances_nr.py",
    "tests/nr/test_executeur_quota_fournisseur_nr.py",
    "tests/nr/test_acp_opencode_instance_nr.py",
    "tests/nr/test_veille_changelogs_flux_natifs_nr.py",
    "tests/nr/test_capsule_annexe_par_pointeur_nr.py",
    # 17/10 -- substrat d'orchestration : claim par sujet (RFC 7519/8693), OpenCode (modelId, relance, choix du modele),
    # suspension cablee, ring des pairs en relecture, bail de mission des delegations longues.
    "tests/nr/test_reclamation_par_sujet_prouve_nr.py",
    "tests/nr/test_opencode_modele_et_relance_nr.py",
    "tests/nr/test_opencode_choix_du_modele_nr.py",
    "tests/nr/test_repli_hors_executeur_suspendu_nr.py",
    "tests/nr/test_ring_des_pairs_relecture_nr.py",
    "tests/nr/test_delegation_longue_signale_sa_progression_nr.py",
    "tests/nr/test_delegation_declare_son_travail_au_superviseur_nr.py",
    # 17/10 soir -- moindre privilege : une instance OpenCode recoit la seule cle de SON fournisseur ; les pairs web
    # lisent le VIVANT (fichiers suivis d'alpha, ring <= 2, exclusions), plus le dist public perime.
    "tests/nr/test_opencode_cle_du_seul_fournisseur_nr.py",
    "tests/nr/test_pair_lire_vivant_nr.py",
    # 17/10 soir -- l'effort de raisonnement de Codex suit la taille de la tache (quota Free : >= 9 %/mois par reponse).
    "tests/nr/test_codex_effort_selon_taille_nr.py",
    # 17/10 soir (P2) -- le guetteur de tache lit progress_at avant de crier FIGEE : STALE n'est pas DEAD.
    "tests/nr/test_guetteur_tache_lit_le_progres_nr.py",
    # 17/10 soir -- exception d'ESSAI aux sous-agents Claude : armee par l'owner, bornee, econome, mesuree.
    "tests/nr/test_tool_gate_essai_sous_agents_nr.py",
    "tests/nr/test_tool_gate_chantier_actif_nr.py",
    "tests/nr/test_ci_reference_lot0a_nr.py",
    "tests/nr/test_chantier_actif_hub_nr.py",
    "tests/nr/test_etage0_nr.py",
    "tests/nr/test_registre_cliquets_nr.py",
    # 12/12 -- SPEC constitution rev3 : L0 (mesure des hooks sous l'owner, EXG-C03) et L1 (gate fail-closed, EXG-C01).
    "tests/nr/test_hooks_mesure_owner_nr.py",
    "tests/nr/test_tool_gate_fail_closed_nr.py",
    "tests/nr/test_dev_mode_attestation_nr.py",
    "tests/nr/test_aucun_chemin_de_profil_suivi_nr.py",
    "tests/nr/test_personas_sante_gelees_nr.py",
    "tests/nr/test_gateway_identite_prouvee_nr.py",
    "tests/nr/test_compose_images_epinglees_nr.py",
    "tests/nr/test_chemins_profil_contenu_nr.py",
    "tests/nr/test_spatial_cache_sans_pickle_nr.py",
    "tests/nr/test_sandbox_env_et_clawhub_nr.py",
    "tests/nr/test_web_service_sans_shell_nr.py",
    "tests/nr/test_run_python_sans_override_env_nr.py",
    "tests/nr/test_compte_exec_sans_coffre_nr.py",
    "tests/nr/test_garde_fou_sante_contrat_nr.py",
    "tests/nr/test_audit_copilot_sql_exec_nr.py",
    "tests/nr/test_secrets_ci_environnement_nr.py",
    # 17/10 soir -- tache [local] : Ollama en loopback, enabled_providers ferme, 0 jeton cloud (quotas forts preserves).
    "tests/nr/test_opencode_tache_locale_nr.py",
    # 17/10 nuit -- quota gratuit epuise : une relance sur repli_modele, dite (owner : quota openrouter puis bascule).
    "tests/nr/test_opencode_repli_sur_quota_nr.py",
    # 17/10 nuit -- digestion conv : hash sha256 + dedup de contenu a l'insertion (cause racine des doublons du 14/10).
    "tests/nr/test_conv_hash_rempli_nr.py",
    "tests/nr/test_executeur_ne_committe_jamais_le_marqueur_nr.py",
    # Demande owner R7 b623ecc7915c : le pre-commit bloque transitoires, verrous orphelins, marqueur de worktree.
    "tests/nr/test_precommit_bloque_les_transitoires_nr.py",
    # Mesure 15/10 (wj_fc7e31285b) : le verdict d'un job de veille se recalcule quand sa chaine termine.
    "tests/nr/test_job_veille_clos_quand_chaine_terminee_nr.py",
    # Client Gemini web (AGY, integre le 15/10) : surface figee, https, origine controlee, PKCE nettoye.
    "tests/nr/test_gemini_web_pair_client_nr.py",
    # Decision owner 15/10 : constantes du corps exposees au MCP en LECTURE SEULE (outil dynamique).
    "tests/nr/test_constantes_du_corps_lecture_seule_nr.py",
    # Decision owner 15/10 (modele Gemini selon l'appelant) : les 4 lecteurs vivants corriges par AGY.
    "tests/nr/test_gemini_bridge_modele_appelant_nr.py",
    "tests/nr/test_litellm_connector_modele_appelant_nr.py",
    "tests/nr/test_gemini_poll_daemon_modele_appelant_nr.py",
    "tests/nr/test_after_model_hook_modele_appelant_nr.py",
    # Decision owner 15/10 : Nokido porte Lean (amorce formel/ d'AGY, juge, boucle, provisionnement dans runtime/).
    "tests/nr/test_lean_conformite_harness_nr.py",
    "tests/nr/test_lean_verify_nr.py",
    "tests/nr/test_lean_prove_nr.py",
    "tests/nr/test_lean_provision_nr.py",
    # Decision owner 15/10 « les deux » : Promptfoo compare les voies de la matrice, cles gardees au coffre.
    "tests/nr/test_promptfoo_pont_nr.py",
    # STALE != DEAD : la reprise des noeuds de chaine exige un processus PROUVE mort (pid + heure de creation).
    "tests/nr/test_noeud_running_orphelin_nr.py",
    # Demande owner 15/10 : le tray montre le mode DEV, les agents vivants avec leur provenance, les ordres recents.
    "tests/nr/test_tray_agents_provenance_ordres_nr.py",
    # Provenance d'un agent MESUREE par le hub (IP du client, reseau), jamais declaree par l'agent (15/10).
    "tests/nr/test_hub_presence_provenance_mesuree_nr.py",
    # Sonde commune : un catalogue de modeles se lit sous data/models/results/items, pas sous un seul format.
    "tests/nr/test_endpoint_commun_formes_nr.py",
    # L'accuse de notify rend le frame archive et le destinataire reel (derogation owner 15/10, plainte de Codex).
    "tests/nr/test_notify_rend_le_frame_nr.py",
    # Pack natif (15/10) : l'arbre publie lui-meme ; un essentiel absent refuse le pack, bge-m3 local seul.
    "tests/nr/test_pack_natif_couverture_nr.py",
    # Banc HumanEval : un quota JOURNALIER epuise arrete le run et compte les non-joues (banc 164 du 15/10).
    "tests/nr/test_humaneval_arret_quota_journalier_nr.py",
    # Compte d'execution DECLARE par le script et verifie a l'appel, relais compris (owner 15/10 : « pour de bon »).
    "tests/nr/test_gate_compte_declare_nr.py",
    # Aucune charge de l'agent pendant une CI de reference : temoin pose par forge_ci_reference, mure par le gate.
    "tests/nr/test_gate_ci_en_cours_nr.py",
    # Surface swarm : le participant litellm attend l'ask asynchrone (une coroutine rendue perdait toute la session).
    "tests/nr/test_swarm_litellm_attend_nr.py",
    # Bail de mission : reprise unique avec checkpoint, abandon apres plafond (veille lot_B_25).
    "tests/nr/test_tache_bail_expire_reprise_nr.py",
    # Aucun outil ne passe --no-verify a git : le pre-commit porte le scan de secrets (veille lot_C_03).
    "tests/nr/test_aucun_outil_ne_contourne_les_hooks_git_nr.py",
    # Soupape anti-perte etroite : ts/ps1 derogeables nommement et traces, secrets jamais (owner 24/09).
    "tests/nr/test_git_gate_soupape_etroite_nr.py",
    # Phase health > 90 s : l'audit des journaux n'arpente plus les copies de depot (87 s mesurees).
    "tests/nr/test_health_journaux_sans_copies_de_depot_nr.py",
    # Alertes de version : identite canonique depuis la source, securite lue, lecture seule (veille lot_C_06).
    "tests/nr/test_watch_alerts_identite_canonique_nr.py",
    # Veille : une ingestion non prouvee ne marque plus « vu » ; refus HTTP sans ecriture directe (C_06b).
    "tests/nr/test_rss_watcher_ne_perd_plus_d_alerte_nr.py",
    # Health : ports de la fusion multi-capteurs sondes en parallele (18 s de serie), semantique inchangee.
    "tests/nr/test_fusion_ports_sondes_en_parallele_nr.py",
    # Usage fournisseurs : un compte fait par tokenizer local s'enregistre ESTIMATED, jamais REPORTED.
    "tests/nr/test_usage_provider_estime_n_est_pas_rapporte_nr.py",
    # Health : smoke HTTP des services en parallele (8 s de serie), issues up/auth/erreur inchangees.
    "tests/nr/test_health_services_http_en_parallele_nr.py",
    # UI : la campagne ui-acceptance ouvre chaque vue du menu de l'application hub (jamais visitee avant).
    "tests/nr/test_ui_campagne_couvre_les_vues_hub_nr.py",
    # UI : la page /epistemic rend les memes faits sans parcourir rag_chunks (index non selectif `active`).
    "tests/nr/test_epistemic_page_sans_balayage_nr.py",
    # TUI multi-CLI : l'aide F1 / /help n'est plus effacee en < 1 s par la boucle de statut.
    "tests/nr/test_tui_aide_reste_visible_nr.py",
    # UI :8766 : ids accedes presents (#sdot), polices servies (/static/fonts), refus MCP dit.
    "tests/nr/test_pages_ui_8766_saines_nr.py",
    # TUI : chaque raccourci ctrl+<lettre> est emis ET decode tel quel par un vrai terminal (Ctrl+M = Entree).
    "tests/nr/test_tui_raccourcis_atteignables_nr.py",
    # Vue persona : le bouton ne promet pas une revocation qu'il ne fait pas (« Masquer », bundle servi compris).
    "tests/nr/test_hub_persona_masquer_nr.py",
    # Sonde headless des TUI (instrument de preuve de la TUI v13 sous trusted_script) : trois etats.
    "tests/nr/test_forge_tui_sonde_nr.py",
    # TUI v13 : RAG via le hub (decision owner 1), plus de chargement de toute la base au montage.
    "tests/nr/test_tui_rag_via_hub_nr.py",
    # Page /rag : instantane de la phase health (age expose), plus 17 s de comptages par chargement.
    "tests/nr/test_rag_stats_instantane_nr.py",
    "tests/nr/test_opencode_web_ferme_nr.py",
    # 2026-09-25 : passerelle :7777, voie outils — le modele DEMANDE est servi s'il est mesure
    # APPELLE, sinon refus nomme (plus de qwen impose) ; pare-feu sur tout ce qui part et revient.
    "tests/nr/test_passerelle_voie_outils_nr.py",
    # 2026-09-25 : TUI 13.6 (tools/nokido_tui.py) -- au lancement REEL, app/tui_adapters etait
    # introuvable et avale : PTY SSH et slash v13.6 morts sans un mot. Charges, et absence dite.
    "tests/nr/test_tui_136_adaptateurs_nr.py",
    # 2026-09-25 : couche « squashed » du detecteur d'injection -- ecart BORNE entre les deux
    # mots (le prompt systeme d'opencode etait bloque pour un .gitignore suivi d'« instructions »).
    "tests/nr/test_squashed_ecart_borne_nr.py",
    # 2026-09-25 : forge_network ne charge plus scapy (Npcap) a l'import -- la TUI v13 restait
    # figee dans `load_winpcapy` avant tout affichage (bridge :7440).
    "tests/nr/test_network_scapy_paresseux_nr.py",
    # 2026-09-25 : TUI v13 servie par le bridge -- la purge du demarrage retirait `__main__`
    # (OSError « source code not available » dans Textual), puis un appel a un accesseur
    # disparu (forge_prefect.get_prefect_manager) ; et le journal du lanceur :7400 se refermait
    # a chaque rafraichissement (3 s).
    "tests/nr/test_purge_garde_main_nr.py",
    "tests/nr/test_prefect_manager_appel_vivant_nr.py",
    "tests/nr/test_launcher_journal_survit_refresh_nr.py",
    # 2026-09-25 : SovereignMembrane en mode REVERSIBLE (pseudonymisation de la passerelle,
    # decision owner) + NoiseGuardian (deanonymize inverse, alias en collision).
    "tests/nr/test_membrane_reversible_nr.py",
    # 2026-09-25 : /forge/feed -- mojibake FIGE dans la source (ðŸ§ ) et heure UTC affichee brute.
    "tests/nr/test_portail_sans_mojibake_nr.py",
    # 2026-09-25 : sonde tool-call -- modeles FORTS designes (--modeles, fusion au rapport) et
    # 429 = NON_MESURE (Groq gratuit plafonnait opencode a 8 000 jetons/min).
    "tests/nr/test_tool_call_probe_modeles_nr.py",
    # 2026-09-25 : ce qu'un agent EXECUTE par le hub (run, governed_edit...) est lisible apres
    # coup -- journal des actes, caviarde, borne ; l'audit MCP coupait tout a 80/120 caracteres.
    "tests/nr/test_journal_actes_agents_nr.py",
    "tests/nr/test_token_usage_appel_alertant_compte_nr.py",
    "tests/nr/test_acces_ssh_au_coffre_nr.py",
    "tests/nr/test_soif_bloquee_par_dependance_nr.py",
    "tests/nr/test_veille_modele_vivant_nr.py",
    "tests/nr/test_soif_choisit_son_traitement_nr.py",
    "tests/nr/test_soif_examen_a_la_demande_nr.py",
    "tests/nr/test_soif_veto_sommeil_examen_nr.py",
    # 02/12 (soif, banc de pertinence) : NR du banc soif_pertinence — observation seule,
    # UNKNOWN jamais sain, matrice de confusion (faux positifs / faux negatifs / abstentions),
    # jeu de calibration versionne (>= 40 questions).
    "tests/nr/test_soif_banc_pertinence_nr.py",
    # Soif lot B (2026-10-02) : AVEUGLE_PARTIEL, cycle de vie des lacunes (fermeture par remesure
    # du meme instrument, IRRESOLUE owner seulement), plafond algedonique par fenetre, etalonnage gele.
    "tests/nr/test_soif_lot_b_nr.py",
    "tests/nr/test_effecteurs_du_tri_nr.py",
    "tests/nr/test_docs_deportes_hors_audit_nr.py",
    "tests/nr/test_medecin_lit_les_examens_nr.py",
    "tests/nr/test_critique_exige_deux_sondes_nr.py",
    "tests/nr/test_capteur_ram_superviseur_nr.py",
    "tests/nr/test_tri_des_experiences_nr.py",
    # 2026-09-25 : une EMISSION (status=CALL) n'est pas une issue -- groq/mistral lus « 0 % » alors
    # que leur reponse (ligne IN du canal CLOUD) n'atteint jamais execution_traces.
    "tests/nr/test_trace_mining_emission_n_est_pas_une_issue_nr.py",
    # 2026-09-25 : l'ISSUE d'un appel fournisseur atteint execution_traces (ligne IN du canal CLOUD),
    # un statut illisible est INCONNU (jamais OK), et l'echec du fournisseur s'ecrit comme sa reussite.
    "tests/nr/test_trace_sidecar_issue_cloud_nr.py",
    "tests/nr/test_proxy_journalise_echec_fournisseur_nr.py",
    # 2026-09-25 : le capteur d'intentions non tenues lit une liste BLANCHE de docs d'intention
    # (105 « ecarts » de 53 sources -> 21 de 12 docs) ; une ancienne mention n'est jamais RESOLU.
    "tests/nr/test_unmet_intention_liste_blanche_nr.py",
    # 2026-09-25 : cascade epuisee par la CAPACITE -> repli AGY puis Claude Code (fournisseurs declares
    # du proxy) ; jamais apres un refus de garde (DLP, injection, SecretGuard).
    "tests/nr/test_router_repli_oauth_capacite_nr.py",
    # 2026-09-26 : un tour assistant VIDE n'entre plus dans le fil (il faisait rendre 400 a tous les
    # appels suivants du fil -- swarm P1 bis).
    "tests/nr/test_proxy_fil_sans_tour_vide_nr.py",
    # 2026-09-26 (veille RSI) : l'evaluateur est hors de portee d'une mutation, et le gain exige une
    # non-regression PAR test (reparer 2 tests et en casser 1 n'est pas une amelioration).
    "tests/nr/test_juge_evaluateur_hors_portee_nr.py",
    # 2026-09-26 : des moteurs SearXNG muets ne se lisent pas comme un web vide (4/4 veilles de la
    # soif « no results » sans erreur) -- erreur nommee, repli academique.
    "tests/nr/test_veille_moteurs_muets_nr.py",
    # 2026-09-26 (veille RSI) : le gain d'une generation est un verdict de PARETO -- ajouter des
    # modules sans couverture n'est plus une victoire.
    "tests/nr/test_generation_fitness_pareto_nr.py",
    # Frein AUTOMATIQUE sur recul de capacite hors bande (meme cle de dimension), abstention dite
    # sur mesure illisible ; forge_capability_benchmark lit les capacites mesurees (2026-10-02).
    "tests/nr/test_frein_auto_capacite_nr.py",
    # 2026-09-26 (veille RSI, P7) : le registre d'evolution est CHAINE ; une entree reecrite,
    # supprimee ou inseree se detecte.
    "tests/nr/test_registre_evolution_chaine_nr.py",
    # 2026-09-26 (fiche V3) : une page arXiv /abs/ est re-sourcee en /html/ (article, pas resume).
    "tests/nr/test_veille_arxiv_html_nr.py",
    # 2026-09-26 : la veille respecte le GEL (INSERT OR REPLACE le levait) et ecarte le hors sujet en le disant.
    "tests/nr/test_veille_gel_et_pertinence_nr.py",
    # 2026-09-26 : la suite pure passe sa liste par fichier @ (815 tests = 34 714 car. > 32 767, WinError 206).
    "tests/nr/test_ci_suite_pure_ligne_de_commande_nr.py",
    # 2026-11-05 : un worker mort dit quel test et, si c'est os._exit, quelle pile.
    "tests/nr/test_vol_worker_ci_nr.py",
    # 2026-09-26 : une duree (`_S`/`_MS`/`_SECONDS`) n'est pas un secret pour la regle secret-from-env.
    "tests/nr/test_golden_secret_env_duree_nr.py",
    # 2026-09-26 (owner) : les cliquets golden-rules + duplication sont joues au PRE-PUSH, sur le SHA pousse.
    "tests/nr/test_prepush_cliquets_nr.py",
    # 2026-09-26 (owner) : un changement de modele ou de CLI rappelle l'audit de prompts au demarrage, jusqu'a acquittement.
    "tests/nr/test_session_start_rappel_audit_nr.py",
    # 2026-09-26 : --sortie relatif de la mesure pip-audit resolu contre le depot (NREM1 lisait un echec).
    "tests/nr/test_pip_audit_sortie_relative_nr.py",
    # Sauvegarde : cle hors des arguments (py7zr en processus), cible fixe E:, meme volume ecarte.
    "tests/nr/test_sauvegarde_cible_fixe_nr.py",
    # Chaine proposer -> appliquer cablee : reflexe seul, cortical jamais, acte trace.
    "tests/nr/test_pattern_proposal_applier_nr.py",
    # Capacite OBSERVEE des fournisseurs (x-ratelimit-*) captee au point d'appel litellm du
    # routeur ; FRAICHE / PERIMEE / INCONNU, MAL_FORME dit, liste blanche (2026-10-02).
    "tests/nr/test_capacite_fournisseur_observee_nr.py",
    # Regeneration L1 (2026-10-01, rendu claude.ai relu par CLAUDE) : set_param sur liste blanche,
    # cortical tant que la porte n'est pas armee, valeur precedente memorisee, retour a l'empreinte.
    "tests/nr/test_applicateur_set_param_l1_nr.py",
    # Regeneration : mesure APRES application, revert reel (git revert -m 1) PROUVE par l'arbre et
    # la bande, frein a deux reverts -- sur un DEPOT TEMPORAIRE (git local seul).
    "tests/nr/test_controleur_mesure_apres_revert_nr.py",
    # Un depot portant un chemin invalide sous NTFS (searxng `...conf:socket`) se clone
    # quand meme : chemin NOMME et exclu, le reste extrait (2026-09-23).
    "tests/nr/test_veille_clone_chemins_windows_nr.py",
    # Le capteur suit les depots DUMPES (identite deduite comme le dumper) et
    # re-recupere les CRITIQUES sur une intention de 180 j (decision owner 2026-09-23).
    "tests/nr/test_veille_github_critiques_nr.py",
    # 2026-09-23 : dumps de veille hors depot (E:), resolveur unique des 4 lecteurs.
    "tests/nr/test_veille_dumps_hors_depot_nr.py",
    # 2026-09-23 : ver Shai-Hulud dans le registre de veille — refus d'auto-lancement,
    # controle securite (marqueurs + Defender) au point de passage vers le RAG.
    "tests/nr/test_veille_intake_autolance_nr.py",
    # 2026-09-23 : ingestion d'un dump EN FLUX (job tue a 7 138 Mo), equivalence prouvee.
    "tests/nr/test_gitingest_ingest_flux_nr.py",
    # 2026-09-23 : substance seulement (owner points 1-4) + resume de la moelle.
    "tests/nr/test_veille_substance_nr.py",
    # 2026-09-23 : journal_size_limit sur les deux portes d'ecriture + priorite memoire.
    "tests/nr/test_wal_journal_size_limit_nr.py",
    # 2026-09-23 : le moteur RAG ne charge plus les chunks active=0 (raffinage owner).
    "tests/nr/test_rag_respecte_active_nr.py",
    # 2026-09-23 : re-filtrage LOCAL v3 des dumps (sans re-cloner), tracable, source intacte.
    "tests/nr/test_veille_refiltrage_local_nr.py",
    # 2026-09-23 : l'ingestion regule le WAL (attend le checkpoint) au lieu de l'empiler.
    "tests/nr/test_veille_regulation_wal_nr.py",
    "tests/nr/test_drains_sont_gouvernes_nr.py",
    "tests/nr/test_watch_tache_m2m_nr.py",
    # `test_inbox_ownership_route_nr` n'est PAS ici : il importe `nokido_hub`,
    # dont l'import reinitialise le manager de jetons et casse 9 tests de
    # `test_cycle_de_vie_jetons_nr` PLUS LOIN dans la suite (mesure 2026-09-22 :
    # 15/15 en isolation, 9 echecs des que les deux tournent ensemble,
    # « Format token invalide »). Sa place est BLOCS_ISOLES, avec les autres
    # tests qui chargent le hub.
    # Commite mais declare NULLE PART jusqu'au 2026-09-22 : il ne tournait donc
    # ni en local ni sur GitHub. Mesure avant declaration : 1 test, VERT.
    "tests/nr/test_appui_forge_hub_token_rotation_nr.py",
    "tests/nr/test_revocation_chemins_connus_nr.py",
    "tests/nr/test_rag_stats_ne_lit_pas_le_texte_nr.py",
    "tests/nr/test_capacite_atteinte_sans_garde_nr.py",
    "tests/nr/test_matrice_loopback_credential_nr.py",
    # Audit « noms non definis » (2026-09-29, mesures/audits/noms_non_definis.md) :
    # un NR par bug corrige, statiques (symtable, helper tests/nr/_noms_lies.py),
    # purs -- aucun service, aucun reseau, aucun secret.
    "tests/nr/test_handler_ci_journal_loop_nr.py",
    "tests/nr/test_handler_ci_loop_orchestrateur_nr.py",
    "tests/nr/test_dispatch_ai_routeur_intelligent_nr.py",
    "tests/nr/test_skilltree_legacy_asyncio_nr.py",
    "tests/nr/test_at_dispatch_escape_nr.py",
    "tests/nr/test_at_dispatch_ssh_cle_nr.py",
    "tests/nr/test_at_dispatch_ssh_reconnexion_nr.py",
    "tests/nr/test_at_dispatch_ssh_version_nr.py",
    "tests/nr/test_at_dispatch_debug_log_nr.py",
    "tests/nr/test_at_dispatch_scan_rag_nr.py",
    "tests/nr/test_at_dispatch_ids_disponibilite_nr.py",
    "tests/nr/test_at_dispatch_ids_etat_nr.py",
    "tests/nr/test_at_dispatch_agentic_moteur_nr.py",
    "tests/nr/test_at_dispatch_evolve_contexte_nr.py",
    "tests/nr/test_at_dispatch_ollama_statut_nr.py",
    "tests/nr/test_at_dispatch_ragas_etat_ollama_nr.py",
    "tests/nr/test_at_dispatch_services_ajout_nr.py",
    "tests/nr/test_dispatch_ai_apprentissage_predictif_nr.py",
    "tests/nr/test_dispatch_ai_badges_agents_nr.py",
    "tests/nr/test_dispatch_ai_suggestions_terminal_nr.py",
    "tests/nr/test_dispatch_ai_commandes_alternatives_nr.py",
    "tests/nr/test_dispatch_network_ids_etat_nr.py",
    "tests/nr/test_handler_ci_workflow_prefect_nr.py",
    "tests/nr/test_handler_ci_loop_merge_checkpoint_nr.py",
    "tests/nr/test_handler_rag_chemins_nr.py",
    "tests/nr/test_handler_rag_validation_suggestion_nr.py",
    "tests/nr/test_nokido_validation_suggestion_nr.py",
    "tests/nr/test_hub_handlers_loop_self_nr.py",
    "tests/nr/test_hub_handlers_loop_contexte_nr.py",
    "tests/nr/test_hub_handlers_workflow_hub_nr.py",
    "tests/nr/test_hub_handlers_delegations_nr.py",
    "tests/nr/test_hub_handlers_prefect_nr.py",
    "tests/nr/test_loop_propagation_patch_nr.py",
    "tests/nr/test_loop_apply_suggestion_signature_nr.py",
    "tests/nr/test_loop_apply_suggestion_contexte_nr.py",
    "tests/nr/test_nokido_apply_suggestion_nr.py",
    "tests/nr/test_nokido_post_loop_safe_check_nr.py",
    "tests/nr/test_handler_patch_run_escape_nr.py",
    "tests/nr/test_handler_patch_classify_texte_nr.py",
    "tests/nr/test_handler_patch_debug_log_nr.py",
    "tests/nr/test_handler_patch_classify_agenttype_nr.py",
    "tests/nr/test_handlers_classify_wrapper_nr.py",
    "tests/nr/test_core_models_classify_texte_nr.py",
    "tests/nr/test_handlers_compose_nr.py",
    "tests/nr/test_handlers_handle_rag_non_masque_nr.py",
    "tests/nr/test_handlers_role_nr.py",
    "tests/nr/test_handlers_debug_log_nr.py",
    "tests/nr/test_core_models_prefect_ssh_nr.py",
    "tests/nr/test_handlers_contexte_distant_nr.py",
    "tests/nr/test_handlers_classifieur_intention_nr.py",
    "tests/nr/test_handlers_types_routage_nr.py",
    "tests/nr/test_core_models_session_unregister_nr.py",
    "tests/nr/test_core_models_classifieur_predictif_nr.py",
    "tests/nr/test_nokido_jauge_entropie_nr.py",
    "tests/nr/test_nokido_contexte_distant_nr.py",
    "tests/nr/test_nokido_claude_lanceur_nr.py",
    "tests/nr/test_contexte_par_source_nr.py",
    "tests/nr/test_hook_rappel_sans_repetition_nr.py",
    "tests/nr/test_run_sortie_bornee_nr.py",
    "tests/nr/test_mcp_entetes_identite_nr.py",
    "tests/nr/test_identites_audit_nr.py",
    "tests/nr/test_agentic_evolve_contexte_nr.py",
    "tests/nr/test_disco_proxy_nr.py",
    "tests/nr/test_mixin_ai_noms_nr.py",
    "tests/nr/test_mixin_patch_audit_memoire_nr.py",
    "tests/nr/test_mixin_patch_focus_saisie_nr.py",
    "tests/nr/test_mixin_patch_checkpoints_nr.py",
    "tests/nr/test_runtime_embedder_local_nr.py",
    "tests/nr/test_runtime_generateur_local_nr.py",
    "tests/nr/test_ssh_assistant_conteneurs_nr.py",
    "tests/nr/test_ssh_handle_reconnexion_nr.py",
    "tests/nr/test_ui_widgets_ecrans_modaux_nr.py",
    # sys.stdout remplace a l'IMPORT (2026-09-29, mesures/audits/stabilite_ci.md 2.2) : un NR par
    # module deplace ; purs -- import sous une fausse sortie + AST, aucun service,
    # aucun reseau, aucun secret.
    "tests/nr/test_stdout_import_goap_hub_bridge_nr.py",
    "tests/nr/test_stdout_import_self_patcher_nr.py",
    "tests/nr/test_stdout_import_paste_clean_nr.py",
    # NR des 20-22/10 restes hors suite (rouge test_suite_pure_ratchet_nr, CI de reference 172ae64c4) :
    # relus un par un -- chemins %NOKIDO_DATA%/ et embeddings.db en CHAINES analysees, bases sous tmp_path,
    # aucun port ouvert, aucun reseau, aucun secret.
    "tests/nr/test_ancrage_regles_memoire_nr.py",
    "tests/nr/test_bash_guard_monitor_delegations_nr.py",
    "tests/nr/test_census_echantillon_dit_et_filtre_nr.py",
    "tests/nr/test_census_essaim_cable_nr.py",
    "tests/nr/test_certification_heritee_diff_restreint_nr.py",
    "tests/nr/test_db_advisor_mode_portee_nr.py",
    "tests/nr/test_db_advisor_ordre_et_bruit_nr.py",
    "tests/nr/test_db_advisor_portee_et_index_complet_nr.py",
    "tests/nr/test_db_advisor_racines_c_et_temporaires_nr.py",
    "tests/nr/test_db_advisor_tri_rowid_borne_nr.py",
    "tests/nr/test_dev_mode_message_non_admin_nr.py",
    "tests/nr/test_double_none_leve_importerror_nr.py",
    "tests/nr/test_executeur_claude_headless_nr.py",
    "tests/nr/test_juge_failure_avec_livraison_nr.py",
    "tests/nr/test_migrate_env_secret_libelle_nr.py",
    "tests/nr/test_pack_cache_vecteurs_nr.py",
    "tests/nr/test_pack_import_cible_db_nr.py",
    "tests/nr/test_readme_stats_mesure_bornee_nr.py",
    "tests/nr/test_reaffectation_sur_echec_auth_nr.py",
    "tests/nr/test_tache_reservee_non_reaffectable_nr.py",
    "tests/nr/test_recette_provisionne_chiffrement_nr.py",
    "tests/nr/test_release_pack_candidat_repris_nr.py",
    "tests/nr/test_repetition_audite_les_manifestes_livres_nr.py",
    # La CI de reference refuse de partir sans audit pip FRAIS des manifestes livres, au meme contenu qu'au sha (22/10).
    "tests/nr/test_ci_reference_exige_audit_manifestes_nr.py",
    # 11/12 : garde-pure et CHANGELOG du push joues AVANT la certification. Pur : executeur et garde simules.
    "tests/nr/test_ci_reference_garde_pure_preflight_nr.py",
    # 13/12 : garde-pure RED sur dacc65460 (CI de reference refusee, job_781c2cb93371). Classement officiel
    # forge_suite_pure_triage._marqueurs (job_9bd4557ae264) : aucun marqueur d'impurete ; heritage_handles ne joue
    # que sous Windows (skipif). Les 13 autres sont declares au registre config/suite_pure_poste_requis.txt.
    "tests/nr/test_agy_usage_quota_nr.py",
    "tests/nr/test_audit_copilot_sql_2_4_nr.py",
    "tests/nr/test_echange_audience_inscrite_nr.py",
    "tests/nr/test_gabarit_client_oauth_nr.py",
    "tests/nr/test_heartbeat_pid_sans_shell_nr.py",
    "tests/nr/test_heritage_handles_limite_nr.py",
    "tests/nr/test_juge_code_compte_bac_nr.py",
    "tests/nr/test_page_clients_oauth_html_nr.py",
    "tests/nr/test_profil_exec_conteneur_nr.py",
    "tests/nr/test_r5_illisible_pas_absent_nr.py",
    "tests/nr/test_negociation_par_elicitation_nr.py",
    "tests/nr/test_tray_decisions_miroir_source_nr.py",
    # 14-15/12 : pare-feu (donnees non scannees, contenu run_job), tray (delai, expire != refus, Non par defaut),
    # post-commit git illisible, flaps du reveil a echeance, timeout du gate ui-acceptance
    "tests/nr/test_intent_risk_donnees_non_scannees_nr.py",
    "tests/nr/test_intent_risk_run_job_contenu_nr.py",
    "tests/nr/test_tray_validation_delai_nr.py",
    "tests/nr/test_ordre_expire_n_est_pas_refus_nr.py",
    "tests/nr/test_post_commit_git_illisible_nr.py",
    "tests/nr/test_flap_reveil_echeance_superviseur_nr.py",
    "tests/nr/test_ci_ui_acceptance_timeout_nr.py",
    "tests/nr/test_chantier_ouverture_tray_nr.py",
    "tests/nr/test_publication_sans_preuve_valide_refusee_nr.py",
    "tests/nr/test_promotion_preuve_signee_nr.py",
    "tests/nr/test_signer_preuve_hors_racine_refusee_nr.py",
    "tests/nr/test_integration_garde_sujet_et_changelog_nr.py",  # 15/12 PROOF-PROMO-001 : pas de publication sans preuve certifiee
    "tests/nr/test_intent_risk_script_versionne_intact_nr.py",  # 15/12 owner : script run_job versionne intact non renegocie  # 15/12 : chantier owner ouvert par decision au tray
    "tests/nr/test_oauth_client_inconnu_refuse_nr.py",
    "tests/nr/test_statusline_travaux_nr.py",
    "tests/nr/test_job_watch_ordre_nr.py",
    "tests/nr/test_admission_ci_script_execute_nr.py",
    "tests/nr/test_inventaire_enfant_agent_identifie_nr.py",
    # Integres le 22/10 soir sans declaration (cliquet test_suite_pure_ratchet rouge) : tous purs (tmp, ASGI en
    # memoire, transcript synthetique), zero service externe.
    "tests/nr/test_governed_edit_worktree_par_provenance_nr.py",
    "tests/nr/test_hooks_repetitions_nr.py",
    "tests/nr/test_hub_provenance_rotation_nr.py",
    # Site utilisateur masque pour la base miniforge SEULEMENT (decision owner 22/10 « par etapes, mesure »).
    "tests/nr/test_lanceurs_python_masquent_site_utilisateur_nr.py",
    # Raffinage phase 0 : plan d'archive sur E: en SIMULATION (aucune base ouverte, rien ecrit) (22/10).
    "tests/nr/test_snapshot_plan_phase0_nr.py",
    # Atlas des donnees : statuts distincts par magasin (declare/localise/ouvert/requete/integrite/fraicheur) (22/10).
    "tests/nr/test_atlas_donnees_statuts_nr.py",
    "tests/nr/test_pair_consentement_limiteur_nr.py",
    "tests/nr/test_pair_funnel_protection_mesuree_nr.py",
    "tests/nr/test_task_result_task_id_invalide_nr.py",
    # Methode A (22/10) : le commit gouverne joue les NR impactes et refuse si rouge, illisible ou au-dessus du plafond.
    "tests/nr/test_forge_governed_commit_nr.py",
    "tests/nr/test_roadmap_chemin_critique_empreinte_nr.py",
    "tests/nr/test_roadmap_chronologie_vagues_nr.py",
    "tests/nr/test_roadmap_en_cours_et_subsomption_nr.py",
    "tests/nr/test_roadmap_marqueurs_ouvert_et_decision_nr.py",
    "tests/nr/test_sante_sans_count_massif_nr.py",
    "tests/nr/test_suivi_delegations_nr.py",
    "tests/nr/test_tray_commandes_decouvrables_nr.py",
    "tests/nr/test_wiki_sourceforge_par_api_nr.py",
    "tests/nr/test_surface_indisponible_expire_nr.py",
    # Pre-controle reproduit le profil de reference sur diff infra (P1_methode_B, 2026-10-22)
    "tests/nr/test_precontrole_profil_reference_nr.py",
    # 31/10 : 206 orphelins SUIVIS valides un par un (job valider_orphelins, --timeout=30)
    "tests/nr/test_a2a_carte_digests_nr.py",
    "tests/nr/test_acp_agent_mort_dit_nr.py",
    "tests/nr/test_acp_claude_sans_claudecode_nr.py",
    "tests/nr/test_acp_client_crochets_nr.py",
    "tests/nr/test_acp_decision_signee_nr.py",
    "tests/nr/test_acp_epingle_illisible_nr.py",
    "tests/nr/test_acp_epingler_superviseur_nr.py",
    "tests/nr/test_acp_jwks_nr.py",
    "tests/nr/test_acp_outil_worker_meme_vocabulaire_nr.py",
    "tests/nr/test_acp_parite_nr.py",
    "tests/nr/test_acp_pool_sessions_nr.py",
    "tests/nr/test_acp_profil_allege_nr.py",
    "tests/nr/test_acp_reprise_session_nr.py",
    "tests/nr/test_acp_router_mode_nr.py",
    "tests/nr/test_acp_router_modele_nr.py",
    "tests/nr/test_acp_router_nr.py",
    "tests/nr/test_acp_router_permissions_garde_nr.py",
    "tests/nr/test_acp_router_permissions_nr.py",
    "tests/nr/test_acp_router_recette_securite_nr.py",
    "tests/nr/test_acp_router_worktree_par_ecrivain_nr.py",
    "tests/nr/test_acp_session_proprietaire_nr.py",
    "tests/nr/test_acp_sonde_raw_agent_nr.py",
    "tests/nr/test_acp_usage_capture_nr.py",
    "tests/nr/test_acp_views_agy_nr.py",
    "tests/nr/test_acp_views_csrf_nr.py",
    "tests/nr/test_acp_views_session_owner_nr.py",
    "tests/nr/test_acp_worker_auth_nr.py",
    "tests/nr/test_acp_worker_diag_env_nr.py",
    "tests/nr/test_acp_worker_sessions_nr.py",
    "tests/nr/test_admission_pi_observation_nr.py",
    "tests/nr/test_admission_poids_declare_nr.py",
    "tests/nr/test_agy_chemin_absolu_worktree_tache_nr.py",
    "tests/nr/test_agy_chemins_absolutises_nr.py",
    "tests/nr/test_agy_effort_selon_taille_nr.py",
    "tests/nr/test_agy_journal_de_session_nr.py",
    "tests/nr/test_agy_lecture_chemin_absolu_nr.py",
    "tests/nr/test_agy_lecture_hors_worktree_nr.py",
    "tests/nr/test_agy_prefixe_stable_nr.py",
    "tests/nr/test_agy_projet_dans_le_worktree_nr.py",
    "tests/nr/test_agy_refus_dit_son_chemin_nr.py",
    "tests/nr/test_agy_rendu_conserve_a_la_reaffectation_nr.py",
    "tests/nr/test_agy_sans_expansion_skills_nr.py",
    "tests/nr/test_agy_sortie_brute_conservee_nr.py",
    "tests/nr/test_arene_dossier_vu_apres_succes_nr.py",
    "tests/nr/test_assign_agent_sans_executeur_nr.py",
    "tests/nr/test_bench_takehome_bornes_nr.py",
    "tests/nr/test_bench_takehome_registre_nr.py",
    "tests/nr/test_bench_traduction_corpus_borne_nr.py",
    "tests/nr/test_bench_traduction_decodage_borne_nr.py",
    "tests/nr/test_bench_traduction_nr.py",
    "tests/nr/test_budget_epuise_est_un_quota_nr.py",
    "tests/nr/test_budget_epuise_marque_surface_nr.py",
    "tests/nr/test_coupe_circuit_essai_perime_nr.py",
    "tests/nr/test_consentement_demande_recente_nr.py",
    "tests/nr/test_cadence_reprend_apres_reveil_nr.py",
    "tests/nr/test_canal_claude_code_http_nr.py",
    "tests/nr/test_census_surfaces_free_tier_completes_nr.py",
    "tests/nr/test_circadien_demande_au_regulateur_nr.py",
    "tests/nr/test_circadien_inactivite_mesuree_nr.py",
    "tests/nr/test_circadien_sommeil_consolide_nr.py",
    "tests/nr/test_circadien_specs_proposees_nr.py",
    "tests/nr/test_claude_headless_max_en_attendant_nr.py",
    "tests/nr/test_cloisonnement_coffre_nr.py",
    "tests/nr/test_cloisonnement_identite_videur_nr.py",
    "tests/nr/test_cloisonnement_notify_nr.py",
    "tests/nr/test_cloisonnement_postal_nr.py",
    "tests/nr/test_cloisonnement_tableau_noir_nr.py",
    "tests/nr/test_cloisonnement_tasks_nr.py",
    "tests/nr/test_cof1_principal_hub_exempte_nr.py",
    "tests/nr/test_coffre_observation_journal_durable_nr.py",
    "tests/nr/test_coffre_observation_pile_nr.py",
    "tests/nr/test_collab_legacy_pool_borne_nr.py",
    "tests/nr/test_consigne_pointeur_resolu_nr.py",
    "tests/nr/test_consolidateur_bat_pendant_le_sommeil_nr.py",
    "tests/nr/test_credit_amont_chainage_nr.py",
    "tests/nr/test_credit_epuise_reaffecte_nr.py",
    "tests/nr/test_cs2_formulaire_schema_inerte_nr.py",
    "tests/nr/test_dataset_sync_generateur_dans_hash_nr.py",
    "tests/nr/test_delivery_integrity_pointeur_spec_nr.py",
    "tests/nr/test_dette_resolue_ailleurs_nr.py",
    "tests/nr/test_embed_appel_borne_libere_nr.py",
    "tests/nr/test_enquete_noms_inventes_nr.py",
    "tests/nr/test_ensure_service_restarted_dit_vrai_nr.py",
    "tests/nr/test_ensure_stop_deja_arrete_nr.py",
    "tests/nr/test_etaler_veilles_parallele_nr.py",
    "tests/nr/test_executeur_delegations_paralleles_nr.py",
    "tests/nr/test_executeur_reveil_depot_nr.py",
    "tests/nr/test_executor_auth_faux_positif_commits_nr.py",
    "tests/nr/test_forge_bm25_equivaut_rank_bm25_nr.py",
    "tests/nr/test_fusion_outils_mcp_phase3_nr.py",
    "tests/nr/test_goap_drain_borne_libere_nr.py",
    "tests/nr/test_governed_edit_noms_non_definis_nr.py",
    "tests/nr/test_governed_write_refuse_troncature_nr.py",
    "tests/nr/test_gpu_auto_motif_mesure_nr.py",
    "tests/nr/test_hamilton_epargne_travail_en_vol_nr.py",
    "tests/nr/test_hamilton_reprise_utile_dans_le_budget_nr.py",
    "tests/nr/test_handoff_cloud_firewall_ferme_nr.py",
    "tests/nr/test_handoff_garde_sortie_bornee_nr.py",
    "tests/nr/test_handoff_outils_cloud_nr.py",
    "tests/nr/test_handoff_passation_compacte_nr.py",
    "tests/nr/test_harness_worker_pouls_et_chien_nr.py",
    "tests/nr/test_harness_worker_veto_sommeil_nr.py",
    "tests/nr/test_hook_tray_en_attente_nr.py",
    "tests/nr/test_hub_client_echange_dpop_nr.py",
    "tests/nr/test_identite_de_job_par_script_nr.py",
    "tests/nr/test_identite_executeur_attestee_nr.py",
    "tests/nr/test_identite_swarm_lanceur_nr.py",
    "tests/nr/test_import_sans_ecriture_nr.py",
    "tests/nr/test_introspect_bench_mesure.py",
    "tests/nr/test_introspect_borne_sorties_identiques_nr.py",
    "tests/nr/test_jeton_injecte_classe_a_part_nr.py",
    "tests/nr/test_job_portee_ensure_service_nr.py",
    "tests/nr/test_journal_regulation_par_tick_nr.py",
    "tests/nr/test_lanceur_passer_identite_nr.py",
    "tests/nr/test_lecture_conditionnelle_registry_nr.py",
    "tests/nr/test_lecture_hub_formes_nr.py",
    "tests/nr/test_livraison_reecriture_destructrice_nr.py",
    "tests/nr/test_mcp_lab_tool_form_echappe_nr.py",
    "tests/nr/test_mcp_nr_pool_borne_nr.py",
    "tests/nr/test_mem_watchdog_etat_hors_tests_nr.py",
    "tests/nr/test_mem_watchdog_paliers_nr.py",
    "tests/nr/test_middleware_outils_docker_du_catalogue_nr.py",
    "tests/nr/test_middleware_refuse_au_lieu_de_couper_nr.py",
    "tests/nr/test_non_livre_pointeur_sans_artefact_nr.py",
    "tests/nr/test_nvidia_nim_aligne_routeur_nr.py",
    "tests/nr/test_observer_clients_mcp_nr.py",
    "tests/nr/test_opencode_instances_principal_declare_nr.py",
    "tests/nr/test_opencode_journal_format_reel_nr.py",
    "tests/nr/test_opencode_quota_journal_nr.py",
    "tests/nr/test_ordo_demarrage_nr.py",
    "tests/nr/test_ordre_redemarrage_solde_au_boot_nr.py",
    "tests/nr/test_ordre_restart_hub_nr.py",
    "tests/nr/test_outil_hub_acp_nr.py",
    "tests/nr/test_palier_agy_modele_leger_nr.py",
    "tests/nr/test_palier_claude_api_nr.py",
    "tests/nr/test_palier_codex_effort_nr.py",
    "tests/nr/test_palier_effort_borne_nr.py",
    "tests/nr/test_passeport_routeur_direct_nr.py",
    "tests/nr/test_passeport_use_case_nr.py",
    "tests/nr/test_pytest_coffre_factice_nr.py",
    "tests/nr/test_quality_gate_illisible_nr.py",
    "tests/nr/test_quota_codex_usage_limit_nr.py",
    "tests/nr/test_readme_vitrine_nr.py",
    "tests/nr/test_redact_text_dlp_1_a_4_nr.py",
    "tests/nr/test_regulation_n_endort_pas_travail_en_vol_nr.py",
    "tests/nr/test_regulation_reveille_ce_qu_elle_endort_nr.py",
    "tests/nr/test_resource_manager_etat_memoire_hub_nr.py",
    "tests/nr/test_restart_fenetre_de_validation_nr.py",
    "tests/nr/test_reveil_evinces_utile_dans_le_budget_nr.py",
    "tests/nr/test_routeur_nemotron_super_identifiant_nr.py",
    "tests/nr/test_rss_watcher_echange_nr.py",
    "tests/nr/test_run_job_emet_jeton_de_job_nr.py",
    "tests/nr/test_run_synchrone_garde_memoire_hub_nr.py",
    "tests/nr/test_scope_deterministe_delegation_nr.py",
    "tests/nr/test_secours_lanceur_echange_avant_coffre_nr.py",
    "tests/nr/test_secours_lanceur_nr.py",
    "tests/nr/test_secours_texte_complet_nr.py",
    "tests/nr/test_service_jeton_injecte_sans_coffre_nr.py",
    "tests/nr/test_skill_enricher_bat_pendant_le_sommeil_nr.py",
    "tests/nr/test_soif_instruments_takehome_nr.py",
    "tests/nr/test_spec_extractor_verifier_nr.py",
    # 08/12 : chaque pointeur de REVIEW.md (/code-review) mene a une section existante.
    "tests/nr/test_review_md_pointeurs_nr.py",
    "tests/nr/test_suites_pointeur_pool_nr.py",
    "tests/nr/test_supervisor_ctl_status_un_service_nr.py",
    "tests/nr/test_supervisor_stop_sans_relance_nr.py",
    "tests/nr/test_swarm_dedup_nr.py",
    "tests/nr/test_swarm_enchaine_lanceur_nr.py",
    "tests/nr/test_swarm_final_appel_ignore_nr.py",
    "tests/nr/test_swarm_final_sans_outils_charge_nr.py",
    "tests/nr/test_swarm_juge_ancrage_unites_nr.py",
    "tests/nr/test_swarm_perimetre_par_tache_nr.py",
    "tests/nr/test_swarm_redacteurs_forts_nr.py",
    "tests/nr/test_swarm_reprise_condensee_nr.py",
    "tests/nr/test_swarm_secours_bonne_file_nr.py",
    "tests/nr/test_swarm_secours_executeurs_nr.py",
    "tests/nr/test_swarm_secours_finitions_nr.py",
    "tests/nr/test_swarm_secours_par_lanceur_nr.py",
    "tests/nr/test_swarm_secours_texte_lanceur_nr.py",
    "tests/nr/test_swarm_synthese_cascade_nr.py",
    "tests/nr/test_swarm_synthese_garde_nr.py",
    "tests/nr/test_swarm_synthese_substance_nr.py",
    "tests/nr/test_takehome_evolution_nr.py",
    "tests/nr/test_task_status_reel_nr.py",
    "tests/nr/test_token_cache_nr.py",
    "tests/nr/test_tray_panneau_se_ferme_nr.py",
    "tests/nr/test_tray_se_recharge_apres_restart_hub_nr.py",
    "tests/nr/test_veille_qualite_27_10_nr.py",
    "tests/nr/test_veille_recherche_degradee_nr.py",
    "tests/nr/test_veille_reveille_son_consommateur_nr.py",
    "tests/nr/test_veilles_prioritaires_nr.py",
    "tests/nr/test_vibe_export_observable_nr.py",
    "tests/nr/test_vibe_tours_par_taille_nr.py",
    "tests/nr/test_wasm_outil_dynamique_nr.py",
    "tests/nr/test_watch_delegations_livraison_nr.py",
    "tests/nr/test_webhub_taille_corps_nr.py",
    "tests/nr/test_whoami_demarre_a_nr.py",
    "tests/nr/test_whoami_pilier_endormi_nr.py",
    "tests/nr/test_worktree_alias_headless_nr.py",
    "tests/nr/test_worktree_reliquat_retire_nr.py",
    # 31/10 : 3 NR rouges des orphelins, REPARES (CORPUS[0], sys.path tools, chien -> tmp_path) + temoin forge_utils
    "tests/nr/test_executeur_mode_enquete_nr.py",
    "tests/nr/test_harness_worker_parle_nr.py",
    "tests/nr/test_forge_utils_partages_nr.py",
    "tests/nr/test_symbiose_vues_derivees_nr.py",   # 31/10 : carte d'attention, economie etag, rayon d'impact
    "tests/nr/test_dialogue_score_dit_scoreur_illisible_nr.py",   # 31/10 : hook de friction, plus de 0 muet
    "tests/nr/test_actes_lectures_rotation_nr.py",   # 31/10 : lectures au journal d'actes + rotation 20 Mo
    "tests/nr/test_circadien_phase_tiree_nr.py",   # 31/10 : phase tiree hors creneau, FTS differe puis rattrape
    "tests/nr/test_guet_consoles_nr.py",   # 31/10 : guet des pops cmd, lanceur nomme, temoin de vie
    "tests/nr/test_litellm_proxy_boucle_locale_nr.py",   # 1/11 : proxy litellm sur 127.0.0.1 (CVE-2026-114612)
    "tests/nr/test_bump_superrepo_pathspec_top_nr.py",   # 1/11 : le bump ne commite que ses gitlinks
    "tests/nr/test_reveil_embedder_dit_nr.py",   # 1/11 : contention :8099 au journal, pack refuse avant le 1er lot
    "tests/nr/test_ci_bloc_fige_apres_junit_nr.py",   # 15/11 : bloc fige apres son JUnit complet juge sur JUnit et tue
    "tests/nr/test_merge_gate_voie_hub_owner_nr.py",
    # 23/11 : NR des correctifs du jour (Claude + delegues), verts sur tmp_path / doublures, sans service.
    "tests/nr/test_chat_postal_trames_m2m_nr.py",
    "tests/nr/test_homeostasie_budget_repos_nr.py",
    "tests/nr/test_humeur_vivante_hub_nr.py",
    "tests/nr/test_integrer_meta_pont_oauth_nr.py",
    "tests/nr/test_libelle_agent_oauth_nr.py",
    "tests/nr/test_postal_ring_registre_nr.py",
    "tests/nr/test_vues_vivantes_organisme_postal_nr.py",   # 23/11 : voie hub run action=integrer sous compte owner (forge_merge_gate)
    # 23/11 : 195 orphelins du cliquet suite pure (196 livres ; test_ci_pollution_bisect_et_mutmut_gardes_nr ROUGE au
    # rejeu Claude job_5049e8d462bc -> socle avec motif), sans marqueur d'impurete (forge_suite_pure_triage + RAGEngine,
    # V:, nokido_hub, pile ML) et VERTS en lots de <= 20 sur un worktree frais (-p no:cacheprovider -o addopts=).
    "tests/nr/test_absolutiser_garde_contrat_nr.py",
    "tests/nr/test_acp_flux_ferme_dit_la_cause_nr.py",
    "tests/nr/test_acp_rendu_vide_dit_sa_cause_nr.py",
    "tests/nr/test_agy_L_hydrogen_preuve_famille_nr.py",
    "tests/nr/test_agy_attente_L_sonde_nr.py",
    "tests/nr/test_agy_config_profils_reels_nr.py",
    "tests/nr/test_agy_magasin_cli_pas_desktop_nr.py",
    "tests/nr/test_agy_sante_modele_independante_livraison_nr.py",
    "tests/nr/test_agy_settings_invalide_jamais_ecrase_nr.py",
    "tests/nr/test_agy_slot_permission_mcp_nokido_nr.py",
    "tests/nr/test_alertes_high_masquage_et_rejeu_nr.py",
    "tests/nr/test_alignment_trace_delai_effectif_nr.py",
    "tests/nr/test_amygdale_habituation_consequences_nr.py",
    "tests/nr/test_amygdale_plancher_gravite_nr.py",
    "tests/nr/test_amygdale_raccordee_nr.py",
    "tests/nr/test_api_claude_interdite_nr.py",
    "tests/nr/test_artefact_absent_hors_contexte_servi_nr.py",
    "tests/nr/test_ask_erreur_fournisseur_centralisee_nr.py",
    "tests/nr/test_ask_gemini_cli_erreur_nr.py",
    "tests/nr/test_ask_mcp_parametre_model_nr.py",
    "tests/nr/test_attribution_ram_job_hors_hub_nr.py",
    "tests/nr/test_boucles_ppr3_nr.py",
    "tests/nr/test_boucles_saillance_nr.py",
    "tests/nr/test_bridge_oauth_url_retour_nr.py",
    "tests/nr/test_carte_attention_fichiers_cites_seuls_nr.py",
    "tests/nr/test_cause_echec_marques_connues_nr.py",
    "tests/nr/test_cause_echec_verdict_du_juge_nr.py",
    # (test_ci_pollution_bisect_et_mutmut_gardes_nr.py : ROUGE au rejeu 23/11, au socle avec motif)
    "tests/nr/test_claude_headless_oauth_nr.py",
    "tests/nr/test_coagulation_digestion_nr.py",
    "tests/nr/test_coagulation_escalade_porte_la_cause_nr.py",
    "tests/nr/test_codex_mcp_run_approuve_nr.py",
    "tests/nr/test_coffre_obsidian_nr.py",
    "tests/nr/test_comm_watch_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_compaction_par_sous_but_nr.py",
    "tests/nr/test_compaction_traces_bornees_nr.py",
    "tests/nr/test_conseil_note_planification_pas_echec_nr.py",
    "tests/nr/test_consentement_garde_la_surface_nr.py",
    "tests/nr/test_consigne_codex_worktree_nr.py",
    "tests/nr/test_consigne_empreinte_recette_nr.py",
    "tests/nr/test_contexte_allege_sans_contradiction_nr.py",
    "tests/nr/test_contexte_allege_shell_par_le_hub_nr.py",
    "tests/nr/test_contexte_par_pointeur_nr.py",
    "tests/nr/test_contexte_servi_selon_ring_nr.py",
    "tests/nr/test_contrat_aucun_reponse_livrable_nr.py",
    "tests/nr/test_contrat_commit_rendu_texte_non_livre_nr.py",
    "tests/nr/test_contrat_explicite_prime_nr.py",
    "tests/nr/test_conv_exports_created_at_nr.py",
    "tests/nr/test_conv_indexer_opencode_nr.py",
    "tests/nr/test_count_tokens_hors_boucle_nr.py",
    "tests/nr/test_decision_executant_observe_nr.py",
    "tests/nr/test_defauts_executeur_revue_20261121_nr.py",
    "tests/nr/test_echantillon_ram_dossier_absent_nr.py",
    "tests/nr/test_embed_cache_stats_nr.py",
    "tests/nr/test_embed_cloud_sans_sujet_prive_nr.py",
    "tests/nr/test_embed_router_cloudflare_sous_lots_nr.py",
    "tests/nr/test_embed_router_modal_tei_nr.py",
    "tests/nr/test_encodeur_sans_barre_tqdm_nr.py",
    "tests/nr/test_epistemic_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_executant_observe_nr.py",
    "tests/nr/test_executeur_drain_a_l_arret_nr.py",
    "tests/nr/test_executeur_occupe_unique_nr.py",
    "tests/nr/test_executeur_pouls_boucle_refile_nr.py",
    "tests/nr/test_executeur_recharge_a_vide_nr.py",
    "tests/nr/test_fantome_recyclage_volontaire_nr.py",
    "tests/nr/test_faux_contexte_non_servi_noms_nus_nr.py",
    "tests/nr/test_firehose_tests_exemptes_nr.py",
    "tests/nr/test_flap_journal_sommeil_ordonne_nr.py",
    "tests/nr/test_flux_reseau_page_affiche_nr.py",
    "tests/nr/test_fournisseur_mammouth_declare_nr.py",
    "tests/nr/test_garde_contexte_consigne_resolue_nr.py",
    "tests/nr/test_garde_contexte_livrable_nr.py",
    "tests/nr/test_garde_red_negation_nr.py",
    "tests/nr/test_garde_solde_cle_au_coffre_nr.py",
    "tests/nr/test_garde_solde_mammouth_nr.py",
    "tests/nr/test_garde_solde_seuil_sans_prix_nr.py",
    "tests/nr/test_gate_help_sans_argparse_nr.py",
    "tests/nr/test_graph_linker_ppr_delegue_nr.py",
    "tests/nr/test_graph_ppr_invariants_nr.py",
    "tests/nr/test_graph_ppr_marche_unique_nr.py",
    "tests/nr/test_graph_ppr_module_nr.py",
    "tests/nr/test_graph_ppr_moteurs_delegues_nr.py",
    "tests/nr/test_guet_barriere_a_revoir_nr.py",
    "tests/nr/test_guet_exports_multi_membres_nr.py",
    "tests/nr/test_handlers_hub_hors_boucle_nr.py",
    "tests/nr/test_harness_env_job_liste_blanche_nr.py",
    "tests/nr/test_health_diagnostic_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_hub_boucle_non_bloquee_par_audit_videur_nr.py",
    "tests/nr/test_hub_health_expose_compteurs_npu_nr.py",
    "tests/nr/test_illisible_jamais_compte_reussi_nr.py",
    "tests/nr/test_impacte_testmon_cacheprovider_nr.py",
    "tests/nr/test_inbox_tick_poll_event_nr.py",
    "tests/nr/test_index_manifest_modele_declare_nr.py",
    "tests/nr/test_inference_active_prior_lisse_nr.py",
    "tests/nr/test_ingestion_pipeline_reflexe_sur_le_coeur_nr.py",
    "tests/nr/test_insuline_lot_pluripotent_nr.py",
    "tests/nr/test_intent_verifier_collage_instructions_nr.py",
    "tests/nr/test_job_watch_tache_bloquee_par_dependance_nr.py",
    "tests/nr/test_journal_arene_horodate_nr.py",
    "tests/nr/test_journal_executeur_par_agent_nr.py",
    "tests/nr/test_journal_gateway_horodate_nr.py",
    "tests/nr/test_juge_pointer_ref_ancre_nr.py",
    "tests/nr/test_keeper_dette_absente_illisible_nr.py",
    "tests/nr/test_keeper_perception_corps_nr.py",
    "tests/nr/test_kpi_frontieres_nr.py",
    "tests/nr/test_lacune_certaine_ressentie_nr.py",
    "tests/nr/test_lag_declenche_delestage_differable_nr.py",
    "tests/nr/test_liberer_ram_endort_non_demande_nr.py",
    "tests/nr/test_livrable_chemin_absolu_nr.py",
    "tests/nr/test_livraison_nom_nu_et_tests_illisibles_nr.py",
    "tests/nr/test_livraison_rejoue_ses_nr_nr.py",
    "tests/nr/test_llms_txt_sous_index_nr.py",
    "tests/nr/test_lot2a_borne_ecriture_par_tache_nr.py",
    "tests/nr/test_lot2b_run_job_contournements_nr.py",
    "tests/nr/test_m2m_phase_cardiaque_nr.py",
    "tests/nr/test_m2m_phase_ecrivains_nr.py",
    "tests/nr/test_mammouth_choix_modele_nr.py",
    "tests/nr/test_mammouth_cle_fournisseur_illisible_nr.py",
    "tests/nr/test_mammouth_slot_sans_claude_owner_nr.py",
    "tests/nr/test_mcp_tool_poisoning_scan_nr.py",
    "tests/nr/test_membrane_codex_sans_filtre_nr.py",
    "tests/nr/test_membrane_ring1_sans_filtre_nr.py",
    "tests/nr/test_merge_gate_refus_droits_dit_nr.py",
    "tests/nr/test_morceaux_ref_chemin_absolu_espaces_nr.py",
    "tests/nr/test_motivation_hormones_emises_nr.py",
    "tests/nr/test_no_silent_green_verdict_nr.py",
    "tests/nr/test_oauth_mcp_identite_propre_nr.py",
    "tests/nr/test_oracle_repl_hors_boucle_nr.py",
    "tests/nr/test_orchestrateur_cancelled_pas_done_nr.py",
    "tests/nr/test_ordre_go_accorder_nr.py",
    "tests/nr/test_organ_afferent_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_organ_pulse_escalade_apres_traitement_nr.py",
    "tests/nr/test_pair_iss_rfc9207_nr.py",
    "tests/nr/test_pair_sha_non_caviarde_nr.py",
    "tests/nr/test_pair_url_publique_coffre_nr.py",
    "tests/nr/test_phenom_buffer_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_pipelines_incontournables_nr.py",
    "tests/nr/test_plan_puct_bonus_epistemique_nr.py",
    "tests/nr/test_pointer_ref_liste_virgules_nr.py",
    "tests/nr/test_pointer_ref_prose_nr.py",
    "tests/nr/test_pointeur_consigne_toutes_voies_nr.py",
    "tests/nr/test_port_reconcile_tiers_nr.py",
    "tests/nr/test_pouls_porte_le_coeur_nr.py",
    "tests/nr/test_preparer_slot_avant_autorisation_nr.py",
    "tests/nr/test_process_inventory_echantillons_nr.py",
    "tests/nr/test_proprioception_faux_echecs_nr.py",
    "tests/nr/test_proprioception_mesure_taches_nr.py",
    "tests/nr/test_provenance_libelle_agy_canonique_nr.py",
    "tests/nr/test_provenance_run_job_nr.py",
    "tests/nr/test_provenance_trusted_script_nr.py",
    "tests/nr/test_provision_agy_serverurl_nr.py",
    "tests/nr/test_puct_allocation_limitee_nr.py",
    "tests/nr/test_pulse_pont_public_nr.py",
    "tests/nr/test_quota_colonne_absente_pas_de_zero_nr.py",
    "tests/nr/test_ranx_retrieval_eval_nr.py",
    "tests/nr/test_read_function_body_hors_boucle_nr.py",
    "tests/nr/test_reconciliateur_commande_fusion_valide_nr.py",
    "tests/nr/test_recyclage_declare_au_journal_des_flaps_nr.py",
    "tests/nr/test_recyclage_mesure_memoire_privee_nr.py",
    "tests/nr/test_referenced_test_files_exist_nr.py",
    "tests/nr/test_refus_anonyme_jamais_ring_maitre_nr.py",
    "tests/nr/test_registre_extraction_durcie_nr.py",
    "tests/nr/test_regulation_lag_observe_par_defaut_nr.py",
    "tests/nr/test_regulation_tache_perimee_hors_vol_nr.py",
    "tests/nr/test_rejeu_contrat_message_echec_nr.py",
    "tests/nr/test_rejeu_pytest_erreur_interne_nr.py",
    "tests/nr/test_rendu_delegue_preserve_nr.py",
    "tests/nr/test_rendus_preserves_sans_collision_nr.py",
    "tests/nr/test_replay_source_illisible_nr.py",
    "tests/nr/test_reussites_consignees_nr.py",
    "tests/nr/test_reveil_enfant_parent_livre_nr.py",
    "tests/nr/test_roadmap_proposition_dependances_nr.py",
    "tests/nr/test_roadmap_unification_proposition_nr.py",
    "tests/nr/test_run_job_worktree_de_l_appelant_nr.py",
    "tests/nr/test_saillance_orphelins_declares_nr.py",
    "tests/nr/test_session_start_relance_veille_doc_nr.py",
    "tests/nr/test_slots_headless_preinscrits_nr.py",
    "tests/nr/test_ssot_maintainer_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_ssot_rafraichir_sans_droit_nr.py",
    "tests/nr/test_surface_oauth_worktree_nr.py",
    "tests/nr/test_tache_differee_sans_pouls_nr.py",
    "tests/nr/test_task_result_statut_rendu_nr.py",
    "tests/nr/test_task_status_executant_reel_nr.py",
    "tests/nr/test_tests_autorises_chemins_absolus_nr.py",
    "tests/nr/test_threat_salience_declaree_nr.py",
    "tests/nr/test_tokenizer_hors_boucle_nr.py",
    "tests/nr/test_usage_absent_pas_de_cache_nr.py",
    "tests/nr/test_veille_cli_reingere_sur_version_nr.py",
    "tests/nr/test_veille_clone_ingest_help_nr.py",
    "tests/nr/test_veille_delegations_barriere_annonce_nr.py",
    "tests/nr/test_veille_depots_refuses_nr.py",
    "tests/nr/test_veille_doc_nouvelle_nr.py",
    "tests/nr/test_worktree_muets_journalises_nr.py",
    "tests/nr/test_worktree_slots_oauth_mammouth_nr.py",
    "tests/nr/test_worktree_tache_moindre_exposition_nr.py",
    "tests/nr/test_write_retry_nomme_la_base_nr.py",
    "tests/nr/test_wt_codex_ecriture_bac_nr.py",
    # 26/11 : gate de digestion des veilles (8e noeud digest, verdict, dette executeurs, gate SSoT).
    "tests/nr/test_gate_digestion_veille_nr.py",
    # 08/12 (owner « Solder la garde ») : NR ajoutes depuis 33cf96517, verts SEULS (forge_suite_pure_triage.valider,
    # --timeout=30), verdict sandbox/workspace/garde_pure_742.json.
    "tests/nr/test_access_switches_cache_nr.py",
    "tests/nr/test_acp_depot_reveille_worker_nr.py",
    "tests/nr/test_acp_sessions_orphelines_nr.py",
    "tests/nr/test_admission_cpu_contre_mesure_nr.py",
    "tests/nr/test_admission_cpu_fenetre_nr.py",
    "tests/nr/test_admission_pagination_calibrage_nr.py",
    "tests/nr/test_admission_par_lourdeur_nr.py",
    "tests/nr/test_agy_effort_orchestrator_nr.py",
    "tests/nr/test_agy_gcp_client_propre_nr.py",
    "tests/nr/test_agy_gcp_modele_par_consigne_nr.py",
    "tests/nr/test_agy_modele_dynamique_abonnement_nr.py",
    "tests/nr/test_agy_print_timeout_effort_modele_nr.py",
    "tests/nr/test_agy_print_timeout_reprise_nr.py",
    "tests/nr/test_agy_profil_lecture_meme_ring_nr.py",
    "tests/nr/test_agy_prompt_par_pointeur_nr.py",
    "tests/nr/test_agy_replis_coherents_nr.py",
    "tests/nr/test_agy_reprise_conversation_nr.py",
    "tests/nr/test_agy_slot_permissions_gouvernees_nr.py",
    "tests/nr/test_anatomie_trafic_forme_reelle_nr.py",
    "tests/nr/test_anatomie_trafic_reel_nr.py",
    "tests/nr/test_anti_oubli_fraicheur_nr.py",
    "tests/nr/test_appui_acp_form_nr.py",
    "tests/nr/test_appui_acp_harness_nr.py",
    "tests/nr/test_appui_agy_add_dir_form_nr.py",
    "tests/nr/test_appui_agy_config_form_nr.py",
    "tests/nr/test_appui_agy_run_form_nr.py",
    "tests/nr/test_appui_audit_gardes_tokens_nr.py",
    "tests/nr/test_appui_backfill_intent_nr.py",
    "tests/nr/test_appui_banc_snn_shadow_nr.py",
    "tests/nr/test_appui_banc_snn_shadow_probe_nr.py",
    "tests/nr/test_appui_bench_chain_nr.py",
    "tests/nr/test_appui_dyn_metier_dispatch_form_nr.py",
    "tests/nr/test_appui_forge_agent_hardware_nr.py",
    "tests/nr/test_appui_forge_agent_keys_nr.py",
    "tests/nr/test_appui_forge_audit_perimetre_nr.py",
    "tests/nr/test_appui_forge_authz_http_nr.py",
    "tests/nr/test_appui_forge_ci_pin_actions_nr.py",
    "tests/nr/test_appui_forge_coffre_reserve_provision_nr.py",
    "tests/nr/test_appui_forge_critical_gate_nr.py",
    "tests/nr/test_appui_forge_dep_manager_auto_nr.py",
    "tests/nr/test_appui_forge_dist_install_probe_nr.py",
    "tests/nr/test_appui_forge_enquetes_publier_nr.py",
    "tests/nr/test_appui_forge_git_shell_guard_nr.py",
    "tests/nr/test_appui_forge_go_service_deploy_nr.py",
    "tests/nr/test_appui_forge_hotpath_probe_nr.py",
    "tests/nr/test_appui_forge_intent_risk_nr.py",
    "tests/nr/test_appui_forge_inventaire_docs_rag_nr.py",
    "tests/nr/test_appui_forge_jeton_lanceur_nr.py",
    "tests/nr/test_appui_forge_llama_cpu_banc_nr.py",
    "tests/nr/test_appui_forge_logboot_nr.py",
    "tests/nr/test_appui_forge_mcp_securite_reseau_nr.py",
    "tests/nr/test_appui_forge_mesure_nr.py",
    "tests/nr/test_appui_forge_mixin_ai_nr.py",
    "tests/nr/test_appui_forge_oauth_clients_nr.py",
    "tests/nr/test_appui_forge_oauth_http_nr.py",
    "tests/nr/test_appui_forge_passerelle_hub_nr.py",
    "tests/nr/test_appui_forge_passerelle_pair_nr.py",
    "tests/nr/test_appui_forge_portail_cle_nr.py",
    "tests/nr/test_appui_forge_pypi_freshvenv_nr.py",
    "tests/nr/test_appui_forge_pypi_prototype_layout_nr.py",
    "tests/nr/test_appui_forge_pypi_prototype_nr.py",
    "tests/nr/test_appui_forge_rag_usage_signal_nr.py",
    "tests/nr/test_appui_forge_rag_via_hub_nr.py",
    "tests/nr/test_appui_forge_release_chaine_nr.py",
    "tests/nr/test_appui_forge_rotation_proof_nr.py",
    "tests/nr/test_appui_forge_run_sortie_nr.py",
    "tests/nr/test_appui_forge_runtime_observer_nr.py",
    "tests/nr/test_appui_forge_runtime_smoke_nr.py",
    "tests/nr/test_appui_forge_signature_hub_nr.py",
    "tests/nr/test_appui_forge_swebench_strategy_debate_nr.py",
    "tests/nr/test_appui_forge_transient_executor_nr.py",
    "tests/nr/test_appui_github_form_nr.py",
    "tests/nr/test_appui_introspect_form_nr.py",
    "tests/nr/test_appui_memory_form_nr.py",
    "tests/nr/test_appui_provider_views_nr.py",
    "tests/nr/test_appui_redaction_middleware_nr.py",
    "tests/nr/test_appui_services_views_nr.py",
    "tests/nr/test_appui_session_webhub_nr.py",
    "tests/nr/test_appui_taille_corps_middleware_nr.py",
    "tests/nr/test_appui_tool_constantes_du_corps_nr.py",
    "tests/nr/test_appui_tool_scope_form_nr.py",
    "tests/nr/test_appui_ws_origine_nr.py",
    "tests/nr/test_archiver_calibration_nr.py",
    "tests/nr/test_arene_ring_par_provenance_nr.py",
    "tests/nr/test_ask_cite_fiches_h_nr.py",
    "tests/nr/test_atlas_sans_doublon_v1_nr.py",
    "tests/nr/test_audit_hors_depot_contexte_python_nr.py",
    "tests/nr/test_auto_boot_hors_app_nr.py",
    "tests/nr/test_besoin_ref_durable_nr.py",
    "tests/nr/test_biblio_en_attente_reveille_worker_nr.py",
    "tests/nr/test_biblio_rejet_readmis_nr.py",
    "tests/nr/test_biblio_searching_perimes_nr.py",
    "tests/nr/test_biblio_url_explicite_admise_nr.py",
    "tests/nr/test_board_directions_cycle_de_vie_nr.py",
    "tests/nr/test_brouillon_matiere_complete_nr.py",
    "tests/nr/test_budget_volume_relance_stop_nr.py",
    "tests/nr/test_calibration_instrument_nr.py",
    "tests/nr/test_calibration_tri_nr.py",
    "tests/nr/test_candidat_cite_ses_preuves_nr.py",
    "tests/nr/test_candidat_rejete_garde_sa_sortie_nr.py",
    "tests/nr/test_candidat_une_veille_cli_nr.py",
    "tests/nr/test_capacite_minimale_jamais_reaffectee_plus_faible_nr.py",
    "tests/nr/test_capture_surrogates_nr.py",
    "tests/nr/test_catalogue_providers_politique_nr.py",
    "tests/nr/test_causes_echec_fournisseurs_nr.py",
    "tests/nr/test_census_classe_motif_nr.py",
    "tests/nr/test_ci_local_gate_workflows_nr.py",
    "tests/nr/test_citation_ligne_niveau_module_nr.py",
    "tests/nr/test_cla_publique_nr.py",
    "tests/nr/test_docs_index_suivis_nr.py",  # 10/12 : git local seul (depot jetable), zero service externe
    "tests/nr/test_rejeu_red_confine_nr.py",
    "tests/nr/test_pair_rag_ring_nr.py",
    "tests/nr/test_ci_preflight_nr.py",  # 10/12 : git + pytest imbrique locaux, zero service externe
    "tests/nr/test_ci_reference_preflight_nr.py",  # 10/12 : ci_local factice, zero service externe
    # P0-3a (10/12) : NR du jour hors plan, cables (preuve : test_nr_du_10_12_dans_le_plan_certifiant).
    "tests/nr/test_ci_lock_hashes_nr.py",
    "tests/nr/test_ci_hygiene_c10_nr.py",  # lot C10 (17/12) : AST/YAML + lanceur factice, zero service externe
    "tests/nr/test_claude_headless_advisor_trace_nr.py",
    "tests/nr/test_audit_paquet_saute_nr.py",  # lot trous avant GO : paquet saute = ILLISIBLE, faux executeur
    "tests/nr/test_changelog_voie_officielle_nr.py",  # forme de la CI de reference, depot git temporaire
    "tests/nr/test_claude_headless_outil_agent_nr.py",
    "tests/nr/test_claude_clean_identifiants_suit_le_login_nr.py",
    "tests/nr/test_claude_cli_auth_expiree_dite_nr.py",
    "tests/nr/test_claude_headless_conseiller_nr.py",
    "tests/nr/test_codex_slot_gratuit_nr.py",
    "tests/nr/test_coffre_genres_interrupteur_nr.py",
    "tests/nr/test_coffre_maitre_genre_identite_nr.py",
    "tests/nr/test_colonie_f1f2_e2e_nr.py",
    "tests/nr/test_commande_tray_pure_nr.py",
    "tests/nr/test_tray_commandes_presse_papier_nr.py",
    "tests/nr/test_compaction_sure_admission_profil_nr.py",
    "tests/nr/test_compte_rendu_ordre_releve_par_poll_nr.py",
    "tests/nr/test_compteurs_npu_lisibles_nr.py",
    "tests/nr/test_compteurs_npu_lit_le_module_charge_nr.py",
    "tests/nr/test_config_vibe_3_1_5_nr.py",
    "tests/nr/test_confrontation_par_symbole_nr.py",
    "tests/nr/test_conseil_en_cours_nr.py",
    "tests/nr/test_consigne_analyse_coherente_nr.py",
    "tests/nr/test_contexte_cite_introuvable_refuse_nr.py",
    "tests/nr/test_contexte_vivant_repli_fichiers_nr.py",
    "tests/nr/test_controles_promotion_stricts_nr.py",
    "tests/nr/test_controleur_relance_nr.py",
    "tests/nr/test_conv_indexer_temoin_passage_nr.py",
    "tests/nr/test_conv_indexer_web_dates_nr.py",
    "tests/nr/test_cortisol_quota_pression_globale_nr.py",
    "tests/nr/test_coupure_gcp_nr.py",
    "tests/nr/test_couture_essai_rsi_dispatcher_nr.py",
    "tests/nr/test_couverture_format_tolerant_nr.py",
    "tests/nr/test_couverture_juges_schema_propre_nr.py",
    "tests/nr/test_couverture_matiere_nr.py",
    "tests/nr/test_couverture_questions_nr.py",
    "tests/nr/test_couverture_relance_omises_nr.py",
    "tests/nr/test_couverture_statut_global_nr.py",
    "tests/nr/test_debat_combinaisons_cout_nr.py",
    "tests/nr/test_decision_coherente_nr.py",
    "tests/nr/test_declaration_ts_cablage_non_prouve_nr.py",
    "tests/nr/test_delivery_integrity_remesure_par_rescan_nr.py",
    "tests/nr/test_deno_check_mode_test_nr.py",
    "tests/nr/test_dependabot_cooldown_nr.py",
    "tests/nr/test_dette_veille_illisible_n_est_pas_zero_nr.py",
    "tests/nr/test_diag_statut_par_cause_nr.py",
    "tests/nr/test_digest_budget_jetons_raisonnement_nr.py",
    "tests/nr/test_digest_rappel_json_apres_documents_nr.py",
    "tests/nr/test_digest_rotation_fournisseur_quota_nr.py",
    "tests/nr/test_digestion_deterministe_nr.py",
    "tests/nr/test_digestion_ne_bloque_pas_la_veille_nr.py",
    "tests/nr/test_digestion_nocturne_worker_nr.py",
    "tests/nr/test_digestion_organe_proprietaire_nr.py",
    "tests/nr/test_direction_liberer_nr.py",
    "tests/nr/test_disjoncteur_acces_fournisseur_nr.py",
    "tests/nr/test_disposition_terminale_veille_nr.py",
    "tests/nr/test_disque_par_service_publie_nr.py",
    "tests/nr/test_docker_vmm_pas_wsl_nr.py",
    "tests/nr/test_docs_chemins_morts_ellipse_nr.py",
    "tests/nr/test_dossier_code_reel_nr.py",
    "tests/nr/test_econome_inconnu_pas_calme_nr.py",
    "tests/nr/test_econome_surfaces_reelles_nr.py",
    "tests/nr/test_endocrine_recepteur_declare_reel_nr.py",
    "tests/nr/test_exclusion_datee_fournisseur_nr.py",
    "tests/nr/test_exclusion_surface_respectee_reaffectation_nr.py",
    "tests/nr/test_executeur_antigravity_gcp_nr.py",
    "tests/nr/test_executeur_sans_cales_de_doublure_nr.py",
    "tests/nr/test_exp_p1_mesure_nr.py",
    "tests/nr/test_explorer_page_autonome_nr.py",
    "tests/nr/test_extraction_etagee_gros_corpus_nr.py",
    "tests/nr/test_fausse_reponse_surcharge_francais_nr.py",
    "tests/nr/test_fiche_sans_manifeste_legacy_nr.py",
    "tests/nr/test_fiche_versionnee_autre_veille_nr.py",
    "tests/nr/test_fiches_legacy_unverified_nr.py",
    "tests/nr/test_filtre_critere_titre_resume_reels_nr.py",
    "tests/nr/test_forge_moltbook_nr.py",
    "tests/nr/test_forge_wolfram_nr.py",
    "tests/nr/test_garde_intent_endormi_sans_alerte_nr.py",
    "tests/nr/test_garde_recopie_cible_consigne_nr.py",
    "tests/nr/test_garde_tool_call_relais_mammouth_nr.py",
    "tests/nr/test_gate_cognitif_consultation_vue_nr.py",
    "tests/nr/test_gate_cognitif_creation_absence_prouvee_nr.py",
    "tests/nr/test_gate_cognitif_rognage_budget_nr.py",
    "tests/nr/test_gate_digestion_admet_la_soif_nr.py",
    "tests/nr/test_gemini_modele_existant_nr.py",
    "tests/nr/test_goap_capteur_obligatoire_nr.py",
    "tests/nr/test_goap_conseiller_trois_points_nr.py",
    "tests/nr/test_goap_en_attente_nr.py",
    "tests/nr/test_goap_json_tronque_nr.py",
    "tests/nr/test_goap_plan_symbolique_lot_c_nr.py",
    "tests/nr/test_goap_sussman_nr.py",
    "tests/nr/test_goap_symbolique_solide_nr.py",
    "tests/nr/test_goap_workflow_nr.py",
    "tests/nr/test_golden_rappel_canaux_nr.py",
    "tests/nr/test_graph_page_erreurs_visibles_nr.py",
    "tests/nr/test_graph_studio_gnn_et_spectral_nr.py",
    "tests/nr/test_graph_studio_node2vec_sans_zeros_nr.py",
    "tests/nr/test_harness_reveille_par_demande_oauth_nr.py",
    "tests/nr/test_hook_integrity_perimetre_owner_nr.py",
    "tests/nr/test_hub_boucle_sans_appel_bloquant_nr.py",
    "tests/nr/test_hub_client_repli_portee_journal_nr.py",
    "tests/nr/test_hub_kaggle_writeups_nr.py",
    "tests/nr/test_hub_outil_conseiller_nr.py",
    "tests/nr/test_hub_ressources_cablage_nr.py",
    "tests/nr/test_identite_nod_ring1_nr.py",
    "tests/nr/test_incomplet_raison_absente_nr.py",
    "tests/nr/test_inconnu_dit_quota_cout_nr.py",
    "tests/nr/test_ingest_ecarts_persistes_nr.py",
    "tests/nr/test_ingest_github_garde_doc_et_c_nr.py",
    "tests/nr/test_integrer_critique_elicitation_nr.py",
    "tests/nr/test_integrer_critique_repli_tray_nr.py",
    "tests/nr/test_intent_echos_inter_modeles_nr.py",
    "tests/nr/test_intent_miner_tour_humain_nr.py",
    "tests/nr/test_intent_verifier_provenance_par_occurrence_nr.py",
    "tests/nr/test_intention_modeles_et_mesure_fraiche_nr.py",
    "tests/nr/test_introspect_base_malformee_nr.py",
    "tests/nr/test_job_watch_bilan_reactives_nr.py",
    "tests/nr/test_journal_promotion_durable_nr.py",
    "tests/nr/test_juge_sortie_tronquee_nr.py",
    "tests/nr/test_jure2_troisieme_famille_nr.py",
    "tests/nr/test_jures_payants_reveillent_relais_nr.py",
    "tests/nr/test_jury_affirmations_code_nr.py",
    "tests/nr/test_jury_code_pertinence_nr.py",
    "tests/nr/test_jury_grands_modeles_nr.py",
    "tests/nr/test_jury_par_lots_nr.py",
    "tests/nr/test_jury_trace_et_recherche_probante_nr.py",
    "tests/nr/test_kaggle_pont_hub_unique_nr.py",
    "tests/nr/test_kaggle_writeups_nr.py",
    "tests/nr/test_lacune_motif_gabarit_nr.py",
    "tests/nr/test_lacunes_manifeste_recherche_nr.py",
    "tests/nr/test_lane_admission_except_muets_nr.py",
    "tests/nr/test_lean_verify_hors_arbre_partage_nr.py",
    "tests/nr/test_ledger_contrat_evidence_nr.py",
    "tests/nr/test_ligne_preuve_ponctuation_nr.py",
    "tests/nr/test_lignes_preuve_normalisees_nr.py",
    "tests/nr/test_livrable_ignore_jamais_reaffecte_nr.py",
    "tests/nr/test_livraison_chemin_absolu_espaces_nr.py",
    "tests/nr/test_livraison_manifestee_ledger_nr.py",
    "tests/nr/test_lourdeur_en_vol_recalculee_nr.py",
    "tests/nr/test_lourdeur_par_nature_nr.py",
    "tests/nr/test_mammouth_catalogue_et_cout_nr.py",
    "tests/nr/test_mammouth_plafond_appel_nr.py",
    "tests/nr/test_mammouth_plafond_modele_fort_nr.py",
    "tests/nr/test_manifeste_compact_fiche_nr.py",
    "tests/nr/test_marqueur_brouillon_prose_nr.py",
    "tests/nr/test_matiere_entiere_grand_modele_nr.py",
    "tests/nr/test_matiere_veille_multi_sources_nr.py",
    "tests/nr/test_mcp_config_claude_desktop_absent_nr.py",
    "tests/nr/test_mcp_ressources_listen_nr.py",
    "tests/nr/test_mcp_tools_call_resulttype_nr.py",
    "tests/nr/test_mcptox_descripteurs_nr.py",
    "tests/nr/test_merge_gate_dit_les_rouges_nr.py",
    "tests/nr/test_moltbook_battement_ressource_nr.py",
    "tests/nr/test_moltbook_bouton_tray_nr.py",
    "tests/nr/test_moltbook_capter_reponses_nr.py",
    "tests/nr/test_moltbook_defi_auto_nr.py",
    "tests/nr/test_moltbook_ecritures_gouvernees_nr.py",
    "tests/nr/test_moltbook_fil_tronque_nr.py",
    "tests/nr/test_moltbook_hub_reponse_dans_le_fil_nr.py",
    "tests/nr/test_moltbook_jury_reponses_nr.py",
    "tests/nr/test_moltbook_lecture_pointeur_nr.py",
    "tests/nr/test_moltbook_mesurer_apports_nr.py",
    "tests/nr/test_moltbook_post_flight_tiers_nr.py",
    "tests/nr/test_moltbook_publier_hub_nr.py",
    "tests/nr/test_moltbook_publier_tray_nr.py",
    "tests/nr/test_moltbook_reponse_repondue_nr.py",
    "tests/nr/test_moteur_durable_unique_nr.py",
    "tests/nr/test_motivation_decroissance_nr.py",
    "tests/nr/test_mrtr_confirmation_owner_nr.py",
    "tests/nr/test_nokido_stop_drapeau_fts_consomme_nr.py",
    "tests/nr/test_noyau_rsi_archive_elites_nr.py",
    "tests/nr/test_noyau_rsi_budget_campagne_nr.py",
    "tests/nr/test_noyau_rsi_campagne_fermee_nr.py",
    "tests/nr/test_noyau_rsi_contrat_candidat_nr.py",
    "tests/nr/test_noyau_rsi_controleur_ab_nr.py",
    "tests/nr/test_noyau_rsi_ood_reproduction_nr.py",
    "tests/nr/test_oauth_atrophie_sonde_gemini_perimee_nr.py",
    "tests/nr/test_oauth_mutex_corps_sans_attente_nr.py",
    "tests/nr/test_obsidian_lit_l_index_vivant_nr.py",
    "tests/nr/test_oo_windows_jauges_nr.py",
    "tests/nr/test_opencode_illisible_ne_plante_pas_nr.py",
    "tests/nr/test_opencode_instance_passerelle_nokido_nr.py",
    "tests/nr/test_ordonnancement_file_taches_nr.py",
    "tests/nr/test_ordres_superviseur_nommes_nr.py",
    "tests/nr/test_organ_pulse_sonde_nerf_ttl_nr.py",
    "tests/nr/test_organes_vitaux_ont_intention_nr.py",
    "tests/nr/test_otel_metriques_nr.py",
    "tests/nr/test_otel_sdk_disabled_respecte_nr.py",
    "tests/nr/test_pair_fichier_nomme_hors_arbre_nr.py",
    "tests/nr/test_pair_lire_reponse_par_id_nr.py",
    "tests/nr/test_pair_local_provenance_executeur_nr.py",
    "tests/nr/test_pair_ordre_repli_tray_nr.py",
    "tests/nr/test_pair_ouverture_par_fichier_nr.py",
    "tests/nr/test_pair_ouverture_sujet_prive_nr.py",
    "tests/nr/test_pair_reponse_casse_du_nom_nr.py",
    "tests/nr/test_paradigm_soumission_nr.py",
    "tests/nr/test_passerelle_identifiant_prefixe_nr.py",
    "tests/nr/test_passerelle_reasoning_tokens_nr.py",
    "tests/nr/test_pertinence_theme_ou_reutilisee_nr.py",
    "tests/nr/test_pistes_dedup_entre_lacunes_nr.py",
    "tests/nr/test_plafond_api_claude_nr.py",
    "tests/nr/test_pouls_identite_du_code_nr.py",
    "tests/nr/test_preuve_code_hors_python_nr.py",
    "tests/nr/test_preuves_citations_verifiees_nr.py",
    "tests/nr/test_promotion_chemin_candidat_nr.py",
    "tests/nr/test_promotion_fiche_creuse_nr.py",
    "tests/nr/test_promotion_juge_candidat_delegue_nr.py",
    "tests/nr/test_promotion_mise_en_scene_nr.py",
    "tests/nr/test_promotion_refuse_mecanique_nr.py",
    "tests/nr/test_promotion_sans_matiere_nr.py",
    "tests/nr/test_promotion_saute_candidats_mecaniques_nr.py",
    "tests/nr/test_promouvoir_cli_nr.py",
    "tests/nr/test_prompt_guard_doc_claude_code_nr.py",
    "tests/nr/test_prompt_guard_doc_github_nr.py",
    "tests/nr/test_providers_census_nr.py",
    "tests/nr/test_providers_politique_badge_nr.py",
    "tests/nr/test_quota_get_zero_token_nr.py",
    "tests/nr/test_quota_hook_n_ecrit_pas_gemini_md_nr.py",
    "tests/nr/test_rag_regroupe_meme_classe_confiance_nr.py",
    "tests/nr/test_rag_regroupe_textes_identiques_nr.py",
    "tests/nr/test_ram_zones_ombre_windows_nr.py",
    "tests/nr/test_rappel_etages_nr.py",
    "tests/nr/test_ratchet_forme_tronquee_nr.py",
    "tests/nr/test_rattrapage_cycle_de_vie_nr.py",
    "tests/nr/test_rattrapage_tient_intention_veille_nr.py",
    "tests/nr/test_rattrapage_veilles_depuis_nr.py",
    "tests/nr/test_rbac_tous_les_agents_nr.py",
    "tests/nr/test_ref_veille_posee_par_organe_nr.py",
    "tests/nr/test_refile_modele_agy_reste_gcp_nr.py",
    "tests/nr/test_refile_quota_agy_par_modele_nr.py",
    "tests/nr/test_refus_contenu_relance_analyse_nr.py",
    "tests/nr/test_refus_dit_sa_cause_nr.py",
    "tests/nr/test_refus_gratuit_opencode_pas_borne_nr.py",
    "tests/nr/test_refus_redacteur_passe_au_suivant_nr.py",
    "tests/nr/test_rejeu_jury_legacy_nr.py",
    "tests/nr/test_rejeu_publie_tel_que_montre_nr.py",
    "tests/nr/test_relais_owner_jures_payants_nr.py",
    "tests/nr/test_relance_branchement_nr.py",
    "tests/nr/test_reparation_bornee_nr.py",
    "tests/nr/test_replay_bench_evalset_nr.py",
    "tests/nr/test_repli_claude_dernier_recours_nr.py",
    "tests/nr/test_repli_jamais_vers_claude_headless_nr.py",
    "tests/nr/test_repli_raisonnement_fort_nr.py",
    "tests/nr/test_reponse_tache_organe_non_tronquee_nr.py",
    "tests/nr/test_reports_lister_sans_relecture_nr.py",
    "tests/nr/test_rerank_stats_nr.py",
    "tests/nr/test_retention_veille_lsh_nr.py",
    "tests/nr/test_retirer_fiche_veille_nr.py",
    "tests/nr/test_routeur_cooldown_par_modele_nr.py",
    "tests/nr/test_rsi_adaptateur_routage_nr.py",
    "tests/nr/test_rsi_essai_amendement_nr.py",
    "tests/nr/test_rsi_essai_prospectif_tirage_nr.py",
    "tests/nr/test_rsi_pilote_routage_nr.py",
    "tests/nr/test_sampler_cpu_reference_privee_nr.py",
    "tests/nr/test_sampler_latence_tick_nr.py",
    "tests/nr/test_searxng_bloc_api_migration_nr.py",
    "tests/nr/test_sense_alertes_owner_au_tour_nr.py",
    "tests/nr/test_service_endormi_par_superviseur_nr.py",
    "tests/nr/test_serving_audit_sans_balayage_fts_nr.py",
    "tests/nr/test_session_context_shim_filename_nr.py",
    "tests/nr/test_soif_enquete_integree_nr.py",
    "tests/nr/test_soif_frontiere_soin_soif_nr.py",
    "tests/nr/test_soif_instrument_wolfram_nr.py",
    "tests/nr/test_soif_journal_isole_des_tests_nr.py",
    "tests/nr/test_soif_juges_adaptateur_borne_nr.py",
    "tests/nr/test_soif_lacunes_isolees_des_tests_nr.py",
    "tests/nr/test_soif_nuit_productive_nr.py",
    "tests/nr/test_soif_trois_axes_nr.py",
    "tests/nr/test_soif_veille_porte_critere_lacune_nr.py",
    "tests/nr/test_soin_banc_escalade_une_fois_nr.py",
    "tests/nr/test_sonde_identite_jamais_reaffectee_nr.py",
    "tests/nr/test_sonde_interface_nr.py",
    "tests/nr/test_spawn_bac_emet_jeton_de_job_nr.py",
    "tests/nr/test_startup_erreur_fatale_rc_temp_nr.py",
    "tests/nr/test_statusline_causes_regroupees_nr.py",
    "tests/nr/test_stop_absence_sans_consultation_nr.py",
    "tests/nr/test_stop_commande_hors_tray_nr.py",
    "tests/nr/test_superviseur_restart_explicite_relance_nr.py",
    "tests/nr/test_superviseur_restart_port_tenu_nr.py",
    "tests/nr/test_symbiose_epargne_la_matiere_de_digestion_nr.py",
    "tests/nr/test_symbiose_epargne_le_jury_nr.py",
    "tests/nr/test_symbiose_epargne_tache_organe_nr.py",
    "tests/nr/test_tach_canonique_nr.py",
    "tests/nr/test_task_duo_waves_bloque_pas_force_nr.py",
    "tests/nr/test_trace_decision_contrat_nr.py",
    "tests/nr/test_trace_sidecar_abstention_dite_nr.py",
    "tests/nr/test_trace_spine_afferences_atlas_nr.py",
    "tests/nr/test_trace_spine_rotation_nr.py",
    "tests/nr/test_trace_writer_endormi_par_politique_nr.py",
    "tests/nr/test_transitoire_dit_une_fois_nr.py",
    "tests/nr/test_tray_rappel_montre_la_commande_nr.py",
    "tests/nr/test_tri_incertain_monte_au_grand_modele_nr.py",
    "tests/nr/test_trusted_pythonpath_racine_nr.py",
    "tests/nr/test_tui_sert_nr.py",
    "tests/nr/test_ui_campagne_live_nr.py",
    "tests/nr/test_ui_campagne_live_sans_repli_nr.py",
    "tests/nr/test_ui_campaign_clic_par_effet_nr.py",
    "tests/nr/test_ui_clics_budget_nr.py",  # lot 3 : attentes sur condition, rechargement conditionnel, menu dedoublonne
    "tests/nr/test_reveil_diagnostic_echantillon_nr.py",  # 11/12 : reveil journalise, --routes diagnostic, echantillon /docs
    "tests/nr/test_graph_bail_rechargement_nr.py",  # 11/12 : recharger une page n'eteint plus le service a la demande
    "tests/nr/test_ui_campaign_page_figee_bornee_nr.py",  # 10/12 : navigateur, reseau et coffre factices
    "tests/nr/test_un_seul_lecteur_capacite_nr.py",
    "tests/nr/test_vague_candidats_idempotente_nr.py",
    "tests/nr/test_vague_candidats_nr.py",
    "tests/nr/test_vague_escalade_llm_nr.py",
    "tests/nr/test_vague_regenere_brouillon_perime_nr.py",
    "tests/nr/test_veille_anti_captcha_nr.py",
    "tests/nr/test_veille_hub_restart_ordre_courant_nr.py",
    "tests/nr/test_veille_index_sur_h_nr.py",
    "tests/nr/test_veille_ingestion_v_suspendue_nr.py",
    "tests/nr/test_veille_redigerer_promouvoir_nr.py",
    "tests/nr/test_veille_redigerer_rouvrir_cli_nr.py",
    "tests/nr/test_veille_repli_tavily_nr.py",
    "tests/nr/test_veille_store_sans_content_nr.py",
    "tests/nr/test_veille_verdict_ingere_store_zero_nr.py",
    "tests/nr/test_veilleur_tache_en_file_nr.py",
    "tests/nr/test_veilleur_tache_illisible_dit_nr.py",
    "tests/nr/test_veilleur_tache_journal_executeur_nr.py",
    "tests/nr/test_vitals_d3dkmt_igpu_nr.py",
    "tests/nr/test_vitals_vm_memoire_nr.py",
    "tests/nr/test_vitals_volume_libre_min_nr.py",
    "tests/nr/test_voie1_contexte_du_vivant_nr.py",
    "tests/nr/test_watch_worker_pouls_rythme_nr.py",
    "tests/nr/test_windows_sandbox_temp_nettoye_nr.py",
    "tests/nr/test_wj_avec_fiche_preuve_canonique_nr.py",
    "tests/nr/test_workflows_zizmor_nr.py",
    # 08/12 : rouges SEULS corriges (import nu de tools/, etat vivant des quotas, docs/INDEX.md regenere).
    "tests/nr/test_organ_pulse_cortisol_auto_entretenu_nr.py",
    "tests/nr/test_consigne_tache_sous_persona_nr.py",
    "tests/nr/test_orientation_depot_nr.py",
    "tests/nr/test_formel_racine_publiable_nr.py",
    # 08/12 : NR take-home verts (push au depot PRIVE, choix owner ; bloques au public par config/sujets_prives.txt).
    "tests/nr/test_bench_takehome_juge_durci_nr.py",
    "tests/nr/test_digestion_takehome_reportee_nr.py",
    "tests/nr/test_juger_takehome_court_nr.py",
    "tests/nr/test_lean_takehome_identites_nr.py",
    "tests/nr/test_lean_takehome_round_nr.py",
    "tests/nr/test_rsi_adaptateur_vliw_nr.py",
    "tests/nr/test_soif_banc_takehome_zero_admissible_nr.py",
    "tests/nr/test_takehome_colonie_raccordee_nr.py",
    "tests/nr/test_takehome_contrat_unique_nr.py",
    "tests/nr/test_takehome_evolution_cause_refus_nr.py",
    "tests/nr/test_takehome_evolution_panel_nr.py",
    "tests/nr/test_takehome_filtre_panel_nr.py",
    "tests/nr/test_takehome_juge_conforme_paradigm_nr.py",
    "tests/nr/test_takehome_map_elites_nr.py",
    "tests/nr/test_takehome_modele_monde_nr.py",
    "tests/nr/test_takehome_negatifs_archives_nr.py",
    "tests/nr/test_takehome_panel_motif_nr.py",
    "tests/nr/test_takehome_reference_officielle_nr.py",
    # 13/12 : PRV-001 (preuve CI signee), pre-vol, search_recent hors boucle (garde-pure RED, job_63f82885a573)
    "tests/nr/test_ci_proof_jwks_versionne_nr.py",
    "tests/nr/test_ci_proof_signee_nr.py",
    "tests/nr/test_ci_reference_pre_vol_nr.py",
    "tests/nr/test_ci_reference_prevol_pip_audit_nr.py",
    "tests/nr/test_etage0_basetemp_preuve_nr.py",
    "tests/nr/test_sdist_reproductible_nr.py",
    "tests/nr/test_ordre_ci_run_actions_nr.py",
    "tests/nr/test_ci_reference_signer_run_nr.py",
    "tests/nr/test_etat_arbre_sous_compte_job_nr.py",
    "tests/nr/test_hub_signer_preuve_ci_nr.py",
    "tests/nr/test_search_recent_fts_hors_boucle_nr.py",
    "tests/nr/test_signature_hub_typ_explicite_nr.py",
    "tests/nr/test_bac_outil_forge_motif_lisible_nr.py",
    "tests/nr/test_lean_verify_erreurs_lisibles_nr.py",
    "tests/nr/test_negociation_intention_affichee_nr.py",
    # repro CI 13/12 (a42e49a32) : correctifs A, B, C, E et livraisons AGY maturite/cartes
    "tests/nr/test_dist_workflows_chemin_long_nr.py",
    "tests/nr/test_sandbox_creds_worktree_nr.py",
    "tests/nr/test_lean_verify_parallelisme_borne_nr.py",
    "tests/nr/test_import_handlers_sans_faiss_nr.py",
    "tests/nr/test_ci_shard_openmp_borne_nr.py",
    "tests/nr/test_cartes_federees_nr.py",
    "tests/nr/test_carte_maturite_nr.py",
    "tests/nr/test_leurres_sans_motif_de_secret_nr.py",
    "tests/nr/test_dist_public_sandbox_liste_blanche_nr.py",
    "tests/nr/test_correspondance_mltrl_niveaux_sources_nr.py",
    "tests/nr/test_niveau_ntp_nr.py",
    "tests/nr/test_ps_sandbox_confinement_nr.py",
    # Gate capacites : `fichier.py:7474` est une reference de ligne, pas un port (CI b2c7efa81, 20/12).
    "tests/nr/test_capability_ports_ref_ligne_nr.py",
    # 20/12 : garde-pure RED sur b9eea094b5e9 (CI de reference refusee, job_5f4087be7d63). Triage officiel
    # forge_suite_pure_triage (_marqueurs + valider, chacun SEUL hors ligne, job_155fe329efe5) : 233 verts.
    "tests/nr/test_a2ui_validateur_v1_0_nr.py",
    "tests/nr/test_acp_client_env_liste_blanche_nr.py",
    "tests/nr/test_acp_resultats_acl_fermee_nr.py",
    "tests/nr/test_acp_router_erreurs_dites_nr.py",
    "tests/nr/test_acp_set_mode_et_init_nr.py",
    "tests/nr/test_acp_tour_stopreason_nr.py",
    "tests/nr/test_acp_worker_fichiers_hostiles_nr.py",
    "tests/nr/test_acp_ws_identite_du_credential_nr.py",
    "tests/nr/test_admission_bus_central_nr.py",
    "tests/nr/test_admission_par_slot_nr.py",
    "tests/nr/test_agy_mode_orchestrator_nr.py",
    "tests/nr/test_agy_trois_orchestrateurs_nr.py",
    "tests/nr/test_amygdale_rejeu_seuils_nr.py",
    "tests/nr/test_ancres_invariants_routeur_nr.py",
    "tests/nr/test_arbitre_porte_signal_additif_nr.py",
    "tests/nr/test_artefact_local_sans_revendication_l3_nr.py",
    "tests/nr/test_assign_rend_fiche_decision_nr.py",
    "tests/nr/test_aucun_chemin_personnel_en_dur_nr.py",
    "tests/nr/test_authz_matrice_illisible_nr.py",
    "tests/nr/test_authz_shadow_temps2_nr.py",
    "tests/nr/test_bac_ne_tente_plus_le_coffre_nr.py",
    "tests/nr/test_backup_manifeste_illisible_dit_nr.py",
    "tests/nr/test_bot_publier_signature_prouvee_nr.py",
    "tests/nr/test_bridge_launch_mediation_bac_nr.py",
    "tests/nr/test_bus_l4_edge_nr.py",
    "tests/nr/test_bus_t03_kind_fiable_datagramme_nr.py",
    "tests/nr/test_bus_t09_pas_d_injection_stdin_agy_nr.py",
    "tests/nr/test_call_cascade_forced_provider_nr.py",
    "tests/nr/test_call_cascade_garde_critique_nr.py",
    "tests/nr/test_cf19c_acp_comptage_nr.py",
    "tests/nr/test_cf19c_echappements_web_nr.py",
    "tests/nr/test_changelog_ligne_provenance_nr.py",
    "tests/nr/test_ci_lancer_depot_nr.py",
    "tests/nr/test_cli_harness_env_liste_blanche_nr.py",
    "tests/nr/test_code_genere_compte_non_fiable_nr.py",
    "tests/nr/test_codeql_bad_tag_filter_nr.py",
    "tests/nr/test_codex_bac_windows_nr.py",
    "tests/nr/test_codex_harness_vivant_nr.py",
    "tests/nr/test_coeur_muet_detecte_nr.py",
    "tests/nr/test_coffre_enveloppe_hors_windows_nr.py",
    "tests/nr/test_coffre_obsidian_conformite_c11_nr.py",
    "tests/nr/test_coffre_reserve_audit_mammouth_nr.py",
    "tests/nr/test_coffre_reserves_hors_commun_nr.py",
    "tests/nr/test_coffre_test_isolation_totale_nr.py",
    "tests/nr/test_commit_session_provenance_nr.py",
    "tests/nr/test_comptes_bac_masques_ecran_connexion_nr.py",
    "tests/nr/test_conformite_decompte_nr.py",
    "tests/nr/test_conformite_decompte_vocabulaire_niveau_nr.py",
    "tests/nr/test_contexte_cite_entre_parentheses_nr.py",
    "tests/nr/test_contexte_cite_non_suivi_servi_depuis_root_nr.py",
    "tests/nr/test_contexte_rendu_liste_nr.py",
    "tests/nr/test_copilot_consigne_par_fichier_nr.py",
    "tests/nr/test_coupe_circuit_partiel_livre_nr.py",
    "tests/nr/test_delegation_coupee_si_remplacee_nr.py",
    "tests/nr/test_delegation_owner_directed_nr.py",
    "tests/nr/test_deny_coffre_comptes_bac_nr.py",
    "tests/nr/test_dep_mcp_bornee_v1_nr.py",
    "tests/nr/test_dispatch_intent_capacite_nr.py",
    "tests/nr/test_dispatchers_exec_dans_le_bac_nr.py",
    "tests/nr/test_dist_codeql_embarque_nr.py",
    "tests/nr/test_release_joint_un_sbom_nr.py",
    "tests/nr/test_dist_exclut_tests_de_modules_prives_nr.py",
    "tests/nr/test_dist_sans_test_orphelin_nr.py",
    "tests/nr/test_dist_url_publiques_nr.py",
    "tests/nr/test_dist_vendored_intact_nr.py",
    "tests/nr/test_dlg034_rendu_preserve_fin_de_voie_nr.py",
    "tests/nr/test_echappements_valides_nr.py",
    "tests/nr/test_effort_transmis_journalise_nr.py",
    "tests/nr/test_embed_router_politique_vs_panne_nr.py",
    "tests/nr/test_encode_1024_compteurs_repli_nr.py",
    "tests/nr/test_env_delegue_liste_blanche_nr.py",
    "tests/nr/test_essai_rsi_hors_essai_motive_nr.py",
    "tests/nr/test_etat_sommeil_emetteur_nr.py",
    "tests/nr/test_event_hub_admission_bus_nr.py",
    "tests/nr/test_event_hub_champs_transport_nr.py",
    "tests/nr/test_eventbus_trusted_nr.py",
    "tests/nr/test_fiche_vers_chemins_nr.py",
    "tests/nr/test_firewall_pre_fail_open_visible_nr.py",
    "tests/nr/test_frugal_cascade_sans_code_mort_nr.py",
    "tests/nr/test_gate_binaire_nouveau_refuse_nr.py",
    "tests/nr/test_gate_lock_de_build_legitime_nr.py",
    "tests/nr/test_gate_matrice_sync_nr.py",
    "tests/nr/test_gui_switch_conf_transfer_nr.py",
    "tests/nr/test_harness_stdin_rompu_nr.py",
    "tests/nr/test_hooks_muets_sans_perte_nr.py",
    "tests/nr/test_hub_handlers_do_ci_defini_nr.py",
    "tests/nr/test_identifiants_profil_garde_nr.py",
    "tests/nr/test_identite_claude_api_oauth_provenance_nr.py",
    "tests/nr/test_idn_rbac_001_refus_par_defaut_nr.py",
    "tests/nr/test_idn_rbac_002_observation_routes_nr.py",
    "tests/nr/test_idn_rbac_003_observation_nr.py",
    "tests/nr/test_idn_rbac_004_forge_deep_explore_nr.py",
    "tests/nr/test_idn_rbac_004_gate_alias_nr.py",
    "tests/nr/test_idn_rbac_005_borne_maitre_par_defaut_nr.py",
    "tests/nr/test_idn_rbac_006_ring_unique_nr.py",
    "tests/nr/test_immunite_apprend_du_journal_reel_nr.py",
    "tests/nr/test_inbox_tick_horloge_nr.py",
    "tests/nr/test_integrite_master_revocation_scope_nr.py",
    "tests/nr/test_intention_au_stade_message_nr.py",
    "tests/nr/test_intention_creation_armee_nr.py",
    "tests/nr/test_intention_creation_observation_nr.py",
    "tests/nr/test_intoto_verif_c7_nr.py",
    "tests/nr/test_introspect_fiches_sans_doublon_nr.py",
    "tests/nr/test_jeton_pour_sans_repli_statique_bac_nr.py",
    "tests/nr/test_journal_corps_nr.py",
    "tests/nr/test_journal_identites_delegation_nr.py",
    "tests/nr/test_juge_premiere_requete_nr.py",
    "tests/nr/test_lecteur_unique_pouls_nr.py",
    "tests/nr/test_ledger_sha_change_emis_nr.py",
    "tests/nr/test_llm_endpoint_liste_blanche_nr.py",
    "tests/nr/test_lot_final_sans_chemin_local_nr.py",
    "tests/nr/test_m2m_cles_dupliquees_nr.py",
    "tests/nr/test_m2m_ecriture_transaction_appelant_nr.py",
    "tests/nr/test_m2m_enveloppe_transaction_nr.py",
    "tests/nr/test_m2m_migration_lot1_nr.py",
    "tests/nr/test_m2m_migration_lot2_nr.py",
    "tests/nr/test_m2m_mode_error_par_emetteur_nr.py",
    "tests/nr/test_m2m_mode_origine_alias_nr.py",
    "tests/nr/test_m2m_origine_signee_nr.py",
    "tests/nr/test_magasin_state_nr.py",
    "tests/nr/test_mammouth_journal_veilleur_nr.py",
    "tests/nr/test_mcp_resources_read_code_2026_nr.py",
    "tests/nr/test_mcp_server_journal_illisible_nr.py",
    "tests/nr/test_membrane_aead_mission_nr.py",
    "tests/nr/test_membrane_audit_famille3_nr.py",
    "tests/nr/test_membrane_b64_outil_nr.py",
    "tests/nr/test_membrane_c5a_dpapi_token_nr.py",
    "tests/nr/test_membrane_cle_mission_nr.py",
    "tests/nr/test_membrane_contenu_opaque_bytes_nr.py",
    "tests/nr/test_membrane_contenu_opaque_nr.py",
    "tests/nr/test_membrane_master_key_coffre_nr.py",
    "tests/nr/test_membrane_motifs_sans_sujets_nr.py",
    "tests/nr/test_membrane_srv_prefixe_nr.py",
    "tests/nr/test_merge_gate_rouge_nomme_nr.py",
    "tests/nr/test_metier_pool_personas_nr.py",
    "tests/nr/test_miroir_verified_illisible_refuse_nr.py",
    "tests/nr/test_modeles_pickle_verifies_nr.py",
    "tests/nr/test_mypy_cible_version_minimale_nr.py",
    "tests/nr/test_naissance_ligne_corrompue_journalisee_nr.py",
    "tests/nr/test_need_clarify_jamais_reaffecte_nr.py",
    "tests/nr/test_npz_sans_pickle_nr.py",
    "tests/nr/test_nr_paramiko_tofu.py",
    "tests/nr/test_organes_vitaux_jamais_endormis_nr.py",
    "tests/nr/test_organisme_vivant_blocked_alerte_nr.py",
    "tests/nr/test_pair_rag_classement_bm25_nr.py",
    "tests/nr/test_palier_effort_drapeaux_mesures_nr.py",
    "tests/nr/test_paquet_premiere_requete_motif_nr.py",
    "tests/nr/test_path_injection_restants_nr.py",
    "tests/nr/test_personas_sante_intrusion_nr.py",
    "tests/nr/test_pipeline_veille_motif_watch_nr.py",
    "tests/nr/test_pipeline_veille_pas_veilleur_nr.py",
    "tests/nr/test_pipelines_point_entree_options_reelles_nr.py",
    "tests/nr/test_plateforme_build_declaree_nr.py",
    "tests/nr/test_portail_cle_agent_es256_nr.py",
    "tests/nr/test_porte_sommeil_nr.py",
    "tests/nr/test_pouls_clients_du_lecteur_unique_nr.py",
    "tests/nr/test_pouls_porte_capacite_nr.py",
    "tests/nr/test_process_user_input_contrat_appel_nr.py",
    "tests/nr/test_profil_communautaire_public_nr.py",
    "tests/nr/test_promo_next_tray_nr.py",
    "tests/nr/test_provider_ask_secret_guard_nr.py",
    "tests/nr/test_proxy_refus_pare_feu_pas_auth_nr.py",
    "tests/nr/test_ps_sandbox_env_liste_blanche_nr.py",
    "tests/nr/test_ps_sandbox_jea_non_retrograde_nr.py",
    "tests/nr/test_publication_depuis_runner_heberge_nr.py",
    "tests/nr/test_pytest_warnings_actifs_nr.py",
    "tests/nr/test_quality_gate_affichage_score_brut_nr.py",
    "tests/nr/test_quality_gate_fatal_illisible_nr.py",
    "tests/nr/test_ram_soi_exclut_pouls_perime_nr.py",
    "tests/nr/test_rbac_audit_horodatage_utc_nr.py",
    "tests/nr/test_rbac_list_entities_sql_lie_nr.py",
    "tests/nr/test_readme_inventaire_observation_nr.py",
    "tests/nr/test_readme_inventaire_preuves_nr.py",
    "tests/nr/test_reaffectation_surface_respecte_capacite_nr.py",
    "tests/nr/test_reference_interface_a_jour_nr.py",
    "tests/nr/test_registre_route_task_sans_task_router_nr.py",
    "tests/nr/test_regulateurs_single_flight_nr.py",
    "tests/nr/test_rejeu_red_basetemp_nr.py",
    "tests/nr/test_release_brouillon_avant_tag_nr.py",
    "tests/nr/test_release_chaine_pousse_par_le_bot_nr.py",
    "tests/nr/test_release_manifeste_licence_par_artefact_nr.py",
    "tests/nr/test_release_par_pr_politique_nr.py",
    "tests/nr/test_release_refus_brouillon_nr.py",
    "tests/nr/test_releve_reglages_github_nr.py",
    "tests/nr/test_remediation_pouls_sur_le_coeur_nr.py",
    "tests/nr/test_repartiteur_exclut_executeur_defaillant_nr.py",
    "tests/nr/test_reprise_prompt_guard_descriptor_bool_nr.py",
    "tests/nr/test_reprise_ui_moulinette_cible_resultat_nr.py",
    "tests/nr/test_ressource_delegation_context_nr.py",
    "tests/nr/test_rien_produit_sous_contrat_nr.py",
    "tests/nr/test_rotation_echec_ecriture_nr.py",
    "tests/nr/test_route_taches_via_cascade_nr.py",
    "tests/nr/test_router_add_key_au_coffre_nr.py",
    "tests/nr/test_rsp_decision_par_action_nr.py",
    "tests/nr/test_rsp_ring4_exec_refuse_nr.py",
    "tests/nr/test_runas_mode_confiance_nr.py",
    "tests/nr/test_runner_selfhosted_non_reutilise_pour_publier_nr.py",
    "tests/nr/test_scan_securite_ci_bloquant_nr.py",
    "tests/nr/test_sec_cmp_003_intention_gate_dispatch_nr.py",
    "tests/nr/test_secret_egress_saisie_echo_nr.py",
    "tests/nr/test_secrets_set_saisie_masquee_nr.py",
    "tests/nr/test_sequestre_cle_backup_prive_nr.py",
    "tests/nr/test_session_fiche_cablage_nr.py",
    "tests/nr/test_session_vers_fiche_nr.py",
    "tests/nr/test_snn_selftest_zero_epoch_nr.py",
    "tests/nr/test_spatial_cache_json_nr.py",
    "tests/nr/test_sqlcipher_cle_passphrase_nr.py",
    "tests/nr/test_ssh_cle_hote_epinglee_nr.py",
    "tests/nr/test_stack_trace_next_nr.py",
    "tests/nr/test_statebus_agy_lancement_nr.py",
    "tests/nr/test_statebus_agy_stream_nr.py",
    "tests/nr/test_statebus_agy_usage_reel_nr.py",
    "tests/nr/test_statusline_sans_fenetre_nr.py",
    "tests/nr/test_suite_pure_sur_pr_nr.py",
    "tests/nr/test_swarm_sse_borne_nr.py",
    "tests/nr/test_task_router_deprecie_nr.py",
    "tests/nr/test_task_status_reaff_inconnu_nr.py",
    "tests/nr/test_tirage_rsi_previol_quota_nr.py",
    "tests/nr/test_tls_serveurs_pfs_nr.py",
    "tests/nr/test_tmp_drafts_non_purgeable_nr.py",
    "tests/nr/test_trame_identique_transports_nr.py",
    "tests/nr/test_transitions_taches_au_journal_nr.py",
    "tests/nr/test_transitoires_jamais_livres_nr.py",
    "tests/nr/test_tunnel_launch_ressource_absente_nr.py",
    "tests/nr/test_ui_generate_meta_echappee_nr.py",
    "tests/nr/test_vitrine_coherente_nr.py",
    "tests/nr/test_web_hub_famille4_xss_nr.py",
    "tests/nr/test_web_hub_pas_de_trace_exposee_nr.py",
    "tests/nr/test_whoami_trois_etats_nr.py",
    "tests/nr/test_workflows_sans_injection_nr.py",
    "tests/nr/test_xss_dom_web_hub_nr.py",
    "tests/nr/test_zmq_enveloppe_v1_nr.py",
    # 20/12 : les 6 rouges du meme triage, corriges en 8f6b1a354 (rejeu 107 verts job_a25808b4ab04) ; pre-vol RED
    # sans eux (job_07915c2947a0).
    "tests/nr/test_aucune_lecture_secret_hors_coffre_nr.py",
    "tests/nr/test_bac_refus_hors_windows_nr.py",
    "tests/nr/test_docs_controle_source_nr.py",
    "tests/nr/test_pas_de_tempfile_mktemp_nr.py",
    "tests/nr/test_porte_thalamique_nr.py",
    "tests/nr/test_tag_refuse_sans_suite_pure_verte_nr.py",
    # 20/12 : cliquet de couverture (etage 0 FAIL, job_57e4a0d0b48c) -- forge_banc_superviseur_cycle_vie sans NR.
]

# ── tests d'APPUI generes ────────────────────────────────────────────────────
# NON inscrits dans la suite pure — MESURE du 2026-09-08, abstention DELIBEREE.
#
# Verses d'un bloc dans PURE_TESTS, ils font CRASHER pytest : rc 0xC0000005
# (ACCESS_VIOLATION) au 8717e test, sans resume, sans JUnit, sans stderr — trois runs
# de CI perdus a chercher un test rouge qui n'existait pas. Or chacun passe SEUL, et
# par lots de quatre : ce n'est donc aucun module en particulier, c'est le CUMUL de
# quelques milliers d'imports dans UN process. Meme motif que `_a_part` plus bas, ou
# des fichiers sont deja joues dans une invocation separee pour cette raison.
#
# Tant que leur integration n'est pas MESUREE (invocation dediee, ou lots bornes),
# les inscrire ferait rougir la CI de tout le monde pour un gain de metrique. On
# observe avant d'enforcer — et on l'ECRIT, plutot que de laisser une absence passer
# pour un oubli.
#
# Consequence assumee : ces tests ne protegent aucune surface tant qu'ils ne sont pas
# dans la suite, et `perimetre non vide` ne les compte pas non plus (ils echappent aux
# quatre conventions ET a la detection par import, qui ne voit pas `import_module`).
# Les deux points restent OUVERTS.

# ast-bunker (miroir eco-shield.yml job ast-bunker) : parse + feature-flags.
_BUNKER_TARGETS = [
    "app/forge_collab_modes.py",
    "app/forge_ollama_bridge.py",
    "app/forge_prompt_guard.py",
    "app/forge_conv_sanitizer.py",
    "app/forge_env_crypt.py",
    "app/forge_settings.py",
    "tools/nokido_mcp_server.py",
]


def _has(mod: str) -> bool:
    try:
        __import__(mod)
        return True
    except Exception:
        return False


def _args_selection_impacte(a, has, modifies=None) -> tuple:
    """(args pytest, env, moteur) de la selection ``--impacte`` -- testmon en est le MOTEUR (choix owner 10/11 ;
    livrable OPENCODE_GPTOSS 8d6f77dfa). 1) ``--impacte`` + testmon -> ``-p testmon.pytest_testmon --testmon`` +
    TESTMON_DATAFILE=<racine>/sandbox/ci/.testmondata ; 2) sans testmon -> heuristique par fichiers actuelle ;
    3) sans ``--impacte`` -> JAMAIS testmon (la CI de reference reste complete et certifiante).
    `-p` explicite (verificateur, 10/11) : la suite pure tourne sous PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, ou
    `--testmon` seul est rejete (« unrecognized arguments: --testmon », mesure)."""
    def _get(key, default=False):
        return a.get(key, default) if isinstance(a, dict) else getattr(a, key, default)

    if not bool(_get("impacte", False)):
        return [], {}, None
    # 09/12 : testmon ne suit que le code Python execute, pas un fichier LU par un test (requirements.txt lu par
    # test_manifeste_distribution_nr : modifie par c78c286a7, le NR n'a pas tourne). Fichier global touche -> pas
    # de --testmon, suite complete : meme prudence que forge_ci_selection._est_global (NR cas4/cas5).
    try:
        from forge_ci_selection import _est_global
        _globaux = sorted({m for m in (modifies or []) if m and _est_global(m)})
    except ImportError:
        _globaux = []
    if _globaux:
        return [], {}, "complet (fichier global touche : %s ; testmon ne suit pas les fichiers lus)" % (
            ", ".join(_globaux[:3]))
    if callable(has) and bool(has("testmon")):
        datafile = ROOT / "sandbox" / "ci" / ".testmondata"
        return ["-p", "testmon.pytest_testmon", "--testmon"], {"TESTMON_DATAFILE": str(datafile)}, "testmon"
    return [], {}, "fichiers (testmon absent)"


def _options_cache_pytest(impacte_args) -> list:
    """Options de cache de la commande pytest de la suite pure. Par defaut `-p no:cacheprovider` (aucune ecriture
    de .pytest_cache dans le depot). Avec testmon, le cacheprovider est REQUIS : testmon lit `options["lf"]`, que
    seul ce plugin declare -- sans lui, INTERNALERROR KeyError: 'lf' et aucune iteration --impacte ne tourne
    (mesure 23/11, NR tests/nr/test_impacte_testmon_cacheprovider_nr.py). Son cache va alors sous sandbox/ci."""
    if "--testmon" in (impacte_args or []):
        return ["-o", "cache_dir=%s" % (ROOT / "sandbox" / "ci" / ".pytest_cache")]
    return ["-p", "no:cacheprovider"]


# ── TROIS ETATS, PAS DEUX ────────────────────────────────────────────────────
# PASS   : le gate a tourne et n'a rien trouve.
# FAIL   : le gate a tourne et a trouve un defaut.
# UNKNOWN: le gate n'a PAS PU se prononcer (outil absent, service down, secret
#          manquant). Ce n'est pas un succes — c'est une ABSENCE DE MESURE.
#
# MESURE 2026-08-14 : `return name, (ok or not blocking)` rendait TRUE pour tout
# gate non bloquant, meme en echec. Au resume, pip-audit trouvant 18
# vulnerabilites, archi-lint violant les Golden Rules et gitleaks introuvable
# s'affichaient tous en vert. Et un rc!=0 « binaire absent » etait indistinguable
# d'un rc!=0 « defaut trouve ». Dix commits ont ete pousses ce jour-la sur la foi
# de ce vert.
#
# Un UNKNOWN sur un domaine CRITIQUE bloque la livraison — sauf si un SUPPLEANT
# est declare : un controle peut legitimement etre couvert ailleurs, mais cela
# doit etre ECRIT, pas suppose.
_INCONCLUS: list = []

# Duree de CHAQUE gate, remplie par `_run` (leur point de passage unique). Sert a
# repondre « quel gate coute quoi » par la mesure, et non par la reputation des
# outils. Ajoute le 2026-09-04 quand la suite pure a cesse d'etre le goulot.
_CHRONO: list = []


def _afficher_chrono() -> None:
    """Classement des gates par duree, du plus cher au moins cher.

    Sans ce classement, la prochaine optimisation viserait ce qu'on CROIT lent. Le
    total est rappele pour que chaque part se lise en proportion : gagner 80 % sur
    un gate qui pese 3 % du temps ne se voit pas (loi d'Amdahl, deja verifiee ici --
    diviser pytest par trois n'a fait baisser la CI complete que de 23 %).
    """
    if not _CHRONO:
        return
    total = sum(d for _n, d in _CHRONO)
    print("\n\033[1;36m═══ TEMPS PAR GATE ═══\033[0m")
    for nom, d in sorted(_CHRONO, key=lambda x: x[1], reverse=True):
        part = (d / total * 100) if total else 0
        barre = "█" * max(1, int(part / 2.5))
        print("  %6.1f s  %5.1f%%  %-38s %s" % (d, part, nom[:38], barre))
    print("  %6.1f s  100.0%%  TOTAL (gates seuls, hors orchestration)" % total)
# CAUSES D'ANERGIE MESUREES. Une anergie sans cause ni suppleant se relit comme
# une negligence ; nommee, elle devient soit reparable, soit assumee.
# ⚠️ N'inscrire ici qu'une cause MESUREE, jamais supposee : une explication
# inventee est pire qu'une case vide, elle clot l'enquete.
def _coffre_de_l_installation():
    """Le coffre DPAPI de l'INSTALLATION — pas celui de l'arbre juge.

    En mode `--reference`, `ROOT` designe un worktree detache ou `data/` est
    gitignore : le coffre n'y est pas. On remonte alors au depot principal par
    le `gitdir` du worktree (`.git` y est un FICHIER, pas un dossier).

    Rend `None` quand il ne trouve pas — et l'appelant le DIT. Ne devine jamais
    un chemin : un coffre absent et un coffre vide se lisent tous deux « secret
    absent », donc une fausse piste couterait une enquete.

    ⚠️ Cette fonction doit rester au NIVEAU MODULE. Posee une premiere fois
    juste avant le bloc `ui-acceptance`, dont le commentaire est INDENTE, elle
    a coupe en deux la fonction englobante : 23 `undefined name` sur `a` et
    `results`, et les tests restaient verts parce qu'aucun ne traverse cette
    zone. Une ancre indentee ne recoit jamais un `def` de premier niveau.
    """
    local = ROOT / "data" / "machine_vault.dat"
    if local.exists():
        return local
    g = ROOT / ".git"
    try:
        if g.is_file():
            brut = g.read_text(encoding="utf-8", errors="replace").strip()
            if brut.startswith("gitdir:"):
                p = Path(brut.split(":", 1)[1].strip())
                # .../<depot>/.git/worktrees/<nom>  ->  <depot>/data/...
                for parent in p.parents:
                    if parent.name == ".git":
                        cand = parent.parent / "data" / "machine_vault.dat"
                        if cand.exists():
                            return cand
                        break
    except OSError:  # muet-ok : on rend None, et l'appelant l'annonce
        pass
    return None


_ANERGIE_CAUSES = {
    "pip-audit": (
        "POLITIQUE DE COMPTE, pas une panne. La CI tourne sous "
        "`LaForgeSbxOffline`, dont l'egress est bloque : mesure du 2026-09-17, "
        "meme machine et meme instant, `pypi.org` rend HTTP 000 en 0,03 s "
        "sous ce compte (refus LOCAL immediat) et HTTP 200 en 0,33 s sous "
        "`LaForgeSbxOnline`. Seul le COMPTE change. "
        "`DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE` : installer pip-audit n'y "
        "changerait rien, l'outil tourne. Et l'herméticite de la CI est VOULUE "
        "-- lui donner l'egress ferait passer des tests capables de joindre le "
        "reseau sans qu'on le sache. La mesure part donc en `run_job "
        "online=true` (declaree en NREM1 du circadien depuis le 2026-09-17), et "
        "ce gate JUGE la fraicheur du rapport au lieu de refaire l'appel"
    ),
    "archi-lint": (
        "semgrep est INSTALLE mais meurt au demarrage sous les comptes de "
        "service (CertOpenSystemStore rend NULL : pas de magasin de certificats "
        "utilisateur). Verifie le 2026-09-16 sous LaForgeSbxOffline ET "
        "LaForgeSbxOnline ; le plantage precede les options, donc "
        "SEMGREP_SEND_METRICS=off n'y change rien"
    ),
}


def _anergie_detail(cle: str) -> str:
    """Le complement du message d'anergie : cause mesuree et suppleant declare.

    MESURE 2026-09-16 : `archi-lint` a ete signale ANERGIQUE (domaine CRITIQUE)
    quatre fois dans la meme journee, sans qu'aucune action soit possible et
    alors que son domaine EST couvert par un suppleant declare. Le message
    alarmait donc sur un trou qui n'existait pas, et taisait la seule chose
    utile : pourquoi le garde ne se prononce plus.

    Un garde qui crie a faux se fait desarmer -- on corrige le faux positif,
    on ne supprime pas le signal. Rien n'est invente : sans cause mesuree NI
    suppleant declare, le complement reste VIDE.
    """
    bouts = []
    cause = _ANERGIE_CAUSES.get(cle)
    if cause:
        bouts.append("cause : %s" % cause)
    supp = _SUPPLEANTS.get(cle)
    if not supp:
        # ⚠️ DEUX CHEMINS, UN SEUL LISAIT LA TABLE (mesure 2026-09-17).
        # Un suppleant peut etre DECLARE en dur (`_SUPPLEANTS`) ou CONSTATE a
        # l'execution, avec sa date -- c'est le cas de `pip-audit`, supplee par
        # un rapport deporte dont la fraicheur est calculee au moment du run.
        # `_anergie_detail` ne lisait que la table statique : le meme rapport
        # affichait donc « supplee par pip_audit_<date>, 0.9 j » trois lignes
        # au-dessus de « ANERGIQUE — aucun verdict reel depuis jamais », sans
        # suppleant. Le detail juste et l'agregat nu, dans le meme ecran.
        for _nom, _bloquant, _constate in (_INCONCLUS or []):
            if _constate and _nom.split()[0].lower() == cle:
                supp = _constate
                break
    if supp:
        bouts.append("domaine SUPPLEE par %s" % supp)
    return (" — " + " | ".join(bouts)) if bouts else ""


_DOMAINES_CRITIQUES = ("gitleaks", "pip-audit", "archi-lint", "golden-rules",
                       "duplication", "license", "capacites",
                       "ui-acceptance", "integration", "ast-bunker",
                       "workflows")
_SUPPLEANTS = {
    "gitleaks": "pre-commit secret-guard (hook Nokido, scanne chaque commit)",
    # `forge_golden_rules_ast` a ete ecrit POUR remplacer semgrep, devenu aveugle
    # (reseau ferme en sandbox, site-packages non inscriptible). Il tourne, lui,
    # et porte le cliquet ERROR : archi-lint non mesure n'est donc pas un trou
    # de couverture -- mais cela doit se DIRE, pas se deguiser en vert.
    "archi-lint": "golden-rules (moteur AST natif, cliquet ERROR)",
}
_RC_OUTIL_ABSENT = (9009, 127)   # cmd.exe / POSIX : commande introuvable

# Empreinte des fichiers que la fermeture commiterait, figee AU DEBUT du run.
# L'arbre est VIVANT pendant les douze minutes qui suivent : sans ce temoin, le
# `git add` final emporterait l'etat du disque a t2, pas celui mesure a t0.
_EMPREINTES_FERMETURE: dict = {}

# Au-dela, une mesure d'approvisionnement ne vaut plus verdict : les avis OSV
# bougent tous les jours, un rapport ancien dit l'etat d'un AUTRE depot.
_AUDIT_FRAICHEUR_J = 7


def _age_mesure(chemin) -> tuple:
    """(age_en_jours, source_de_la_date) — la date du NOM prime sur le mtime.

    Un checkout de worktree rajeunit tous les fichiers : `st_mtime` y ferait passer
    une mesure de 2020 pour celle du jour. La date vit donc dans le nom
    (`pip_audit_2026-09-07.json`), qui survit au checkout et au versionnement. Le
    repli sur mtime reste possible mais il se DIT, sinon on ne sait pas quelle
    horloge a servi. Un chemin absent leve : ABSENT n'est ni frais ni perime.
    """
    from nokido_agent.tools.forge_deps_reconcilier import date_du_nom  # noqa: PLC0415

    p = Path(chemin)
    stat = p.stat()  # leve si absent, volontairement
    depuis = date_du_nom(p)
    if depuis is not None:
        return (time.time() - depuis) / 86400.0, "date du nom"
    return (time.time() - stat.st_mtime) / 86400.0, "repli mtime (nom sans date)"


_MAGASINS_PLAYWRIGHT = (Path("C:/nokido/ms-playwright"),)


def _magasin_playwright(home=None, magasins=None) -> tuple:
    """(chemin, motif) — ou vivent les navigateurs, SANS le deduire du HOME.

    MESURE 2026-09-09, en lancant Playwright NU (sans profil persistant) :

        BrowserType.launch: Executable doesn't exist at
          C:/Users/Default/AppData/Local/ms-playwright/firefox-1532/firefox/firefox.exe

    `firefox-1532` -- la version EXACTE reclamee -- est present dans
    `C:/nokido/ms-playwright`. Rien ne manquait : Playwright derive son magasin de
    HOME, qui vaut `C:/Users/Default` pour les comptes de service. Meme famille que
    `_python_ui`, un etage plus bas.

    Ce qui l'a rendu invisible : la campagne passe par `launch_persistent_context`,
    qui PEND puis expire a 180 s (« harnais mort au lancement ») au lieu de nommer
    l'executable manquant. Un timeout ne dit rien ; c'est le lancement nu qui a rendu
    la cause en deux secondes. Reflexe : devant un timeout muet, RETIRER les options
    avant de changer de compte.

    Le HOME reste prioritaire s'il porte deja un magasin : on ne redirige que ce qui
    serait autrement introuvable.
    """
    home = Path.home() if home is None else Path(home)
    essais = []
    du_home = home / "AppData" / "Local" / "ms-playwright"
    for origine, cand in ([("HOME", du_home)]
                          + [("magasin declare", Path(m))
                             for m in (magasins or _MAGASINS_PLAYWRIGHT)]):
        if cand.is_dir():
            return str(cand), origine
        essais.append("%s=%s" % (origine, cand))
    return None, "aucun magasin de navigateurs — essayes : " + " ; ".join(essais)


def nature_indisponibilite_ui(rapport) -> tuple:
    """('BUDGET_OU_PAGE_FIGEE', detail nomme) ou ('SERVICE_INJOIGNABLE', '').

    Pure. Budget epuise / page figee laisse `interruption` (phase + route) et/ou
    `pages_figees` dans report.json, avec des pages DEJA mesurees : annoncer alors
    « interface injoignable, aucune page chargee » est faux (run 48772431316 : 52 pages
    mesurees, interruption phase=clics route=/reports/). Les deux cas restent
    BLOQUANTS (NON LIVRABLE) ; seule la cause affichee change.
    """
    rep = rapport if isinstance(rapport, dict) else {}
    itr = rep.get("interruption") or {}
    figees = rep.get("pages_figees") or []
    if not itr and not figees:
        return "SERVICE_INJOIGNABLE", ""
    if itr:
        detail = "phase=%s route=%s : %s" % (itr.get("phase", "?"), itr.get("route", "?"),
                                              itr.get("motif", "motif non precise"))
    else:
        detail = "page figee : %s" % ", ".join(
            str(f.get("route", "?")) if isinstance(f, dict) else str(f) for f in figees)
    return "BUDGET_OU_PAGE_FIGEE", "%s ; %d page(s) mesuree(s), %d route(s) non jugee(s)" % (
        detail, len(rep.get("pages") or []), len(rep.get("routes_non_jugees") or []))


def _lire_rapport_ui() -> dict:
    try:
        return json.loads((ROOT / "sandbox" / "ui_campaign" / "report.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - rapport absent/illisible : cause « injoignable » conservee
        return {}


def _message_unknown_ui(rapport) -> str:
    nat, det = nature_indisponibilite_ui(rapport)
    if nat == "BUDGET_OU_PAGE_FIGEE":
        return ("→ UNKNOWN — budget epuise ou page figee (%s), contrat NON JUGE (rc=2). "
                "Des pages ont ete servies avant l'arret ; l'etat du service a l'arret n'est pas mesure. "
                "Ce n'est pas un succes et le gate reste bloquant." % det)
    return ("→ UNKNOWN — interface injoignable, contrat NON JUGE (rc=2). "
            "Ce n'est pas un succes : aucune page n'a ete chargee.")


def _emettre_temoin_ui(rc, t0, only, ui_demande) -> dict:
    """Ecrit UI_ACCEPTANCE_WITNESS a cote du rapport de campagne.

    Le temoin repond a quatre questions que ni le `rc` ni le log ne permettent de
    trancher apres coup : qu'a-t-on execute, qu'a-t-on PAS execute, l'application
    a-t-elle vraiment ete jugee, combien de temps cela a pris.

    `selection` vient d'ICI et de nulle part ailleurs : la campagne ignore ce que la
    CI lui a demande. C'est pourtant le champ qui prouve l'EXCLUSIVITE -- « le bon
    gate s'execute » ne dit pas « SEUL le bon gate s'execute », et le 2026-09-09 le
    garde d'exclusivite etait mort sans que rien ne le signale.

    Ne bloque JAMAIS la CI : un temoin qui fait rougir un run est un juge, pas un
    temoin.
    """
    try:
        sys.path.insert(0, str(ROOT))
        from nokido_agent.tools import forge_ui_temoin as _tem
        from nokido_agent.tools.forge_lecture_json import lire as _lire

        base = ROOT / "sandbox" / "ui_campaign"
        rapport, etat = _lire(base / "report.json")
        if etat != "LU":
            rapport = {"verdict": "UNKNOWN", "reason": "rapport de campagne %s" % etat}
        # Les gates NON demandes qui se seraient executes quand meme : sous `--only`,
        # `_run` les court-circuite, donc la liste est vide par construction. Elle
        # cesserait de l'etre si un producteur echappait au selecteur -- c'est
        # precisement ce que le cliquet structurel surveille.
        temoin = _tem.construire({
            "identity": {"tested_sha": _sha_courant(), "run_id": os.environ.get("GITHUB_RUN_ID")},
            "selection": {"requested": ", ".join(only) if only else None,
                          "selected": ["ui-acceptance"] if ui_demande else [],
                          "non_selected_gates_executed": []},
            "transport": rapport.get("transport") or {},
            "browser": rapport.get("browser") or {},
            "report": rapport,
            "timing": {"duration_s_mesure_ci": round(time.time() - t0, 1)},
        })
        temoin["exit_code"] = rc
        if temoin.get("application", {}).get("verdict") == "INDISPONIBLE":
            _nat, _det = nature_indisponibilite_ui(rapport)
            if _nat == "BUDGET_OU_PAGE_FIGEE":
                temoin["application"]["reason"] = (
                    "budget epuise ou page figee (%s) : des pages ont ete servies avant l'arret, "
                    "l'etat du service a l'arret n'est pas mesure ; les routes "
                    "restantes sont NON JUGEES -- ni tenues ni violees" % _det)
        (base).mkdir(parents=True, exist_ok=True)
        (base / "witness.json").write_text(
            json.dumps(temoin, ensure_ascii=False, indent=2), encoding="utf-8")
        print("  \033[90m[temoin] UI_ACCEPTANCE_WITNESS final=%s — %s\033[0m"
              % (temoin["final"], temoin["application"]["reason"] or "contrat tenu"))
        return temoin
    except Exception as _e:  # noqa: BLE001 - le temoin ne fait jamais rougir un run
        print("  \033[90m[temoin] non emis (%s: %s)\033[0m"
              % (type(_e).__name__, str(_e)[:80]))
        return {}


def _sha_courant(env=None) -> str:
    """Le sha de l'arbre JUGE — dans un run `--reference`, celui du worktree.

    MESURE 2026-09-09 (run GitHub 34390571371) : le temoin est sorti
    `tested_sha: null`. Cette fonction n'interrogeait que `git rev-parse` et avalait
    son echec ; or `GITHUB_SHA` etait pose par le runner et ignore. Un temoin qui
    certifie sans dire sur QUOI ne certifie rien.

    L'ordre n'est pas arbitraire : `GITHUB_SHA` designe le commit que le workflow a
    CHECKOUT, c'est-a-dire exactement l'objet de la mesure. `git rev-parse` reste le
    repli local, et l'echec des deux rend None -- un sha inconnu se DIT, il ne
    s'invente pas.
    """
    env = os.environ if env is None else env
    depuis_ci = (env.get("GITHUB_SHA") or "").strip()
    if depuis_ci:
        return depuis_ci
    try:
        # `subprocess` est importe AU NIVEAU MODULE. La premiere version appelait
        # `_sp.run` — un alias importe dans une AUTRE fonction (ligne ~3120) :
        # `NameError` a chaque appel, avale par l'`except`, et le temoin rendait
        # `tested_sha: None`. La fonction ecrite pour empecher les certificats
        # ANONYMES en produisait un, en silence (mesure 2026-09-10, defaut
        # introduit par d22fcc676 la veille).
        #
        # Meme motif que l'amorce `sys.path` : un symbole importe dans une
        # fonction n'existe pas dans les autres. Un import n'est pas un contrat
        # entre fonctions.
        # `errors="replace"` : sans lui, un octet non decodable dans la sortie
        # fait lever `_readerthread` DANS subprocess — l'exception ne vient pas
        # de git mais du lecteur, et elle remonte a un endroit ou personne ne
        # l'attend. Anti-regression de l'incident 47 Go.
        return subprocess.run(["git", "-c", "safe.directory=*", "rev-parse", "HEAD"],
                              cwd=str(ROOT), capture_output=True, text=True,
                              errors="replace", timeout=10).stdout.strip() or None
    except Exception as _e:  # noqa: BLE001
        print("  \033[90m[temoin] sha indetermine (%s) — le temoin le dira\033[0m"
              % type(_e).__name__)
        return None


def _gravite_inconclusion(nom, demande_explicite) -> bool:
    """Cette inconclusion compte-t-elle comme un gate CRITIQUE non mesure ?

    REQUESTED != ACHIEVED, applique dans le bon sens. Ne pas obtenir un verdict
    qu'on a DEMANDE (`--ui-gate`, `--only <gate>`) est un echec. Ne pas obtenir un
    verdict que PERSONNE n'a demande -- le gate s'est reveille seul par
    auto-detection -- est une information.

    MESURE 2026-09-09 (CI de reference job_1dffb1d9eb38) : rc=1 avec « Tous les gates
    bloquants passent » et ZERO test en echec. Le rouge venait d'ici. Or le gate UI ne
    PEUT PAS juger sous le compte des jobs (Playwright pilote le navigateur par le
    loopback, que ce compte bloque) : l'auto-detection fabriquait donc un rouge
    PERMANENT sur toute CI locale. Un garde qui crie a faux se fait desarmer, et
    c'est le garde ENTIER qu'on perd, pas seulement son bruit.

    Ce n'est PAS un vert par absence : l'inconclusion reste consignee dans
    `_INCONCLUS` et AFFICHEE au resume. Seule sa gravite change. Sous
    `--only <gate>`, `_verdict_sans_mesure` continue par ailleurs de refuser de
    conclure quand rien n'a mesure.
    """
    return bool(demande_explicite) and _critique(nom)


def _ui_doit_tourner(ui_gate, only, ui_demande, ui_auto, fast, auto_permis=True) -> tuple:
    """(faut_il_lancer, motif) — la campagne ui-acceptance doit-elle s'executer ?

    MESURE 2026-09-09, trouvee par la DUREE d'un NR. Le garde d'exclusivite etait
    ecrit en `elif` de l'auto-detection :

        if not ui_gate and not ui_demande and not fast:
            ui_auto = _webhub_repond()[0]
        elif ONLY and not ui_demande:
            ui_auto = False          # <-- BRANCHE MORTE

    Sous `--only "ruff critique"` les TROIS conditions du `if` sont vraies : la
    premiere branche est prise et le `elif` n'est jamais atteint. Des que :7400
    repondait, `--only X` lancait donc la campagne UI complete — precisement ce que
    `--only` existe pour empecher.

    Le defaut est reste invisible parce qu'un SECOND le masquait : `_python_ui`
    resolvait l'interpreteur par `Path.home()`, faux sous le compte de service, donc
    le gate se sautait avant de demarrer. Corriger le second a revele le premier, en
    faisant passer `test_le_point_d_entree_traverse_vraiment` de 5 s a plus de 100 s.

    Une decision qui gouverne un gate ne reste pas enfouie dans une chaine if/elif :
    la sortir ici la rend testable SANS demarrer Playwright.
    """
    if ui_gate:
        return True, "--ui-gate explicite"
    if only:
        # EXCLUSIVITE, en premier et hors de toute autre condition.
        return bool(ui_demande), ("demande par --only" if ui_demande
                                  else "non demande par --only (exclusivite)")
    if fast:
        return False, "--fast : campagne UI hors du run partiel"
    if not auto_permis:
        # Un job DEDIE porte deja le contrat UI : le rejouer ici tuerait ce job-ci.
        # Mesure : `gates` dure 857 s pour une borne a 900 s, et la campagne a un
        # budget INTERNE de 480 s (`forge_ui_campaign._BUDGET_S`). L'auto-detection
        # reste le bon defaut en CI locale, ou aucun job dedie n'existe.
        return False, ("auto-detection desarmee (LAFORGE_UI_AUTO=0) : le contrat UI "
                       "est porte par un job dedie")
    return bool(ui_auto), ("auto-detecte : interface joignable" if ui_auto
                           else "auto-detecte : interface injoignable")


def _python_ui(home=None, executable=None, env=None) -> tuple:
    """(chemin, origine|motif) — l'interpreteur du gate UI, SANS dependre du HOME.

    MESURE 2026-09-09. La resolution etait `Path.home() / "miniforge3" / "envs" /
    "laforge_py314" / "python.exe"`. Sous le compte de service, `HOME=C:/Users/Default` :
    le chemin teste devenait `C:/Users/Default/miniforge3/...`, qui n'existe pour
    personne. Le gate se sautait donc lui-meme en accusant une absence qui n'en etait
    pas une -- les DEUX fichiers reels sont presents et lisibles depuis ce compte.

    L'interpreteur QUI EXECUTE est present par construction : c'est la source de verite
    du corps (`forge_python_bin.LAFORGE_PYTHON` vaut `sys.executable`). On l'emprunte
    au lieu de reconstruire un chemin depuis un HOME qui n'est pas le notre.

    Chaque candidat ecarte est NOMME dans le motif : une absence dit ce qu'elle n'a pas
    pu voir, sinon elle est indiscernable de « je n'ai pas regarde ».
    """
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    executable = sys.executable if executable is None else executable
    essais = []
    for origine, cand in (
            ("LAFORGE_UI_PYTHON", env.get("LAFORGE_UI_PYTHON")),
            ("interpreteur courant", executable),
            ("HOME/miniforge3", str(home / "miniforge3" / "envs"
                                    / "laforge_py314" / "python.exe"))):
        if not cand:
            continue
        if Path(cand).exists():
            return cand, origine
        essais.append("%s=%s" % (origine, cand))
    return None, ("aucun interpreteur trouve — essayes : "
                  + " ; ".join(essais or ["(aucun candidat)"]))


def _webhub_repond(port: int = 7400, timeout: float = 2.5) -> tuple:
    """(joignable, motif) — l'interface web repond-elle APPLICATIVEMENT ?

    ⚠️ TRANSPORT != APPLICATIF. Un port en LISTEN ne prouve pas qu'une page se charge :
    le 2026-09-06, :7400 ecoutait avec quatre CLOSE_WAIT accumules et tout GET expirait
    -- transport vivant, applicatif mort. On interroge donc `/health`, et un 401 sur `/`
    compte comme une REPONSE (l'AuthMiddleware fait son travail), pas comme une panne.

    Un refus NOMME sa cause : « injoignable » sans motif se re-instruit a chaque run.
    """
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415

    url = "http://127.0.0.1:%d/health" % port
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            if r.status == 200:
                return True, "GET /health 200"
            return False, "GET /health rend %s" % r.status
    except urllib.error.HTTPError as e:
        # Une reponse HTTP, meme 4xx, prouve que l'applicatif tourne.
        return True, "GET /health rend %s (applicatif vivant)" % e.code
    except Exception as e:  # noqa: BLE001
        return False, "injoignable sur :%d (%s)" % (port, type(e).__name__)


def _temoin_versionne(chemin) -> "bool | None":
    """True si `chemin` est SUIVI par git dans ce depot, False s'il ne l'est pas, None si git est ILLISIBLE.

    La CI de reference tourne dans un worktree au sha : elle ne voit QUE le versionne. Un temoin frais mais
    non suivi rend le pre-controle vert et la reference rouge (gate critique NON MESURE) -- recidives du 26/09
    et du 14/10, une reference perdue (~25 min). UNKNOWN n'est pas NO : git injoignable rend None, pas False.
    """
    try:
        r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "ls-files", "--error-unmatch",
                            "--", str(chemin)], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode == 0:
        return True
    err = (r.stderr or "").lower()
    return False if ("did not match" in err or "outside repository" in err or "is outside" in err) else None


def _note_versionnement(src) -> str:
    v = _temoin_versionne(src)
    if v is True:
        return ""
    if v is False:
        return (" ; temoin NON versionne : la CI de reference (worktree au sha) ne le verra pas -- le versionner "
                "sous sandbox/pip_audit_history")
    return " ; versionnement du temoin ILLISIBLE (git injoignable)"


def _mesure_pip_audit_deportee() -> tuple:
    """(frais, detail) — le gate JUGE ce qu'un autre compte a MESURE.

    Le compte de la CI n'a pas d'egress : `pypi.org` rend `WinError 10013` et l'audit
    meurt avant le premier paquet (2026-09-07). La mesure est donc produite par
    `tools/forge_pip_audit_mesure.py`, lance en `run_job online=true`, qui n'ecrit un
    rapport QUE s'il a reellement audite. Ici on ne fait que lire sa FRAICHEUR.

    On reutilise `forge_deps_reconcilier.rapport_courant()` — sa selection du plus
    recent a ete corrigee le 2026-09-07 apres qu'un nom code en dur eut fait annoncer
    135 CVE quand il en restait 45. Une seconde selection divergerait le jour ou l'une
    des deux serait corrigee.
    """
    try:
        from nokido_agent.tools.forge_deps_reconcilier import rapport_courant  # noqa: PLC0415

        src = rapport_courant()
    except Exception as e:  # noqa: BLE001
        return False, "selection du rapport indisponible (%s)" % type(e).__name__
    if not src or not Path(src).exists():
        return False, ("aucun rapport deporte dans sandbox/ — lancer "
                       "forge_pip_audit_mesure.py en run_job online=true")
    age_j, _source = _age_mesure(src)
    if age_j > _AUDIT_FRAICHEUR_J:
        return False, ("rapport %s vieux de %.1f j (> %d j, %s) : perime, pas absent"
                       % (Path(src).name, age_j, _AUDIT_FRAICHEUR_J, _source)) + _note_versionnement(src)
    return True, ("mesure deportee %s, %.1f j (< %d j, %s)"
                  % (Path(src).name, age_j, _AUDIT_FRAICHEUR_J, _source)) + _note_versionnement(src)

_ARCHI_LINT_HISTORIQUE = ROOT / "sandbox" / "archi_lint_history"


def _mesure_archi_lint_deportee(dossier=None) -> tuple:
    """(frais, ok, detail) — archi-lint juge la mesure DEPORTEE faite sous le compte owner (decision owner 18/10).

    semgrep meurt sous les comptes du hub : sa telemetrie construit un authenticator ca-certs au demarrage, et
    ca-certs n'ouvre sous Windows que `CertOpenSystemStore(0, "ROOT")` du profil courant (lib/ca_certs.ml:87),
    absent sous un compte de service. `--metrics=off` et la 1.172.0 n'y changent rien (mesure 18/10) ; les
    mainteneurs ne prevoient pas de correctif (semgrep#11525). `forge_archi_lint.py --ecrire-mesure`, lance par la
    tache planifiee owner, ecrit `archi_lint_<jour>.json` ; on n'en juge que la FRAICHEUR (meme regle que
    pip-audit) et le verdict. `ok` vaut None tant qu'aucune mesure fraiche n'est lue.
    """
    d = Path(dossier) if dossier is not None else _ARCHI_LINT_HISTORIQUE
    rapports = sorted(d.glob("archi_lint_*.json")) if d.is_dir() else []
    if not rapports:
        return False, None, ("aucun rapport deporte dans %s — lancer `forge_archi_lint.py --ecrire-mesure` "
                             "sous le compte owner (tache planifiee)" % d)
    src = rapports[-1]  # la date vit dans le nom (AAAA-MM-JJ) : l'ordre du nom est l'ordre du temps
    age_j, source = _age_mesure(src)
    if age_j > _AUDIT_FRAICHEUR_J:
        return False, None, ("rapport %s vieux de %.1f j (> %d j, %s) : perime, pas absent"
                             % (src.name, age_j, _AUDIT_FRAICHEUR_J, source))
    try:
        r = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, None, "rapport %s ILLISIBLE (%s)" % (src.name, type(e).__name__)
    if not r.get("fichiers_scannes"):
        return False, None, "rapport %s sans fichier lu : pas une mesure" % src.name
    v = _temoin_versionne(src)
    note = ("" if v is True else " ; temoin NON versionne : la CI de reference ne le verra pas" if v is False
            else " ; versionnement du temoin ILLISIBLE (git injoignable)")
    return True, bool(r.get("ok")), ("mesure deportee %s, %.1f j (< %d j, %s), sha %s, %s fichiers, findings %s%s"
                                     % (src.name, age_j, _AUDIT_FRAICHEUR_J, source, r.get("sha", "?"),
                                        r.get("fichiers_scannes"), r.get("findings") or {}, note))

# ── VITALITE DES GARDES : depuis QUAND ce gate a-t-il rendu un verdict REEL ? ─
# _INCONCLUS ne voit qu'UN run. Un gate qui cesse d'etre lance — retire d'un
# workflow, binaire desinstalle, flag opt-in jamais repasse — ne produit plus
# AUCUNE ligne : il disparait du resume au lieu d'y crier. C'est l'ANERGIE, le
# vert par absence. Deja paye deux fois : semgrep a affiche `scanned_files=0`
# avec une coche verte pendant des semaines, et le cliquet de mutation est
# reste INDETERMINE muet sans que personne le voie.
# Le registre est un CLIQUET commite, au meme endroit que le socle de mutation :
# il ne mesure pas le code, il mesure LES GARDES.
VITALITE = ROOT / "tests" / "nr" / "vitalite_gardes.json"
_ANERGIE_JOURS = 14   # au-dela, un gate d'un domaine CRITIQUE bloque la livraison


def _cle_garde(name: str) -> str:
    """Nom stable d'un gate : sans suffixe d'etat ni parenthese de detail."""
    return name.split(" [")[0].split(" (")[0].strip().lower()


def marque_resume(nom, ok, cles_inconclues) -> str:
    """OK | ECHEC | INCONNU pour UN gate du resume. Decision PURE.

    L'INCONCLUSION PRIME SUR LE BOOLEEN, et ce n'est pas un detail : `_run` rend
    True sur un UNKNOWN (« pas un echec du CODE »), donc lire la marque sur `ok`
    seul affiche un succes la ou rien n'a ete mesure.

    L'appariement se fait sur la CLE, jamais sur le libelle. Mesure du 2026-09-14
    (certification de `3ecc8d5a3`) : `results` enregistre « ui-acceptance (contrat
    web_hub :7400) [NON JUGE] » et `_INCONCLUS` « ui-acceptance (contrat web_hub
    :7400) » -- l'egalite de chaines echouait, et un gate portant « NON JUGE »
    dans son propre libelle s'affichait VERT."""
    if _cle_garde(nom) in (cles_inconclues or set()):
        return "INCONNU"
    return "OK" if ok else "ECHEC"


def phrase_non_mesures(inconclus) -> str:
    """Ce que la ligne finale a le droit d'affirmer. Decision PURE.

    Elle disait « tous supplees » EN DUR, sans jamais le verifier. Le meme ecran
    portait alors, a trois lignes d'intervalle, « NON MESURE (aucun supplement
    declare) » et « tous supplees » -- le detail juste, l'agregat faux. Un agregat
    qui ne compte pas affirme ; celui-ci compte, et NOMME ceux qui manquent."""
    if not inconclus:
        return ""          # rien a signaler n'ecrit rien : une parenthese vide inquiete
    sans = [n for n, _b, s in inconclus if not s]
    total = len(inconclus)
    if not sans:
        return "%d non mesure(s), tous supplees" % total
    return ("%d non mesure(s), %d supplee(s), %d SANS suppleant : %s"
            % (total, total - len(sans), len(sans),
               ", ".join(_cle_garde(n) for n in sans)))


# Depot de repli : `tests/nr/` n'est PAS inscriptible par les comptes sandbox, sous
# lesquels tourne `run_job`. Meme patron que la capture de generation — la mesure
# est DEPOSEE ici, l'inscription dans l'arbre versionne est un geste gouverne
# (`tools/forge_vitalite_inscrire.py` en `trusted_script`).
VITALITE_ATTENTE = ROOT / "sandbox" / "vitalite_en_attente" / "vitalite_gardes.json"

# MODE PREUVE : les sorties de run QUITTENT l'arbre juge (2026-09-11).
# Mesure du premier run `--reference` reel : les gates avaient bien bascule dans le
# worktree, mais PROOF_DIR restait VIDE et `tests/nr/vitalite_gardes.json` — un
# fichier SUIVI — y etait ecrit. Il ne bloquait la capture que parce que la liste
# blanche le tolere, et une tolerance n'est pas une justification.
# Le registre de vitalite est un cliquet COMMITE : l'ecrire dans un worktree detache
# qui sera detruit n'a aucun sens. En mode preuve il rejoint donc les artefacts,
# hors de l'arbre que la capture s'apprete a juger. Sans PROOF_DIR, RIEN ne change :
# pour un run ordinaire le cliquet reste a sa place versionnee.
_PROOF_DIR = os.environ.get("NOKIDO_PROOF_DIR")
if _PROOF_DIR:
    VITALITE = Path(_PROOF_DIR) / "vitalite_gardes.json"
    VITALITE_ATTENTE = Path(_PROOF_DIR) / "vitalite_gardes.json"


def _racine_artefacts(compte: str) -> Path:
    """Ou vivent les artefacts d'un run : basetemp pytest, rapport JUnit, gitconfig.

    EN MODE PREUVE ils quittent l'arbre juge. Mesure du 2026-09-11 : apres avoir
    sorti le registre de vitalite, `git status` du worktree juge portait encore
    `?? sandbox/ci_<compte>/`. La capture l'acceptait -- `sandbox/` est une sortie
    de preuve declaree -- mais une TOLERANCE n'est pas une justification : le
    worktree de preuve doit rester exclusivement le CODE JUGE.

    Hors mode preuve, l'emplacement historique par compte est conserve tel quel, et
    il reste necessaire : deux comptes ne peuvent pas partager un basetemp (mesure
    2026-09-03, 7 731 « failed on setup »).
    """
    if _PROOF_DIR:
        return Path(_PROOF_DIR) / ("ci_%s" % compte)
    return ROOT / "sandbox" / ("ci_%s" % compte)


# ── PROFIL DE LA CI DE REFERENCE & PRE-CONTROLE TURBO (2026-10-22) ───────────
# Item architecture_rules P1_methode_B_precontrole_profil_reference_20261020 (decision owner).
# Le pre-controle turbo reproduit le PROFIL de la CI de reference :
#   - basetemp aussi profond (MAX_PATH resistance), meme compte, xdist, BAIL de priorite
# et devient OBLIGATOIRE des qu'un fichier d'infra est touche (ou que le diff est ILLISIBLE).

FICHIERS_INFRA = (
    "tests/conftest.py",
    "app/forge_heartbeat.py",
    "tools/ci_local.py",
    "services.toml",
    "proxy_deno/core/services.toml",
)

# TTL du bail d'un PRE-controle : 1200 s (20 min), contre 3600 s auparavant. Le `finally` (ExitStack)
# rend le bail a toute sortie normale, exception ou Ctrl-C ; le TTL ne couvre que la mort DURE du
# processus (kill -9, coupure) ou aucun finally ne s'execute. Il doit donc depasser la duree d'un
# pre-controle turbo (suite pure sous xdist, de l'ordre de 5 a 15 min) avec marge, sans endormir
# les services DIFFERABLE une heure apres un crash.
TTL_BAIL_PRECONTROLE_S = 1200.0


def _chemin_normalise(chemin: str) -> str:
    """Chemin en separateurs '/', normalise par posixpath (pas de lstrip de caracteres)."""
    import posixpath
    p = str(chemin).strip().replace("\\", "/")
    return posixpath.normpath(p) if p else ""


def est_fichier_infra(chemin: str) -> bool:
    """True si le chemin designe un fichier d'infrastructure critique (comparaison de chemin normalisee).

    `foo_services.toml` n'est PAS `services.toml` : on compare des composants entiers.
    """
    p = _chemin_normalise(chemin)
    return any(p == f or p.endswith("/" + f) for f in FICHIERS_INFRA)


def diff_touche_infra(diff_fichiers: list[str]) -> bool:
    """True si au moins un fichier du diff est un fichier d'infrastructure."""
    return any(est_fichier_infra(f) for f in (diff_fichiers or []))


def _compte_sur(compte: str | None) -> str:
    return "".join(c for c in (compte or os.environ.get("USERNAME") or "anon")
                   if c.isalnum() or c == "_") or "anon"


def basetemp_reference(compte: str | None = None, racine: Path | None = None,
                       execution_id: str | None = None) -> Path:
    """Chemin du basetemp pytest de la CI de reference (forme turbo).

    <PROOF_ROOT>/<execution_id>/artefacts/ci_<compte>/bt  (~140 a 150 car. sous Windows).
    """
    compte = _compte_sur(compte)
    eid = execution_id or os.environ.get("NOKIDO_EXECUTION_ID") or "ci-reference-canonical"
    proof_root = Path(os.environ.get("NOKIDO_PROOF_ROOT") or (Path(tempfile.gettempdir()) / "nokido_proof"))
    return proof_root / eid / "artefacts" / ("ci_%s" % compte) / "bt"


def _pid_ci_vivant(pid, ctime=None) -> bool:
    """Vrai si `pid` vit ET a la meme heure de creation (anti recyclage de pid)."""
    try:
        import psutil
        pr = psutil.Process(int(pid))
        if ctime is not None and abs(pr.create_time() - float(ctime)) > 2.0:
            return False
        return pr.is_running()
    except ImportError:
        try:
            os.kill(int(pid), 0)
            return True
        except OSError:
            return False
    except Exception:
        return False


def _ctime_propre():
    try:
        import psutil
        return psutil.Process(os.getpid()).create_time()
    except Exception:
        return None


def basetemp_exclusif(base: Path, execution_id: str | None = None, pid_vivant=None) -> Path:
    """Basetemp exclusif au run hors mode preuve (verrou pidfile pid + heure de creation).

    Mode preuve (execution_id / NOKIDO_EXECUTION_ID) : inchange. Verrou tenu par un autre
    ci_local VIVANT : basetemp propre au run (meme profondeur, suffixe court). Verrou orphelin
    (pid mort prouve) : nettoye, chemin habituel repris. Ne leve jamais.
    """
    base = Path(base)
    if execution_id or os.environ.get("NOKIDO_EXECUTION_ID"):
        return base
    vivant = pid_vivant or _pid_ci_vivant
    moi = os.getpid()
    try:
        base.parent.mkdir(parents=True, exist_ok=True)
        for autre in list(base.parent.glob(base.name + "*.lock")):
            try:
                d = json.loads(autre.read_text(encoding="utf-8"))
                if int(d["pid"]) != moi and not vivant(int(d["pid"]), d.get("ctime")):
                    autre.unlink()
                    cible = autre.with_name(autre.name[:-len(".lock")])
                    if cible != base:
                        import shutil
                        shutil.rmtree(cible, ignore_errors=True)
            except Exception:  # verrou d'une autre CI illisible ou en course : on le laisse, et on le DIT
                __import__("logging").getLogger(__name__).debug("verrou %s ignore (illisible ou en course)", autre,
                                                                exc_info=True)
                continue
        cand = base
        for i in range(50):
            verrou = cand.parent / (cand.name + ".lock")
            try:
                d = json.loads(verrou.read_text(encoding="utf-8"))
                tenu = int(d["pid"]) != moi and vivant(int(d["pid"]), d.get("ctime"))
            except Exception:
                tenu = False
            if not tenu:
                verrou.write_text(json.dumps({"pid": moi, "ctime": _ctime_propre()}), encoding="utf-8")
                return cand
            cand = base.parent / ("%s_%d_%d" % (base.name[:2], moi, i))
        return cand
    except Exception:
        return base


def basetemp_precontrole(diff_fichiers: list[str] | None = None,
                         compte: str | None = None,
                         racine: Path | None = None,
                         execution_id: str | None = None,
                         force_profil: bool = False) -> Path:
    """Basetemp pytest du pre-controle local.

    Infra touchee (ou `force_profil`) : profondeur >= celle de la reference (MAX_PATH).
    Sinon : sandbox/ci_<compte>/bt.
    """
    racine = Path(racine or ROOT)
    compte = _compte_sur(compte)
    eid = execution_id or "ci-precontrole-profil-ref"

    if force_profil or diff_touche_infra(diff_fichiers or []):
        ref_len = len(str(basetemp_reference(compte=compte, racine=racine, execution_id=execution_id)))
        base = racine / "sandbox" / "workspace" / "tmp" / "nokido_proof" / eid / "artefacts" / ("ci_%s" % compte) / "bt"
        if len(str(base)) < ref_len:
            rembourrage = "_" * (ref_len - len(str(base)))
            base = racine / "sandbox" / "workspace" / "tmp" / "nokido_proof" / (eid + rembourrage) / "artefacts" / ("ci_%s" % compte) / "bt"
        return base

    return racine / "sandbox" / ("ci_%s" % compte) / "bt"


def _injecter_jeton_sujet_ci(env: dict | None = None, ttl: float = 3600.0) -> None:
    """Lanceur hote (lot 2b) : injecte NOKIDO_JOB_SUBJECT_TOKEN pour CI_REFERENCE avant demande de bail."""
    cible = os.environ if env is None else env
    if cible.get("NOKIDO_JOB_SUBJECT_TOKEN"):
        return
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        try:
            from nokido_agent.app.forge_oauth_route import preparer_env_jeton_sujet
        except ImportError:
            from app.forge_oauth_route import preparer_env_jeton_sujet
        preparer_env_jeton_sujet("CI_REFERENCE", portees=["resource:request"], ttl=ttl, env=cible)
    except Exception as exc:  # noqa: BLE001 - contexte sans secret HMAC (ex. bac) : dit sur stderr sans casser
        print(
            f"[ci_local] jeton sujet CI_REFERENCE non emis ({type(exc).__name__}): {exc}",
            file=sys.stderr,
        )


_BAIL_VERROU = threading.Lock()
_BAIL_ACTIF: dict | None = None
_DERNIERE_PROGRESSION_TS: float | None = None
_STALL_TIMEOUT_DEFAUT_S = 600.0


def signaler_progression(horloge=None) -> float:
    """Enregistre un battement de progression (horodatage monotone) pour la garde STALLED du bail."""
    global _DERNIERE_PROGRESSION_TS
    ts = float((horloge or time.monotonic)())
    _DERNIERE_PROGRESSION_TS = ts
    return ts


def coordinator_alive(pid: int | None = None, ctime: float | None = None) -> bool:
    """True si le coordinateur CI (PID courant par defaut) est vivant."""
    cible = os.getpid() if pid is None else int(pid)
    return _pid_ci_vivant(cible, ctime)


def progression_stalled(stall_timeout_s: float = _STALL_TIMEOUT_DEFAUT_S,
                        horloge=None,
                        derniere_progression: float | None = None) -> bool:
    """True si aucune progression n'a ete signalee depuis au moins `stall_timeout_s` secondes."""
    now = float((horloge or time.monotonic)())
    ref = _DERNIERE_PROGRESSION_TS if derniere_progression is None else float(derniere_progression)
    if ref is None:
        return False
    return (now - ref) >= float(stall_timeout_s)


def renouveler_bail(bail_id: str | None = None,
                    agent: str = "CI_REFERENCE",
                    *,
                    coordinator_alive_fn=None,
                    progression_stalled_fn=None,
                    demander_bail_fn=None) -> dict:
    """Prolonge le bail actif UNIQUEMENT si le coordinateur est vivant ET la progression n'est pas STALLED."""
    ident = bail_id or ((_BAIL_ACTIF or {}).get("id"))
    if not ident:
        return {"ok": False, "renouvele": False, "raison": "AUCUN_BAIL_ACTIF"}
    vivant = bool((coordinator_alive_fn or coordinator_alive)())
    if not vivant:
        return {"ok": False, "renouvele": False, "raison": "COORDINATEUR_MORT"}
    fige = bool((progression_stalled_fn or progression_stalled)())
    if fige:
        return {"ok": False, "renouvele": False, "raison": "STALLED"}
    if demander_bail_fn is None:
        _injecter_jeton_sujet_ci(ttl=float(TTL_BAIL_PRECONTROLE_S) + 30.0)
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        try:
            from nokido_agent.app.forge_resource_manager import demander_bail as _db  # noqa: PLC0415
        except ImportError:
            from app.forge_resource_manager import demander_bail as _db  # noqa: PLC0415
        fn = _db
    else:
        fn = demander_bail_fn
    try:
        rep = fn("renouveler", agent=agent, id=ident)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "renouvele": False, "raison": "REGULATION_INDISPONIBLE(%s)" % type(exc).__name__}
    ok = bool((rep or {}).get("ok"))
    raison = "" if ok else str((rep or {}).get("error") or (rep or {}).get("detail") or "ECHEC_RENOUVELLEMENT")
    return {"ok": ok, "renouvele": ok, "reponse": rep, "raison": raison}


class _GestionnaireBailPriorite:
    """Contexte unique et renouvelable autour de `bail_priorite` (EXG-12).

    - Singleton module (`_BAIL_ACTIF`) : ne re-instancie jamais `bail_priorite` tant qu'un bail vit.
    - Renouvelle periodiquement tant que `coordinator_alive()` est vrai ET `progression_stalled()` est faux.
    - En sortie normale / exception (`finally`), coupe le thread et libere le bail immediatement (< 5 s).
    """

    def __init__(self, motif: str, *, ttl_s: float | None = None,
                 periode_renouvellement_s: float | None = None,
                 stall_timeout_s: float = _STALL_TIMEOUT_DEFAUT_S,
                 agent: str = "CI_REFERENCE", horloge=None, bail_fn=None,
                 demander_bail_fn=None, coordinator_alive_fn=None,
                 progression_stalled_fn=None):
        self._motif = motif
        self._ttl_s = ttl_s
        self._periode_s = periode_renouvellement_s
        self._stall_timeout_s = float(stall_timeout_s)
        self._agent = agent
        self._horloge = horloge
        self._bail_fn = bail_fn
        self._demander_bail_fn = demander_bail_fn
        self._coord_alive_fn = coordinator_alive_fn
        self._stalled_fn = progression_stalled_fn
        self._est_proprietaire = False
        self._ctx = None
        self._stop: threading.Event | None = None
        self._thread: threading.Thread | None = None

    def __enter__(self):
        global _BAIL_ACTIF
        with _BAIL_VERROU:
            if _BAIL_ACTIF is not None:
                self._est_proprietaire = False
                return _BAIL_ACTIF["res"]
            ttl = float(TTL_BAIL_PRECONTROLE_S if self._ttl_s is None else self._ttl_s)
            periode = float(self._periode_s if self._periode_s is not None else max(0.05, ttl / 3.0))
            if self._bail_fn is None:
                _injecter_jeton_sujet_ci(ttl=ttl + 30.0)
                if str(ROOT) not in sys.path:
                    sys.path.insert(0, str(ROOT))
                try:
                    from nokido_agent.app.forge_resource_manager import bail_priorite  # noqa: PLC0415
                    fn = bail_priorite
                except Exception as e:  # noqa: BLE001
                    fn = None
                    ctx = contextlib.nullcontext({"ok": False, "error": "REGULATION_INDISPONIBLE(%s)" % type(e).__name__})
            else:
                fn = self._bail_fn
            if fn is not None:
                try:
                    ctx = fn(self._motif, classe="court", ttl_s=ttl, agent=self._agent)
                except Exception as e:  # noqa: BLE001
                    ctx = contextlib.nullcontext({"ok": False, "error": "REGULATION_INDISPONIBLE(%s)" % type(e).__name__})
            res = ctx.__enter__()
            bail_id = ((res or {}).get("bail") or {}).get("id")
            signaler_progression(horloge=self._horloge)
            self._est_proprietaire = True
            self._ctx = ctx
            self._stop = threading.Event()
            _BAIL_ACTIF = {
                "id": bail_id,
                "res": res,
                "agent": self._agent,
                "ttl_s": ttl,
                "gestionnaire": self,
                "renouvellements": 0,
            }
            if bail_id:
                stop_evt = self._stop
                stalled_fn = self._stalled_fn or (
                    lambda: progression_stalled(stall_timeout_s=self._stall_timeout_s, horloge=self._horloge)
                )

                def _boucle_renouvellement() -> None:
                    while not stop_evt.wait(periode):
                        r = renouveler_bail(
                            bail_id,
                            agent=self._agent,
                            coordinator_alive_fn=self._coord_alive_fn,
                            progression_stalled_fn=stalled_fn,
                            demander_bail_fn=self._demander_bail_fn,
                        )
                        if r.get("renouvele"):
                            with _BAIL_VERROU:
                                if _BAIL_ACTIF is not None and _BAIL_ACTIF.get("id") == bail_id:
                                    _BAIL_ACTIF["renouvellements"] += 1
                        else:
                            raison = str(r.get("raison") or "")
                            if raison in ("COORDINATEUR_MORT", "STALLED", "AUCUN_BAIL_ACTIF",
                                          "bail_inconnu_ou_clos", "HTTP_404"):
                                print("  [pre-controle] arret renouvellement bail %s (%s) -- expiration naturelle <= %.1f s"
                                      % (bail_id, raison, ttl), flush=True)
                                break

                t = threading.Thread(target=_boucle_renouvellement, daemon=True, name="renouvellement-bail-ci")
                self._thread = t
                t.start()
            return res

    def __exit__(self, exc_type, exc_val, exc_tb):
        global _BAIL_ACTIF
        if not self._est_proprietaire:
            return False
        # ruff B012 (19/12) : le `return` place dans `finally` avalait EN SILENCE toute exception de l'arret du
        # battement. Meme comportement (la sortie du contexte reste prioritaire), mais l'erreur est journalisee.
        erreur = None
        try:
            if self._stop is not None:
                self._stop.set()
            if self._thread is not None and self._thread.is_alive():
                self._thread.join(timeout=2.0)
        except BaseException as exc:  # noqa: BLE001 -- repropagee plus bas si aucun contexte ne la prend
            erreur = exc
        try:
            if self._ctx is not None:
                if erreur is not None:
                    __import__("logging").getLogger(__name__).warning(
                        "arret du battement du bail en echec (%s) : sortie du contexte prioritaire",
                        type(erreur).__name__)
                return self._ctx.__exit__(exc_type, exc_val, exc_tb)
        finally:
            with _BAIL_VERROU:
                if _BAIL_ACTIF is not None and _BAIL_ACTIF.get("gestionnaire") is self:
                    _BAIL_ACTIF = None
        if erreur is not None:
            raise erreur
        return False


def _bail_precontrole(motif: str = "Pre-controle turbo (profil reference)",
                      *,
                      ttl_s: float | None = None,
                      periode_renouvellement_s: float | None = None,
                      stall_timeout_s: float = _STALL_TIMEOUT_DEFAUT_S,
                      horloge=None,
                      bail_fn=None,
                      demander_bail_fn=None,
                      coordinator_alive_fn=None,
                      progression_stalled_fn=None):
    """Bail de priorite UNIQUE et renouvelable au hub sous l'identite CI_REFERENCE (ring 2).

    Ne leve jamais : une regulation injoignable se DIT et le pre-controle continue.
    """
    return _GestionnaireBailPriorite(
        motif,
        ttl_s=ttl_s,
        periode_renouvellement_s=periode_renouvellement_s,
        stall_timeout_s=stall_timeout_s,
        agent="CI_REFERENCE",
        horloge=horloge,
        bail_fn=bail_fn,
        demander_bail_fn=demander_bail_fn,
        coordinator_alive_fn=coordinator_alive_fn,
        progression_stalled_fn=progression_stalled_fn,
    )


def _dire_bail(res) -> str:
    res = res or {}
    b = res.get("bail") or {}
    if b.get("id"):
        return "PRIS %s (%s)" % (b["id"], b.get("mode") or "mode INCONNU")
    return "NON PRIS (%s) -- continue sans priorite" % (res.get("error") or res.get("detail") or "?")


# Pile de sortie du bail : fermee par `main()` dans un `with` -> le bail est rendu sur TOUTE sortie
# (retour, exception, KeyboardInterrupt). Jamais atexit seul (non execute sur kill/os._exit).
_PILE_BAIL: "contextlib.ExitStack | None" = None


def _prendre_bail(ctx):
    """Entre dans le contexte du bail SUR la pile de `main()` ; rend la reponse du bail."""
    if _PILE_BAIL is None:
        return ctx.__enter__()  # appel hors main() : pas de pile, comportement degrade explicite
    return _PILE_BAIL.enter_context(ctx)


def _rendre_bail() -> None:
    """Rend le bail des maintenant (idempotent : la pile est vide ensuite)."""
    if _PILE_BAIL is not None:
        _PILE_BAIL.close()
    actif = _BAIL_ACTIF
    if actif is not None:
        g = actif.get("gestionnaire")
        if g is not None:
            g.__exit__(None, None, None)


def profil_precontrole(diff_fichiers: list[str] | None = None,
                       turbo: bool = False,
                       compte: str | None = None,
                       racine: Path | None = None,
                       execution_id: str | None = None,
                       etat_diff: str | None = None) -> dict:
    """Profil d'execution du pre-controle selon le diff.

    Un diff ILLISIBLE (git refuse sous le compte du hub) est traite comme INFRA : ne rien savoir
    des changements ne autorise pas a alleger le profil. Le profil est alors APPLIQUE et `diff_illisible`
    le DIT.
    """
    diff_fichiers = list(diff_fichiers or [])
    racine = Path(racine or ROOT)
    compte_reel = _compte_sur(compte)

    diff_illisible = str(etat_diff or "").startswith("ILLISIBLE")
    infra_touche = diff_touche_infra(diff_fichiers) or diff_illisible
    fichiers_infra = [f for f in diff_fichiers if est_fichier_infra(f)]

    ref_btmp = basetemp_reference(compte=compte_reel, racine=racine, execution_id=execution_id)
    profondeur_ref = len(str(ref_btmp))
    btmp = basetemp_exclusif(basetemp_precontrole(diff_fichiers=diff_fichiers, compte=compte_reel, racine=racine,
                                                  execution_id=execution_id, force_profil=infra_touche),
                             execution_id=execution_id)
    profondeur_btmp = len(str(btmp))

    xdist_actif = True if infra_touche else bool(turbo)

    return {
        "infra_touche": infra_touche,
        "diff_illisible": diff_illisible,
        "fichiers_infra_touches": fichiers_infra,
        "profil_reference_requis": infra_touche,
        "basetemp": btmp,
        "profondeur_basetemp": profondeur_btmp,
        "basetemp_reference": ref_btmp,
        "profondeur_reference": profondeur_ref,
        "basetemp_conforme_reference": (profondeur_btmp >= profondeur_ref) if infra_touche else True,
        "turbo": xdist_actif,
        "xdist": xdist_actif,
        "compte": compte_reel,
        "bail_requis": infra_touche,
        "agent_bail": "CI_REFERENCE" if infra_touche else None,
    }


def _args_depuis_fichier(tests, fichier) -> list:
    """Ecrit la liste des tests (un par ligne) et rend l'argument pytest `@fichier` qui la designe.

    Plafond de CreateProcess : 32 767 car. MESURE 2026-09-26 (CI de reference f6b3613bb) : 815 tests
    declares = 34 714 car. de chemins relatifs ; Windows rend WinError 206, que Python leve en
    FileNotFoundError -- le gate a dit « outil introuvable » et la suite pure n'a PAS tourne. La liste
    avait franchi le plafond en grandissant. pytest (>= 8.2) lit ses arguments dans un fichier `@chemin` :
    la commande garde une longueur FIXE quel que soit le nombre de tests.
    """
    fichier = Path(fichier)
    fichier.write_text("".join("%s\n" % t for t in tests), encoding="utf-8")
    return ["@%s" % fichier]


def _args_suite_pure(tests, fichier, turbo: bool) -> tuple:
    """Arguments pytest de la suite pure et variables d'environnement a y ajouter : `(args, env)`.

    MESURE 2026-09-29 (audit stabilite CI, `mesures/audits/stabilite_ci.md`) : passer ~900 fichiers en
    ARGUMENTS rend la collecte QUADRATIQUE -- pytest re-parcourt le paquet `tests/nr` pour chacun :
    237 s contre 9,8 s avec un seul argument. Hors turbo on passe donc la seule racine `tests` et la
    liste dans NOKIDO_CI_LISTE ; `tests/conftest.py` ecarte sans les importer les fichiers absents de
    la liste et rejoue l'ordre declare.

    Turbo (2026-10-14) : le repli sur `@fichier` en --turbo est RETIRE. Le conftest retire la variable
    avant que xdist lance ses workers, mais leur transmet desormais le chemin par `workerinput` : ils
    filtrent comme le sequentiel. Mesure qui l'impose : en `@fichier`, chaque worker de
    `--turbo --turbo-workers 3` a passe plus de 10 min en collecte sans importer un seul test.
    `turbo` reste dans la signature : l'appelant le transmet, la forme ne depend plus de lui.

    Repli sur `@fichier` (forme precedente, meme perimetre) quand le filtre ne peut pas s'appliquer :
    une entree hors `tests/`, qui n'est pas un fichier `.py`, ou qui vise un test (`::`) : le filtre
    ne sait retenir que des fichiers entiers sous `tests/`.
    """
    args = _args_depuis_fichier(tests, fichier)
    norm = [str(t).replace("\\", "/") for t in tests]
    if not norm or any("::" in t or not t.startswith("tests/") or not t.endswith(".py") for t in norm):
        return args, {}
    return ["tests"], {"NOKIDO_CI_LISTE": str(Path(fichier))}


# ── SUITE PURE PAR BLOCS (2026-11-14) ────────────────────────────────────────
# Mesure : pre-vols job_78cd46c44b2d et job_adbe5d3af6e2 (14/11) -- un seul test lent
# (pytest-timeout, methode thread sous Windows = os._exit) tuait TOUTE la session de
# ~2 300 fichiers et le JUnit etait ABSENT. La suite pure etait UN seul processus.
# Desormais la liste ordonnee est decoupee en blocs de N fichiers (defaut 200,
# NOKIDO_CI_TAILLE_BLOC) : chaque bloc a son propre pytest et son propre JUnit, et le
# verdict du gate est `verdict_suite` -- un bloc tue n'emporte plus la preuve des autres.

_TAILLE_BLOC_DEFAUT = 200


def _taille_bloc() -> int:
    """Taille d'un bloc de la suite pure : NOKIDO_CI_TAILLE_BLOC, defaut 200.

    Une valeur illisible ou <= 0 ne reduit pas la suite : elle retombe sur le defaut
    et le DIT. Un bloc de 0 ou negatif ferait tourner une boucle vide ou ecourtee.
    """
    # Variable ABSENTE ou vide = defaut, en silence. Posee mais blanche (" ") = valeur
    # illisible, DITE : une variable posee n'est pas une variable absente.
    brut = os.environ.get("NOKIDO_CI_TAILLE_BLOC")
    if brut is None or brut == "":
        return _TAILLE_BLOC_DEFAUT
    brut = brut.strip()
    try:
        n = int(brut)
    except ValueError:
        print("  [pytest] NOKIDO_CI_TAILLE_BLOC illisible (%r) -- bloc de %d"
              % (brut, _TAILLE_BLOC_DEFAUT), flush=True)
        return _TAILLE_BLOC_DEFAUT
    if n <= 0:
        print("  [pytest] NOKIDO_CI_TAILLE_BLOC invalide (%r) -- bloc de %d"
              % (brut, _TAILLE_BLOC_DEFAUT), flush=True)
        return _TAILLE_BLOC_DEFAUT
    return n


def _decouper_blocs(liste, taille=None) -> list:
    """Decoupe la liste ordonnee en blocs de `taille` fichiers, ordre conserve.

    Aucun fichier n'est retire ni ajoute : la concatenation des blocs rend la liste
    d'origine. C'est l'invariant qui garantit qu'un decoupage ne reduit pas la suite.
    """
    liste = list(liste or [])
    n = _taille_bloc() if taille is None else int(taille)
    if n <= 0:
        n = _TAILLE_BLOC_DEFAUT
    return [liste[i:i + n] for i in range(0, len(liste), n)]


def _fusionner_junits(chemins, cible) -> int:
    """Reconstitue le JUnit unique (ancien chemin) par fusion des rapports de blocs.

    Rend le nombre de rapports fusionnes. Un rapport illisible est ECARTE et DIT :
    la fusion n'invente pas une preuve et ne fait pas disparaitre un bloc. `_lire_junit`
    somme les <testsuite> quelle que soit la racine (--junitxml de pytest tantot
    <testsuite>, tantot <testsuites>).
    """
    import xml.etree.ElementTree as _ET  # noqa: PLC0415
    racine = _ET.Element("testsuites")
    n = 0
    for c in chemins or []:
        try:
            r = _ET.parse(c).getroot()
        except Exception as ex:  # noqa: BLE001 - un rapport illisible n'est pas une preuve
            print("  [junit] bloc illisible, non fusionne (%s: %s)" % (c, type(ex).__name__),
                  flush=True)
            continue
        if r.tag == "testsuite":
            racine.append(r)
        else:
            for s in r.iter("testsuite"):
                racine.append(s)
        n += 1
    cible = Path(cible)
    try:
        cible.parent.mkdir(parents=True, exist_ok=True)
        _ET.ElementTree(racine).write(cible, encoding="utf-8", xml_declaration=True)
    except OSError as ex:  # noqa: BLE001 - une preuve non ecrite se DIT
        print("  [junit] fusion non ecrite (%s: %s)" % (type(ex).__name__, ex), flush=True)
        return 0
    return n


_CAUSE_FIGE_APRES_JUNIT = "pytest fige apres son bilan, juge sur JUnit, processus tue"
_SEUIL_FIGE_APRES_JUNIT_DEFAUT_S = 300.0
_PYSPY_INSTALLATION = Path(r"%NOKIDO_ROOT%\sandbox\workspace\outils\py-spy.exe")


def _seuil_fige_apres_junit(seuil_s=None, env=None) -> float:
    """Seuil (s) au-dela duquel un bloc dont le JUnit est complet est juge fige."""
    if seuil_s is not None:
        try:
            v = float(seuil_s)
            if v > 0:
                return v
        except (TypeError, ValueError):  # muet-ok : retombe sur l'environnement ou le defaut
            pass
    source_env = env if isinstance(env, dict) and "NOKIDO_CI_FIGE_APRES_JUNIT_S" in env else os.environ
    brut = (source_env.get("NOKIDO_CI_FIGE_APRES_JUNIT_S") or "").strip()
    if brut:
        try:
            v = float(brut)
            if v > 0:
                return v
        except ValueError:  # muet-ok : annonce ci-dessous et retour au defaut
            pass
        print("  [ci] NOKIDO_CI_FIGE_APRES_JUNIT_S=%r invalide -> defaut %g"
              % (brut, _SEUIL_FIGE_APRES_JUNIT_DEFAUT_S), flush=True)
    return _SEUIL_FIGE_APRES_JUNIT_DEFAUT_S


def _junit_complet(chemin) -> bool:
    """Vrai SSI le fichier JUnit existe, se termine par sa balise fermante et porte un bilan complet."""
    try:
        p = Path(chemin)
        if not p.is_file():
            return False
        texte = p.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return False
    if not texte or not (texte.endswith("</testsuite>") or texte.endswith("</testsuites>")):
        return False
    try:
        import xml.etree.ElementTree as _ET  # noqa: PLC0415
        racine = _ET.fromstring(texte)
    except Exception:  # noqa: BLE001
        return False
    suites = [racine] if racine.tag == "testsuite" else list(racine.iter("testsuite"))
    if not suites:
        return False
    total_tests = 0
    for s in suites:
        for clef in ("tests", "failures", "errors", "skipped"):
            try:
                val = int(s.get(clef, 0) or 0)
            except ValueError:
                return False
            if clef == "tests":
                total_tests += val
    nb_cas = sum(1 for _ in racine.iter("testcase"))
    return total_tests > 0 and nb_cas >= total_tests


def _chemin_pyspy() -> Path:
    """Localise py-spy.exe dans l'arbre courant, le depot principal du worktree ou le chemin canonique."""
    local = ROOT / "sandbox" / "workspace" / "outils" / "py-spy.exe"
    if local.is_file():
        return local
    g = ROOT / ".git"
    try:
        if g.is_file():
            brut = g.read_text(encoding="utf-8", errors="replace").strip()
            if brut.startswith("gitdir:"):
                p = Path(brut.split(":", 1)[1].strip())
                for parent in p.parents:
                    if parent.name == ".git":
                        cand = parent.parent / "sandbox" / "workspace" / "outils" / "py-spy.exe"
                        if cand.is_file():
                            return cand
                        break
    except OSError:  # muet-ok : repli sur le chemin d'installation
        pass
    return _PYSPY_INSTALLATION


def _capturer_pile_pyspy(pid, xml) -> Path:
    """Prend la pile py-spy du processus fige a cote du JUnit ; absence ou echec dit ILLISIBLE sans bloquer."""
    xml_p = Path(xml)
    sortie = xml_p.with_name(xml_p.stem + "_pyspy.txt")
    pyspy = _chemin_pyspy()
    texte_pile = None
    raison = "py-spy absent (%s)" % pyspy
    if pid is not None and pyspy.is_file():
        try:
            r = subprocess.run(
                [str(pyspy), "dump", "--pid", str(int(pid))],
                capture_output=True, text=True, errors="replace", timeout=15,
            )
            brut = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
            if r.returncode == 0 and brut:
                texte_pile = brut
            else:
                raison = "rc=%s %s" % (r.returncode, brut[:160])
        except Exception as ex:  # noqa: BLE001
            raison = "%s: %s" % (type(ex).__name__, ex)
    try:
        sortie.parent.mkdir(parents=True, exist_ok=True)
        if texte_pile:
            sortie.write_text(texte_pile + "\n", encoding="utf-8")
            print("  [py-spy] pile du pid %s ecrite dans %s" % (pid, sortie.name), flush=True)
        else:
            sortie.write_text("ILLISIBLE (%s)\n" % raison, encoding="utf-8")
            print("  [py-spy] pile ILLISIBLE pour pid=%s (%s) -- non bloquant" % (pid, raison), flush=True)
    except OSError as ex:
        print("  [py-spy] pile ILLISIBLE et trace non ecrite (%s: %s)" % (type(ex).__name__, ex), flush=True)
    return sortie


def _tuer_arbre_processus(proc_ou_pid) -> None:
    """Tue l'arbre du processus (enfants puis parent) sans lever d'exception."""
    pid = getattr(proc_ou_pid, "pid", proc_ou_pid)
    if pid is not None:
        try:
            import psutil  # noqa: PLC0415
            parent = psutil.Process(int(pid))
            enfants = parent.children(recursive=True)
            for enf in enfants:
                try:
                    enf.kill()
                except Exception:  # noqa: BLE001 — muet-ok : enfant deja mort
                    pass
            try:
                parent.kill()
            except Exception:  # noqa: BLE001 — muet-ok : parent deja mort
                pass
        except Exception:  # noqa: BLE001 — muet-ok : repli sur proc.kill()
            pass
    if hasattr(proc_ou_pid, "kill"):
        try:
            proc_ou_pid.kill()
        except Exception:  # noqa: BLE001 — muet-ok : processus deja mort
            pass


def _timeout_ui_gate_s(env: dict[str, str] | None = None) -> float:
    """Delai maximal (en secondes) du gate ui-acceptance (defaut 900 s)."""
    src = os.environ if env is None else env
    raw = str(src.get("NOKIDO_UI_GATE_TIMEOUT_S", "")).strip()
    if raw:
        try:
            val = float(raw)
            if val > 0:
                return val
        except ValueError:
            print("[ci_local] NOKIDO_UI_GATE_TIMEOUT_S=%r illisible : defaut 900 s" % raw, file=sys.stderr)
    return 900.0


def _executer_gate_ui(
    cmd: list[str],
    cwd: str | Path,
    env: dict[str, str],
    timeout_s: float | None = None,
) -> int:
    """Lance le gate ui-acceptance avec timeout et tue tout l'arbre en cas de depassement."""
    limite = _timeout_ui_gate_s(env) if timeout_s is None else float(timeout_s)
    proc = subprocess.Popen(cmd, cwd=str(cwd), env=env)
    try:
        return proc.wait(timeout=limite)
    except subprocess.TimeoutExpired:
        _tuer_arbre_processus(proc)
        try:
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001 — muet-ok : processus deja tue
            pass
        n_str = int(limite) if limite == int(limite) else limite
        print(f"  [ui] TIMEOUT après {n_str} s — arbre terminé")
        return 2


def _veilleur_bloc_junit(xml, seuil_s=None, env=None, veilleur_amont=None) -> tuple:
    """Construit un couple `veilleur=(seuil, fn)` qui coupe un bloc fige APRES un JUnit complet."""
    seuil = _seuil_fige_apres_junit(seuil_s, env=env)
    xml_p = Path(xml)
    etat = {"t_complet": None, "declenche": False, "t_debut": time.time()}
    seuil_amont, diag_amont = (None, None)
    if veilleur_amont and len(veilleur_amont) >= 2:
        seuil_amont, diag_amont = float(veilleur_amont[0]), veilleur_amont[1]

    def _diag(proc=None):
        maintenant = time.time()
        if _junit_complet(xml_p):
            try:
                mtime = xml_p.stat().st_mtime
            except OSError:
                mtime = maintenant
            if etat["t_complet"] is None:
                etat["t_complet"] = min(maintenant, mtime)
            if maintenant - etat["t_complet"] >= seuil:
                if proc is not None and getattr(proc, "poll", lambda: None)() is not None:
                    return None
                if not etat["declenche"]:
                    etat["declenche"] = True
                    _capturer_pile_pyspy(getattr(proc, "pid", None), xml_p)
                    if proc is not None:
                        _tuer_arbre_processus(proc)
                return _CAUSE_FIGE_APRES_JUNIT
        else:
            etat["t_complet"] = None
        if callable(diag_amont) and seuil_amont is not None and (maintenant - etat["t_debut"]) >= seuil_amont:
            try:
                return diag_amont(proc)
            except TypeError:
                return diag_amont()
        return None

    seuil_effectif = min(seuil, seuil_amont) if seuil_amont is not None else seuil
    return (seuil_effectif, _diag)


_PREUVE_TESTS: dict = {}   # P0-B2 : dernier rendu de la suite pure en blocs (attendus/executes par bloc)


def _collecter_attendus(racine, bloc, args, env, timeout=600) -> "set | None":
    """Attendus d'un bloc = collecte REELLE du lanceur (`pytest --collect-only -q`), normalisee
    classname::name. None si la collecte echoue (l'absence de mesure n'est pas un vert)."""
    from forge_ci_proof import normalize_id  # noqa: PLC0415
    # Repro 13/12 : sous testmon, couper le cacheprovider = INTERNALERROR KeyError 'lf' (helper commun).
    cmd = [PY, "-m", "pytest", *args, "--collect-only", "-q", *_options_cache_pytest(args)]
    try:
        r = subprocess.run(cmd, cwd=str(racine), capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, **(env or {})}, errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, 5):
        return None
    return {i for i in (normalize_id(ln) for ln in r.stdout.splitlines()) if i}


def _lancer_blocs_suite_pure(racine, blocs, artefacts, btmp, plug, env_base,
                              nom="pytest (suite pure)", timeout=30, run=None,
                              args_extra=None, veilleur=None, fusion=None,
                              seuil_fige_junit_s=None, paralleles: int = 1,
                              collecter=None, rss_cap_mb: int | None = None,
                              job_attacher=None, job_fermer=None,
                              verifier_oom_job=None) -> dict:
    """Execute les blocs de la suite pure : chacun son pytest, son JUnit.

    `paralleles` > 1 (09/12, decision owner « shards isoles ») : jusqu'a N blocs EN MEME TEMPS, chacun dans son
    processus pytest et son basetemp (`<btmp>_b<i>` : pytest vide son basetemp au demarrage). Contrairement au
    controleur xdist unique, la mort d'un processus ne coute que SON bloc : les JUnit des autres restent des preuves.
    Le depot de `run` est relu par nom (`par_nom`), jamais par le `dernier` global qu'un voisin ecraserait.

    Rend {"blocs", "bilans", "chemins", "verdict"}. `blocs` et `bilans` sont clefs au
    nom du bloc (`bloc 1/N`) ; `chemins` sont les JUnit de chaque bloc. `verdict` vaut
    True si TOUS les blocs sont PASS -- c'est l'agregat que `verdict_suite` confirme.
    Le JUnit ancien chemin (`fusion`) est reconstitue par fusion pour ne casser aucun
    lecteur existant.
    """
    import inspect  # noqa: PLC0415

    run = _run if run is None else run
    racine = Path(racine)
    artefacts = Path(artefacts)
    blocs = [list(b) for b in (blocs or [])]
    blocs_v, bilans, chemins = {}, {}, []
    memoire_pics: dict = {}
    job_etats: dict = {}
    oom_shards: list[str] = []
    paralleles = max(1, int(paralleles or 1))
    import threading  # noqa: PLC0415

    try:
        _sig_run = inspect.signature(run).parameters
        _run_accepte_job = (
            "rss_cap_mb" in _sig_run
            or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in _sig_run.values())
        )
    except (TypeError, ValueError):
        _run_accepte_job = False
    cap_mb_effectif = _rss_cap_mb_shard(rss_cap_mb, env_base)

    tues: list = []

    def _un_bloc(i, bloc, suffixe=""):
        etiquette = "bloc %d/%d" % (i, len(blocs))
        btmp_bloc = btmp if paralleles == 1 else "%s_b%d" % (btmp, i)
        if suffixe:
            btmp_bloc = "%s%s" % (btmp_bloc, suffixe)
        xml = artefacts / ("pytest_pur_junit_bloc_%d%s.xml" % (i, suffixe))
        try:
            xml.unlink()        # jamais juger sur le rapport du run precedent
        except OSError:  # muet-ok : absent = l'etat voulu est deja atteint
            pass
        liste = artefacts / ("pytest_pur_tests_bloc_%d.txt" % i)
        args, env_liste = _args_suite_pure(bloc, liste, False)
        # B2 (10/12) : `_run` part de `os.environ`, et la coupe de l'auto-chargement ne neutralise ni
        # `PYTEST_ADDOPTS` (un `-k` herite vide le bloc) ni `PYTEST_PLUGINS` (un greffon absent le tue en
        # collecte). VIDES et non retirees : `_run` fait un `update`, qui ne sait pas supprimer.
        env_hermetique = {"PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": ""}
        attendus_bloc = None
        if collecter is not None:
            attendus_bloc = collecter(racine, bloc, [*args, *(args_extra or [])],
                                      {**(env_base or {}), **env_liste, **env_hermetique})
        # Repro 13/12 (job_f3718c73401c) : `-p no:cacheprovider` en dur ici tuait les 17 blocs --impacte (testmon lit
        # options["lf"], declare par le cacheprovider) ; le chemin par blocs suit desormais le meme helper.
        cmd = [PY, "-m", "pytest", *args, *(args_extra or []), "-q", "--tb=short",
               *_options_cache_pytest(args_extra), "--basetemp=%s" % btmp_bloc,
               "--junitxml=%s" % xml, *plug, "--capture=no"]
        # Garde de l'ancien gate : sans le plugin, `--timeout` est une option INCONNUE et pytest
        # sort en erreur d'usage sans rapport (NR test_sans_plugin_timeout_l_option_n_est_pas_passee).
        if timeout and _has("pytest_timeout"):
            cmd += ["--timeout=%s" % timeout]
        # CI-PROOF-BASETEMP (10/12) : le basetemp PROPRE au bloc est dit a l'enfant. Hors de gettempdir(), le garde de
        # `_ecrire_ci_proof` prenait le tmp_path d'un test pour le vrai repertoire de preuve (9 rouges ci_proof_cable).
        env_bloc = {**(env_base or {}), **env_liste, **env_hermetique,
                    "NOKIDO_PYTEST_BASETEMP": str(btmp_bloc)}
        veilleur_bloc = _veilleur_bloc_junit(
            xml, seuil_s=seuil_fige_junit_s, env=env_bloc, veilleur_amont=veilleur,
        )
        _telemetrie("avant: %s" % etiquette)
        nom_run = "%s [%s]" % (nom, etiquette)
        pic = {"prive_go": None}
        arret = threading.Event()
        if paralleles > 1:
            threading.Thread(target=_echantillonner_pic_shard, args=(str(xml), pic, arret), daemon=True,
                             name="pic-%s" % etiquette).start()
        try:
            kw_run = {"blocking": True, "env": env_bloc, "cwd": str(racine), "veilleur": veilleur_bloc}
            if _run_accepte_job:
                kw_run.update(
                    rss_cap_mb=cap_mb_effectif,
                    job_attacher=job_attacher,
                    job_fermer=job_fermer,
                    verifier_oom_job=verifier_oom_job,
                )
            _n, _ok = run(nom_run, cmd, **kw_run)
        finally:
            arret.set()
        if pic["prive_go"] is not None:
            print("  [shards] %s : pic memoire privee %.2f Go" % (etiquette, pic["prive_go"]), flush=True)
        memoire_pics[etiquette] = pic["prive_go"]
        _telemetrie("apres: %s" % etiquette)
        der = (run.__dict__.get("par_nom") or {}).get(nom_run)
        if der is None:
            # Un `run` qui ne range pas par nom (doublure de NR) : le global n'est sur qu'en sequentiel.
            der = (run.__dict__.get("dernier") or {}) if paralleles == 1 else {}
        if der.get("job_etat") is not None:
            job_etats[etiquette] = der.get("job_etat")
        oom_depasse = bool(der.get("oom_cap_exceeded"))
        if oom_depasse:
            oom_shards.append(etiquette)
        bilan = _lire_junit(xml)
        verdict = verdict_bloc(der.get("rc"), der.get("sortie"), bilan,
                               bool(der.get("delai_depasse")), oom_cap_depasse=oom_depasse)
        if _CAUSE_FIGE_APRES_JUNIT in str(der.get("suite_figee") or ""):
            print("  [junit] %s : %s -> verdict %s"
                  % (etiquette, _CAUSE_FIGE_APRES_JUNIT, verdict), flush=True)
        if bilan is None:
            # Un bloc sans preuve le DIT, avec son verdict : hors turbo, l'ancien message du gate
            # n'est plus joue (NR test_un_bloc_sans_rapport_le_dit).
            print("  ⚠ %s : aucun rapport JUnit lisible (rc=%s) -> verdict %s, %d fichier(s) sans preuve"
                  % (etiquette, der.get("rc"), verdict, len(bloc)), flush=True)
        fige = bool(der.get("delai_depasse")) or _CAUSE_SILENCE in str(der.get("suite_figee") or "")
        if not suffixe and not oom_depasse and verdict != "PASS" and not fige and _bloc_tue(der.get("rc"), bilan):
            tues.append((i, bloc, etiquette))
        return etiquette, bilan, verdict, xml, attendus_bloc

    if paralleles == 1:
        rendus = [_un_bloc(i, b) for i, b in enumerate(blocs, 1)]
    else:
        from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

        with ThreadPoolExecutor(max_workers=paralleles, thread_name_prefix="shard") as pool:
            rendus = list(pool.map(lambda ib: _un_bloc(*ib), list(enumerate(blocs, 1))))
    # CI-RAM-REPRISE-003 : le bloc TUE est relance SEUL (les autres ont fini), UNE fois, si la RAM le permet. Son
    # premier verdict reste celui du gate : la reprise informe (transitoire ou reproductible), elle ne rachete pas.
    reprises: dict = {}
    for i, bloc, etiquette in sorted(tues):
        if _libre_suffit_un_shard():
            print("  ↻ [reprise] %s tue : relance seul (premier echec CONSERVE)" % etiquette, flush=True)
            reprises[etiquette] = _un_bloc(i, bloc, "_reprise")[2]
            print("  [reprise] %s -> %s" % (etiquette, reprises[etiquette]), flush=True)
        else:
            reprises[etiquette] = "NON_MESURE"
            print("  ⚠ [reprise] %s NON relance : RAM insuffisante pour un shard" % etiquette, flush=True)
    attendus, executes = {}, {}
    for etiquette, bilan, verdict, xml, att in rendus:   # ordre des blocs, quel que soit l'ordre de fin
        bilans[etiquette] = bilan
        blocs_v[etiquette] = verdict
        chemins.append(xml)
        if att is not None:
            # JUnit PAR BLOC, jamais le fusionne ; skipped INCLUS (execute-ignore != absent).
            from forge_ci_proof import tests_executes  # noqa: PLC0415
            attendus[etiquette] = sorted(att)
            executes[etiquette] = sorted(tests_executes([xml]))
    if fusion is not None:
        _fusionner_junits(chemins, fusion)
    rendu = {"blocs": blocs_v, "bilans": bilans, "chemins": chemins, "memoire_pics_go": memoire_pics,
             "reprises": reprises,
             "job_etats": job_etats,
             "oom_shards": oom_shards,
             "verdict": all(v == "PASS" for v in blocs_v.values())}
    if collecter is not None:
        rendu["attendus"], rendu["executes"] = attendus, executes
        if len(attendus) < len(blocs):
            rendu["collecte_incomplete"] = True   # un bloc non collecte : pas de preuve d'arbre exact
    return rendu


def _echantillonner_pic_shard(marque, pic, arret, periode_s=5.0):
    """Pic de memoire PRIVEE de l'arbre du shard (processus dont la ligne de commande porte `marque`, le JUnit du
    bloc, et leurs descendants). Mesure seulement : illisible -> le pic reste None, jamais 0."""
    try:
        import psutil  # noqa: PLC0415
    except Exception:  # noqa: BLE001 — muet-ok : sans psutil, pas de mesure (None le dit)
        return
    while not arret.wait(periode_s):
        total, vu = 0, False
        for p in psutil.process_iter(["cmdline"]):
            try:
                if marque not in " ".join(p.info["cmdline"] or []):
                    continue
                arbre = [p] + p.children(recursive=True)
                for q in arbre:
                    mi = q.memory_info()
                    total += getattr(mi, "private", None) or mi.rss
                vu = True
            except Exception:  # noqa: BLE001 — muet-ok : processus fini ou refuse pendant la lecture
                continue
        if vu:
            go = total / 2 ** 30
            pic["prive_go"] = go if pic["prive_go"] is None else max(pic["prive_go"], go)


# Paliers de RAM LIBRE (Go) -> workers xdist. Mesure du 2026-10-14 (calibration, suite pure entiere) : le pic de
# l'arbre vaut 3 809 Mo a -n 3 et 4 250 a 4 347 Mo a -n 4 (borne d'un job : 6 000 Mo), la RAM libre descendant de
# 2,3 a 2,7 Go pendant le run. L'ancien defaut -- la moitie des coeurs, 8 ici -- aurait depasse la borne.
_PALIERS_TURBO = ((4.8, 4), (3.6, 3))


def _ranger_vols_precedents(dossier) -> int:
    """Deplace dans `<dossier>/precedents/<horodatage>/` les vol_*.log et faulthandler_*.log deja presents ;
    rend leur nombre. JAMAIS de suppression (post-mortem possible). 11/11, pre-vol job_0d40c2f333e5 : 72 des
    81 journaux venaient d'anciens runs et le veilleur a nomme un coupable PERIME. Muet sur toute erreur."""
    try:
        d = Path(dossier)
        vieux = [p for motif in ("vol_*.log", "faulthandler_*.log") for p in d.glob(motif) if p.is_file()]
        if not vieux:
            return 0
        cible = d / "precedents" / time.strftime("%Y%m%d_%H%M%S")
        cible.mkdir(parents=True, exist_ok=True)
        n = 0
        for p in vieux:
            try:
                p.replace(cible / p.name)
                n += 1
            except OSError:  # muet-ok : tenu par un processus vivant, laisse en place, range au prochain run
                continue
        return n
    except Exception:  # noqa: BLE001 — muet-ok : un rangement ne casse jamais la CI
        return 0


_CAUSE_SILENCE = "SILENCE PROLONGE"


def _plafond_silence_s(env=None) -> float:
    """Plafond ABSOLU de silence d'une suite veillee, en secondes (0 = desarme). Lu a chaque appel.

    08/12 (run 48102930618, owner « inadmissible ») : pytest-pur a 99 % a 16:53:49, puis 44 min sans une
    ligne jusqu'a l'annulation au plafond GitHub de 60 min. Le veilleur ne coupait que si un diagnostic
    NOMMAIT un worker mort ; un controleur xdist fige sans worker mort (fin de session, thread survivant)
    attendait a vie. Au-dela de ce plafond, la suite est tuee et le silence NOMME (FAIL mesure).
    `LAFORGE_CI_SILENCE_MAX_S` ; illisible = defaut 900 (la collecte la plus lente mesuree : 9 min 19)."""
    brut = (env if env is not None else os.environ).get("LAFORGE_CI_SILENCE_MAX_S", "900")
    try:
        return max(0.0, float(brut))
    except (TypeError, ValueError):
        print("  ⚠ LAFORGE_CI_SILENCE_MAX_S illisible (%r) : plafond de silence 900 s" % (brut,), flush=True)
        return 900.0


def _suite_avec_reprise(lancer, cmd, lire_dernier, avant=None, max_reprises: int = 3,
                        diag_mort=None) -> tuple:
    """Lance la suite ; si elle finit FIGEE (worker mort), la RELANCE sans le fichier coupable, jusqu'a une
    passe complete ou `max_reprises`. Rend (nom, ok, coupables) ; ok est False des qu'il y a un coupable.

    11/11 : `--dist=loadfile` fige le controleur xdist a CHAQUE mort de worker (mini-suite hors depot,
    job_90b120a4b6a7 ; `--max-worker-restart` n'y change rien). Cinq pre-vols de 50 min ont nomme UN coupable
    chacun. Ici un seul run les nomme tous. `lancer(cmd) -> (nom, ok)` ; `lire_dernier()` rend le depot de
    `_run` (cle `suite_figee`) ; `avant()` range les journaux de vol avant CHAQUE passe.
    Un diagnostic sans fichier lisible n'est jamais devine : on s'arrete, verdict FAIL."""
    import re as _re  # noqa: PLC0415

    coupables: list = []
    courant = list(cmd)
    while True:
        if avant is not None:
            avant()
        nom, ok = lancer(courant)
        _der = lire_dernier() or {}
        fige = _der.get("suite_figee")
        if not fige and diag_mort is not None and _der.get("rc") not in (0, 1):
            # Autre forme du meme bogue (epreuve reelle job_56f59932a8d5) : xdist ne se fige pas, il PLANTE
            # (INTERNALERROR, rc=3) en replanifiant apres la mort du worker. rc 0/1 = pytest a conclu : jamais
            # de reprise sur un simple rouge. Le coupable vient des journaux de vol du run courant.
            try:
                fige = diag_mort()
            except Exception:  # noqa: BLE001 — muet-ok : diagnostic illisible = pas de reprise
                fige = None
        if fige and _CAUSE_SILENCE in str(fige) and diag_mort is not None:
            # 09/12 (CI 48259154760) : silence de 904 s puis « PAS DE REPRISE », alors que les journaux de vol
            # du MEME run nommaient gw1 (os._exit pendant test_crawl_profondeur_nr). `--dist=loadfile` fige le
            # controleur a chaque mort de worker (11/11) : le silence en est la consequence. On demande donc la
            # preuve aux journaux de vol ; seule une attribution os._exit remplace le silence.
            try:
                _prouve = diag_mort()
            except Exception:  # noqa: BLE001 — muet-ok : diagnostic illisible = le silence reste sans coupable
                _prouve = None
            if _prouve and _CAUSE_SILENCE not in str(_prouve):
                print("  ↳ silence ATTRIBUE par les journaux de vol : %s" % str(_prouve)[:200], flush=True)
                fige = _prouve
        if not fige:
            break
        if _CAUSE_SILENCE in str(fige):
            # Aucun worker mort nomme : le fichier de la derniere ligne n'est PAS un coupable prouve.
            print("  ⚠ PAS DE REPRISE (silence sans coupable prouve) : %s" % str(fige)[:240], flush=True)
            ok = False
            break
        m = _re.search(r"(tests[\\/][^\s:]+\.py)", str(fige))
        fichier = m.group(1).replace("\\", "/") if m else None
        if fichier is None:
            print("  ⚠ REPRISE impossible : coupable sans fichier lisible (%s)" % str(fige)[:160], flush=True)
            ok = False
            break
        nouveau = fichier not in coupables
        if nouveau:
            coupables.append(fichier)
        if not nouveau or len(coupables) > max_reprises:
            print("  ⚠ REPRISE arretee apres %d coupable(s) : %s" % (len(coupables), ", ".join(coupables)), flush=True)
            break
        print("  ↻ REPRISE %d/%d de la suite SANS %s (worker mort : %s)"
              % (len(coupables), max_reprises, fichier, str(fige)[:160]), flush=True)
        courant = courant + ["--deselect", fichier]
    if coupables:
        ok = False
        print("  ❌ SUITE : %d fichier(s) ont tue leur worker (exclus des passes suivantes, a corriger) : %s"
              % (len(coupables), ", ".join(coupables)), flush=True)
    return nom, ok, coupables


def _diag_worker_mort(dossier) -> str | None:
    """Pour le veilleur de `_run` : nomme le 1er worker xdist arrete en plein test d'apres l'enregistreur
    de vol (`forge_vol_worker.rapporter`), un os._exit en priorite ; None si aucun. MUET (appele toutes
    les 30 s pendant une immobilite) ; toute exception -> None : un diagnostic ne decide jamais seul."""
    try:
        import contextlib  # noqa: PLC0415
        import io  # noqa: PLC0415

        import forge_vol_worker as _vol  # noqa: PLC0415

        with contextlib.redirect_stdout(io.StringIO()):
            morts = _vol.rapporter(dossier)
        morts = sorted(morts, key=lambda d: (not d.get("os_exit"), d.get("heure", "")))
        if not morts:
            return None
        d = morts[0]
        return "%s %s (%s)" % (d.get("worker"), d.get("test"), "os._exit" if d.get("os_exit") else "sans os._exit")
    except Exception:  # noqa: BLE001 — muet-ok : diagnostic illisible = on continue d'attendre
        return None


def _rapporter_faulthandler(dossier) -> list:
    """Montre les traces de plantage NATIF laissees par les processus pytest (tests/conftest.py les ecrit quand
    NOKIDO_FAULTHANDLER_DIR est pose). Rend [(fichier, lignes)] des fichiers NON VIDES ; un fichier vide = processus
    sorti sans plantage natif. Mesure 2026-10-14 : un worker mort « Not properly terminated », sans aucune trace,
    et 15 plantages pyarrow (arrow.dll, 0xc0000005) au journal Windows -- on ne voyait ni QUI ni OU."""
    traces = []
    try:
        fichiers = sorted(Path(dossier).glob("faulthandler_*.log"))
    except OSError as e:
        print("  [faulthandler] dossier ILLISIBLE (%s) : un plantage natif n'aurait pas de trace" % type(e).__name__)
        return traces
    for f in fichiers:
        try:
            lignes = [l for l in f.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
        except OSError as e:
            print("  [faulthandler] %s ILLISIBLE (%s)" % (f.name, type(e).__name__))
            continue
        if lignes:
            traces.append((f.name, lignes))
            print("\033[31m  [faulthandler] PLANTAGE NATIF %s (%d lignes) :\033[0m" % (f.name, len(lignes)))
            for l in lignes[:14]:
                print("     " + l[:200])
            # LE THREAD FAUTIF EST A LA FIN (1/11) : faulthandler ecrit « Current thread ... » APRES les autres
            # threads. Les 14 premieres lignes ne montraient que des threads endormis (run GitHub 41277423064,
            # 113 lignes) : le coupable etait coupe a chaque fois. Il est montre, et la coupe est DITE.
            fautif = next((i for i, l in enumerate(lignes) if "Current thread" in l), None)
            if fautif is not None and fautif >= 14:
                print("     [... %d ligne(s) de threads non fautifs omises]" % (fautif - 14))
                for l in lignes[fautif:fautif + 20]:
                    print("     " + l[:200])
            elif fautif is None:
                print("     [thread fautif ABSENT de la trace : %d ligne(s), voir %s]" % (len(lignes), f))
    if fichiers and not traces:
        print("\033[90m  [faulthandler] %d processus suivi(s), aucun plantage natif\033[0m" % len(fichiers))
    return traces


def _workers_turbo(demande=None) -> int:
    """Nombre de workers du turbo : celui DEMANDE, sinon choisi sur la RAM libre au depart, et DIT.

    RAM illisible -> 3 (le palier du milieu), et on le dit : ne pas savoir n'autorise ni le maximum ni le minimum.
    """
    if demande:
        return int(demande)
    try:
        import psutil
        libre = psutil.virtual_memory().available / 2 ** 30
    except Exception as e:  # noqa: BLE001
        print("  [turbo] RAM libre ILLISIBLE (%s) -> 3 workers" % type(e).__name__, flush=True)
        return 3
    n = next((w for seuil, w in _PALIERS_TURBO if libre >= seuil), 2)
    print("  [turbo] RAM libre %.1f Go -> %d workers (paliers %s, sinon 2)" % (libre, n, _PALIERS_TURBO), flush=True)
    return n


# Shards isoles (09/12, decision owner apres mesure job_f1105c85553a) : 4 pytest COMPLETS ont mene la machine a
# 98,1 % de RAM (10,8 -> 0,6 Go libres, ~2,5 Go par shard). Les paliers xdist (un controleur, imports partages)
# ne valent pas pour eux. Budget par shard et marge mesures ; plafond 2 par defaut.
def _turbo_xdist(env=None) -> bool:
    """Le turbo passe-t-il par l'ancien controleur xdist unique (un seul JUnit) ? Seul ce chemin autorise a lire le
    JUnit FUSIONNE comme bloc « suite pure » et a y fonder un rachat : en shards, ce rapport est la SOMME des blocs
    deja comptes (double compte mesure job_f1105c85553a : 51 681 pour 25 733) et il ignore un shard mort sans
    rapport (un rachat y rendrait vert un run incomplet)."""
    return (os.environ if env is None else env).get("NOKIDO_CI_TURBO_XDIST") == "1"


def _controleur_xdist(turbo, env=None) -> bool:
    """Decision UNIQUE (09/12, exigence owner : NR comportemental, plus de sous-chaines) : la suite pure passe-t-elle
    par l'ancien controleur xdist, seul chemin qui lit le JUnit FUSIONNE et peut y fonder un rachat ?"""
    return bool(turbo) and _turbo_xdist(env)


def _shards_suite_pure(turbo, env=None, libre_go=None, lire_ram_bytes=None) -> int:
    """Nombre de processus pytest isoles pour les blocs : 1 hors turbo ou sous controleur xdist, sinon _nb_shards
    (2 au plus, 1 si RAM illisible [NON_MESURE], 0 si RAM mesuree < 4,1 Go)."""
    if not turbo or _controleur_xdist(turbo, env):
        return 1
    return _nb_shards(libre_go=libre_go, env=env, lire_ram_bytes=lire_ram_bytes)


def _issue_suite_fusionnee(turbo, verdict, xml, dernier, env=None) -> tuple:
    """(verdict, blocs, bilans) tires du JUnit FUSIONNE : rachat puis bloc « suite pure ». Reserve au controleur
    xdist ; en shards rien n'est lu (ce rapport double les blocs et ignore un shard mort sans rapport)."""
    if not _controleur_xdist(turbo, env):
        return verdict, {}, {}
    if not verdict:
        _bilan = _lire_junit(xml)
        if _bilan is None:
            print("  ⚠ aucun rapport JUnit lisible : le gate reste en ECHEC "
                  "(on ne rachete pas un rc non nul sans preuve ecrite).",
                  flush=True)
        elif _bilan["problemes"] == 0 and _bilan["tests"] > 0:
            print("  ✅ RACHAT SUR PREUVE ECRITE : %d tests, 0 echec, 0 erreur "
                  "dans %s. Le processus est mort APRES la session (flux ferme "
                  "au shutdown) — le travail est fait et mesure, le rc non nul "
                  "ne dit rien du depot." % (_bilan["tests"], xml.name),
                  flush=True)
            verdict = True
        else:
            print("  ❌ le rapport JUnit CONFIRME l'echec : %d test(s) en echec, "
                  "%d erreur(s) sur %d." % (_bilan["failures"], _bilan["errors"],
                                            _bilan["tests"]), flush=True)
            for _cas, _genre, _msg in _bilan.get("rates") or []:
                print("     [%s] %s" % (_genre.upper(), _cas), flush=True)
                if _msg:
                    print("        %s" % _msg, flush=True)
            if not _bilan.get("rates"):
                print("     (rapport sans <testcase> nomme : compte sans nom, "
                      "a instruire — pas un rachat)", flush=True)
            _emettre_rel(xml)  # le self-patcher recoit l'echec LOCALISE (jamais bloquant)
    bilan = _lire_junit(xml)
    etat = verdict_bloc(dernier.get("rc"), dernier.get("sortie"), bilan, bool(dernier.get("delai_depasse")))
    return verdict, {"suite pure": etat}, {"suite pure": bilan}


_SHARD_BUDGET_GO = 2.6
_SHARD_MARGE_GO = 1.5
_SHARDS_MAX_DEFAUT = 2


def _plafond_shards(maximum=None, env=None) -> tuple[int, bool, int | None]:
    """Resout le plafond de shards borne a _SHARDS_MAX_DEFAUT (2). Refuse toute surcharge > 2 et le DIT."""
    env = os.environ if env is None else env
    raw = env.get("NOKIDO_CI_SHARDS_MAX") if maximum is None else maximum
    if raw is None or str(raw).strip() == "":
        return _SHARDS_MAX_DEFAUT, False, None
    try:
        demande = int(raw)
    except (TypeError, ValueError):
        return _SHARDS_MAX_DEFAUT, False, None
    if demande > _SHARDS_MAX_DEFAUT:
        print("  [shards] REFUS NOKIDO_CI_SHARDS_MAX=%s > %d (aucune decision owner prouvee) -> ramene a %d"
              % (demande, _SHARDS_MAX_DEFAUT, _SHARDS_MAX_DEFAUT), flush=True)
        return _SHARDS_MAX_DEFAUT, True, demande
    return max(1, demande), False, demande


def determine_shards(ram_bytes: int | float | None,
                     maximum: int | None = None,
                     env=None) -> dict:
    """Calcule le nombre de shards (0, 1 ou 2) selon la RAM libre en octets (EXG-13).

    - Plafond borne a 2 par defaut ; NOKIDO_CI_SHARDS_MAX > 2 est refuse et ramene a 2 (DIT).
    - RAM illisible (`None`, `<= 0`, non finie) -> 1 shard declare `NON_MESURE` (jamais plus).
    - RAM mesuree : `n = min(plafond, floor((RAM_libre_Go - 1,5) / 2,6))` ; `< 4,1 Go` -> 0 shard.
    """
    plafond, surcharge_refusee, demande = _plafond_shards(maximum=maximum, env=env)
    valide = False
    ram_val = None
    if ram_bytes is not None and not isinstance(ram_bytes, bool):
        try:
            ram_val = float(ram_bytes)
            valide = math.isfinite(ram_val) and ram_val > 0.0
        except (TypeError, ValueError):
            valide = False
    if not valide or ram_val is None:
        print("  [shards] RAM libre ILLISIBLE -> 1 shard [NON_MESURE]", flush=True)
        return {
            "shards": 1,
            "etat": "NON_MESURE",
            "ram_go": None,
            "plafond": plafond,
            "surcharge_refusee": surcharge_refusee,
            "demande_max": demande,
        }
    libre_go = ram_val / (2 ** 30)
    n = 0
    for k in range(plafond, 0, -1):
        if libre_go + 1e-9 >= k * _SHARD_BUDGET_GO + _SHARD_MARGE_GO:
            n = k
            break
    etat = "OK" if n >= 1 else "INTERRUPTED_LOW_RAM"
    suffixe = " [RAM_INSUFFISANTE]" if n == 0 else ""
    print("  [shards] RAM libre %.2f Go -> %d shard(s) (budget %.1f Go/shard + marge %.1f Go, plafond %d)%s"
          % (libre_go, n, _SHARD_BUDGET_GO, _SHARD_MARGE_GO, plafond, suffixe), flush=True)
    return {
        "shards": n,
        "etat": etat,
        "ram_go": libre_go,
        "plafond": plafond,
        "surcharge_refusee": surcharge_refusee,
        "demande_max": demande,
    }


def _nb_shards(libre_go=None, maximum=None, env=None, lire_ram_bytes=None) -> int:
    """Nombre de shards de la suite pure : 0, 1 ou 2 selon la RAM libre ; illisible -> 1 [NON_MESURE]."""
    env = os.environ if env is None else env
    if libre_go is None:
        try:
            if lire_ram_bytes is not None:
                ram_bytes = lire_ram_bytes()
            else:
                import psutil  # noqa: PLC0415
                ram_bytes = psutil.virtual_memory().available
        except Exception as e:  # noqa: BLE001
            _plafond_shards(maximum=maximum, env=env)
            print("  [shards] RAM libre ILLISIBLE (%s) -> 1 shard [NON_MESURE]" % type(e).__name__, flush=True)
            return 1
        return int(determine_shards(ram_bytes, maximum=maximum, env=env)["shards"])
    try:
        go_val = float(libre_go)
    except (TypeError, ValueError):
        return int(determine_shards(None, maximum=maximum, env=env)["shards"])
    if not math.isfinite(go_val) or go_val < 0.0:
        return int(determine_shards(None, maximum=maximum, env=env)["shards"])
    if go_val == 0.0:
        plafond, _, _ = _plafond_shards(maximum=maximum, env=env)
        print("  [shards] RAM libre 0.00 Go -> 0 shard(s) (budget %.1f Go/shard + marge %.1f Go, plafond %d) "
              "[RAM_INSUFFISANTE]" % (_SHARD_BUDGET_GO, _SHARD_MARGE_GO, plafond), flush=True)
        return 0
    return int(determine_shards(go_val * (2 ** 30), maximum=maximum, env=env)["shards"])


def _reserver_ram_suite(shards: int, reserver=None, *,
                        attente_max_s: float = 0.0, intervalle_s: float = 1.0,
                        horloge=None, dormir=None) -> tuple:
    """CI-RAM-RESERVE-001 / SHARD-002 / EXG-13 : demande `shards x pic + marge` AVANT de lancer ;
    RAM illisible (`libre_go is None`) -> 1 shard declare `NON_MESURE` ; RAM mesuree < 4,1 Go -> attente
    bornee puis refus 0 shard (`INTERRUPTED_LOW_RAM`)."""
    mini = _SHARD_BUDGET_GO + _SHARD_MARGE_GO
    shards_cible = max(1, int(shards))
    besoin = shards_cible * _SHARD_BUDGET_GO + _SHARD_MARGE_GO
    reserver_fn = reserver or _demander_reservation_hub
    horloge_fn = horloge or time.monotonic
    dormir_fn = dormir or time.sleep

    res = dict(reserver_fn(besoin, mini) or {})
    libre = res.get("libre_go")
    if libre is None and res.get("etat") in ("NON_MESURE", "REGULATION_INDISPONIBLE"):
        res_nm = dict(res, etat="NON_MESURE")
        print("  [ram] RAM libre ILLISIBLE -> 1 shard [NON_MESURE]", flush=True)
        return 1, res_nm

    if (not res.get("ok") or (libre is not None and float(libre) < mini)) and float(attente_max_s) > 0.0:
        debut = float(horloge_fn())
        while (float(horloge_fn()) - debut) < float(attente_max_s):
            dormir_fn(min(float(intervalle_s), max(0.0, float(attente_max_s) - (float(horloge_fn()) - debut))))
            res = dict(reserver_fn(besoin, mini) or {})
            libre = res.get("libre_go")
            if libre is None and res.get("etat") in ("NON_MESURE", "REGULATION_INDISPONIBLE"):
                res_nm = dict(res, etat="NON_MESURE")
                print("  [ram] RAM libre ILLISIBLE -> 1 shard [NON_MESURE]", flush=True)
                return 1, res_nm
            if res.get("ok") and (libre is None or float(libre) >= mini):
                break

    if not res.get("ok") or (libre is not None and float(libre) < mini):
        res_refus = dict(res, ok=False, etat="INTERRUPTED_LOW_RAM")
        print("  [ram] reservation %.1f Go (mini %.1f) : 0 shard accorde, libre %s Go [INTERRUPTED_LOW_RAM]"
              % (besoin, mini, libre), flush=True)
        return 0, res_refus

    n = shards_cible if (libre is not None and float(libre) >= besoin) else 1
    n = min(_SHARDS_MAX_DEFAUT, n)
    print("  [ram] reservation %.1f Go (mini %.1f) : %d shard(s) accorde(s), libre %s Go %s"
          % (besoin, mini, n, libre, ", ".join(res.get("actions") or [])), flush=True)
    return n, res


def _jouer_suite_pure_sous_ram(shards: int, resa: dict | None, *, lancer, rendre, inconclus: list,
                               results: list) -> tuple:
    """CI-RAM-SHARD-002 : decision de `_main_impl` apres `_reserver_ram_suite` -> (verdict, nom, res_blocs|None).

    0 shard accorde : la suite n'est PAS lancee, ni verte ni rouge ; l'inconclus est BLOQUANT (le juge le rend
    `GATE_NON_MESURE`) et rien n'est rendu (rien n'a ete pris). Sinon `lancer(shards)` puis la reservation est
    TOUJOURS rendue, meme si le lancement leve. NR tests/nr/test_ci_hygiene_c10_nr.py."""
    if not shards:
        etat = (resa or {}).get("etat") or "INTERRUPTED_LOW_RAM"
        print("  ⚠ %s : RAM insuffisante meme pour 1 shard (libre=%s Go < %.1f Go), suite NON lancee"
              % (etat, (resa or {}).get("libre_go"), _SHARD_BUDGET_GO + _SHARD_MARGE_GO), flush=True)
        inconclus.append(("pytest (suite pure)", True, None))
        results.append(("pytest (suite pure) [%s — RAM]" % etat, False))
        return True, "", None
    try:
        return None, None, lancer(shards)
    finally:
        rendre(resa)


def _demander_reservation_hub(besoin: float, mini: float) -> dict:
    """La reservation s'execute DANS LE HUB. Hub injoignable ou refus : aucun levier, mais la RAM libre se mesure
    quand meme (et c'est DIT) ; illisible -> pas ok."""
    try:
        _injecter_jeton_sujet_ci(ttl=300.0)
        from nokido_agent.app.forge_resource_manager import demander_reservation_ci  # noqa: PLC0415

        res = demander_reservation_ci("reserver", besoin_go=besoin, besoin_min_go=mini)
    except Exception as e:  # noqa: BLE001
        res = {"error": type(e).__name__}
    if "libre_go" in res:
        return res
    print("  [ram] REGULATION INDISPONIBLE (%s) : mesure seule, aucun levier" % res.get("error"), flush=True)
    try:
        import psutil  # noqa: PLC0415

        libre = psutil.virtual_memory().available / 2 ** 30
    except Exception:  # noqa: BLE001 — muet-ok : dit par le refus qui suit
        return {"ok": False, "libre_go": None, "etat": "REGULATION_INDISPONIBLE"}
    return {"ok": libre >= mini, "libre_go": round(libre, 2), "etat": "REGULATION_INDISPONIBLE"}


def _rendre_ram_suite(res) -> None:
    if not (res or {}).get("tient"):
        return
    try:
        _injecter_jeton_sujet_ci(ttl=300.0)
        from nokido_agent.app.forge_resource_manager import demander_reservation_ci  # noqa: PLC0415

        rendu = demander_reservation_ci("rendre")
        print("  [ram] rendu : %s ; non rendu : %s" % (rendu.get("reveilles"), rendu.get("echecs")
                                                       or rendu.get("error") or "rien"), flush=True)
    except Exception as e:  # noqa: BLE001 — rendre ne decide pas du verdict, mais un echec se DIT
        print("  ⚠ [ram] reservation NON RENDUE (%s) : expirera a son TTL" % type(e).__name__, flush=True)


def _libre_suffit_un_shard() -> bool:
    """Budget d'une reprise : un shard + marge LIBRES maintenant ; RAM illisible -> False."""
    try:
        import psutil  # noqa: PLC0415

        return psutil.virtual_memory().available / 2 ** 30 >= _SHARD_BUDGET_GO + _SHARD_MARGE_GO
    except Exception:  # noqa: BLE001 — muet-ok : l'appelant dit « non relance »
        return False


def _bloc_tue(rc, bilan) -> bool:
    """CI-RAM-REPRISE-003 : le processus du bloc a-t-il ete TUE (OOM, os._exit) ? Un rouge ordinaire laisse un
    JUnit ; rc 2/4/5 = interruption, erreur d'usage, rien collecte."""
    return rc in (137, -9) or (bilan is None and rc not in (None, 0, 2, 4, 5))

# DEUX AXES ORTHOGONAUX, et les confondre est le piege (2026-09-07).
#   etat de lecture : "LU" · "ABSENT" · "ILLISIBLE"
#   fraicheur       : "FRESH" · "STALE" · "INCONNUE"
#   perimetre       : "FULL" · "PARTIAL" · "UNKNOWN"
# `FRESH + PARTIAL` est un etat LEGITIME : un run `--fast` peut etre tout recent et
# ne couvrir qu'une fraction des gardes. **FRESH n'est pas COMPLETE.** Sans le
# perimetre, un registre partiel se relit comme l'etat complet du systeme, et les
# gardes qu'il ne couvre PAS passent pour « jamais mesures ».
_VITALITE_ETAT = "ABSENT"
_VITALITE_SOURCE = None
_VITALITE_FRAICHEUR = "INCONNUE"
_VITALITE_PERIMETRE = "UNKNOWN"

# TTL PROPRE a la vitalite. Ce n'est pas celui des capacites (72 h) : un domaine peut
# rester legitimement sans nouveau verdict plusieurs jours si la CI n'a pas tourne,
# sans que le registre soit pour autant douteux. Herite d'un autre domaine, ce seuil
# aurait crie a chaque week-end.
_VITALITE_TTL_J = 3


def _rel(p: Path) -> str:
    """Chemin DIT relatif au depot s'il y vit, absolu sinon -- ne leve JAMAIS.

    Mesure 2026-09-07 (run GitHub 34138167173, sha 22f7b1ef3, puis 34129668534) :
    `src.relative_to(ROOT)` levait ValueError sur le runner, dont le basetemp de
    pytest vit HORS du depot (_work/_temp), alors que le basetemp local vit DANS
    sandbox/ -- 3 CI locales vertes, 2 pushes rouges. Un chemin d'AFFICHAGE n'a
    pas le droit de faire tomber un gate ; NR test_vitalite_inscription_nr
    (fixtures au layout du runner).
    """
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def _charger_vitalite() -> dict:
    """Le registre le plus RECENT entre l'arbre versionne et le depot en attente.

    ⚠️ CE QUI A ETE PAYE (2026-09-07). L'ancienne version rendait `{}` sur OSError
    comme sur JSONDecodeError : un registre ILLISIBLE devenait indistinguable de
    « aucun garde n'a jamais rendu de verdict ». Or ce registre sert a detecter
    l'ANERGIE — un registre qu'on ne sait pas lire aurait donc declare TOUS les
    gardes morts d'un coup, a 14 jours, et rendu la CI rouge sur rien.
    `_ecrire_vitalite` l'annoncait deja dans son commentaire ; la lecture ne s'en
    protegeait pas.

    Le depot en attente peut etre PLUS FRAIS que l'arbre : les runs sous compte
    sandbox n'ecrivent que la. On prend le plus recent des deux, et on le DIT.
    """
    global _VITALITE_ETAT, _VITALITE_SOURCE, _VITALITE_FRAICHEUR, _VITALITE_PERIMETRE
    cands = [p for p in (VITALITE, VITALITE_ATTENTE) if p.exists()]
    if not cands:
        _VITALITE_ETAT, _VITALITE_SOURCE = "ABSENT", None
        _VITALITE_FRAICHEUR, _VITALITE_PERIMETRE = "INCONNUE", "UNKNOWN"
        return {}
    src = max(cands, key=lambda p: p.stat().st_mtime)
    try:
        with open(src, encoding="utf-8") as fh:
            brut = json.load(fh)
        gardes = brut.get("gardes", {})
    except (OSError, json.JSONDecodeError) as exc:
        _VITALITE_ETAT, _VITALITE_SOURCE = "ILLISIBLE", "%s (%s)" % (
            src.name, type(exc).__name__)
        _VITALITE_FRAICHEUR, _VITALITE_PERIMETRE = "INCONNUE", "UNKNOWN"
        return {}
    _VITALITE_ETAT, _VITALITE_SOURCE = "LU", _rel(src)
    # Un registre ANCIEN n'est pas un capteur vivant : sans cette distinction, un
    # fichier fige se relit comme « ces gardes ont ete vus a cette date ».
    _obs = brut.get("observe_le")
    if _obs:
        try:
            _age = (date.today() - date.fromisoformat(str(_obs)[:10])).days
            _VITALITE_FRAICHEUR = "FRESH" if _age <= _VITALITE_TTL_J else "STALE"
        except ValueError:
            _VITALITE_FRAICHEUR = "INCONNUE"   # date illisible : on ne devine pas
    else:
        _VITALITE_FRAICHEUR = "INCONNUE"       # champ absent (registre d'avant)
    _p = brut.get("perimetre")
    _VITALITE_PERIMETRE = _p if _p in ("FULL", "PARTIAL") else "UNKNOWN"
    return gardes


def _maj_vitalite(results: list[tuple[str, bool]], registre: dict, jour: str) -> dict:
    """Horodate au JOUR (pas a la seconde) : sinon le registre diffe a chaque run."""
    inconclus = {_cle_garde(n) for n, _b, _s in _INCONCLUS}
    for name, ok in results:
        cle = _cle_garde(name)
        fiche = registre.setdefault(cle, {})
        if cle in inconclus:
            if fiche.get("dernier_unknown") != jour:
                fiche["unknown_consecutifs"] = int(fiche.get("unknown_consecutifs", 0)) + 1
            fiche["dernier_unknown"] = jour
        else:
            fiche["dernier_reel"] = jour
            fiche["etat"] = "PASS" if ok else "FAIL"
            fiche["unknown_consecutifs"] = 0
    return registre


def _anergiques(registre: dict, jour: str) -> list[tuple[str, int, bool]]:
    """(cle, jours depuis le dernier verdict reel, domaine critique). -1 = jamais."""
    out: list[tuple[str, int, bool]] = []
    for cle, fiche in sorted(registre.items()):
        reel = fiche.get("dernier_reel")
        if not reel:
            out.append((cle, -1, _critique(cle)))
            continue
        try:
            ecart = (date.fromisoformat(jour) - date.fromisoformat(reel)).days
        except (TypeError, ValueError):  # muet-ok : date illisible = non datable
            # Donc non jugeable sur l'anergie : la compter en retard accuserait
            # a tort. INCONNU n'est pas NON.
            continue
        if ecart > _ANERGIE_JOURS:
            out.append((cle, ecart, _critique(cle)))
    return out


def _enveloppe_vitalite(registre: dict, partiel: bool) -> dict:
    """Le registre PORTE son propre contexte : sans lui, un consommateur ne peut ni
    juger sa fraicheur ni savoir ce qu'il couvre."""
    return {"genere_par": "tools/ci_local.py",
            "seuil_anergie_jours": _ANERGIE_JOURS,
            "observe_le": date.today().isoformat(),
            # Perimetre du FICHIER, pas du dernier run : apres fusion d'un depot
            # PARTIAL dans une cible FULL, le fichier reste aussi complet qu'avant.
            "perimetre": "PARTIAL" if partiel else "FULL",
            "gardes": registre}


def _ecrire_vitalite(registre: dict, partiel: bool = False) -> None:
    # Sur le runner, ecrire salirait l'arbre — et le cliquet de mutation exige un
    # arbre propre pour se prononcer. La fraicheur vient donc des runs locaux.
    if os.environ.get("CI"):
        return
    try:
        VITALITE.parent.mkdir(parents=True, exist_ok=True)
        with open(VITALITE, "w", encoding="utf-8") as fh:
            json.dump(_enveloppe_vitalite(registre, partiel),
                      fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
    except OSError as exc:
        # Nommer le REMEDE, pas seulement le symptome. Mesure 2026-09-04 : le
        # registre n'etait plus ecrit depuis la veille parce que `run_job`
        # s'execute sous LaForgeSbxOffline, qui n'a que (R) sur tests/nr —
        # LaForgeTrusted y a (M) (`forge_compte_capabilites` : ecrire_tests_nr
        # = oui). Un avertissement qui ne dit pas quoi faire se relit comme du
        # bruit, et ce registre-ci detecte l'ANERGIE des gardes : gele, il finit
        # par les declarer tous morts a 14 jours, d'un coup et a tort.
        # DEPOT DE REPLI plutot qu'un avertissement seul : un registre qui n'avance
        # jamais n'est pas un cliquet. `run_job` tourne sous un compte sandbox qui
        # n'a que (R) sur tests/nr ; on ecrit donc ou l'on peut, et l'inscription
        # dans l'arbre versionne devient un geste gouverne — exactement le patron
        # deja employe pour la capture de generation.
        try:
            VITALITE_ATTENTE.parent.mkdir(parents=True, exist_ok=True)
            with open(VITALITE_ATTENTE, "w", encoding="utf-8") as fh:
                json.dump(_enveloppe_vitalite(registre, partiel),
                          fh, ensure_ascii=False, indent=2, sort_keys=True)
                fh.write("\n")
            print(f"  ⚠ registre de vitalite non ecrit dans l'arbre ({exc})")
            print("     mesure DEPOSEE : %s" % _rel(VITALITE_ATTENTE))
            print("     inscription : `run action=trusted_script "
                  "path=tools/forge_vitalite_inscrire.py` (LaForgeTrusted ecrit "
                  "tests/nr ; les comptes sandbox ne le peuvent pas)")
        except OSError as exc2:
            print(f"  ⚠ registre de vitalite NI ecrit NI depose ({exc} / {exc2}) : "
                  "le cliquet n'avance pas, l'anergie sera sous-estimee")


def _critique(name: str) -> bool:
    n = name.lower()
    return any(d in n for d in _DOMAINES_CRITIQUES)


# ── SELECTEUR EXCLUSIF `--only` (2026-09-09) ───────────────────────────────────
# POURQUOI. Le workflow lance `ci_local.py --ui-gate` dans le job `ui-acceptance`.
# Or ce drapeau est ADDITIF -- son aide le dit : « + contrat d'acceptation UI ». Le
# job rejouait donc TOUTE la CI avant d'entamer la campagne, alors qu'il declare
# `needs: gates`, c'est-a-dire qu'il depend du job qui vient de faire ce travail.
# Mesure du run 34351716951 : gates 857 s (vert), ui-acceptance 929 s -> TUE a 15m00.
# Sept `cancelled` consecutifs viennent de la. Le timeout avait deja ete releve de 10
# a 15 min le 2026-08-30 pour ce meme symptome : on ne rallonge pas le tuyau avant
# d'avoir retire la boucle.
#
# Le selecteur se branche dans `_run`, PASSAGE UNIQUE des 21 gates : un seul site
# plutot que vingt et un, et aucun gate ne peut lui echapper par oubli.
_ONLY: list | None = None
_NON_DEMANDE = "\x00non-demande"   # sentinelle filtree avant le resume


def _poser_only(valeurs) -> None:
    """Arme (ou desarme avec None) la selection exclusive. Reversible."""
    global _ONLY
    _ONLY = [str(v).strip().lower() for v in (valeurs or []) if str(v).strip()] or None


def _demande(nom: str) -> bool:
    """Ce gate est-il demande ?

    Sans `--only`, TOUT est demande : le comportement par defaut ne bouge pas d'un
    iota. Avec `--only`, seul ce qui matche passe -- y compris un nom qui ne matche
    RIEN, auquel cas plus aucun gate ne tourne. C'est voulu : un filtre qui retombe
    sur « tout autoriser » quand il ne reconnait rien transformerait une faute de
    frappe en run complet, c'est-a-dire exactement le defaut qu'on corrige.
    """
    if not _ONLY:
        return True
    n = (nom or "").lower()
    return any(o in n for o in _ONLY)


def resume_ruff(sortie: str) -> str | None:
    """Resume LISIBLE d'une sortie ruff (19/10, item roadmap_p1_ci_github_apres_0212) : codes comptes et fichiers
    touches, formats complet (`--> f:l:c`) et concis (`f:l:c: CODE`). Rien a resumer -> None, jamais un faux « 0 »."""
    import re as _re
    from collections import Counter as _Counter
    codes, fichiers = _Counter(), []
    for m in _re.finditer(r"^(?:([\w./\\-]+\.py):\d+:\d+:\s*)?([A-Z]{1,3}\d{3})\b", sortie or "", _re.M):
        codes[m.group(2)] += 1
        if m.group(1) and m.group(1) not in fichiers:
            fichiers.append(m.group(1))
    for m in _re.finditer(r"-->\s*([\w./\\-]+\.py):\d+:\d+", sortie or ""):
        if m.group(1) not in fichiers:
            fichiers.append(m.group(1))
    if not codes:
        return None
    n = sum(codes.values())
    return "ruff : %d violation(s) -- %s ; fichiers : %s" % (
        n, ", ".join("%sx%d" % (c, k) for c, k in codes.most_common()), ", ".join(fichiers[:12]) or "?")


def _importer_soif_juges():
    """Charge `app/forge_soif_juges.py` depuis ROOT en priorite (worktree-safe), avec repli paquet."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from app import forge_soif_juges as _sj  # noqa: PLC0415
        return _sj
    except ImportError:
        from nokido_agent.app import forge_soif_juges as _sj  # noqa: PLC0415
        return _sj


def _rss_cap_mb_shard(rss_cap_mb=None, env=None) -> int:
    """Plafond memoire (Mo) par shard : argument explicite, NOKIDO_CI_SHARD_RSS_CAP_MB, ou ~2662 Mo (2,6 Go)."""
    if rss_cap_mb is not None:
        return int(rss_cap_mb)
    e = os.environ if env is None else env
    raw = e.get("NOKIDO_CI_SHARD_RSS_CAP_MB")
    if raw is not None and str(raw).strip():
        try:
            val = int(raw)
            if val > 0:
                return val
        except ValueError:
            print("  ⚠ [shard-job] NOKIDO_CI_SHARD_RSS_CAP_MB=%r invalide -> defaut %.0f Mo"
                  % (raw, _SHARD_BUDGET_GO * 1024), flush=True)
    return int(round(_SHARD_BUDGET_GO * 1024))


def armer_job_shard(pid: int, rss_cap_mb: int | None, env=None, attacher=None) -> dict:
    """Attache un shard (pid) a un Job Object Win32 avec JOB_OBJECT_LIMIT_JOB_MEMORY (EXG-13).

    `LAFORGE_CI_JOB_OBJECT=0` -> etat explicitement NON_PLAFONNE (dit, jamais un faux arme).
    Echec d'armement -> dit, jamais silencieux.
    """
    e = os.environ if env is None else env
    if str(e.get("LAFORGE_CI_JOB_OBJECT", "1")).strip() == "0":
        print("  [shard-job] pid=%s non plafonne (LAFORGE_CI_JOB_OBJECT=0)" % pid, flush=True)
        return {
            "arme": False,
            "plafonne": False,
            "etat_plafond": "NON_PLAFONNE",
            "rss_cap_mb": None,
            "handle": None,
            "motif": "desarme (LAFORGE_CI_JOB_OBJECT=0)",
        }
    if rss_cap_mb is None or int(rss_cap_mb) <= 0:
        print("  [shard-job] pid=%s non plafonne (rss_cap_mb absent ou <= 0)" % pid, flush=True)
        return {
            "arme": False,
            "plafonne": False,
            "etat_plafond": "NON_PLAFONNE",
            "rss_cap_mb": None,
            "handle": None,
            "motif": "rss_cap_mb absent",
        }
    cap_mb = int(rss_cap_mb)
    if attacher is None and os.name != "nt":
        print("  [shard-job] pid=%s non plafonne (OS non Windows : %s)" % (pid, os.name), flush=True)
        return {
            "arme": False,
            "plafonne": False,
            "etat_plafond": "NON_PLAFONNE",
            "rss_cap_mb": cap_mb,
            "handle": None,
            "motif": "OS non Windows (%s)" % os.name,
        }
    try:
        fn = attacher or _importer_soif_juges()._attacher_job_win32_ctypes
        handle = fn(int(pid), None, job_mem_bytes=cap_mb * 1024 * 1024)
    except Exception as ex:  # noqa: BLE001 -- dit, jamais un faux arme
        motif = "echec armement Job Object (%s)" % type(ex).__name__
        print("  ⚠ [shard-job] pid=%s NON PLAFONNE -- %s" % (pid, motif), flush=True)
        return {
            "arme": False,
            "plafonne": False,
            "etat_plafond": "NON_PLAFONNE",
            "rss_cap_mb": cap_mb,
            "handle": None,
            "motif": motif,
        }
    if not handle:
        motif = "echec armement Job Object (CreateJobObject/Assign refuse)"
        print("  ⚠ [shard-job] pid=%s NON PLAFONNE -- %s" % (pid, motif), flush=True)
        return {
            "arme": False,
            "plafonne": False,
            "etat_plafond": "NON_PLAFONNE",
            "rss_cap_mb": cap_mb,
            "handle": None,
            "motif": motif,
        }
    print("  [shard-job] pid=%s PLAFONNE %d Mo (JOB_OBJECT_LIMIT_JOB_MEMORY)" % (pid, cap_mb), flush=True)
    return {
        "arme": True,
        "plafonne": True,
        "etat_plafond": "PLAFONNE",
        "rss_cap_mb": cap_mb,
        "handle": handle,
        "motif": "",
    }


def _env_natif_borne(e: dict) -> dict:
    """Borne le parallelisme NATIF (OpenMP) des sous-processus de la CI. Repro CI 13/12 (job_fc32200be006) : blocs
    6 et 14 de la suite pure en SHARD_OOM_CAP_EXCEEDED (plafond 2 662 Mo). Mesure job_938c3a6337a3 : `import faiss`
    = 2 424 Mo par defaut (OpenMP reserve pour 16 threads des l'import), 18 Mo avec OMP_NUM_THREADS=1, index compris.
    Une valeur posee (non vide) reste prioritaire. NR : tests/nr/test_ci_shard_openmp_borne_nr.py."""
    if not str(e.get("OMP_NUM_THREADS") or "").strip():
        e["OMP_NUM_THREADS"] = "1"
    return e


def _run(name: str, cmd: list[str], blocking: bool, env: dict | None = None,
         rc_non_mesure: tuple = (), motifs_non_mesure: tuple = (),
         timeout_s: float | None = None, veilleur: tuple | None = None,
         veille_periode_s: float = 30.0, cwd: str | None = None,
         rss_cap_mb: int | None = None, job_attacher=None,
         job_fermer=None, verifier_oom_job=None) -> tuple[str, bool]:
    """`rc_non_mesure` : codes par lesquels CE gate dit « je n'ai pas pu lire ».

    `motifs_non_mesure` : marqueurs de SORTIE disant la meme chose, pour les outils
    dont le code de retour ne distingue pas « j'ai trouve un probleme » de « je n'ai
    pas pu regarder`. MESURE 2026-09-07 : `pip-audit` rend 1 dans les DEUX cas -- une
    CVE trouvee et pypi injoignable (`WinError 10013`, le compte de la CI n'a pas
    d'egress). Le gate etant `warn`, son rc non nul se lisait ✅ au resume : un
    domaine declare CRITIQUE affichait vert en n'ayant audite AUCUN paquet, en 1,3 s.
    Meme signature que la panne du 2026-09-06 (cache absent, 1,4 s), autre cause.
    Le rc ne pouvant pas discriminer, le signal est dans la SORTIE.

    MESURE 2026-08-19 : `forge_archi_lint` declare la convention dans son propre
    code -- `return 3` sur quatre chemins d'abandon, dont un commente « un gate
    qui ne lit rien ne vaut pas un vert ». Mais l'appelant ne connaissait que
    `_RC_OUTIL_ABSENT` : rc=3 retombait donc en « warn », et le resume affichait
    ✅ alors que semgrep n'avait pas demarre et que ZERO fichier avait ete lu.
    L'auteur du gate avait code l'intention ; l'appelant ne l'avait jamais lue.
    """
    if not _demande(name):
        # Non demande : on n'execute RIEN et on ne pollue pas le resume. La
        # sentinelle est filtree en tete de `_summary`.
        return (_NON_DEMANDE, True)
    print(f"\n\033[1;36m── {name} ──\033[0m  {'(bloquant)' if blocking else '(warn)'}", flush=True)
    # PROGRESSION LISIBLE DE L'EXTERIEUR. `read_job()` joint une cle `progress`
    # et `forge_vitals_tools` appelle `all_active()` : deux consommateurs qui
    # n'avaient AUCUN emetteur (le module lui-meme n'existait pas). Un run de CI
    # se suivait donc en pollant `log_tail`, a l'aveugle, alors que le contrat de
    # sortie prevoyait la barre. Emettre ici couvre TOUTES les etapes d'un coup :
    # `_run` est leur point de passage unique.
    _run.__dict__["n"] = _run.__dict__.get("n", 0) + 1
    try:
        from nokido_agent.tools.forge_job_progress import emit as _jp_emit  # noqa: PLC0415

        _jp_emit(name, index=_run.__dict__["n"], message="en cours")
    except Exception:  # noqa: BLE001 — muet-ok : l'observabilite ne casse pas le gate
        pass  # muet-ok : hors job (LAFORGE_JOB_ID absent) ou module indisponible
    e = dict(os.environ)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e["PYTHONIOENCODING"] = "utf-8"  # sous-processus (bandit/pytest) -> pas de crash cp1252
    # GIT SOUS UN COMPTE DE SERVICE. Mesure 2026-09-03 : le compte du hub a
    # USERPROFILE=C:\Users\Default, et git meurt en « unable to read config file
    # 'C:/Users/Default/.gitconfig' » — pour git c'est FATAL, donc `git init` rend 1
    # et SEPT tests NR tombaient (5x lats, 2x archeologie) sans qu'aucun defaut de
    # code n'existe. On ne cree rien dans le profil Default, partage par tous les
    # comptes de service : GIT_CONFIG_GLOBAL est la variable prevue pour ca, pointee
    # sur un fichier vide dans les artefacts du compte courant.
    if not e.get("GIT_CONFIG_GLOBAL"):
        _compte = "".join(c for c in (os.environ.get("USERNAME") or "anon")
                          if c.isalnum() or c == "_") or "anon"
        _gc = _racine_artefacts(_compte) / "gitconfig"
        try:
            _gc.parent.mkdir(parents=True, exist_ok=True)
            # Pas un fichier VIDE : il manquait `safe.directory`. Mesure 2026-09-03 :
            # un fichier vide reglait bien le « unable to read config file », mais le
            # depot appartient a l'owner et un compte de service se voit alors refuser
            # « detected dubious ownership » — 4 tests tombaient sur ce seul motif.
            # Les deux defauts venaient du meme fichier absent ; n'en corriger qu'un
            # laissait croire le probleme traite.
            _voulu = "[safe]\n\tdirectory = *\n"
            try:
                _actuel = _gc.read_text(encoding="utf-8") if _gc.exists() else ""
            except OSError:
                _actuel = ""      # illisible : on reecrit plutot que de supposer
            if _actuel != _voulu:
                _gc.write_text(_voulu, encoding="utf-8")
            e["GIT_CONFIG_GLOBAL"] = str(_gc)
        except OSError as _eg:
            print("  ⚠ GIT_CONFIG_GLOBAL non pose (%s) : les gates qui appellent git "
                  "peuvent echouer sous ce compte, sans defaut de code."
                  % type(_eg).__name__, flush=True)
    _env_natif_borne(e)
    if env:
        e.update(env)
    # TEE, et non plus un stdout herite. MESURE 2026-08-26 : le gate « pytest (suite
    # pure) » a echoue en CI en n'affichant QUE « → FAIL (rc=1) » -- ni le test fautif,
    # ni l'assertion, ni meme le compte de tests. Deux causes cumulees : le parent
    # bufferise ses `print` quand la sortie n'est pas un terminal (donc l'en-tete du
    # gate arrivait APRES la sortie du sous-processus, ailleurs dans le journal), et
    # rien ne rappelait cette sortie au moment du verdict. Un gate bloquant qui refuse
    # sans dire pourquoi oblige a deviner : c'est le defaut que ce depot combat
    # partout ailleurs, ici dans l'instrument qui juge tous les autres.
    # On relaie ligne par ligne (l'ordre redevient vrai, le direct est conserve) et on
    # garde la fin pour la redire au verdict.
    # CHRONO PAR GATE. Ajoute le 2026-09-04 : apres le passage de la suite pure en
    # parallele (300 s -> 100 s), pytest n'est PLUS le goulot -- mais personne ne
    # savait lequel l'etait devenu. Optimiser d'apres la reputation des outils
    # (« la mutation est lente », « semgrep est lourd ») serait exactement le defaut
    # que ce depot combat : agir sur une impression au lieu d'une mesure. `_run` est
    # le point de passage UNIQUE de tous les gates, donc le chrono s'y pose une fois
    # et les couvre tous.
    # BORNE DE DUREE PAR GATE. MESURE 2026-09-08 : les cinq derniers runs GitHub sont
    # `cancelled` -- pas `failure` -- et le job `gates` s'arrete a 20 min PILE, soit le
    # `timeout-minutes: 20` du workflow. Sans borne INTERNE, c'est une borne EXTERNE
    # qui coupe -- et une borne externe n'explique rien, elle annule. Ici la borne
    # NOMME ce qui s'est passe, et le depassement vaut NON MESURE, jamais ECHEC : un
    # gate coupe n'a pas trouve de probleme, il n'a pas fini de regarder.
    #
    # ⚠ CORRECTION DU 2026-09-09, et elle porte sur MA PROPRE MESURE. J'ai d'abord
    # attribue les 18 minutes a `pip-audit`. C'ETAIT FAUX : la ligne de verdict
    # `→ OK (rc=0, 1120.5 s)` est celle de `pytest (suite pure)`, et `pip-audit` finit
    # en UNKNOWN presque aussitot. Mon extraction par regex a lu des EN-TETES DE
    # FIXTURE comme des en-tetes de gate -- les blocs `── pip-audit ──` apparaissent
    # DANS la sortie de pytest, parce qu'un NR teste la classification de ce gate, et
    # le motif a rattache le verdict de pytest a l'en-tete le plus proche. Meme defaut
    # que « un instrument ne lit jamais son propre vocabulaire », applique cette fois
    # au JOURNAL. Consequence : cette borne est une vraie dette comblee, mais elle ne
    # corrige PAS le depassement du budget GitHub. Le budget est mange par la suite
    # pure (18,7 min), et c'est la qu'il faut agir -- pas ici.
    signaler_progression()
    _t0 = time.time()
    queue: list[str] = []
    _borne_atteinte = {"v": False}
    _minuteur = None
    # VEILLEUR DE SUITE FIGEE (10/11). Mesure : gw2 tue par pytest-timeout (os._exit), le controleur
    # xdist attend ses tests perdus A VIE (« 99 % ») ; aucune borne ne mord, le pre-vol est tue a la
    # main sans verdict. `veilleur=(immobile_s, diagnostic)` : sortie immobile depuis immobile_s ET
    # diagnostic() nomme un worker mort -> processus tue, verdict FAIL (echec MESURE, pas UNKNOWN).
    # diagnostic() qui rend None ou leve -> on continue d'attendre.
    _fige: dict = {"diag": None, "immobile": 0.0}
    _derniere = {"t": time.time()}
    _stop_veille = None
    _job_shard = None
    _oom_cap = False
    rc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(ROOT if cwd is None else cwd), env=e, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace",
                                bufsize=1)
        if rss_cap_mb is not None:
            _job_shard = armer_job_shard(proc.pid, rss_cap_mb, env=e, attacher=job_attacher)
        if timeout_s:
            import threading  # noqa: PLC0415

            def _couper() -> None:
                _borne_atteinte["v"] = True
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001 — muet-ok : le processus est deja mort
                    pass  # muet-ok
            _minuteur = threading.Timer(float(timeout_s), _couper)
            _minuteur.daemon = True
            _minuteur.start()
        if veilleur:
            import threading  # noqa: PLC0415

            _stop_veille = threading.Event()
            _immobile_s, _diagnostic = float(veilleur[0]), veilleur[1]
            _periode_veille = min(float(veille_periode_s), max(0.2, _immobile_s / 3.0))

            def _veiller() -> None:
                while not _stop_veille.wait(_periode_veille):
                    _calme = time.time() - _derniere["t"]
                    if _calme < _immobile_s:
                        continue
                    try:
                        try:
                            _d = _diagnostic(proc)
                        except TypeError:
                            _d = _diagnostic()
                    except Exception:  # noqa: BLE001 — muet-ok : diagnostic illisible = on attend
                        _d = None
                    if not _d:
                        _plafond = _plafond_silence_s()
                        if _plafond and _calme >= _plafond:
                            _d = ("%s : %.0f s sans sortie et sans worker mort nomme -- controleur fige "
                                  "(derniere sortie : %s)" % (_CAUSE_SILENCE, _calme,
                                                              (queue[-1] if queue else "aucune")[:160]))
                    if _d:
                        _fige["diag"], _fige["immobile"] = str(_d), _calme
                        _tuer_arbre_processus(proc)
                        return
            threading.Thread(target=_veiller, daemon=True, name="veilleur-suite").start()
        _dernier_sign_prog = _derniere["t"]
        for ligne in proc.stdout or ():
            _maint = time.time()
            _derniere["t"] = _maint
            if _maint - _dernier_sign_prog >= 1.0:
                signaler_progression()
                _dernier_sign_prog = _maint
            print(ligne.rstrip("\n"), flush=True)
            queue.append(ligne.rstrip("\n"))
            if len(queue) > 80:
                del queue[0]
        rc = proc.wait()
        signaler_progression()
    except (FileNotFoundError, OSError) as ex:
        # WinError 206 (ligne de commande > 32 767 car.) est levee en FileNotFoundError : ce n'est PAS un
        # outil introuvable. MESURE 2026-09-26 : la suite pure n'a pas tourne et le gate accusait l'outil.
        if getattr(ex, "winerror", None) == 206:
            print("  → UNKNOWN (ligne de commande trop longue : WinError 206, %d car. > 32 767)"
                  % len(subprocess.list2cmdline([str(c) for c in cmd])), flush=True)
        else:
            print(f"  → UNKNOWN (outil introuvable : {type(ex).__name__})", flush=True)
        rc = None
    finally:
        if _minuteur is not None:
            _minuteur.cancel()
        if _stop_veille is not None:
            _stop_veille.set()
        if _job_shard and _job_shard.get("plafonne") and _job_shard.get("handle") is not None:
            _h_job = _job_shard["handle"]
            try:
                if verifier_oom_job is not None:
                    _oom_cap = bool(verifier_oom_job(_job_shard, rc, queue))
                else:
                    _dep = False
                    if os.name == "nt" and job_attacher is None:
                        _dep = _importer_soif_juges()._job_memoire_depassee_win32_ctypes(_h_job)
                    _oom_cap = bool(_dep or rc in (-1073741801, 3221225495))
            except Exception as _e_oom:  # noqa: BLE001
                # Detection ILLISIBLE : la decision reste « pas de plafond memoire » (inchange), mais elle est DITE --
                # une detection en panne n'est pas une absence de depassement (UNKNOWN != NO).
                _oom_cap = False
                print("[shard %s] detection du plafond memoire ILLISIBLE (%s) : non classe OOM"
                      % (name, type(_e_oom).__name__), file=sys.stderr, flush=True)
            try:
                if job_fermer is not None:
                    job_fermer(_h_job, terminer=True)
                elif os.name == "nt" and job_attacher is None:
                    _importer_soif_juges()._fermer_job_win32_ctypes(_h_job, terminer=True)
            except Exception as _e_job:  # noqa: BLE001
                # Fermeture du job objet en echec : des processus du shard peuvent survivre. DIT, jamais avale.
                print("[shard %s] fermeture du job objet en echec (%s) : processus du shard possiblement vivants"
                      % (name, type(_e_job).__name__), file=sys.stderr, flush=True)
    _dt = time.time() - _t0
    _CHRONO.append((name, _dt))
    if _oom_cap:
        _depot = {
            "rc": rc,
            "sortie": "\n".join(queue),
            "motif_non_mesure": None,
            "delai_depasse": False,
            "oom_cap_exceeded": True,
            "statut_oom": "SHARD_OOM_CAP_EXCEEDED",
            "job_etat": _job_shard,
        }
        _run.__dict__["dernier"] = _depot
        _run.__dict__.setdefault("par_nom", {})[name] = _depot
        print("  ❌ SHARD_OOM_CAP_EXCEEDED : plafond memoire %s Mo depasse (%s, rc=%s, %.1f s) -- "
              "shard et descendance termines" % (_job_shard.get("rss_cap_mb"), name, rc, _dt), flush=True)
        return name, not blocking
    if _fige["diag"]:
        _depot = {"rc": rc, "sortie": "\n".join(queue), "motif_non_mesure": None,
                  "suite_figee": _fige["diag"], "job_etat": _job_shard, "oom_cap_exceeded": False}
        _run.__dict__["dernier"] = _depot
        # 09/12 (shards paralleles) : `dernier` est GLOBAL ; deux blocs simultanes s'ecraseraient. Le meme depot
        # est range par nom, relu sans course par l'appelant qui connait son nom.
        _run.__dict__.setdefault("par_nom", {})[name] = _depot
        if _CAUSE_FIGE_APRES_JUNIT in _fige["diag"]:
            print("  [junit] %s (apres %.1f s d'immobilite, %.1f s)"
                  % (_fige["diag"], _fige["immobile"], _dt), flush=True)
            return name, True
        if _CAUSE_SILENCE in _fige["diag"]:
            print("  ⚠ SUITE FIGEE SANS WORKER MORT : %s" % _fige["diag"], flush=True)
        else:
            print("  ⚠ SUITE FIGEE : worker mort pendant %s -- run arrete apres %.0f s d'immobilite"
                  % (_fige["diag"], _fige["immobile"]), flush=True)
        print(f"  → {'FAIL' if blocking else 'WARN'} (suite figee, {_dt:.1f} s)", flush=True)
        return name, not blocking
    _motif_nm = next((m for m in motifs_non_mesure if m in "\n".join(queue)), None)
    if _borne_atteinte["v"]:
        _motif_nm = ("borne de %g s atteinte -- gate NON MESURE, pas en echec"
                     % float(timeout_s))
    # CE QUE `_run` SAIT ET NE RENDAIT PAS. Le code de retour et la sortie existent
    # ici et disparaissaient au `return`, qui ne rend qu'un booleen. Or c'est
    # exactement ce qu'il faut pour distinguer un bloc TUE d'un bloc en echec.
    # On les depose plutot que d'elargir la signature : `_run` a des dizaines
    # d'appelants, et aucun d'eux n'a besoin de changer.
    _depot = {"rc": rc, "sortie": "\n".join(queue), "motif_non_mesure": _motif_nm,
              "delai_depasse": bool(_borne_atteinte["v"]),
              "job_etat": _job_shard, "oom_cap_exceeded": False}
    _run.__dict__["dernier"] = _depot
    _run.__dict__.setdefault("par_nom", {})[name] = _depot
    if rc is None or rc in _RC_OUTIL_ABSENT or rc in rc_non_mesure or _motif_nm:
        suppleant = _SUPPLEANTS.get(name.split()[0].lower())
        _INCONCLUS.append((name, _critique(name) and not suppleant, suppleant))
        print("  → UNKNOWN — le gate n'a pas pu se prononcer"
              + (f" [{_motif_nm}]" if _motif_nm else "")
              + (f" ; supplee par {suppleant}" if suppleant else ""))
        return name, True   # pas un echec du CODE : une absence de mesure
    ok = rc == 0
    print(f"  → {'OK' if ok else ('FAIL' if blocking else 'WARN')} (rc={rc}, {_dt:.1f} s)",
          flush=True)
    if not ok and blocking and queue:
        # Le rappel : au moment ou on lit « FAIL », on lit AUSSI ce qui a echoue.
        interessantes = [ln for ln in queue
                         if ln.startswith(("FAILED", "ERROR", "E ", "assert"))
                         or " failed" in ln or "short test summary" in ln]
        extrait = interessantes[-15:] or queue[-15:]
        print("  ┌ derniere sortie du gate :", flush=True)
        for ln in extrait:
            print("  │ " + ln[:200], flush=True)
        print("  └", flush=True)
        # TROISIEME ETAT. Un outil peut refuser sans avoir conclu : ce n'est ni un
        # succes ni un echec du CODE, et le confondre avec un echec envoie chercher
        # un bug qui n'existe pas. MESURE 2026-08-26 (runs 32957444508 et
        # 32958735437) : le gate « pytest (suite pure) » a rendu rc=1 alors que le
        # journal montre TOUS les fichiers verts et AUCUNE ligne de verdict --
        # ni `N passed`, ni `FAILED`, ni `short test summary`. Le processus s'est
        # donc arrete APRES les tests sans imprimer sa conclusion, et la suite
        # rejouee a l'identique en local rend rc=0. On le NOMME au lieu de le lire
        # comme une regression du depot.
        if any(m in " ".join(queue) for m in ("passed", "failed", "error", "no tests ran")):
            pass  # l'outil a conclu : le verdict ci-dessus est le sien
        else:
            print("  ⚠ CE GATE N'A PAS CONCLU : rc non nul mais aucune ligne de "
                  "verdict dans sa sortie (arret du processus apres le travail, pas "
                  "un echec mesure). Causes connues sous Windows : flux ferme au "
                  "shutdown (« lost sys.stderr »), thread non-daemon qui survit, "
                  "process tue par une borne externe. A instruire comme tel.",
                  flush=True)
    return name, (ok or not blocking)


# ---------------------------------------------------------------------------
# LA PREUVE EST PAR BLOC, PAS PAR PROCESSUS
#
# Un seul processus pytest pour 9561 tests, donc un seul rapport JUnit, ecrit A
# LA FIN de la session : si le processus est TUE avant, la preuve des 9560 tests
# sains disparait avec le fautif. Mesure du 2026-09-13 (run GitHub 34784517659,
# sha b3ed1cc50) -- `pytest-timeout` a coupe pendant un seul fichier, et le gate
# n'a pas pu dire mieux que « rapport illisible ».
#
# On DECLARE donc les fichiers qui doivent tourner dans leur propre processus,
# avec leur propre rapport. Chacun porte son MOTIF : une isolation sans motif se
# relit comme une exemption, et se supprime au premier menage.
# ---------------------------------------------------------------------------

# L'INVARIANT des timeouts mesures, et non la victime du jour. Le 2026-09-18 la
# suite a ete coupee 3 fois sur 4 avec une victime DIFFERENTE a chaque run : la
# victime n'est donc pas la cause. Ce que les piles avaient en commun, c'est la
# creation d'une BOUCLE D'EVENEMENTS. Le 2026-09-19, la CI de reference l'a
# reconfirme : `test_hub_auth.py` coupe a 721 s, pile
# `run_blocking_portal -> run_eventloop`, JUnit emporte, SUITE_INCOMPLETE, et
# donc AUCUNE certification possible -- ce qui bloquait la publication du dist.
# On isole les 19 fichiers qui ouvrent un portail anyio (`TestClient`). Cout :
# 19 demarrages pytest supplementaires (~1 min) ; en face, la preuve des ~590
# autres fichiers cesse de dependre d'eux.
_MOTIF_PORTAIL = (
    "Cree une BOUCLE D'EVENEMENTS : `TestClient` ouvre un portail anyio "
    "(`start_blocking_portal` -> `run_eventloop`) dans un thread pendant que le "
    "MainThread attend sur `future.result()`. Invariant des timeouts mesures les "
    "2026-09-18 et 2026-09-19. Isole, un blocage ne coute plus que la preuve de "
    "son propre bloc."
)

# Blocs isoles ROUGES, hors PURE_TESTS le temps de leur reparation : NOMMES avec la raison MESUREE, jamais tus
# (NR test_blocs_isoles_dans_la_suite_pure_nr). Mesure 2026-10-18 (job_c7171b3e5c60), chacun joue SEUL : ces
# echecs ne dependent pas de l'ordre -- l'hypothese « purgeur web_hub » du 15/10 est refutee. Retirer une ligne
# des que le fichier est vert ET verse dans PURE_TESTS.
ISOLES_EN_REPARATION = {
    # test_hub_l : repare par l'Option L reimplementee (9679f9505), vert 14/14 le 18/10 -> verse dans PURE_TESTS.
    # test_hub_n : repare par le coffre de test isole (forge_secrets._coffre_test, decision owner 18/10), 13/13.
}

BLOCS_ISOLES = (
    ("tests/nr/test_epistemic_schema_absent_nr.py", _MOTIF_PORTAIL),
    # Importe `nokido_hub` pour appeler `inbox_stream` et COMPTER les `pop()` :
    # la preuve de « DENY -> NO EFFECT » exige le vrai handler, pas une lecture
    # de source. Cet import a des effets de bord globaux (manager de jetons),
    # d'ou l'isolation -- le meme motif que les `test_hub_*` ci-dessous.
    ("tests/nr/test_inbox_ownership_route_nr.py", _MOTIF_PORTAIL),
    # Meme motif : monte l'app du hub (`_build_app`) pour appeler
    # `/api/recon/run` et COMPTER les publications sur le bus. L'import de
    # `nokido_hub` reinitialise le manager de jetons -- mesure du 2026-09-22,
    # 9 tests de `test_cycle_de_vie_jetons_nr` tombes en suite partagee.
    ("tests/nr/test_recon_run_consomme_le_scope_nr.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_auth.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_config.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_csp.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_jti_persistence.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_jti_revoke.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_l.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_launcher.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_login_ui.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_m.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_n.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_o.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_sse.py", _MOTIF_PORTAIL),
    ("tests/nr/test_hub_web.py", _MOTIF_PORTAIL),
    ("tests/nr/test_rag_search_route_nr.py", _MOTIF_PORTAIL),
    ("tests/nr/test_tuile_orpheline_nr.py", _MOTIF_PORTAIL),
    ("tests/nr/test_ui_pages_rendent_nr.py", _MOTIF_PORTAIL),
    ("tests/test_forge_openai_proxy_firewall.py", _MOTIF_PORTAIL),
    # Crash NATIF (access violation) a l'import pandas -> pyarrow dans le processus de la suite pure (~15 threads
    # vivants), 2e occurrence mesuree le 18/10 (job_80583a2e9290 : bloc coupe a 1229 s, SUITE_INCOMPLETE) ; vert seul
    # (2 passed). Isole pour que l'accident ne coupe plus toute la suite ; la cause reste ouverte (bb discovered_facts
    # pyarrow_crash_2e_occurrence_20261018).
    ("tests/nr/test_router_dt_dimension_modele_nr.py",
     "import pyarrow tardif dans un processus charge = access violation (18/10) ; seul, il passe"),
    # Rejeu 8 (11/12) : une passe imbriquee a rendu un JUnit lisible SANS l'un de ses deux tests ; vert 3/3 seul et non
    # reproduit dans son bloc. Cause d'origine INCONNUE. Il reste dans PURE_TESTS : joue et bloquant, sans voisin.
    ("tests/nr/test_nr_instables_nr.py",
     "lance deux vraies sessions pytest imbriquees ; passe partielle non expliquee au rejeu 8 (11/12)"),
    ("tests/test_rbac_views.py", _MOTIF_PORTAIL),
    ("tests/nr/test_proprietes_generatives_nr.py",
     "Hypothesis reparcourt sys.modules et parse l'AST de chaque module local a "
     "CHAQUE input (_get_local_constants, providers.py), et vide son cache des "
     "que la moisson grandit. Le cout ne depend donc pas du test mais de ce que "
     "le RESTE de la suite a importe : seul il tient en 2,07 s, dans la suite "
     "complete il a depasse --timeout=30 et emporte le rapport de tous les "
     "autres (run 34784517659). Isole, son cout redevient le sien."),
)

# Ce que `pytest-timeout` imprime avant de tuer le processus. C'est la SEULE
# trace qui distingue « on m'a coupe » de « je ne sais pas pourquoi il n'y a
# rien » -- sans elle les deux se confondent en UNKNOWN, ce qui est honnete mais
# moins utile : un TIMEOUT nomme la cause et designe le fichier a isoler.
_MARQUEURS_TIMEOUT = ("+++ Timeout +++", "Timeout ++++")

# L'etat de suite, porte jusqu'au juge comme `_INCONCLUS` l'est deja : le site
# d'appel de `_inscrire_generation` ne passe que (results, partiel), et un
# manifeste qui ignorerait SUITE_PARTIELLE certifierait une execution reduite.
_ETAT_SUITE = None

# Les REGLES qui transforment une execution en verdict. Hacher ces fichiers, c'est
# repondre a « selon quel contrat ce verdict a-t-il ete rendu ? » — question
# distincte de « qu'est-ce qui devait tourner ? » (le plan). Mesure 2026-09-19 :
# une seule entree de PURE_TESTS separe un sha certifie d'un sha publie.
_CONTRAT_CI = ("tools/ci_local.py", "tools/forge_ci_selection.py",
               "tools/forge_ci_proof.py",
               # PROV-REGLE-001 (lot C2) : le juge du lock et celui de la promotion jugent aussi la preuve.
               "tools/forge_ci_lock.py", "tools/dist_promotion.py")


# D — TELEMETRIE DE BLOC. Bornee : une preuve ne grossit pas sans fin.
_TELEMETRIE = []
_TELEMETRIE_MAX = 400


def _telemetrie(etiquette: str) -> dict:
    """Instantane pris aux FRONTIERES de bloc, pour CORRELER — jamais conclure.

    Mesure ouverte au 2026-09-19 : meme sha, meme runtime certifiant, meme
    suite, resultat VARIABLE — 3 timeouts sur 4 runs, victime DIFFERENTE a
    chaque fois. La victime n'est donc pas la cause, et il manque la seule
    chose qui permettrait d'attribuer : l'etat de la machine AUTOUR du bloc
    coupe. On instrumente ; on ne redecoupe rien tant que la correlation n'est
    pas mesuree.

    Ce que cette sonde N'EST PAS : un temoin. C'est un capteur NEUF, donc un
    SUSPECT — ses valeurs se croisent avec le journal de l'organe avant toute
    action, et deux echantillons ne font pas une tendance.

    Trois etats partout : une valeur, ou `ILLISIBLE(<motif>)` — jamais un zero
    qui se lirait comme « rien ». `cpu_percent(interval=None)` rend 0.0 au
    PREMIER appel PAR CONSTRUCTION : le publier ferait lire « charge nulle »
    la ou l'on n'a rien mesure (piege du snapshot a froid, RULES_SHARED).

    N'est JAMAIS une cause : toute defaillance est capturee et nommee, la sonde
    ne rougit aucun run et n'introduit aucune attente bloquante.
    """
    signaler_progression()
    import time as _t
    snap = {"etiquette": etiquette, "ts": _t.strftime("%H:%M:%S"),
            "mono": round(_t.monotonic(), 3)}
    try:
        import psutil as _ps
    except Exception as e:  # noqa: BLE001
        snap["etat"] = "ILLISIBLE(%s)" % type(e).__name__
        _TELEMETRIE.append(snap) if len(_TELEMETRIE) < _TELEMETRIE_MAX else None
        return snap
    snap["etat"] = "LU"

    def _ou_illisible(nom, fn):
        try:
            snap[nom] = fn()
        except Exception as e:  # noqa: BLE001
            snap[nom] = "ILLISIBLE(%s)" % type(e).__name__

    # `_amorce` : le tout premier appel de cpu_percent sert de reference et ne
    # mesure rien. On le DIT au lieu de publier son 0.0.
    if not getattr(_telemetrie, "_amorce", False):
        try:
            _ps.cpu_percent(interval=None)
        except Exception:  # noqa: BLE001, muet-ok : signale par le champ ci-dessous
            pass
        _telemetrie._amorce = True
        snap["cpu_pct"] = "ILLISIBLE(amorce: le 1er appel est une reference)"
    else:
        _ou_illisible("cpu_pct", lambda: round(_ps.cpu_percent(interval=None), 1))
    _ou_illisible("ram_pct", lambda: _ps.virtual_memory().percent)
    _ou_illisible("ram_dispo_mo", lambda: _ps.virtual_memory().available // 1048576)
    _ou_illisible("pids_total", lambda: len(_ps.pids()))
    try:
        _moi = _ps.Process()
        _ou_illisible("moi_threads", _moi.num_threads)
        _ou_illisible("moi_rss_mo", lambda: _moi.memory_info().rss // 1048576)
        # `num_handles` n'existe que sous Windows : son absence est une PROPRIETE
        # de la plateforme, pas une panne — on la nomme au lieu de rendre 0.
        _ou_illisible("moi_handles",
                      _moi.num_handles if hasattr(_moi, "num_handles")
                      else (lambda: "ILLISIBLE(hors Windows)"))
        # Les ENFANTS sont ce qui compte pour un timeout de bloc : ce sont les
        # processus pytest. Leur RSS est lisible ; celui des services ne l'est
        # pas sous ce compte, et c'est dit plus bas plutot que compte a zero.
        def _enfants():
            tot, vus, illis = 0, 0, 0
            for _c in _moi.children(recursive=True):
                try:
                    tot += _c.memory_info().rss
                    vus += 1
                except Exception:  # noqa: BLE001
                    illis += 1
            return {"rss_mo": tot // 1048576, "vus": vus, "illisibles": illis}
        _ou_illisible("enfants", _enfants)
    except Exception as e:  # noqa: BLE001
        snap["moi"] = "ILLISIBLE(%s)" % type(e).__name__
    snap["NON_COUVERT"] = [
        "RSS des SERVICES : la cmdline est illisible sous ce compte (331/339 "
        "vides, mesure 2026-07-30) — on ne sait pas a qui appartient un pid",
        "deux echantillons encadrent un bloc, ils n'en decrivent pas l'interieur",
    ]
    if len(_TELEMETRIE) < _TELEMETRIE_MAX:
        _TELEMETRIE.append(snap)
    elif len(_TELEMETRIE) == _TELEMETRIE_MAX:
        _TELEMETRIE.append({"etiquette": "BORNE ATTEINTE",
                            "note": "%d instantanes gardes, les suivants sont "
                                    "ECARTES — ce n'est pas une absence"
                                    % _TELEMETRIE_MAX})
    return snap


def verdict_bloc(rc, sortie, bilan, delai_depasse=False, oom_cap_depasse=False):
    """PASS | FAIL | ERROR | TIMEOUT | UNKNOWN pour UN bloc pytest.

    CINQ etats, et chacun a coute quelque chose :

      PASS     des tests ont tourne, le rapport est propre
      FAIL     des tests ont echoue -- une MESURE (ou SHARD_OOM_CAP_EXCEEDED)
      ERROR    des cas ont leve hors assertion (collecte, fixture) -- une mesure
               aussi, mais qui ne dit rien du comportement vise
      TIMEOUT  le bloc a ete TUE : on sait POURQUOI la preuve manque
      UNKNOWN  la preuve manque et on ne sait pas pourquoi -- on le DIT

    `TIMEOUT` n'est PAS un `FAIL`. Un bloc coupe n'a pas trouve de probleme, il
    n'a pas fini de regarder ; les confondre envoie chercher un bug qui n'existe
    pas. Symetriquement, un `rc` nul SANS rapport ne vaut pas `PASS` : un code de
    retour ne rachete jamais une absence de mesure (defaut corrige la veille dans
    la chaine de certification, cf. `verdicts_pour_generation`).

    La fonction est PURE : elle ne lit ni disque ni horloge. C'est ce qui la rend
    eprouvable, la ou la chaine d'entrees-sorties qui l'entoure ne l'est pas."""
    if oom_cap_depasse:
        return "FAIL"
    texte = sortie or ""
    if bilan is not None:
        if bilan.get("problemes"):
            # Une erreur prime sur un echec : tant qu'un cas n'a pas pu s'executer,
            # le verdict des autres ne dit pas ce qu'on croit.
            return "ERROR" if bilan.get("errors") else "FAIL"
        if (bilan.get("tests") or 0) > 0:
            return "PASS"
        # Rapport lisible mais VIDE de cas executes (tout ignore) : rien n'a ete
        # prouve. `_lire_junit` retire deja les `skipped` du compte.
        return "UNKNOWN"
    # Signal du LANCEUR (delai mesure par le parent), jamais une sous-chaine de
    # la sortie : un test peut imprimer n'importe quoi.
    if delai_depasse:
        return "TIMEOUT"
    return "UNKNOWN"


def verdict_suite(blocs):
    """Agrege les blocs SANS jamais faire disparaitre un verdict acquis.

    Deux proprietes distinctes, qu'on confondait en un seul booleen :

      `etat`     SUITE_COMPLETE / SUITE_INCOMPLETE -- a-t-on TOUT mesure ?
      `bloquant` doit-on refuser de publier ?

    Un `FAIL` rend la suite bloquante mais COMPLETE : c'est une mesure. Un
    `TIMEOUT` ou un `UNKNOWN` la rend INCOMPLETE -- et une suite incomplete n'est
    jamais verte, sinon on publierait en appelant « absence de probleme » ce qui
    n'est qu'une absence de regard."""
    blocs = dict(blocs or {})
    sans_preuve = [nom for nom, v in blocs.items() if v in ("TIMEOUT", "UNKNOWN")]
    rouges = [nom for nom, v in blocs.items() if v in ("FAIL", "ERROR")]
    return {
        "blocs": blocs,
        "etat": "SUITE_INCOMPLETE" if sans_preuve else "SUITE_COMPLETE",
        "sans_preuve": sans_preuve,
        "rouges": rouges,
        "bloquant": bool(sans_preuve or rouges),
    }


def bilan_preuve(blocs, bilans, absents, sha):
    """Ce que le verdict DOIT dire, chiffre par chiffre.

    « pytest OK » ne dit pas sur quel arbre, ni combien de cas ont tourne, ni
    combien ont ete ignores, ni ce qui n'a pas pu etre mesure. Le 2026-09-13, la
    CI a affiche un gate rouge sur 9561 tests dont 9560 etaient verts : le chiffre
    manquait, donc la conversation a porte sur « le depot est casse » au lieu de
    « un fichier a ete coupe ».

    DEUX PIEGES, tous deux payes ailleurs dans ce fichier :

      1. un bilan ABSENT (`None`) ne vaut pas zero probleme -- il n'entre pas dans
         les sommes, il entre dans `sans_preuve` ;
      2. un sha illisible se DIT `INCONNU` -- un champ vide se relit comme
         « il n'y a pas de sha », ce qui n'est pas la meme chose.

    Fonction PURE : aucun acces disque, aucun appel git. Ce qui la rend eprouvable
    est exactement ce qui manquait a la chaine qu'elle resume."""
    agg = verdict_suite(blocs)
    bilans = dict(bilans or {})
    incoherence = None
    if "suite pure" in bilans and any(str(k).startswith("bloc ") for k in bilans):
        # 09/12 (job_f1105c85553a : 51 681 annonces pour 25 733 executes) : le JUnit FUSIONNE est la somme des
        # blocs ; l'additionner aux blocs compte chaque resultat deux fois. Il est ecarte des sommes, et la preuve
        # devient BLOQUANTE : un bilan incoherent ne certifie rien, meme si ses chiffres sont ensuite justes.
        bilans.pop("suite pure")
        incoherence = "JUnit fusionne « suite pure » present avec des blocs : ecarte des sommes (double compte)"
    lisibles = [b for b in bilans.values() if b]

    def _somme(clef):
        return sum((b.get(clef) or 0) for b in lisibles)

    return {
        "incoherence": incoherence,
        "sha": sha or "INCONNU",
        "executes": _somme("tests"),
        "skipped": _somme("skipped"),
        "echecs": _somme("failures"),
        "erreurs": _somme("errors"),
        "timeouts": [n for n, v in agg["blocs"].items() if v == "TIMEOUT"],
        "sans_preuve": agg["sans_preuve"],
        "declares_absents": list(absents or []),
        "etat": agg["etat"],
        "bloquant": agg["bloquant"] or incoherence is not None,
        "blocs": agg["blocs"],
    }


# ---------------------------------------------------------------------------
# CE QUI N'EST PAS DANS LE COMMIT ET ENTRE POURTANT DANS LE VERDICT
#
# Mesure du 2026-09-14 : deux runs de reference sur le sha 714f2694a ont rendu
# 2 echecs puis 0, sans qu'une ligne de code change. La cause etait `MEMORY.md`,
# qui vit dans le profil du client, n'est dans AUCUN commit, et que l'agent
# reecrit entre deux runs. Il a fallu une heure pour la retrouver, a la main.
#
#     tested_sha = 714f2694a  -> VRAI, mais INSUFFISANT comme identifiant
#     VERDICT = f(commit, runner, env de mesure, artefacts, deps, profil)
#
# On ne CORRIGE pas cette dependance ici -- versionner le profil deplacerait la
# mutabilite au lieu de la caracteriser. On la REND VISIBLE : une empreinte posee
# a cote du sha, pour que deux verdicts du meme commit soient comparables.
# ---------------------------------------------------------------------------

def _empreinte_fichier(chemin):
    """DELEGUE a `forge_cycle_verdict.empreinte` -- ne pas en reecrire une.

    Le depot porte deja plusieurs empreintes (`forge_code_identity.snapshot`,
    `forge_cycle_verdict.empreinte`, `forge_provision_clients`), et celle-ci
    tient les trois etats qu'il nous faut : sha256, `ABSENT`, `ILLISIBLE:<type>`.
    Sa docstring dit le piege qu'on veut eviter -- « une empreinte vide comparee
    a une empreinte vide serait identique : le garde s'ouvrirait exactement quand
    il ne peut pas voir ». Une sixieme implementation divergerait au premier
    changement de convention, et personne ne le verrait."""
    import importlib  # noqa: PLC0415

    _d = str(Path(__file__).resolve().parent)
    if _d not in sys.path:
        sys.path.insert(0, _d)
    return importlib.import_module("forge_cycle_verdict").empreinte(chemin)


def _etat_empreinte(e) -> str:
    if e == "ABSENT":
        return "ABSENT"
    return "ILLISIBLE" if str(e).startswith("ILLISIBLE") else "LU"


def _contexte_defaut():
    """Les postes hors commit, empruntes au module qui les DECLARE deja."""
    try:
        import importlib  # noqa: PLC0415

        _cb = importlib.import_module("forge_context_budget")
        return [(nom, chemin, "resident du profil, hors Git, mutable entre deux runs")
                for nom, chemin in getattr(_cb, "RESIDENT_PROFIL", ())]
    except Exception:  # noqa: BLE001
        return []      # muet-ok : l'absence est DITE par NON_COUVERT ci-dessous


def empreinte_contexte(entrees=None) -> dict:
    """Empreinte de ce qui, HORS du commit juge, peut faire diverger un verdict.

    `entrees` : suite de (nom, chemin, motif). Chaque poste porte son MOTIF --
    sans lui, une entree du contexte se relit comme une verrue et se supprime au
    premier menage."""
    import hashlib as _hashlib
    faits = {}
    if entrees is None:
        entrees = _contexte_defaut()
        if entrees:
            import importlib  # noqa: PLC0415
            faits = importlib.import_module("forge_context_budget").faits_juges_profil()
    postes = {}
    for nom, chemin, motif in entrees:
        emp = _empreinte_fichier(chemin)
        postes[nom] = {"empreinte": emp, "etat": _etat_empreinte(emp),
                       "motif": motif}
        if nom in faits:
            postes[nom]["fait_juge"] = faits[nom]  # compare par `contexte_reprise` a la place des octets
    return {
        "postes": postes,
        # Deux runs du meme sha sous des comptes differents ne voient pas les
        # memes fichiers : le compte EST une entree de l'experience.
        "compte": os.environ.get("USERNAME") or "INCONNU",
        # La VERSION ne suffit pas a identifier l'environnement : deux envs de
        # meme version portaient la meme empreinte. Mesure 2026-09-19 — les NR
        # d'A3 joues a la main sous miniforge3 3.12 rendaient DIVERGENT quand la
        # chaine certifiante tourne sous `laforge_py314` ; le lock est une
        # CONSTANTE du depot, `fermeture()` lit un environnement VARIABLE, donc
        # le runtime certifiant est celui qui lance ce fichier (`PY =
        # sys.executable`) et il doit etre NOMME dans la preuve.
        # Le NOM de l'env et une empreinte de son prefixe, jamais le chemin brut :
        # un manifeste est destine a etre publie, il ne porte pas de profil.
        "interpreteur": sys.version.split()[0],
        "env": os.path.basename(sys.prefix.rstrip("\\/")) or "INCONNU",
        "env_empreinte": _hashlib.sha256(
            sys.prefix.encode("utf-8", "replace")).hexdigest()[:16],
        # LE DENOMINATEUR. Une empreinte muette sur ses angles morts se lit comme
        # exhaustive, et c'est ainsi qu'on croit avoir tout capture.
        "NON_COUVERT": [
            "artefacts generes non versionnes lus par les gates "
            "(module_cards.json, vitalite_gardes.json, couverture_perimetre.json)",
            "mesures DEPORTEES jugees par un gate sans etre refaites (pip-audit)",
            "suppleances declarees (_SUPPLEANTS) : un gate non execute, couvert "
            "par un tiers hors run",
            "etat des services et du reseau (ui-acceptance, PyPI)",
            # Les versions installees NE SONT PLUS un angle mort : B2 les
            # reconcilie (`dependency_lock_hash` + `dependency_match`). Ce qui
            # reste non couvert est plus etroit, et le dire evite de croire la
            # couverture plus large qu'elle n'est.
            "dependances HORS de la fermeture du lock (RACINES + requires) : "
            "un paquet qu'aucune racine n'atteint n'est pas reconcilie",
        ],
    }


def comparer_contexte(a, b) -> dict:
    """Deux verdicts du meme sha sont-ils COMPARABLES, et sur quoi different-ils ?

    TROIS sorties, jamais deux :

      `divergences`  un poste a MESURABLEMENT change (ou n'existe que d'un cote)
      `indetermines` un poste illisible d'au moins un cote -- on ne conclut NI a
                     l'identite NI a la difference
      `comparable`   faux des qu'un poste est indetermine

    Le cas qui decide : deux `ILLISIBLE` ne sont PAS egaux. Les declarer
    identiques ouvrirait le garde exactement quand il est aveugle. Symetriquement
    -- et ce n'est pas moins important -- deux `ABSENT` sont une vraie mesure :
    une absence CONSTATEE est un fait, une lecture REFUSEE est un aveu. Ne pas
    remplacer une sur-deduction par une autre."""
    pa = (a or {}).get("postes") or {}
    pb = (b or {}).get("postes") or {}
    divergences, indetermines = [], []
    for nom in sorted(set(pa) | set(pb)):
        ea, eb = pa.get(nom), pb.get(nom)
        if ea is None or eb is None:
            divergences.append(nom)          # present d'un seul cote
            continue
        if "ILLISIBLE" in (ea["etat"], eb["etat"]):
            indetermines.append(nom)
            continue
        if ea["empreinte"] != eb["empreinte"]:
            divergences.append(nom)
    for champ in ("compte", "interpreteur"):
        if (a or {}).get(champ) != (b or {}).get(champ):
            divergences.append(champ)
    return {
        "divergences": divergences,
        "indetermines": indetermines,
        "comparable": not indetermines,
    }


# Un rapport JUnit MINIMAL et valide -- le cas nominal du controle. Sans lui, une
# chaine qui repondrait UNKNOWN a tout passerait le controle en ayant perdu toute
# capacite de distinguer : la contre-epreuve fait partie du controle.
_JUNIT_TEMOIN = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<testsuites><testsuite name="auto-preuve" tests="1" failures="0" '
    'errors="0" skipped="0"><testcase classname="auto" name="temoin"/>'
    "</testsuite></testsuites>\n"
)


def auto_preuve(racine) -> dict:
    """CONTROLE POSITIF du producteur : le chemin negatif, OBSERVE a chaque run.

    Les NR prouvent que `verdict_bloc` SAIT rendre UNKNOWN sur un rapport absent.
    Ils ne prouvent pas que la chaine reelle l'emprunte -- aucun run ne produit
    spontanement « rc nul et pas de rapport », donc ce chemin restait vrai par
    construction et par test, jamais par OBSERVATION :

        SOURCE_CORRECT    le code et ses NR purs
        RUNTIME_ACTIVE    charge par le gate
        RUNTIME_OBSERVED  <- ce qui manquait

    On fabrique donc la condition ICI, avec les fonctions de PRODUCTION
    (`_lire_junit`, `verdict_bloc`) et dans le basetemp reel du run, donc sous les
    memes droits que le reste.

    TROIS ETATS, et la distinction est le coeur du dispositif :

        OK              la chaine distingue encore preuve et absence de preuve
        DEFAUT          elle ne distingue plus -- l'instrument qui juge tout le
                        reste est casse, et c'est bloquant
        NON EXECUTABLE  on n'a pas pu fabriquer le cas (droits, disque). Ce n'est
                        PAS un instrument casse, et le confondre enverrait
                        reparer un organe sain -- le motif paye le 2026-09-03,
                        ou 30 929 refus d'acces se sont lus « 7 731 echecs ».

    Le repertoire n'est volontairement PAS cree : le controle s'execute la ou le
    run ecrit deja, ou pas du tout."""
    base = Path(racine)
    suffixe = os.getpid()
    absent = base / ("_auto_preuve_absent_%d.xml" % suffixe)
    corrompu = base / ("_auto_preuve_corrompu_%d.xml" % suffixe)
    temoin = base / ("_auto_preuve_valide_%d.xml" % suffixe)
    try:
        corrompu.write_text("ceci n'est pas un rapport", encoding="utf-8")
        temoin.write_text(_JUNIT_TEMOIN, encoding="utf-8")
        if absent.exists():
            absent.unlink()
    except OSError as exc:
        return {"etat": "NON EXECUTABLE",
                "motif": "%s: %s" % (type(exc).__name__, str(exc)[:120]),
                "cas": []}
    attendus = (
        ("rc nul + rapport absent", absent, "UNKNOWN"),
        ("rc nul + rapport corrompu", corrompu, "UNKNOWN"),
        ("rc nul + rapport valide (cas nominal)", temoin, "PASS"),
    )
    cas = []
    for nom, chemin, attendu in attendus:
        rendu = verdict_bloc(0, "1 passed", _lire_junit(chemin))
        cas.append({"cas": nom, "attendu": attendu, "rendu": rendu,
                    "conforme": rendu == attendu})
    for p in (corrompu, temoin):
        try:
            p.unlink()
        except OSError:   # muet-ok : menage, sans effet sur le verdict
            pass          # muet-ok
    ecarts = [c for c in cas if not c["conforme"]]
    return {
        "etat": "OK" if not ecarts else "DEFAUT",
        "cas": cas,
        "ecarts": ecarts,
        "motif": ("" if not ecarts else
                  "; ".join("%s -> %s (attendu %s)"
                            % (c["cas"], c["rendu"], c["attendu"])
                            for c in ecarts)),
    }


def _emettre_rel(junit, out_dir=None) -> int:
    """Echec CONFIRME -> rapports d'erreur localises (REL) pour le self-patcher (owner 26/10) ; rend le nombre ecrit.

    Le producteur (tools/forge_rel_depuis_junit.py) existait sans appelant. En mode preuve (owner 26/10) : seulement
    quand la CI juge HEAD (LAFORGE_PREUVE_ROLE=baseline, pose par forge_ci_reference), jamais un candidat, et HORS du
    worktree juge (LAFORGE_REL_OUTBOX = bac a sable du depot principal). Coupe par LAFORGE_CI_REL=0, JAMAIS bloquant."""
    if os.environ.get("LAFORGE_CI_REL", "1") == "0":
        return 0
    if _PROOF_DIR:
        role = os.environ.get("LAFORGE_PREUVE_ROLE", "")
        outbox = os.environ.get("LAFORGE_REL_OUTBOX", "")
        if role != "baseline" or not outbox:
            print("  [rel] mode preuve (role=%s, outbox=%s) : aucun REL ecrit -- seule la baseline ecrit, hors du "
                  "worktree juge" % (role or "?", "oui" if outbox else "non"), flush=True)
            return 0
        out_dir = outbox
    try:
        import forge_rel_depuis_junit as _rel

        cible = Path(out_dir) if out_dir else _rel.SANDBOX
        avant = set(cible.glob("evolution_proposal_rel_*.md")) if cible.exists() else set()
        args = ["--junit", str(junit), "--out-dir", str(cible)]
        rc = _rel.main(args)
        apres = set(cible.glob("evolution_proposal_rel_*.md")) if cible.exists() else set()
        n = len(apres - avant)
        print("  [rel] %d rapport(s) d'erreur localise(s) emis pour le self-patcher (rc %s)" % (n, rc), flush=True)
        return n
    except Exception as e:  # noqa: BLE001 - un REL rate ne change jamais le verdict de la CI ; il est DIT
        print("  [rel] emission des REL impossible (%s) -- verdict inchange" % type(e).__name__, flush=True)
        return 0


def _lire_junit(chemin) -> dict | None:
    """Bilan du rapport JUnit, ou None si on N'A PAS PU LIRE.

    TROIS etats, jamais deux : un rapport absent ou corrompu doit se distinguer d'un
    rapport vert, sinon « je n'ai pas pu voir » se lit comme « il n'y a rien a voir » et
    un gate rouge serait rachete par une absence de preuve. C'est pour cela que
    l'appelant garde l'ECHEC quand cette fonction rend None.

    `tests` compte les cas EXECUTES : les ignores (skipped) n'ont rien prouve, donc un
    rapport ou tout est ignore ne rachete rien."""
    try:
        import xml.etree.ElementTree as _ET
        racine = _ET.parse(chemin).getroot()
    except Exception as ex:
        print(f"  [junit] rapport illisible ({type(ex).__name__})", flush=True)
        return None
    suites = [racine] if racine.tag == "testsuite" else list(racine.iter("testsuite"))
    if not suites:
        print("  [junit] aucun <testsuite> dans le rapport", flush=True)
        return None
    total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for s in suites:
        for clef in total:
            try:
                total[clef] += int(s.get(clef, 0) or 0)
            except ValueError:
                return None          # attribut non numerique : rapport douteux
    total["tests"] -= total["skipped"]
    total["problemes"] = total["failures"] + total["errors"]
    # Un compte SANS nom n'est pas exploitable. Le rapport est ecrit dans le basetemp
    # du runner, detruit entre deux runs et jamais publie en artefact : « 2 test(s) en
    # echec » laissait la session suivante sans rien a instruire, et la seule preuve
    # disparaissait avec le run. On nomme les cas ici, dans le journal, qui lui reste.
    rates = []
    for s in suites:
        for cas in s.iter("testcase"):
            for genre in ("failure", "error"):
                for noeud in cas.findall(genre):
                    rates.append(("%s::%s" % (cas.get("classname", ""),
                                              cas.get("name", "")),
                                  genre,
                                  (noeud.get("message") or "").replace("\n", " ")[:200]))
    total["rates"] = rates
    return total


def _ast_bunker() -> tuple[str, bool]:
    """Miroir eco-shield ast-bunker (BLOQUANT) : AST des 7 modules + feature-flags."""
    name = "ast-bunker (AST + feature-flags)"
    print(f"\n\033[1;36m── {name} ──\033[0m  (bloquant)")
    fails = 0
    for f in _BUNKER_TARGETS:
        p = ROOT / f
        if not p.exists():
            print(f"  SKIP {f}")
            continue
        try:
            ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
            print(f"  OK   {f}")
        except SyntaxError as ex:
            print(f"  FAIL {f} L{ex.lineno}: {ex.msg}")
            fails += 1
    checks: dict[str, bool] = {}
    pb = ROOT / "app/forge_ollama_bridge.py"
    if pb.exists():
        s = pb.read_text(encoding="utf-8", errors="ignore")
        checks.update({
            "Proxy-Trigger": "_NEED_PATTERN" in s,
            "Sentinel": "_sentinel_query" in s,
            "Output-Max": "_WEB_OUTPUT_MAX" in s,
            "Ring-Fencing": "ring-fence" in s.lower(),
        })
    pc = ROOT / "app/forge_collab_modes.py"
    if pc.exists():
        s = pc.read_text(encoding="utf-8", errors="ignore")
        checks.update({
            "TOKEN_BUDGET": "TOKEN_BUDGET" in s,
            "blind_instruction": "blind_instruction" in s,
        })
    for k, v in checks.items():
        print(f"  {'OK' if v else 'FAIL'}  {k}")
        if not v:
            fails += 1
    ok = fails == 0
    print(f"  → {'OK' if ok else 'FAIL'} ({fails} échec(s))")
    return name, ok


def empreintes_fermeture(fichiers, racine) -> dict:
    """Empreinte des fichiers a fermer, prise AU DEBUT du run.

    Delegue a `_empreinte_fichier` (donc a `forge_cycle_verdict.empreinte`, qui
    porte les trois etats) : on ne reecrit pas un sha256 de plus."""
    racine = Path(racine)
    return {f: _empreinte_fichier(racine / f) for f in (fichiers or [])}


def fermeture_encore_valide(avant, racine) -> tuple[list, list]:
    """(bouges, indetermines) — l'arbre a-t-il bouge depuis le debut du run ?

    LE TROU QUE CECI FERME (releve le 2026-09-14). `--commit-si-vert` fait son
    `git add` A LA FIN du run, sur les chemins nommes au depart. Entre la mesure
    et ce `add`, une douzaine de minutes s'ecoulent pendant lesquelles l'arbre est
    VIVANT -- l'agent continue d'editer, et d'autres surfaces le partagent :

        t0   les gates mesurent l'etat A
        t1   quelqu'un ecrit l'etat B dans un fichier nomme
        t2   git add <fichier>   ->  c'est B qui part au commit

    Le contrat « on ne commit QUE ce qui a ete mesure vert » ne tenait donc que
    par chance. C'est exactement la situation ou l'on se croit protege : le
    mecanisme existe, il est teste, et son hypothese silencieuse est fausse.

    DEUX LISTES, JAMAIS FONDUES. Un fichier `bouge` est une difference MESUREE ;
    un `indetermine` est une lecture qu'on n'a pas pu faire des deux cotes. Deux
    `ILLISIBLE` ne prouvent pas l'egalite -- les confondre ouvrirait le garde
    precisement quand il est aveugle."""
    racine = Path(racine)
    bouges, indetermines = [], []
    for f, emp_avant in (avant or {}).items():
        emp_apres = _empreinte_fichier(racine / f)
        if (_etat_empreinte(emp_avant) == "ILLISIBLE"
                or _etat_empreinte(emp_apres) == "ILLISIBLE"):
            indetermines.append(f)
        elif emp_apres != emp_avant:
            bouges.append(f)
    return sorted(bouges), sorted(indetermines)


def decider_commit(sujet, fichiers, partiel: bool, racine,
                   reference: bool = False,
                   bouges=(), indetermines=()) -> tuple[bool, str]:
    """Faut-il fermer ce run VERT par un commit ? Decision PURE, aucun git lance.

    N'est appelee que sur le chemin vert de `main` : les trois refus (gate en echec,
    bloquant non mesure, gate anergique) sortent en rc=1 bien avant. Cette fonction
    ne juge donc pas la CI, elle juge si la FERMETURE est legitime.

    Refuse, en NOMMANT le motif :
      - fermeture non demandee (defaut : on ne commit pas tout seul) ;
      - run PARTIEL (--fast) : il annonce lui-meme ne mesurer qu'une fraction, son
        vert ne couvre pas le depot ;
      - run de REFERENCE : il juge un sha COMMITE dans un worktree detache, donc
        ce qui n'est pas commite n'a PAS ete mesure (cf. infra) ;
      - aucun fichier nomme : jamais de `git add -A`, qui balaierait l'uncommitted
        des autres surfaces (arbre de travail PARTAGE) ;
      - un fichier absent du disque, cite par son nom ;
      - sujet vide : un commit sans sujet ne se relit pas.

    ⚠️ POURQUOI `--reference` NE FERME RIEN (ajoute le 2026-09-14). Ce mode annonce
    lui-meme « l'arbre partage n'entre plus dans le verdict » : il juge un sha, dans
    un worktree detache, precisement pour que les autres surfaces puissent continuer
    a editer pendant le run. Les fichiers modifies et NON COMMITES ne sont donc pas
    dans l'arbre mesure -- les committer au nom de ce vert ajouterait du NON-MESURE,
    c'est-a-dire l'inverse exact du contrat de cette fonction.

    L'enchainement juste est en DEUX temps :

        ci_local --commit-si-vert "<sujet>" --commit-fichiers a,b   (mode ordinaire :
                                                                    mesure l'arbre)
        ci_local --reference                                        (certifie le sha
                                                                    ainsi produit)

    Trouve en verifiant une recommandation avant de l'eriger en regle : `--reference
    --commit-si-vert` etait sur le point d'etre conseille, et aurait produit un
    defaut PIRE que le commit manuel qu'il corrigeait.
    """
    if not sujet:
        return False, "fermeture par commit non demandee (--commit-si-vert absent)"
    if not str(sujet).strip():
        return False, "sujet de commit vide"
    if bouges:
        return False, ("fichier(s) MODIFIE(S) pendant le run : %s — ce qui serait "
                       "commite n'est pas ce qui a ete mesure. Relancer la CI sur "
                       "l'arbre tel qu'il est maintenant."
                       % ", ".join(bouges))
    if indetermines:
        return False, ("fichier(s) NON VERIFIABLE(S) : %s — impossible de comparer "
                       "leur etat a celui du debut du run. On ne ferme pas sur ce "
                       "qu'on n'a pas pu verifier ; ce n'est PAS une modification "
                       "constatee." % ", ".join(indetermines))
    if reference:
        return False, ("run de REFERENCE : il juge un sha commite dans un worktree "
                       "detache, donc ce qui n'est pas commite n'a pas ete MESURE. "
                       "Fermer ici commiterait du non-mesure. Enchainer plutot : "
                       "fermeture en mode ordinaire, puis --reference pour certifier "
                       "le sha produit")
    if partiel:
        return False, ("run PARTIEL (--fast) : il ne mesure qu'une fraction des gates, "
                       "son vert ne ferme pas le depot")
    if not fichiers:
        return False, ("aucun fichier nomme : la fermeture exige --commit-fichiers "
                       "(jamais `git add -A` sur un arbre partage)")
    racine = Path(racine)
    manquants = [f for f in fichiers if not (racine / f).exists()]
    if manquants:
        return False, "fichier(s) introuvable(s) sous la racine : " + ", ".join(manquants)
    return True, "CI verte, %d fichier(s) nomme(s) et presents" % len(fichiers)


def _fermer_par_commit(sujet, fichiers, corps, racine) -> int:
    """Execute la fermeture. Best-effort DIT : un echec est nomme, jamais avale.

    `-c safe.directory=*` est obligatoire : le compte qui lance la CI n'est pas
    l'owner du depot, et sans lui git sort en « detected dubious ownership ».
    """
    base = ["git", "-c", "safe.directory=*", "-C", str(racine)]
    try:
        r = subprocess.run(base + ["add", "--"] + list(fichiers),
                           capture_output=True, text=True, errors="replace",
                           timeout=120)
        if r.returncode != 0:
            print("\033[1;31m[fermeture] `git add` refuse (rc=%d) : %s\033[0m"
                  % (r.returncode, (r.stderr or "").strip()[:300]))
            return r.returncode
        cmd = base + ["commit", "-m", str(sujet)]
        if corps:
            cmd += ["-m", str(corps)]
        # Un message de commit porte des accents ; un nom de fichier peut porter
        # n'importe quel octet. Le decodeur ne doit jamais etre le point de rupture.
        r = subprocess.run(cmd, capture_output=True, text=True,
                           errors="replace", timeout=300)
        sortie = ((r.stdout or "") + (r.stderr or "")).strip()
        if r.returncode != 0:
            print("\033[1;31m[fermeture] commit REFUSE (rc=%d) — le gate pre-commit a "
                  "peut-etre parle :\033[0m\n%s" % (r.returncode, sortie[:1200]))
            return r.returncode
        print("\033[1;32m[fermeture] commit ecrit :\033[0m\n%s" % sortie[:800])
        return 0
    except Exception as e:  # noqa: BLE001 — la fermeture ne doit jamais rougir un run vert EN SILENCE
        print("\033[1;31m[fermeture] impossible (%s: %s) — le run reste VERT, "
              "le commit n'a PAS eu lieu\033[0m" % (type(e).__name__, str(e)[:200]))
        return 0


# ── T0 (2026-09-09) : ISOLATION DE LA PREUVE ────────────────────────────────────
# `_inscrire_generation` interroge `git status` du WORKING TREE : la validite de la
# preuve dependait donc de ce que faisaient les autres surfaces pendant les ~20 min
# du run. Avec quatre agents actifs (CLAUDE, ANTIGRAVITY, GEMINI, COWORK) ce n'est
# pas un accident de calendrier mais une propriete du montage -- meme avec des tests
# parfaitement deterministes, la CERTIFICATION de ce qu'ils ont teste ne l'etait pas.
# Quatre CI vertes de suite n'ont ainsi capture aucun sha.
#
# La CI de reference cree donc un worktree DETACHE sur le sha d'entree et s'y
# re-execute. `ROOT` etant derive de `__file__` (L61), TOUT le verdict -- tests,
# gates, git status, generation -- bascule sur le worktree sans une ligne de plus.
# L'arbre partage peut etre modifie, commite ou reset pendant ce temps : la preuve
# n'en depend plus. La CI tient un SHA, elle ne tient plus un ARBRE.
#
# L'EMPLACEMENT n'est plus decide ici (convergence du 2026-09-11) : la creation vit
# dans `forge_worktree`, et la racine se declare par NOKIDO_PROOF_ROOT. L'ancienne
# constante `WT_REFERENCE = ROOT/sandbox/ci_reference_wt` a ete RETIREE plutot que
# laissee en place : un chemin qui ne sert plus laisse croire qu'il sert encore, et
# c'est exactement ce qui m'a fait perdre du temps le matin meme sur un commentaire
# decrivant un `--untracked-files=no` retire deux jours plus tot.


def _argv_sans_reference(argv: list) -> list:
    """Retire `--reference` et sa valeur. SANS ca, le worktree en creerait un autre,
    indefiniment : c'est le drapeau retire qui borne la recursion, pas une sentinelle
    d'environnement (qu'un sous-processus peut perdre)."""
    reste, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--reference":
            # La valeur SUIT le drapeau, sauf si c'en est un autre ou la fin.
            i += 2 if (i + 1 < len(argv) and not argv[i + 1].startswith("-")) else 1
            continue
        if a.startswith("--reference="):
            i += 1
            continue
        reste.append(a)
        i += 1
    return reste


def _git_reference(args: list):
    """(rc, stdout, stderr) — injecte dans `preparer_reference` pour le rendre testable
    sans depot reel."""
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), *args],
                       capture_output=True, text=True, errors="replace", timeout=120)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def preparer_reference(sha: str = None, git=None, wt=None, execution_id=None) -> dict:
    """ADAPTATEUR MINCE vers `forge_worktree.create_proof`. {ok, worktree, sha, motif}.

    CONVERGENCE DU 2026-09-11. Deux implementations d'un worktree detache
    coexistaient : celle-ci (2026-09-09) et `forge_worktree.create_proof`
    (2026-09-11). Deux createurs, c'est deux endroits ou corriger un piege et la
    garantie qu'ils divergeront -- ils avaient DEJA diverge, l'un rafraichissant un
    worktree sur le mauvais sha quand l'autre refusait l'incoherence.

    La logique reelle vit desormais dans `forge_worktree`, parce que le besoin
    depasse la CI : un juge local, AGY, Codex ou un autre validateur doivent pouvoir
    demander un worktree de preuve sans importer toute la logique de ci_local. Le
    rafraichissement, meilleure propriete de cette fonction, y a ete PORTE.

    ⚠️ FAIL-CLOSED, inchange. Si le worktree ne peut pas etre prepare, on REFUSE en
    NOMMANT la panne. Retomber sur l'arbre partage rendrait un verdict d'apparence
    normale dont plus personne ne saurait qu'il ne certifie rien -- le motif
    « UNKNOWN range du cote sain » que la constitution semantique interdit.
    """
    git = git or _git_reference
    if wt is not None:
        # Ignorer en SILENCE serait pire que refuser : l'appelant croirait avoir
        # choisi l'emplacement. L'emplacement se declare par NOKIDO_PROOF_ROOT.
        print("\033[33m[reference] parametre `wt` ignore (%s) — l'emplacement du "
              "worktree de preuve se declare par NOKIDO_PROOF_ROOT\033[0m" % wt)
    if not sha:
        rc, out, err = git(["rev-parse", "HEAD"])
        if rc != 0 or not out:
            return {"ok": False, "worktree": None, "sha": None,
                    "motif": "git rev-parse HEAD rc=%s : %s"
                             % (rc, err[:140] or "sortie vide")}
        sha = out.split()[0]

    # Import PARESSEUX : `tools/` n'est pas toujours sur sys.path quand ci_local est
    # charge comme module, et un test doit pouvoir substituer le createur.
    _tools = str(Path(__file__).resolve().parent)
    if _tools not in sys.path:
        sys.path.insert(0, _tools)
    import forge_worktree as _fw

    res = _fw.create_proof(sha, execution_id=execution_id)
    if res.get("error"):
        return {"ok": False, "worktree": res.get("path"), "sha": sha,
                "motif": res["error"]}
    return {"ok": True, "worktree": res["path"], "sha": sha, "motif": "",
            "statut_worktree": res.get("status")}


# ── ETAGE 0 (SPEC CI rev5 §5.1, Lot 0b, owner 12/12 « lançons tous ces durcissements ») ─────────────────────────
# Une CI complete de 60 min ne doit plus tomber sur ce qu'un controle de 5 min aurait vu. Joue DANS le worktree de
# reference (contenu du SHA fige, identite du job = LaForgeSbxOffline), AVANT l'etage 1. Statuts IDENTIQUES a la CI
# complete : bloquant ici <=> bloquant la-bas, sinon l'etage 0 inventerait des rouges (ou des verts) qu'elle ignore.
REGISTRE_CLIQUETS = "tests/nr/cliquets_prioritaires.json"
ETAGE0_BUDGET_S = 300
VERIFICATEURS_ETAGE0 = (
    # (libelle, argv relatif a la racine, bloquant) -- MIROIR de ce qui fait rougir la CI complete, gates ET NR :
    # census = gate blocking=True ; llms_txt et docs_index = imposes par tests/nr/test_orientation_depot_nr.py
    # (test_a1, test_a4). 12/12 : docs_index classe ici « non bloquant » parce qu'absent des gates -- la CI 732b25de9
    # est tombee dessus (test_a4). spec_extractor : gate blocking=False et aucun NR -> non bloquant.
    ("anatomie (0 module non classe)", ["tools/forge_module_census.py", "--check"], True),
    ("specs produit fraiches (docs/specs)", ["tools/forge_spec_extractor.py", "--verifier"], False),
    ("llms.txt a jour (NR test_a1)", ["tools/forge_llms_txt.py", "--check"], True),
    ("index des docs a jour (NR test_a4)", ["tools/forge_docs_index.py", "--check"], True),
)


import re as _re_e0  # ci_local n'importe pas `re` au niveau module (NameError a l'import, mesure job_a5ada68ed15c)

_ISSUE_RA = _re_e0.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS) (\S+?::\S+)")


def _nodeids_joues(sortie: str) -> tuple:
    """(passes, non_passes) lus dans le resume `-rA` de pytest, nodeids EXACTS (classes et parametres compris ;
    le JUnit, lui, perd la frontiere fichier/classe). Aucun resume -> (None, None) : illisible, jamais 0 rouge."""
    passes, autres, vu = set(), set(), False
    for l in (sortie or "").splitlines():
        m = _ISSUE_RA.match(l.strip())
        if m:
            vu = True
            nid = m.group(2).replace("\\", "/")
            (passes if m.group(1) == "PASSED" else autres).add(nid)
    return (passes, autres) if vu else (None, None)


def etage0(worktree, sha: str, env: dict, proof_dir, base: str = "", executer=subprocess.run,
           budget_s: float = ETAGE0_BUDGET_S, horloge=None) -> dict:
    """Etage 0 dans le worktree de reference. Rend {verdict PASS|FAIL|INCOMPLETE, etapes, duree_s, ...} et l'ecrit
    dans <proof_dir>/etage0.json. FAIL = un controle BLOQUANT de la CI complete echoue (inutile de la lancer).
    INCOMPLETE = budget depasse ou mesure impossible : jamais PASS, la suite complete tranche (§5.1 point 4)."""
    import json as _json
    import time as _time
    horloge = horloge or _time.monotonic
    wt = Path(worktree)
    debut = horloge()
    etapes, verdict = [], "PASS"

    def _reste():
        return budget_s - (horloge() - debut)

    def _jouer(libelle, argv, bloquant, delai):
        nonlocal verdict
        if delai <= 0:
            etapes.append({"etape": libelle, "etat": "NON_MESURE", "motif": "budget epuise"})
            verdict = "INCOMPLETE" if verdict == "PASS" else verdict
            return None
        try:
            r = executer([sys.executable, *argv], cwd=str(wt), env=env, capture_output=True, text=True,
                         errors="replace", timeout=delai)
        except subprocess.TimeoutExpired:
            etapes.append({"etape": libelle, "etat": "NON_MESURE", "motif": "delai %d s depasse" % delai})
            verdict = "INCOMPLETE" if verdict == "PASS" else verdict
            return None
        etat = "PASS" if r.returncode == 0 else ("FAIL" if bloquant else "INFO_ROUGE")
        queue = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()[-3:]
        etapes.append({"etape": libelle, "etat": etat, "rc": r.returncode, "bloquant": bloquant, "fin": queue})
        print("[etage0] %s : %s (rc=%s)" % (libelle, etat, r.returncode), flush=True)
        if etat == "FAIL":
            verdict = "FAIL"
        return r

    # 0.1 a) verificateurs des generateurs, statuts miroirs de la CI complete
    for libelle, argv, bloquant in VERIFICATEURS_ETAGE0:
        if (wt / argv[0]).is_file():
            _jouer(libelle, argv, bloquant, min(120, _reste()))

    # 0.1 b) registre des cliquets : prevu = collecte = joue (EXG-23)
    try:
        prevus = sorted(_json.loads((wt / REGISTRE_CLIQUETS).read_text(encoding="utf-8"))["nodeids"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        prevus = None
        etapes.append({"etape": "registre des cliquets", "etat": "FAIL",
                       "motif": "registre %s illisible (%s)" % (REGISTRE_CLIQUETS, type(e).__name__)})
        verdict = "FAIL"
    if prevus:
        # 21/12 : sans --basetemp, pytest prend le Temp PARTAGE du profil ; son lien `pytest-current` peut appartenir
        # a un autre compte -> PermissionError, FAIL en session owner pour un sha PASS sous le bac. Le dossier
        # temporaire vit dans la preuve du run (NR tests/nr/test_etage0_basetemp_preuve_nr.py).
        _bt = ["--basetemp=%s" % (Path(proof_dir) / "pytest_etage0_cliquets")] if proof_dir else []
        r = _jouer("cliquets (%d nodeids)" % len(prevus),
                   ["-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", *_bt, *prevus], True, _reste())
        if r is not None:
            passes, autres = _nodeids_joues((r.stdout or "") + "\n" + (r.stderr or ""))
            if passes is None:
                etapes.append({"etape": "registre : prevu = joue", "etat": "FAIL",
                               "motif": "resume pytest -rA illisible"})
                verdict = "FAIL"
            else:
                absents = sorted(set(prevus) - passes - autres)
                etapes.append({"etape": "registre : prevu = joue", "etat": "FAIL" if (absents or autres) else "PASS",
                               "prevus": len(prevus), "passes": len(passes), "non_passes": sorted(autres)[:20],
                               "non_joues": absents[:20]})
                if absents or autres:
                    verdict = "FAIL"

    # 0.2) tests du diff : NR modifies entre la base poussee et le SHA
    if base:
        g = executer(["git", "diff", "--name-only", "%s..%s" % (base, sha), "--", "tests/nr"], cwd=str(wt),
                     capture_output=True, text=True, errors="replace", timeout=60)
        modifies = sorted(l.strip() for l in (g.stdout or "").splitlines()
                          if l.strip().endswith(".py") and (wt / l.strip()).is_file())
        if g.returncode != 0:
            etapes.append({"etape": "tests du diff", "etat": "NON_MESURE", "motif": "git diff rc=%s" % g.returncode})
            verdict = "INCOMPLETE" if verdict == "PASS" else verdict
        elif modifies:
            _jouer("tests du diff (%d fichiers)" % len(modifies),
                   ["-m", "pytest", "-q", "-p", "no:cacheprovider", *modifies], True, _reste())
    else:
        etapes.append({"etape": "tests du diff", "etat": "NON_MESURE", "motif": "base de diff inconnue"})
        verdict = "INCOMPLETE" if verdict == "PASS" else verdict

    res = {"verdict": verdict, "sha": sha, "base": base or None, "duree_s": round(horloge() - debut, 1),
           "budget_s": budget_s, "etapes": etapes}
    try:
        Path(proof_dir).mkdir(parents=True, exist_ok=True)
        (Path(proof_dir) / "etage0.json").write_text(_json.dumps(res, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
    except OSError as e:
        print("[etage0] preuve NON ecrite (%s)" % type(e).__name__, flush=True)
    print("[etage0] VERDICT %s en %.0f s (budget %d s)" % (verdict, res["duree_s"], budget_s), flush=True)
    return res


LOCK_ENV_DEFAUT = "requirements.nokido_py314.lock"   # `--env-lock` nu : le lock runtime (owner 10/12)
_LOCK_JUGE: Path | None = None   # lock de l'env juge ET construit (pose par main) ; None = requirements-ci.lock


def _chemin_lock_env(valeur) -> Path:
    """Fichier de lock de `--env-lock[=FICHIER]` : None (option absente) -> lock CI, sinon le fichier donne."""
    return ROOT / (valeur or "requirements-ci.lock")


def _lock_juge() -> Path:
    return _LOCK_JUGE or (ROOT / "requirements-ci.lock")


def _refus_lock_certifiant(fichier) -> str:
    """"" si le lock peut certifier la suite ; sinon le motif ENV_INSUFFISANT (CI-LOCK-ROLE-001).
    Absent, illisible, sans role ou de role outillage-qualite : refus -- jamais un repli sur l'env vivant."""
    from forge_ci_lock import ROLE_SUITE, lire_lock
    lock, motif = lire_lock(fichier)
    if lock is None:
        return "ENV_INSUFFISANT: lock %s (%s)" % (Path(fichier).name, motif)
    if lock.get("role") != ROLE_SUITE:
        return "ENV_INSUFFISANT: lock %s role=%s, requis %s" % (
            Path(fichier).name, lock.get("role") or "AUCUN", ROLE_SUITE)
    return ""


def _attendu_reprise(ref: str = "HEAD") -> tuple:
    """(sha, attendu, details_env) : les criteres qu'une preuve doit porter pour etre reprise. Source unique de la
    reprise (--reprendre-preuve) et du preflight (--preflight, lecture seule). L'env juge est celui QUI SERVIRA : l'env
    lock pose (_ENV_LOCK) s'il a abouti, sinon l'interpreteur courant -- meme regle que la preuve (CI-ENV-PREUVE-003) ;
    avant le 10/12 la reprise jugeait toujours l'interpreteur de l'orchestrateur. sha illisible -> ("", None, motif)."""
    rc, out, err = _git_reference(["rev-parse", ref])
    sha = out.split()[0] if rc == 0 and out else ""
    if not sha:
        return "", None, "sha %s illisible (rc=%s %s)" % (ref, rc, (err or "")[:80])
    from forge_ci_proof import contexte_reprise, empreinte_substrat, hash_contrat, hash_plan
    attendu = {"plan": hash_plan(PURE_TESTS, BLOCS_ISOLES),
               "contrat": hash_contrat([ROOT / c for c in _CONTRAT_CI], racine=ROOT)[0],
               "substrat": empreinte_substrat(), "lock": None, "match": "ILLISIBLE"}
    # Contexte d'env HORS compte, mesure par le meme orchestrateur que la preuve (SPEC_CI_ACCELEREE l.104).
    # Illisible -> None : reprenable() le lit NON_MESURE et refuse, jamais « pareil ».
    try:
        attendu["contexte"] = contexte_reprise(empreinte_contexte())
    except Exception:  # noqa: BLE001
        attendu["contexte"] = None
    # Verdict PAR ARBRE (owner 2026-11-10) : la CI locale certifie souvent un AUTRE sha au contenu identique
    # (mesure : job_pytest_pur_42547794727.log l.152). Arbre illisible -> None : reprise par le sha seul.
    _rc_t, _out_t, _err_t = _git_reference(["rev-parse", ref + "^{tree}"])
    attendu["tree"] = _out_t.split()[0] if _rc_t == 0 and _out_t else None
    details = None
    try:
        from forge_ci_lock import fermeture, hash_lock, hash_lock_v2, lire_lock, reconcilier
        _lock, _motif = lire_lock(_lock_juge())
        if _lock is None:
            details = _motif
        else:
            attendu["lock"] = hash_lock(_lock)
            attendu["lock_v2"] = hash_lock_v2(_lock)  # PROV-LOCKH-001 : --hash= et index compris
            if _ENV_LOCK is not None and _ENV_LOCK.get("etat") != "ECHEC":
                attendu["match"], details = _ENV_LOCK["match"], _ENV_LOCK.get("details")
            else:
                attendu["match"], details = reconcilier(_lock, fermeture()["paquets"])
    except ImportError as e:
        details = "forge_ci_lock indisponible (%s)" % type(e).__name__
    return sha, attendu, details


def _preflight_certification(ref: str = "HEAD", env_lock: bool = False) -> dict:
    """--preflight (deliberation pair_381f483e566826e8, retenue par l'owner le 10/12) : ce qu'une certification
    exigerait pour `ref`, LU sans lancer un seul test, sans construire d'env ni de worktree. Rend et imprime : sha,
    arbre, racines de preuves partagees, criteres attendus, conformite env/lock (ecarts nommes), reprise possible ou
    motifs de refus de chercher_reprise, verdict REPRISE_POSSIBLE | REJEU_CERTIFIABLE | REJEU_NON_CERTIFIABLE |
    ILLISIBLE. N'assouplit rien : il appelle les memes juges que la reprise."""
    racines = [r for r in (os.environ.get("NOKIDO_PREUVES_PARTAGEES") or "").split(os.pathsep) if r.strip()]
    sha, attendu, details = _attendu_reprise(ref)
    r = {"ref": ref, "sha": sha, "attendu": attendu, "racines": racines, "reprise": None, "motifs": []}
    if not sha:
        r["verdict"], r["motifs"] = "ILLISIBLE", [str(details)]
        print("[preflight] ILLISIBLE : %s" % details, flush=True)
        return r
    print("[preflight] sha=%s arbre=%s" % (sha[:12], (attendu.get("tree") or "ILLISIBLE")[:12]), flush=True)
    import hashlib as _hashlib
    _sub = attendu.get("substrat")
    _sub = _hashlib.sha256(json.dumps(_sub, sort_keys=True, default=str).encode()).hexdigest() if _sub else None
    print("[preflight] plan=%s contrat=%s substrat=%s lock=%s" % tuple(
        str(v)[:12] for v in (attendu.get("plan"), attendu.get("contrat"), _sub, attendu.get("lock"))), flush=True)
    print("[preflight] env juge=%s match=%s" % ("lock isole" if _ENV_LOCK is not None else "interpreteur courant",
                                                attendu["match"]), flush=True)
    if env_lock:
        _refus_role = _refus_lock_certifiant(_lock_juge())
        if _refus_role:
            r["verdict"], r["motifs"] = "REJEU_NON_CERTIFIABLE", [_refus_role]
            print("[preflight] %s" % _refus_role, flush=True)
            print("[preflight] VERDICT REJEU_NON_CERTIFIABLE : %s" % _refus_role, flush=True)
            return r
    if isinstance(details, dict):
        for n, d in sorted((details.get("ecarts") or {}).items())[:12]:
            print("[preflight]   ECART %s lock=%s installe=%s" % (n, d.get("lock"), d.get("installe")), flush=True)
        for n in sorted(details.get("manquants") or [])[:12]:
            print("[preflight]   MANQUANT %s" % n, flush=True)
    elif details:
        print("[preflight]   %s" % details, flush=True)
    if not racines:
        r["motifs"] = ["NOKIDO_PREUVES_PARTAGEES absent : aucune preuve ne peut etre cherchee"]
    else:
        from forge_ci_proof import chercher_reprise
        chemin, m, refus = chercher_reprise(sha, racines, attendu)
        r["reprise"], r["motifs"] = (str(chemin) if chemin else None), list(refus or [])
        if not chemin and not r["motifs"]:
            r["motifs"] = ["aucune preuve capturee pour ce sha ni pour son arbre"]
        if chemin:
            r["execution_id"] = (m or {}).get("execution_id")
    for mt in r["motifs"][:8]:
        print("[preflight] refus de reprise : %s" % mt, flush=True)
    if r["reprise"]:
        r["verdict"] = "REPRISE_POSSIBLE"
    elif attendu["match"] == "CONFORME":
        r["verdict"] = "REJEU_CERTIFIABLE"
    elif env_lock and _ENV_LOCK is None:
        # Lecture seule : l'env isole n'est PAS construit ici. Le rejeu le jugera a sa construction (CI-ENV-PREUVE-003) ;
        # conclure CONFORME ou DIVERGENT sur l'env vivant serait une affirmation sans mesure.
        r["verdict"] = "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME"
        print("[preflight] --env-lock : conformite de l'env isole INCONNUE ici (mesuree a sa construction)",
              flush=True)
    else:
        r["verdict"] = "REJEU_NON_CERTIFIABLE"
    print("[preflight] VERDICT %s%s" % (r["verdict"], " (reprise : %s)" % r["reprise"] if r["reprise"] else
          " : env %s -- relancer avec --env-lock ou reconcilier le lock" % attendu["match"]
          if r["verdict"] == "REJEU_NON_CERTIFIABLE" else ""), flush=True)
    return r


_VERDICTS_CERTIFIABLES = ("REPRISE_POSSIBLE", "REJEU_CERTIFIABLE", "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME")


def _rc_preflight(verdict: str) -> int:
    """Code de sortie de --preflight : 0 certifiable, 2 REJEU_NON_CERTIFIABLE, 3 ILLISIBLE (et tout verdict inconnu)."""
    if verdict in _VERDICTS_CERTIFIABLES:
        return 0
    return 2 if verdict == "REJEU_NON_CERTIFIABLE" else 3


RC_SUITE_NON_REJOUEE = 3


def _issue_reprise(rc_reprise, reprise_ou_arret: bool = False):
    """Decision APRES la reprise de preuve (CI-PUSH-SUITE-001, matrice R13, owner 12/12) : 0 si la preuve est reprise ;
    3 (SUITE_NON_REJOUEE) si aucune preuve et `--reprise-ou-arret` -- la suite n'est PAS lancee et le job doit etre
    ROUGE, jamais vert ni saute ; None sinon : la suite est rejouee comme avant."""
    if rc_reprise == 0:
        return 0
    if reprise_ou_arret:
        print("\033[1;31mSUITE_NON_REJOUEE : aucune preuve reprenable pour ce sha -- la suite pure n'est PAS lancee "
              "sur ce poste. Certifier par la CI de reference locale, ou dispatch rejouer_suite_pure=true.\033[0m",
              flush=True)
        return RC_SUITE_NON_REJOUEE
    return None


def _reprendre_preuve_suite_pure(ref: str = "HEAD"):
    """0 si la suite pure de CE sha est deja certifiee par un AUTRE observateur (option A, owner 14/10) : elle n'est
    pas rejouee, et on le DIT avec les axes non re-mesures. None sinon : la suite pure est rejouee normalement.

    Les racines des preuves sont DECLAREES (NOKIDO_PREUVES_PARTAGEES, separateur os.pathsep) : le runner travaille
    dans son propre checkout, la reference ecrit sous l'arbre principal -- deduire le chemin depuis ROOT ne verrait
    rien (meme lecon que la purge des worktrees : chaque compte a son TEMP)."""
    racines = [r for r in (os.environ.get("NOKIDO_PREUVES_PARTAGEES") or "").split(os.pathsep) if r.strip()]
    if not racines:
        print("\033[33m[reprise] NOKIDO_PREUVES_PARTAGEES absent : rien a reprendre, suite pure REJOUEE\033[0m")
        return None
    sha, attendu, details = _attendu_reprise(ref)
    if not sha:
        print("\033[33m[reprise] %s : suite pure REJOUEE\033[0m" % details)
        return None
    from forge_ci_proof import AXES_NON_REMESURES, chercher_reprise
    if not attendu["tree"]:
        print("\033[33m[reprise] arbre HEAD illisible : reprise par le sha seul\033[0m")
    if isinstance(details, str) and "indisponible" in details:
        print("\033[33m[reprise] %s : rien ne peut etre repris\033[0m" % details)
    chemin, m, refus = chercher_reprise(sha, racines, attendu)
    if chemin is None:
        print("\033[33m[reprise] AUCUNE preuve reprenable pour %s -- suite pure REJOUEE. Motifs : %s\033[0m"
              % (sha[:12], " ; ".join(refus[:6]) or "aucune preuve capturee pour ce sha"))
        return None
    print("\033[1;32m[reprise] suite pure CERTIFIEE par un autre observateur (%s), REPRISE par ce runner : NON "
          "rejouee.\033[0m" % m.get("execution_id"))
    _par = "sha" if (m.get("observed_head") or "") == sha else "arbre (sha certifie %s)" % str(
        m.get("observed_head"))[:12]
    print("  [preuve-reprise] sha=%s par=%s etat=%s origine=%s env_origine=%s lock=%s axes_non_remesures=%s"
          % (sha[:12], _par, m.get("certification_state"), chemin, str(m.get("environment_fingerprint"))[:12],
             str(m.get("dependency_lock_hash"))[:12], ",".join(AXES_NON_REMESURES)))
    return 0


_JOB_ARBRE = None  # handle du Job Object : DOIT vivre autant que ce processus (sa fermeture tue l'arbre)


def armer_arbre_mortel(env=None, noms_runner: tuple = ("runner.worker",), *,
                       rss_cap_mb: int | None = None, pid: int | None = None,
                       attacher=None) -> dict:
    """Lie la vie de TOUT l'arbre de ci_local a la sienne : Job Object KILL_ON_JOB_CLOSE + veilleur du runner.

    08/12 (owner « fais le job object pour ui-acceptance ») : l'annulation GitHub du job ui-acceptance (run
    48102930618) a tue Runner.Worker mais PAS ci_local.py (pid 21056) ni son Playwright (python -> node -> chrome) :
    149 min d'orphelin qui chargeait le poste pendant pytest-pur, fige 44 min puis annule au plafond.
    1. Job Object sur CE processus (ses enfants en heritent) : quand ci_local meurt, l'arbre meurt.
    2. Veilleur : si un ancetre Runner.Worker existe au depart et DISPARAIT, ci_local se termine (os._exit) -- la
       fermeture du handle emporte l'arbre. Sans Runner.Worker parmi les ancetres (lancement local) : pas de veilleur.
    3. `rss_cap_mb` (EXG-13 Lot 1) : si fourni (> 0), arme JOB_OBJECT_LIMIT_JOB_MEMORY.
    `LAFORGE_CI_JOB_OBJECT=0` desarme les deux et laisse l'etat explicitement non plafonne (DIT).
    Rend {job, veilleur, plafonne, rss_cap_mb, etat_plafond, motif} ; un echec est DIT."""
    global _JOB_ARBRE
    e = env if env is not None else os.environ
    if str(e.get("LAFORGE_CI_JOB_OBJECT", "1")).strip() == "0":
        print("  [arbre] job object DESARME / non plafonne (LAFORGE_CI_JOB_OBJECT=0)", flush=True)
        return {
            "job": False,
            "veilleur": None,
            "plafonne": False,
            "rss_cap_mb": None,
            "etat_plafond": "NON_PLAFONNE",
            "motif": "desarme (LAFORGE_CI_JOB_OBJECT=0)",
        }
    cap_mb = int(rss_cap_mb) if rss_cap_mb is not None and int(rss_cap_mb) > 0 else None
    job_mem_bytes = cap_mb * 1024 * 1024 if cap_mb is not None else None
    res = {
        "job": False,
        "veilleur": None,
        "plafonne": False,
        "rss_cap_mb": cap_mb,
        "etat_plafond": "NON_PLAFONNE",
        "motif": "",
    }
    cible_pid = os.getpid() if pid is None else int(pid)
    if os.name == "nt" or attacher is not None:
        try:
            fn = attacher or _importer_soif_juges()._attacher_job_win32_ctypes
            if job_mem_bytes is not None:
                _JOB_ARBRE = fn(cible_pid, None, job_mem_bytes=job_mem_bytes)
            else:
                _JOB_ARBRE = fn(cible_pid, None)
            res["job"] = bool(_JOB_ARBRE)
            if _JOB_ARBRE and cap_mb is not None:
                res["plafonne"] = True
                res["etat_plafond"] = "PLAFONNE"
            elif not _JOB_ARBRE:
                res["motif"] = "Job Object NON arme (CreateJobObject/Assign refuse)"
        except Exception as ex:  # noqa: BLE001 -- dit, jamais un faux arme
            res["motif"] = "Job Object NON arme (%s)" % type(ex).__name__
    else:
        res["motif"] = "non plafonne (OS %s)" % os.name
    try:
        import psutil  # noqa: PLC0415

        runner = next((p for p in psutil.Process().parents()
                       if str(p.name() or "").lower().startswith(tuple(noms_runner))), None)
    except Exception as ex:  # noqa: BLE001 -- ascendance illisible : pas de veilleur, c'est dit
        runner = None
        res["motif"] = (res["motif"] + " ; " if res["motif"] else "") + "ascendance illisible (%s)" % type(ex).__name__
    if runner is not None:
        import threading  # noqa: PLC0415

        _pid, _ct = runner.pid, runner.create_time()
        res["veilleur"] = _pid

        def _veiller_runner() -> None:
            while True:
                time.sleep(5)
                try:
                    vivant = psutil.pid_exists(_pid) and psutil.Process(_pid).create_time() == _ct
                except Exception:  # noqa: BLE001 -- muet-ok : processus disparu entre les deux appels = mort
                    vivant = False
                if not vivant:
                    print("\n  ⚠ RUNNER DISPARU (Runner.Worker pid %s) : job annule -- ci_local et tout son arbre "
                          "s'arretent (Job Object)" % _pid, flush=True)
                    os._exit(143)

        threading.Thread(target=_veiller_runner, daemon=True, name="veilleur-runner").start()
    _etat_plaf = ("PLAFONNE %d Mo" % cap_mb) if res["plafonne"] else "non plafonne"
    print("  [arbre] job object %s (%s) ; veilleur runner %s%s" % (
        "ARME" if res["job"] else "absent", _etat_plaf,
        res["veilleur"] or "aucun (lancement local)",
        (" -- " + res["motif"]) if res["motif"] else ""), flush=True)
    return res


_ENV_LOCK: dict | None = None   # env isole construit depuis le lock (CI-ENV-LOCK-001) ; None = env courant


_VAR_ENV_LOCK_RACINE = "NOKIDO_ENV_LOCK_RACINE"           # parent --reference -> enfant : ou vivent les envs isoles
_VAR_ENV_LOCK_CERTIFIANT = "NOKIDO_ENV_LOCK_CERTIFIANT"   # parent --reference -> enfant : mode certifiant


def _env_lock_pour_enfant(env: dict) -> dict:
    """Contexte env-lock du run de reference, ecrit dans l'env de l'enfant. Son ROOT est le worktree detache : sans la
    racine du parent il n'y trouve aucun env et lance pip (hors ligne : ECHEC, rejeu 4d898603f) ; et `--reference`
    retire de son argv lui faisait perdre le mode certifiant."""
    env[_VAR_ENV_LOCK_RACINE] = str(ROOT / "sandbox" / "env_lock")
    env[_VAR_ENV_LOCK_CERTIFIANT] = "1"
    return env


def _options_env_lock(a, env) -> dict:
    """Arguments de `_poser_env_lock`. Les variables du parent sont CONSOMMEES : les sous-processus de la suite ne
    doivent pas en heriter (un NR appelant _poser_env_lock deviendrait certifiant a son insu)."""
    racine = env.pop(_VAR_ENV_LOCK_RACINE, None)
    transmis = env.pop(_VAR_ENV_LOCK_CERTIFIANT, None) == "1"
    return {"racine": Path(racine) if racine else None,
            "certifiant": transmis or bool(getattr(a, "reference", None))}


def _poser_env_lock(racine=None, assurer=None, fichier=None, certifiant=False) -> dict | None:
    """Construit/reutilise l'env isole et y rebinde PY. L'env vivant n'est jamais modifie.
    `certifiant` (--reference) : lock absent/sans role/outillage -> ENV_INSUFFISANT, sortie 2, aucun repli."""
    global PY, _ENV_LOCK
    from forge_ci_lock import assurer_env, lire_lock
    fichier = Path(fichier) if fichier else _lock_juge()
    if certifiant:
        refus = _refus_lock_certifiant(fichier)
        if refus:
            print("\033[31m[env-lock] %s\033[0m" % refus, flush=True)
            sys.exit(2)
    lock, motif = lire_lock(fichier)
    if lock is None:
        print("\033[33m[env-lock] %s : env courant conserve\033[0m" % motif)
        return None
    _racine_env = racine or (ROOT / "sandbox" / "env_lock")
    # 10/12 (revue C3) : le mode certifiant atteint assurer_env -- lock sans hash = ECHEC, --require-hashes sinon.
    # Sans ce passage, --reference installait un lock sans empreintes en silence (CI-LOCK-HASH-001).
    r = assurer(lock, fichier, _racine_env) if assurer else \
        assurer_env(lock, fichier, _racine_env, certifiant=bool(certifiant))
    # Revue du pair (10/12) : la ligne doit etre ATTRIBUABLE -- parent ou enfant `--reference` (racine transmise),
    # racine effective et mode certifiant ; une occurrence agregee ne distingue pas l'un de l'autre.
    print("[env-lock] %s cle=%s match=%s duree=%.1fs role=%s certifiant=%s racine=%s" % (
        r["etat"], r["cle"], r["match"], r["duree"], "enfant-reference" if racine else "appelant",
        "oui" if certifiant else "non", _racine_env), flush=True)
    if r["etat"] == "ECHEC":   # le journal doit dire POURQUOI : motif, etape, sortie bornee et masquee
        _d = r.get("details") or {}
        print("[env-lock] ECHEC motif=%s etape=%s\n%s" % (_d.get("motif"), _d.get("etape"), _d.get("sortie") or ""),
              flush=True)
    _ENV_LOCK = r
    if r["etat"] != "ECHEC":
        PY = r["python"]
    return r


def main() -> int:
    """Point d'entree : la pile `_PILE_BAIL` garantit la restitution du bail (try/finally via with)."""
    global _PILE_BAIL
    armer_arbre_mortel()
    with contextlib.ExitStack() as _pile:
        _PILE_BAIL = _pile
        try:
            return _main_impl()
        finally:
            _PILE_BAIL = None


RC_ILLISIBLE = 255
_ZIZMOR_SEVERITIES_BLOQUANTES = {"medium", "high", "critical"}


def _trouver_binaire(nom: str, env_map: dict[str, str]) -> str | None:
    """Cherche `nom` dans NOKIDO_BIN puis dans PATH."""
    nokido_bin = env_map.get("NOKIDO_BIN", "").strip()
    if nokido_bin:
        trouve = which(nom, path=nokido_bin)
        if trouve:
            return trouve
    return which(nom, path=env_map.get("PATH"))


def run_workflows_gate(root: Path | None = None, env: dict[str, str] | None = None) -> int:
    """Gate workflows : actionlint + zizmor --offline sur .github."""
    base = Path(root) if root is not None else ROOT
    env_map = dict(os.environ)
    if env is not None:
        env_map.update(env)

    try:
        actionlint_bin = _trouver_binaire("actionlint", env_map)
        zizmor_bin = _trouver_binaire("zizmor", env_map)
    except (FileNotFoundError, OSError) as exc:
        print(f"ILLISIBLE : binaire absent ({exc})", flush=True)
        return RC_ILLISIBLE
    manquants = [
        n for n, b in (("actionlint", actionlint_bin), ("zizmor", zizmor_bin)) if not b
    ]
    if manquants:
        details = ", ".join(f"{n} absent" for n in manquants)
        print(f"ILLISIBLE : {details} (NOKIDO_BIN/PATH)", flush=True)
        return RC_ILLISIBLE

    dot_github = base / ".github"
    wf_dir = dot_github / "workflows"
    yml_files = sorted(str(p) for p in wf_dir.glob("*.yml")) + sorted(
        str(p) for p in wf_dir.glob("*.yaml")
    )
    if not yml_files:
        print("ILLISIBLE : aucun workflow dans .github/workflows", flush=True)
        return RC_ILLISIBLE

    try:
        al_proc = subprocess.run(
            [actionlint_bin, *yml_files],
            cwd=str(base),
            env=env_map,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=60,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"ILLISIBLE : actionlint inexecutable ({exc})", flush=True)
        return RC_ILLISIBLE

    al_lines = [ln for ln in (al_proc.stdout or "").splitlines() if ln.strip()]
    al_err_lines = [ln for ln in (al_proc.stderr or "").splitlines() if ln.strip()]
    if al_proc.returncode != 0 or al_lines:
        print(
            f"actionlint : {len(al_lines)} constat(s) (rc={al_proc.returncode})",
            flush=True,
        )
        for ln in al_lines[:20]:
            print(f"  {ln}", flush=True)
        for ln in al_err_lines[:10]:
            print(f"  {ln}", flush=True)

    zm_cmd = [zizmor_bin, "--offline", "--format=json"]
    zm_conf = dot_github / "zizmor.yml"
    if zm_conf.exists():
        zm_cmd += ["--config", str(zm_conf)]
    try:
        zm_proc = subprocess.run(
            [*zm_cmd, str(dot_github)],
            cwd=str(base),
            env=env_map,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=60,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"ILLISIBLE : zizmor inexecutable ({exc})", flush=True)
        return RC_ILLISIBLE

    zm_bloquants = 0
    zm_diags: list[str] = []
    raw_json = (zm_proc.stdout or "").strip()
    if raw_json:
        try:
            findings = json.loads(raw_json)
            if isinstance(findings, list):
                for item in findings:
                    if not isinstance(item, dict):
                        continue
                    if item.get("suppressed"):
                        continue
                    # Format reel zizmor 1.33.1 : determinations.severity (mesure 02/12).
                    # Liste BLANCHE : une severite illisible n'est jamais comptee saine.
                    sev = str(
                        (item.get("determinations") or {}).get("severity") or ""
                    ).strip().lower()
                    if not sev:
                        print(
                            f"ILLISIBLE : severite zizmor absente ({item.get('ident')})",
                            flush=True,
                        )
                        return RC_ILLISIBLE
                    if sev in _ZIZMOR_SEVERITIES_BLOQUANTES:
                        zm_bloquants += 1
                        ident = str(item.get("ident") or "?").strip()
                        desc = str(item.get("desc") or "").strip()
                        msg = f"[{sev}] {ident}: {desc}" if desc else f"[{sev}] {ident}"
                        zm_diags.append(msg)
        except json.JSONDecodeError:
            print("ILLISIBLE : sortie JSON zizmor invalide", flush=True)
            for ln in raw_json.splitlines()[:5]:
                print(f"  {ln}", flush=True)
            for ln in (zm_proc.stderr or "").splitlines()[:5]:
                if ln.strip():
                    print(f"  {ln}", flush=True)
            return RC_ILLISIBLE
    elif zm_proc.returncode != 0:
        print(
            f"ILLISIBLE : zizmor rc={zm_proc.returncode} sans sortie JSON",
            flush=True,
        )
        for ln in (zm_proc.stderr or "").splitlines()[:5]:
            if ln.strip():
                print(f"  {ln}", flush=True)
        return RC_ILLISIBLE

    if zm_bloquants > 0:
        print(f"zizmor : {zm_bloquants} constat(s) >= medium", flush=True)
        for diag in zm_diags[:10]:
            print(f"  {diag}", flush=True)

    if al_proc.returncode != 0 or al_lines or zm_bloquants > 0:
        return 1
    return 0


def _main_impl() -> int:
    ap = argparse.ArgumentParser(prog="ci_local", description="Miroir local complet des GitHub Actions")
    ap.add_argument("--only", action="append", metavar="GATE", default=None,
                    help="EXCLUSIF : n'execute QUE le(s) gate(s) nomme(s) (sous-chaine "
                         "du nom suffit). Repetable. Sans lui, rien ne change.")
    ap.add_argument("--reference", nargs="?", const="", metavar="SHA", default=None,
                    help="CI de REFERENCE : s'execute dans un worktree detache sur "
                         "SHA (defaut HEAD), donc insensible a l'arbre partage")
    ap.add_argument("--fast", action="store_true", help="flake8+ruff critique seuls")
    ap.add_argument("--no-tests", action="store_true", help="saute pytest")
    ap.add_argument("--no-mutation", action="store_true",
                    help="saute le cliquet de mutation (lourd ; utile en iteration rapide)")
    ap.add_argument("--integration", action="store_true", help="+ tests intégration (services locaux)")
    ap.add_argument("--build-dist", action="store_true", help="+ build dist obfusquée (pyarmor)")
    ap.add_argument("--docker", action="store_true", help="+ docker build (validation Dockerfile)")
    ap.add_argument("--release-build", action="store_true", help="+ uv build + twine check")
    ap.add_argument("--ui-gate", action="store_true", help="+ contrat d'acceptation UI web_hub (Playwright, :7400 requis)")
    ap.add_argument("--turbo", action="store_true",
                    help="suite pure en parallele (xdist, --dist=loadfile). "
                         "Mesure 2026-09-04 : 300 s -> ~100 s ; 2026-10-14 (suite entiere) : 1 104 s -> 288 s a "
                         "-n 4. OPT-IN : le gate par defaut reste sequentiel tant que le mode parallele n'a pas "
                         "garde une publication reelle -- la CI de reference et le runner le passent EXPLICITEMENT "
                         "depuis le 14/10 (premiere publication gardee).")
    ap.add_argument("--trace-import", default=None, dest="trace_import", metavar="MODULES",
                    help="modules (separes par des virgules) dont le PREMIER chargement est journalise avec le test "
                         "en cours (sandbox/trace_import.jsonl). Ex. pyarrow : nommer le test qui charge arrow.dll.")
    ap.add_argument("--turbo-workers", type=int, default=None, dest="turbo_workers",
                    help="nombre de workers xdist en --turbo (defaut : choisi sur la RAM LIBRE au depart, "
                         "4 / 3 / 2 -- voir _PALIERS_TURBO). Mesure du 14/10 : l'ancien defaut, la moitie des "
                         "coeurs (8), depassait la RAM libre du poste et le cap RSS de 6000 Mo.")
    ap.add_argument("--reprendre-preuve", action="store_true", dest="reprendre_preuve",
                    help="avec --only pytest : reprendre la preuve de la suite pure capturee pour CE sha par un autre "
                         "observateur (racines NOKIDO_PREUVES_PARTAGEES) au lieu de la rejouer ; sinon rejoue")
    ap.add_argument("--reprise-ou-arret", action="store_true", dest="reprise_ou_arret",
                    help="avec --only pytest --reprendre-preuve : sans preuve reprenable pour CE sha, NE REJOUE PAS "
                         "la suite et rend 3 (SUITE_NON_REJOUEE) au lieu de la lancer. Pose par le job pytest-pur sur "
                         "un push (CI-PUSH-SUITE-001, owner 12/12) ; jamais un 0 : un run sans suite n'est pas vert")
    ap.add_argument("--impacte", action="store_true",
                    help="ne rejouer que les tests que le diff peut avoir casses. "
                         "OPT-IN, et NON CERTIFIANT : publie SUITE_PARTIELLE, ne "
                         "capture aucun sha. La CI d'avant push et d'avant "
                         "publication dist reste COMPLETE.")
    ap.add_argument("--impacte-fichiers", metavar="FICHIER", default=None,
                    dest="impacte_fichiers",
                    help="liste des fichiers modifies (une par ligne), FOURNIE par "
                         "un appelant qui a acces a git. Sous le compte du hub, git "
                         "est refuse : sans cette liste, --impacte joue TOUT.")
    ap.add_argument("--preflight", action="store_true", dest="preflight",
                    help="LECTURE SEULE : criteres de certification du sha (--reference SHA, defaut HEAD), conformite "
                         "env/lock et reprise possible ou motifs de refus ; aucun test lance, aucun env construit")
    ap.add_argument("--env-lock", nargs="?", const=LOCK_ENV_DEFAUT, default=None, metavar="FICHIER", dest="env_lock",
                    help="CI-ENV-LOCK-001 : la suite tourne dans un environnement ISOLE construit depuis un lock "
                         "(une fois par hash de lock, reutilise ensuite). Sans FICHIER : %s (role "
                         "certification-suite). Avec --reference, un lock sans ce role est refuse (ENV_INSUFFISANT). "
                         "L'env vivant n'est jamais modifie." % LOCK_ENV_DEFAUT)
    ap.add_argument("--all", action="store_true", help="active tous les gates opt-in")
    ap.add_argument("--commit-si-vert", metavar="SUJET", default=None,
                    help="ferme un run VERT par un commit portant ce sujet "
                         "(exige --commit-fichiers ; sans effet sur un run --fast)")
    ap.add_argument("--commit-fichiers", metavar="a,b,c", default="",
                    help="liste EXPLICITE des chemins a committer, separes par des "
                         "virgules. Jamais de `git add -A` : l'arbre est partage")
    ap.add_argument("--commit-corps", metavar="TEXTE", default=None,
                    help="corps optionnel du message de commit")
    a = ap.parse_args()
    global _LOCK_JUGE
    if getattr(a, "env_lock", None):
        _LOCK_JUGE = _chemin_lock_env(a.env_lock)   # UN seul lock : celui qui construit l'env est celui qu'on juge
    if getattr(a, "preflight", False):
        # Avant _poser_env_lock : le preflight ne construit RIEN (pair_381f483e566826e8, owner 10/12).
        _verdict = _preflight_certification(getattr(a, "reference", None) or "HEAD",
                                            env_lock=bool(getattr(a, "env_lock", False)))["verdict"]
        # Ligne machine UNIQUE, lue par les appelants (forge_ci_reference) : jamais le rc seul.
        print("PREFLIGHT_VERDICT=%s" % _verdict, flush=True)
        sys.exit(_rc_preflight(_verdict))
    if getattr(a, "env_lock", None):
        _poser_env_lock(**_options_env_lock(a, os.environ))
    if getattr(a, "trace_import", None):
        # 19/10 (owner : traceur a la prochaine CI) : herite par les sous-processus pytest et leurs workers xdist ;
        # le conftest des NR arme tools/forge_trace_import -> sandbox/trace_import.jsonl.
        os.environ["NOKIDO_TRACE_IMPORT"] = a.trace_import
        # une SESSION commune a tous les workers xdist du run (sinon lire_derniere_session ne verrait qu'un worker)
        os.environ.setdefault("NOKIDO_TRACE_SESSION", "ci-%d-%d" % (int(__import__("time").time()), os.getpid()))
    # ON FIGE ICI, AVANT TOUTE MESURE. Plus tard serait deja trop tard : c'est
    # precisement l'intervalle entre le debut des gates et le `git add` qu'il faut
    # couvrir, et d'autres surfaces partagent cet arbre.
    global _EMPREINTES_FERMETURE
    _EMPREINTES_FERMETURE = empreintes_fermeture(
        [f.strip() for f in (getattr(a, "commit_fichiers", "") or "").split(",")
         if f.strip()], ROOT)
    _poser_only(getattr(a, "only", None))
    if _ONLY:
        print("\033[1;36m[only] selection EXCLUSIVE : %s — les autres gates ne sont "
              "pas executes\033[0m" % ", ".join(_ONLY))
    # Option A (owner 14/10) : AVANT toute bascule de worktree, une preuve d'un autre observateur pour ce sha
    # dispense de rejouer la suite pure. Seulement si l'appel ne demande QUE la suite pure.
    # Etape 3 (owner 2026-11-10) : le job `gates` (`--no-tests`, tous gates) reprend la MEME preuve. Sur : `_summary`
    # n'ecrit CAPTURED qu'avec TOUS les gates verts (echec, critique non mesure, anergie -> NO_CAPTURE), et
    # `reprenable` exige CAPTURED/SUITE_COMPLETE, meme contrat (ce fichier compris) et meme machine.
    _gates_seuls = bool(getattr(a, "no_tests", False)) and not _ONLY and not getattr(a, "fast", False)
    if getattr(a, "reprendre_preuve", False) and (_gates_seuls or (_ONLY and set(_ONLY) == {"pytest"})):
        # Meme objet que le preflight : le sha demande (--reference), HEAD par defaut.
        _rc_reprise = _reprendre_preuve_suite_pure(getattr(a, "reference", None) or "HEAD")
        if _rc_reprise == 0 and _gates_seuls:
            print("\033[1;32m[reprise] gates CERTIFIES par cette preuve (CAPTURED = tous gates verts) : NON "
                  "rejoues.\033[0m")
        # CI-PUSH-SUITE-001 : le drapeau ne vaut que pour la suite pure seule (les gates d'un push tournent toujours).
        _issue = _issue_reprise(_rc_reprise, reprise_ou_arret=bool(getattr(a, "reprise_ou_arret", False))
                                and not _gates_seuls)
        if _issue is not None:
            return _issue

    # T0 : bascule vers le worktree de reference AVANT tout gate, pour qu'aucun
    # element du verdict ne lise l'arbre partage (sinon la course est deplacee,
    # pas supprimee). Le drapeau n'est pas repasse : c'est ce qui borne la recursion.
    if getattr(a, "reference", None) is not None:
        import os as _os
        import uuid as _uuid
        # Une execution = un contexte. Deux juges peuvent mesurer le MEME sha en
        # meme temps : sans identifiant, ils partageraient l'arbre et le second
        # `checkout --force` deplacerait celui que le premier est en train de lire.
        _exec_id = (_os.environ.get("NOKIDO_EXECUTION_ID")
                    or "ci-reference-%s" % _uuid.uuid4().hex[:12])
        _ref = preparer_reference(a.reference or None, execution_id=_exec_id)
        if not _ref["ok"]:
            print("\033[1;31m[reference] REFUS — %s\033[0m" % _ref["motif"])
            print("\033[90m  la CI de reference ne retombe PAS sur l'arbre partage : "
                  "un verdict qui ne certifie rien ne doit pas ressembler a un verdict "
                  "normal\033[0m")
            return 2
        _cible = Path(_ref["worktree"]) / "tools" / "ci_local.py"
        if not _cible.is_file():
            print("\033[1;31m[reference] REFUS — %s absent du worktree\033[0m" % _cible)
            return 2
        # PROOF_DIR A COTE de l'arbre juge, jamais DEDANS. Les JUnit, logs, rapports
        # et captures saliraient l'arbre que la capture s'apprete a juger -- c'est
        # exactement le defaut paye le 2026-09-09, ou la CI se retirait a elle-meme
        # le droit de capturer son propre sha en y ecrivant son registre.
        _proof_dir = Path(_ref["worktree"]).parent / "artefacts"
        try:
            _proof_dir.mkdir(parents=True, exist_ok=True)
        except OSError as _exc:
            print("\033[33m[reference] PROOF_DIR non creable (%s) — les sorties "
                  "resteront la ou les gates les ecrivent\033[0m" % type(_exc).__name__)

        # Le contexte voyage par l'ENVIRONNEMENT : le sous-processus recalcule son
        # ROOT depuis `__file__` (donc le worktree), mais il ne peut pas DEVINER
        # quel sha il est cense juger ni ou deposer ses preuves. Sans ces variables
        # son juge rendrait `PROOF_ROOT_MISSING` et la chaine s'arreterait sans
        # certifier -- ce qui est honnete, mais inutile.
        _env = dict(_os.environ)
        _env["NOKIDO_PROOF_WORKTREE"] = str(_ref["worktree"])
        _env["NOKIDO_TARGET_SHA"] = str(_ref["sha"])
        _env["NOKIDO_EXECUTION_ID"] = _exec_id
        _env["NOKIDO_PROOF_DIR"] = str(_proof_dir)
        # La matrice de capacites est une DONNEE d'usage (network_log), jamais versionnee : le worktree ne la
        # porte pas. On transmet celle de l'arbre partage ; le registre d'outils reste lu au sha juge (9/11).
        _env["NOKIDO_REGMATRIX"] = str(_os.environ.get("NOKIDO_REGMATRIX")
                                       or (ROOT / "sandbox" / "regression_matrix.json"))
        _injecter_jeton_sujet_ci(env=_env, ttl=3600.0)
        if getattr(a, "env_lock", None):
            _env_lock_pour_enfant(_env)

        print("\033[1;36m[reference] worktree detache %s @ %s (%s) — l'arbre partage "
              "n'entre plus dans le verdict\033[0m"
              % (_ref["worktree"], _ref["sha"][:9], _exec_id))
        print("\033[90m  [reference] artefacts hors de l'arbre juge : %s\033[0m" % _proof_dir)
        # ETAGE 0 (Lot 0b) : base du diff = ce qui part au push (merge-base avec origin/alpha).
        _mb = subprocess.run(["git", "merge-base", "origin/alpha", str(_ref["sha"])], cwd=_ref["worktree"],
                             capture_output=True, text=True, errors="replace", timeout=60)
        _e0 = etage0(_ref["worktree"], str(_ref["sha"]), _env, _proof_dir,
                     base=(getattr(_mb, "stdout", "") or "").strip() if _mb.returncode == 0 else "")
        if _e0["verdict"] == "FAIL":
            _fautes = [e["etape"] for e in _e0["etapes"] if e.get("etat") == "FAIL"]
            print("[preuve] ETAGE0 FAIL : %s -- suite complete NON lancee (detail %s)"
                  % (", ".join(_fautes), _proof_dir / "etage0.json"), flush=True)
            return 3
        return subprocess.run([sys.executable, str(_cible),
                               *_argv_sans_reference(sys.argv[1:])],
                              cwd=_ref["worktree"], env=_env).returncode
    if a.all:
        a.integration = a.build_dist = a.docker = a.release_build = a.ui_gate = True

    results: list[tuple[str, bool]] = []

    # ── secrets hors coffre (cliquet) : BLOQUANT sur toute lecture NOUVELLE.
    # L'environnement est la seule couche qu'aucune rotation ne met a jour ; 45
    # sites y lisent encore un secret, geles au socle. Le gate n'exige PAS de les
    # resorber — il empeche le 46e. Sans lui, corriger les 45 ne servirait qu'un
    # temps : mesure 2026-09-03, un jeton revoque dans une variable persistante a
    # tenu le pont stdio en 401 pendant des heures, coffre et config pourtant bons.
    results.append(_run("secrets hors coffre (cliquet)",
                        [PY, "tools/forge_secret_source_audit.py"], blocking=True))

    # ── flake8 + ruff critique E9/F63/F7 (BLOQUANT) : ci.yml lint + eco-shield fast-audit
    if _has("flake8"):
        results.append(_run(
            "flake8 critique (E9,F63,F7)",
            # `--isolated` : flake8 REMONTE l'arborescence pour chercher sa config et
            # fait `os.stat()` sur chaque parent. Mesure 2026-09-03 : sous le compte
            # LaForgeSbxOnline il meurt en « Acces refuse » sur la racine du SUPERREPO,
            # un cran au-dessus du depot — gate BLOQUANT rouge, sans un seul defaut de
            # code, et vert sous un autre compte. Le depot n'a ni .flake8 ni tox.ini ni
            # setup.cfg : il n'y a donc RIEN a perdre a l'isoler, et tous les reglages
            # sont deja passes en ligne de commande.
            [PY, "-m", "flake8", "--isolated", "app", "tools", "--count", "--select=E9,F63,F7",
             f"--exclude={EXCLUDE}", "--show-source", "--statistics"],
            blocking=True))
    else:
        print("\n\033[90m[skip] flake8 absent — pip install flake8\033[0m")
    if _has("ruff"):
        results.append(_run(
            "ruff critique (E9,F63,F7)",
            # --no-cache : le depot est partage entre plusieurs comptes (le mien, le
            # runner self-hosted, les comptes de service). Le premier qui cree
            # .ruff_cache le rend inecrivable aux autres -> ruff sort rc=2
            # "Failed to create temporary file: Acces refuse" et le gate BLOQUANT
            # tombe. Mesure 2026-07-24 : c'etait, avec PYBIN, la 2e cause des
            # 2 semaines de CI rouge. Le cache ne vaut pas un gate qui ment.
            [PY, "-m", "ruff", "check", "app", "tools", "--select=E9,F63,F7", "--no-cache"],
            blocking=True))
        _resume = resume_ruff((_run.__dict__.get("dernier") or {}).get("sortie") or "")
        if _resume:
            print("  ▶ " + _resume, flush=True)
    else:
        print("\n\033[90m[skip] ruff absent — pip install ruff\033[0m")

    if a.fast:
        return _summary(results, partiel=True, args=a)

    # ── flake8 style (WARN) : ci.yml lint step 2
    if _has("flake8"):
        results.append(_run(
            "flake8 style (complexity/line-length)",
            [PY, "-m", "flake8", "--isolated", "app", "tools", "--count", "--exit-zero",
             "--max-complexity=15", f"--exclude={EXCLUDE}", "--max-line-length=120", "--statistics"],
            blocking=False))

    # ── couverture de mesure (OBSERVATION, non bloquant) ──────────────────────
    # Publie les DEUX metriques et NOMME les modules sans perimetre. Non bloquant a
    # dessein : « observer avant d'enforcer », le temps de mesurer son bruit — c'est la
    # lecon du gate `anatomie`, promu bloquant puis rouge au premier passage sur le
    # runner. Ce gate repond aussi a la question owner « un module repare sera-t-il
    # couvert dynamiquement ? » : il RE-MESURE a chaque run, la ou la generation seule
    # ne serait qu'une photo datee. La generation, elle, vit en NREM1 (forge_circadian).
    _cp = ROOT / "tools" / "forge_couverture_perimetre.py"
    if _cp.is_file():
        results.append(_run("couverture de mesure (2 metriques, observation)",
                            [PY, str(_cp)], blocking=False))

    # ── ruff style + bandit (WARN) : eco-shield fast-audit
    if _has("ruff"):
        results.append(_run("ruff style", [PY, "-m", "ruff", "check", ".", "--config",
                                           "pyproject.toml", "--no-cache"], blocking=False))
    if _has("bandit"):
        results.append(_run(
            "bandit",
            [PY, "-m", "bandit", "-r", "app", "-x", "app/backups,app/legacy", "-ll",
             "--skip", "B101,B404,B603,B607", "-q"],
            blocking=False))

    # ── ast-bunker (BLOQUANT) : eco-shield
    if _demande("ast-bunker"):
        results.append(_ast_bunker())

    # ── license guard AGPLv3 (BLOQUANT) : ci.yml license-scan
    if (ROOT / "tools" / "forge_license_guard.py").exists():
        results.append(_run("license guard (AGPLv3)", [PY, "tools/forge_license_guard.py"], blocking=True))
        # L'autre moitie de la distribution : les 22 fichiers tiers servis par le portail
        # (JS, CSS, polices), que importlib.metadata ne voit pas. NON BLOQUANT a sa
        # creation (2026-09-29), comme tout gate neuf : on mesure son bruit d'abord.
        results.append(_run("licences embarquees (vendor.lock)",
                            [PY, "tools/forge_license_guard.py", "--embarques"], blocking=False))
        # Les dependances DECLAREES (pyproject + requirements*.txt), pas l'environnement
        # entier : le mode par defaut rendait 0 incompatible sur l'env de CI le 2026-09-29.
        # NON BLOQUANT a sa creation : une declaree absente de l'env sort NON MESUREE.
        results.append(_run("licences declarees (manifestes)",
                            [PY, "tools/forge_license_guard.py", "--declarees"], blocking=False))
    else:
        print("\n\033[90m[skip] forge_license_guard.py absent\033[0m")

    # ── workflows (BLOQUANT) : actionlint + zizmor --offline ────────────────
    results.append(_run(
        "workflows (actionlint + zizmor)",
        [PY, "-c",
         "import sys; sys.path.insert(0, 'tools'); import ci_local; sys.exit(ci_local.run_workflows_gate())"],
        blocking=True,
        rc_non_mesure=(RC_ILLISIBLE,),
        timeout_s=120,
    ))

    # ── archi-lint Golden Rules (WARN) : ci.yml archi-lint
    if (ROOT / "tools" / "forge_archi_lint.py").exists():
        # SONDE DE DEMARRAGE (mesure 2026-08-20). Sous un compte de service sans
        # profil charge, le binaire semgrep meurt AVANT de lire ses arguments :
        #   Failed to create system store X509 authenticator:
        #   ca_certs_iter_on_anchors: CertOpenSystemStore returned NULL
        # L'echec vient de sa TELEMETRIE (opentelemetry_client_cohttp_eio), pas
        # de l'analyse -- et `--metrics=off` n'y change rien, l'authenticator
        # etant construit a l'initialisation. Le gate figurait donc « ❔ NON
        # MESURE » a CHAQUE run depuis le 2026-08-19, sur un domaine declare
        # critique. Un ❔ perpetuel use l'attention et finit par se lire comme
        # du bruit : on distingue desormais « l'outil ne demarre pas ici »
        # (skip explicite, motif nomme) de « le gate n'a pas su se prononcer »
        # (non mesure, qui doit rester rare et regarde). Si semgrep redevient
        # lancable, le gate reprend seul : rien a rearmer.
        _sg = which("semgrep")
        _sg_ok = False
        if _sg:
            try:
                # `errors="replace"` : en mode texte sans lui, une sortie non
                # decodable fait crasher le thread lecteur de subprocess --
                # anti-regression de l'incident 47 Go, et le garde pre-commit
                # l'a rattrape ici meme.
                _sg_ok = subprocess.run([_sg, "--version"], capture_output=True,
                                        text=True, errors="replace",
                                        timeout=60).returncode == 0
            except Exception as _sg_e:  # noqa: BLE001
                print(f"\n\033[90m[skip] sonde semgrep KO ({type(_sg_e).__name__})\033[0m")
        if _sg_ok:
            # rc 2 = semgrep introuvable, rc 3 = abandon (run KO, JSON illisible,
            # ou 0 fichier scanne). Dans les deux cas le gate n'a RIEN mesure :
            # il doit etre compte NON MESURE, jamais vert.
            results.append(_run("archi-lint (Golden Rules)",
                                [PY, "tools/forge_archi_lint.py", "app", "tools"],
                                blocking=False, rc_non_mesure=(2, 3)))
        elif _sg:
            # CAUSE COMPLETE, creusee le 2026-08-20 jusqu'au bout pour que
            # personne ne la recherche une troisieme fois :
            #   - `semgrep.exe` (coeur natif) meurt AVANT de lire ses arguments :
            #     « Failed to create system store X509 authenticator :
            #     CertOpenSystemStore returned NULL ». C'est sa TELEMETRIE, et
            #     `--metrics=off` n'y peut rien, l'authenticator etant construit
            #     a l'initialisation.
            #   - `pysemgrep` (front Python) demarre, LUI -- une fois `HOME`
            #     redirige hors de `C:\Users\Default`, que le compte de service
            #     ne peut pas ecrire. `forge_archi_lint` fait deja cette bascule.
            #   - mais il delegue l'analyse a `semgrep-core`, le MEME binaire
            #     natif, qui meurt a son tour : « RPC subprocess exited with
            #     code 2 / Expected a number, got '' ».
            # Autrement dit : ce n'est pas un probleme de PATH, de HOME ni de
            # flag. Semgrep exige un profil utilisateur charge ; un service n'en
            # a pas. Le faire tourner demanderait de le lancer sous le compte
            # owner -- ce qu'un gate de CI ne fait pas.
            print("\n\033[90m[skip] archi-lint : semgrep INUTILISABLE sous un compte "
                  "de service (le coeur natif semgrep-core meurt, front Python "
                  "compris). Domaine couvert par golden-rules, moteur AST natif "
                  "sans dependance externe.\033[0m")
        else:
            print("\n\033[90m[skip] archi-lint : semgrep absent — "
                  "golden-rules couvre le domaine\033[0m")
        if not _sg_ok and _demande("archi-lint"):
            # MESURE DEPORTEE (decision owner 18/10) : semgrep ne demarre pas sous ce compte, mais il tourne sous le
            # compte owner ; une mesure FRAICHE y vaut verdict reel (le registre de vitalite sort de l'anergie).
            # Le gate reste WARN, comme quand il tourne ici : `_run` rend `ok or not blocking`.
            _al_frais, _al_ok, _al_detail = _mesure_archi_lint_deportee()
            if _al_frais:
                print("\n\033[1;36m── archi-lint (Golden Rules) [mesure deportee] ──\033[0m  (warn)")
                print("  → %s (%s)" % ("OK" if _al_ok else "WARN", _al_detail), flush=True)
                results.append(("archi-lint (Golden Rules)", True))
            else:
                print("  ↳ et AUCUNE mesure deportee exploitable : %s" % _al_detail)
    else:
        print("\n\033[90m[skip] forge_archi_lint.py absent\033[0m")

    # ── golden-rules cliquet (BLOQUANT) : moteur AST natif ────────────────────
    # Le gate semgrep ci-dessus depend d'un binaire qui ne demarre pas sous un
    # compte de service : il a affiche scanned_files=0 + coche verte pendant des
    # semaines (run 31873587600). Celui-ci n'a aucune dependance, et il BLOQUE --
    # sur la nouveaute seulement : les 11 violations ERROR du 2026-08-15 sont
    # gelees dans tests/nr/golden_rules_socle.json.
    if (ROOT / "tools" / "forge_golden_rules_ast.py").exists():
        results.append(_run("golden-rules (cliquet ERROR)",
                            [PY, "tools/forge_golden_rules_ast.py", "app", "tools", "--socle"],
                            blocking=True))
    else:
        print("\n\033[90m[skip] forge_golden_rules_ast.py absent\033[0m")

    # ── duplication (BLOQUANT) : cliquet sur les groupes de clones ────────────
    # Le taux de bruit a ete MESURE avant l'armement, par backtest git : rejoue
    # sur un worktree a HEAD~150, le detecteur trouve 397 groupes contre 402
    # aujourd'hui, avec 2 groupes d'ecart. Environ un groupe nouveau tous les
    # trente commits : assez rare pour bloquer sans paralyser. Quand un nouveau
    # clone est assume, on regenere le socle (--ecrire-socle) et on le commite,
    # comme pour les Golden Rules.
    if (ROOT / "tools" / "forge_dup_detector.py").exists():
        results.append(_run("duplication (cliquet clones)",
                            [PY, "tools/forge_dup_detector.py", "app", "tools", "--socle"],
                            blocking=True))
    else:
        print("\n\033[90m[skip] forge_dup_detector.py absent\033[0m")

    # ── capacites : le README declare, le CODE decide (BLOQUANT) ──────────────
    # Une documentation qui survend une capacite est pire qu'une documentation
    # absente : l'agent suivant la CROIT et construit sur une garantie qui
    # n'existe pas. Le gate confronte chaque declaration verifiable a une mesure
    # prise sur le depot. rc=2 = README illisible, donc NON MESURE et jamais vert.
    if (ROOT / "tools" / "forge_capability_audit.py").exists():
        results.append(_run("capacites (README vs code)",
                            [PY, "tools/forge_capability_audit.py"],
                            blocking=True, rc_non_mesure=(2,)))
    else:
        print("\n\033[90m[skip] forge_capability_audit.py absent\033[0m")

    # ── effet reel (OBSERVATION) : un mecanisme present n'est pas un effet ─────
    # Mandat owner 2026-09-16. Six familles de « present mais sans effet » sont
    # deja instrumentees ailleurs (reachability_ledger, capability_contracts,
    # capability_execution_trace, body_regulation_audit, regulation_efficacy,
    # vitalite_gardes) ; ce gate porte les QUATRE qui ne l'etaient pas, et qui
    # sont precisement celles qui ont RECIDIVE : garde sans emetteur, interrupteur
    # oublie, artefact devant preexister non versionne, politique lue par un seul
    # de ses N chemins.
    # NON BLOQUANT d'emblee, comme `anatomie` : un gate promu bloquant avant
    # d'avoir mesure son bruit se fait desarmer sur son premier faux positif, et
    # c'est le garde ENTIER qu'on perd. Il OBSERVE ; la promotion se decidera sur
    # la mesure, pas d'avance.
    # Et il est cable ICI parce que l'audit qui l'a motive a d'abord etabli que
    # les instruments existants ne sont eux-memes lances par personne -- un
    # auditeur non appele est exactement le defaut qu'il traque.
    if (ROOT / "tools" / "forge_effet_reel_audit.py").exists():
        results.append(_run("effet-reel (mecanisme vs effet) [OBSERVATION]",
                            [PY, "tools/forge_effet_reel_audit.py"],
                            blocking=False))
    else:
        print("\n\033[90m[skip] forge_effet_reel_audit.py absent\033[0m")

    # ── cliquet de CAPACITES (OBSERVATION) : le contrat etait ecrit, jamais relu ─
    # `forge_capability_ratchet` existe depuis le 2026-08-16, compare 166 capacites
    # observees a un socle VERSIONNE (tests/nr/capability_socle.json), distingue
    # GARANTI et OPPORTUNISTE, et rend 3 pour INDETERMINE plutot que de le confondre
    # avec CONFORME. Il avait un NR... et AUCUN gate ne le lancait.
    # C'est le constat de l'audit du 2026-09-16 applique a lui-meme : le registre
    # d'atteignabilite mesure 165 noms de surface MCP pour 58 prouves par usage, et
    # l'instrument capable de surveiller la derive des 166 contrats n'etait appele
    # par personne. Un cliquet que rien ne declenche ne cliquette pas.
    # rc=3 = INDETERMINE -> NON MESURE, jamais un vert.
    # SA MATRICE EST UN ARTEFACT NON VERSIONNE, et c'est decisif ici : en mode
    # `--reference` le worktree est materialise depuis un sha, or `.gitignore`
    # ecarte `sandbox/*.json`. La matrice y est donc TOUJOURS absente, le cliquet
    # rend INDETERMINE, et comme son domaine est critique la CI rougit -- pour une
    # absence de mesure, pas pour une regression. Mesure du 2026-09-16 : deux runs
    # rouges de suite pour ce seul motif, sur un arbre par ailleurs sain.
    # C'est la famille C que ce meme commit instrumente : un artefact devant
    # PREEXISTER que le depot ne porte pas. Le gate le DIT au lieu de le compter
    # en echec -- et il tourne pour de vrai sur l'arbre partage, ou la matrice
    # existe. Un `[skip]` qui se tait serait un vert ; celui-ci nomme ce qui
    # manque et comment le produire.
    _matrice_cap = Path(os.environ.get("NOKIDO_REGMATRIX") or (ROOT / "sandbox" / "regression_matrix.json"))
    if (ROOT / "tools" / "forge_capability_ratchet.py").exists() and _matrice_cap.exists():
        results.append(_run("capacites-cliquet (formes de reponse) [OBSERVATION]",
                            [PY, "tools/forge_capability_ratchet.py", "--check"],
                            blocking=False, rc_non_mesure=(3,)))
    elif not (ROOT / "tools" / "forge_capability_ratchet.py").exists():
        print("\n\033[90m[skip] forge_capability_ratchet.py absent\033[0m")
    else:
        print("\n\033[90m[skip] capacites-cliquet : matrice absente de CET arbre "
              "(%s) — artefact non versionne, invisible d'un worktree detache. "
              "NON MESURE, ce n'est pas un succes. La produire : "
              "forge_regression_matrix.py --extract\033[0m" % _matrice_cap.name)

    # ── anatomie (0 module non classe) : OBSERVATION d'abord, blocage plus tard ──
    # Mesure 2026-09-06 : 301 -> 0 non classes en une journee (lecteur et ecrivain de
    # declaration accordes sur la meme fenetre). Sans garde, le prochain forge_*.py
    # sans declaration ni mot-cle rouvre la breche en silence, et un module non
    # classe est un module que rien ne regule. `--check` est en LECTURE SEULE (aucun
    # artefact). Promu BLOQUANT le 2026-09-06 apres 3 CI consecutives a 0 non classe
    # (critere pose a la creation du gate, le meme jour) : un forge_*.py sans
    # declaration ni mot-cle ne passe plus.
    if (ROOT / "tools" / "forge_module_census.py").exists():
        results.append(_run("anatomie (0 module non classe)",
                            [PY, "tools/forge_module_census.py", "--check"],
                            blocking=True))

    # ── preuve formelle (Lean, formel/) : OBSERVATION d'abord, comme `anatomie` a sa creation ──
    # Decision owner du 15/10 : Nokido porte Lean (juge forge_lean_verify : sources sans sorry/axiom, lake build,
    # axiomes par liste blanche du noyau). rc 0 PROUVE, 1 REFUSE, 2 INCONNU -- Lean absent (chaine non provisionnee
    # dans runtime/elan, du depot ou du depot principal vu d'un worktree) = INCONNU, dit, jamais un vert. NON
    # BLOQUANT tant que son bruit n'est pas mesure sur plusieurs CI.
    if (ROOT / "tools" / "forge_lean_verify.py").exists() and (ROOT / "formel").is_dir():
        results.append(_run("preuve formelle (Lean, formel/)", [PY, "tools/forge_lean_verify.py"],
                            blocking=False))

    # ── specs produit (docs/specs) : FRAICHES par rapport au code ? OBSERVATION d'abord ──
    # Choix owner 31/10 (« gate qui signale + nuit ») : 01_SCHEMA, 02_TRD et 06_PLAN sont GENERES depuis le code par
    # forge_spec_extractor mais etaient figes au 26/10 sans que rien ne le dise. `--verifier` est en LECTURE SEULE ;
    # rc 1 = une spec generee perimee ou absente. NON BLOQUANT tant que son bruit n'est pas mesure.
    if (ROOT / "tools" / "forge_spec_extractor.py").exists():
        results.append(_run("specs produit fraiches (docs/specs)",
                            [PY, "tools/forge_spec_extractor.py", "--verifier"], blocking=False))

    # ── wiki date : la page GENEREE decrit-elle le corps COURANT ? ──────────
    # NON BLOQUANT d'emblee, comme `anatomie` a sa creation : on observe son
    # bruit avant d'enforcer, un gate promu trop tot se fait desarmer.
    #
    # MESURE QUI L'IMPOSE (2026-09-16) : `docs/wiki/20-Modules-Reference.md`
    # datait du 2026-08-30 et 1204 des 1765 modules `tools+app` avaient change
    # depuis — les deux tiers du corps — sans que RIEN ne le signale. La page
    # nommait son outil mais pas l'ETAT du code qu'elle decrivait. Faute de
    # mesure, quelqu'un a colle une rustine MANUELLE en tete ce jour-la (« le
    # corps ci-dessous n'a pas ete reecrit ») : un artefact dont la fraicheur
    # demande une annotation humaine n'a pas de fraicheur mesurable.
    #
    # Le verdict porte sur l'EMPREINTE DU CONTENU publie, jamais sur HEAD : un
    # gate fonde sur « sha inscrit == HEAD » rendrait PERIME des le commit
    # suivant, meme s'il ne touche aucun module.
    #
    # `--check` est en LECTURE SEULE et la page est VERSIONNEE : c'est la
    # lecon du gate `anatomie`, vert 3x en local puis rouge au premier passage
    # sur le runner parce qu'il lisait un artefact non versionne.
    if (ROOT / "docs" / "wiki" / "20-Modules-Reference.md").exists():
        results.append(_run("wiki date (page generee a jour)",
                            [PY, "tools/forge_wiki_modules.py", "--check"],
                            blocking=False))

    # ── cliquet docstring : le vide documentaire ne GRANDIT plus ────────────
    # MESURE DU GEL (2026-09-16) : 879 modules sans docstring sur 2394, apres
    # avoir ecarte le jetable (backups, archives, tmp_, vendored — 130 fichiers
    # comptes et dits). `app/backups/` portait a lui seul CINQ copies du meme
    # fichier de 4902 lignes, comptees comme cinq modules.
    #
    # Le cliquet n'exige PAS de combler les 879 : exiger cela produirait soit
    # un gate rouge en permanence, soit des docstrings inventees depuis le nom
    # du fichier — filet essaye le 2026-07-25 puis RETIRE, parce qu'une
    # etiquette inventee se propage en RAG et dans l'atlas ou plus rien ne la
    # distingue d'une mesure. Il interdit seulement d'AGGRAVER.
    #
    # NON BLOQUANT d'emblee, comme `anatomie` : on mesure son bruit d'abord.
    # CRITERE DE PROMOTION, pose ici a la creation pour qu'il ne se negocie
    # pas plus tard : bloquant apres 3 CI consecutives sans REGRESSION.
    if (ROOT / "tests" / "nr" / "docstring_ratchet.json").exists():
        results.append(_run("cliquet docstring (le vide ne grandit pas)",
                            [PY, "tools/forge_wiki_modules.py", "--ratchet"],
                            blocking=False))

    # ── chemins morts dans la doc : une page ne renvoie pas vers du vide ────
    # MESURE 2026-09-17 (owner : « le wiki porte des informations fausses ou des
    # chemins absents desormais ») : sur `docs/wiki/`, 2465 references de chemin
    # distinctes et 24 qui ne resolvent pas, sur 14 pages.
    #
    # Le gate CLASSE au lieu de detecter -- MORT / COQUILLE / DEPLACE / EXEMPLE.
    # Un detecteur binaire crierait sur `tools/your_tool.py`, placeholder
    # pedagogique legitime de la doc des lanceurs, et se ferait desarmer.
    # Le tri a paye immediatement : 3 « morts » etaient des DEPLACES (dont un
    # effet de la migration de namespace `2fd348209`), 1 une coquille a un
    # caractere (`snn.wante`), et l'un d'eux a mene a une docstring fautive dans
    # le CODE -- `forge_test_resource_calibrator` portait en tete le nom d'un
    # autre module. Sans le tri, on « corrige » la doc en supprimant une mention
    # utile, dans le mauvais sens.
    #
    # NON BLOQUANT : 14 chemins MORTS subsistent, et ce sont de vraies
    # disparitions a instruire, pas des fautes de frappe. Le poser bloquant
    # d'emblee rendrait la CI rouge en permanence -- un gate qu'on ne peut pas
    # satisfaire se fait desarmer. A promouvoir quand les 14 seront instruits.
    if (ROOT / "tools" / "forge_docs_chemins_morts.py").exists():
        results.append(_run("doc: chemins morts (une page ne renvoie pas vers du vide)",
                            [PY, "tools/forge_docs_chemins_morts.py",
                             "--dossier", "docs/wiki", "--check"],
                            blocking=False))

    # ── doc: fraicheur — une page perimee qui ne le DIT pas se lit comme a jour ──
    # MESURE 2026-09-17 : 49 pages sur 50 au-dela de 7 j. Et la date GIT donne
    # bien pire que le `mtime` -- jusqu'a 91 j (`21-SSoT-Cross-CLI`), 70 j pour
    # `01-Installation`, `02-Quick-Start`, `09-TUI-Reference`. Le `mtime`
    # annoncait 25 j : c'etait la date d'un CHECKOUT, pas d'une revue. Sur le
    # runner, ou tout est clone le jour meme, il aurait declare TOUTES les pages
    # fraiches -- meme famille que `job_status` apres un kill externe.
    # Seuil 60 j, NON BLOQUANT : 21 pages le depassent aujourd'hui, et les
    # relire est un travail de fond, pas une rustine. Le gate DIT, il ne
    # pretend pas juger le contenu -- ca demande un humain.
    if (ROOT / "tools" / "forge_docs_datation.py").exists():
        results.append(_run("doc: fraicheur (une page dit quand elle a ete revue)",
                            [PY, "tools/forge_docs_datation.py",
                             "--dossier", "docs/wiki", "--check", "--seuil-j", "60"],
                            blocking=False))

    # ── mutation ratchet (BLOQUANT sur REGRESSION) : cliquet de mutation ──────
    # forge_mutation_test MESURE, ce cliquet BLOQUE : il gele le nombre de mutants
    # survivants par (module, genre) sur les surfaces critiques (les outils
    # anti-regression eux-memes) et echoue des qu'une NOUVELLE faiblesse apparait.
    # Tri-etat : rc 1 = regression (FAIL), rc 3 = surface non mesurable (arbre non
    # propre en local) = UNKNOWN, jamais un faux vert. LOURD (mute + relance la
    # suite du surface) -> --no-mutation en iteration rapide, exclu de --fast.
    # `_demande` est teste ICI et non sur les `results.append` de ce bloc : le
    # cliquet mute puis relance la suite du surface. Garder la sortie laisserait le
    # travail se faire quand meme -- un cliquet vert pour un gain nul.
    if (not a.no_mutation and _demande("mutation")
            and (ROOT / "tools" / "forge_mutation_ratchet.py").exists()):
        name = "mutation-ratchet (surfaces critiques)"
        print(f"\n\033[1;36m── {name} ──\033[0m  (bloquant sur regression)")
        e = dict(os.environ)
        e["PYTHONDONTWRITEBYTECODE"] = "1"
        e["PYTHONIOENCODING"] = "utf-8"
        # Muter, c'est ECRIRE dans tools/. Or un compte qui n'y a que (R) -- tout
        # job detache tourne sous LaForgeSbxOffline -- leve PermissionError des le
        # premier mutant, et le cliquet rend INDETERMINE. C'est ainsi qu'il a
        # figure « vert » sans avoir JAMAIS mordu : le gate ne mesurait rien et
        # personne ne le voyait (mesure 2026-08-18, reconfirmee le 19).
        # `sandbox/` porte, lui, une ACE explicite en ecriture. On y mute une
        # COPIE via un arbre de travail git : le `tools/` reel n'est jamais
        # touche -- plus sur que d'accorder l'ecriture du code a un compte de
        # service pour faire taire un INDETERMINE.
        cwd_mut = ROOT
        try:
            with open(ROOT / "tools" / "forge_mutation_ratchet.py", "r+", encoding="utf-8"):
                pass
        except OSError:
            # CONVERGENCE 2026-09-11 : la creation passe par le createur canonique
            # `forge_worktree`. Cet arbre-ci est un SCRATCH, pas une preuve — le
            # cliquet y ECRIT, c'est tout son objet (il mute le code pour verifier
            # que les tests mordent). D'ou `create_scratch` et non `create_proof` :
            # un seul createur, deux contrats d'usage qui se nomment.
            # L'EMPLACEMENT ne bouge pas : `sandbox/` porte une ACE explicite en
            # ecriture, et deplacer un gate bloquant pendant une convergence
            # ajouterait un risque que rien n'exige.
            wt = ROOT / "sandbox" / "mutation_wt"
            sha = subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(ROOT), "rev-parse", "HEAD"],
                capture_output=True, text=True, errors="replace").stdout.strip()
            _tools = str(Path(__file__).resolve().parent)
            if _tools not in sys.path:
                sys.path.insert(0, _tools)
            import forge_worktree as _fw
            _res_wt = _fw.create_scratch(sha, wt) if sha else {"error": "HEAD illisible"}
            if not _res_wt.get("error") and (wt / "tools" / "forge_mutation_ratchet.py").exists():
                cwd_mut = wt
                print(f"  [worktree] tools/ non inscriptible ici -> mutation sur "
                      f"sandbox/{wt.name} @ {sha[:8]} ({_res_wt.get('status')})")
            else:
                motif = _res_wt.get("error") or "arbre incomplet"
                print(f"  [worktree] indisponible ({motif}) -> le cliquet restera "
                      "INDETERMINE, et il le DIRA")
        rc = subprocess.run([PY, "tools/forge_mutation_ratchet.py", "--check"],
                            cwd=str(cwd_mut), env=e).returncode
        if rc == 0:
            print("  → OK (aucune nouvelle faiblesse de mutation) (rc=0)")
            results.append((name, True))
        elif rc == 1:
            print("  → FAIL (nouvelle faiblesse : un comportement teste ne l'est plus) (rc=1)")
            results.append((name, False))
        else:
            # Un INDETERMINE muet est un vert deguise : le resume l'affichait
            # « ✅ [INDETERMINE] » sans jamais le nommer parmi les non-mesures.
            # Mesure 2026-08-18 : ce gate n'a JAMAIS mesure — refus d'ACL en
            # sandbox, arbre juge non propre en CI — et personne ne l'a vu.
            _INCONCLUS.append((name, _critique(name), None))
            print(f"  → UNKNOWN — le cliquet n'a pas pu mesurer (rc={rc}) ; motif "
                  "ci-dessus (droit d'ecriture, arbre non propre, ou suite deja rouge)")
            results.append((f"{name} [INDETERMINE]", True))
    elif a.no_mutation:
        print("\n\033[90m[skip] mutation-ratchet (--no-mutation)\033[0m")
    else:
        print("\n\033[90m[skip] forge_mutation_ratchet.py absent\033[0m")

    # ── pytest suite "pure" (BLOQUANT) : ci.yml unit-tests
    if not a.no_tests and _has("pytest"):
        present = [t for t in PURE_TESTS if (ROOT / t).exists()]
        _absents = [t for t in PURE_TESTS if not (ROOT / t).exists()]
        # ── SELECTION (--impacte) : ne rejouer que ce que le diff peut casser ──
        # Une iteration touche une poignee de modules ; rejouer la suite entiere a
        # chaque coup coute le temps de l'owner. Le selecteur s'abstient TOUJOURS
        # du cote de la prudence (diff illisible, aucun changement, fichier global
        # -> TOUT), et ce mode ne CERTIFIE rien.
        _selection = None
        # Diff lu UNE fois, pour la selection ET pour le profil du pre-controle. ILLISIBLE n'est
        # jamais lu comme « rien d'infra » : profil_precontrole l'applique et le DIT.
        _mods, _etat_diff = [], "ILLISIBLE(non lu)"
        try:
            _liste = getattr(a, "impacte_fichiers", None)
            if _liste:
                from forge_ci_selection import liste_depuis_fichier
                _mods, _etat_diff = liste_depuis_fichier(_liste, racine=ROOT)
            else:
                from forge_ci_selection import fichiers_modifies
                _mods, _etat_diff = fichiers_modifies(ROOT)
        except Exception as _ediff:
            _mods, _etat_diff = [], "ILLISIBLE(%s)" % type(_ediff).__name__
        # Selection --impacte (testmon = moteur, 10/11). Sans --impacte : JAMAIS de --testmon.
        _impacte_args, _impacte_env, _moteur_impacte = [], {}, None
        if getattr(a, "impacte", False):
            if not _has("testmon"):
                try:
                    from forge_ci_selection import TOUT, resume, selectionner
                except ImportError as _esel:
                    print("  [selection] INDISPONIBLE (%s) — suite COMPLETE jouee. "
                          "Un selecteur absent ne doit jamais REDUIRE le perimetre."
                          % type(_esel).__name__, flush=True)
                else:
                    _selection = selectionner(present, _mods, etat_diff=_etat_diff)
                    print("  " + resume(_selection), flush=True)
                    if _selection["mode"] != TOUT:
                        present = _selection["retenus"]
            else:
                print("  [selection] moteur=testmon — heuristique par fichiers non appliquee", flush=True)
            _impacte_args, _impacte_env, _moteur_impacte = _args_selection_impacte(a, _has, _mods)
            try:  # dossier du TESTMON_DATAFILE ; sans droit, testmon le dira lui-meme
                Path(_impacte_env["TESTMON_DATAFILE"]).parent.mkdir(parents=True, exist_ok=True)
            except (KeyError, OSError):  # muet-ok : pas de testmon (KeyError) ou erreur dite par testmon
                pass
            print("  [impacte] moteur=%s" % _moteur_impacte, flush=True)
        _profil_infra = profil_precontrole(_mods, turbo=getattr(a, "turbo", False),
                                           compte=os.environ.get("USERNAME"), racine=ROOT,
                                           etat_diff=_etat_diff)
        if _absents:
            # Un filtre qui ecarte des donnees le DIT. Sans cette ligne un test
            # DECLARE mais disparu n'est jamais execute et RIEN ne le signale : la
            # suite parait complete, et « je n'ai pas pu le voir » se lit comme
            # « il n'y a rien a voir ». Mesure 2026-08-25 :
            # `tests/nr/test_redteam_link_nr.py` etait ecarte en silence depuis la
            # separation du lab du 22/08, soit trois jours de suite amputee sans le
            # moindre signe. Le cliquet `test_suite_pure_ratchet_nr` attrape les
            # tests AJOUTES hors liste, pas les SUPPRIMES restes dedans.
            print("\n\033[33m[pytest] %d test(s) DECLARE(S) mais ABSENT(S) du disque "
                  "— NON executes : %s\033[0m" % (len(_absents), _absents))
        if present:
            plug = []
            # `-p <module>` doit nommer le module qui PORTE LES HOOKS, pas le paquet.
            # pytest-asyncio 1.3.0 declare son entry-point `[pytest11]` comme
            # `asyncio = pytest_asyncio.plugin` ; `pytest_asyncio/__init__.py`
            # n'exporte que fixture/is_async_test, donc AUCUN hook. Avec
            # PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, `-p pytest_asyncio` enregistrait un
            # plugin VIDE et pytest ne proteste pas (un module importable est accepte
            # en silence) : tout test @pytest.mark.asyncio tombait en "async def
            # functions are not natively supported". Mesure 2026-09-13 : 23 echecs lus
            # une journee entiere comme un defaut du depot. pytest_mock et
            # pytest_timeout portent bien leurs hooks dans le module de tete.
            # Avant tout ajout ici : lire `[pytest11]` dans entry_points.txt du paquet,
            # une montee de version deplace les hooks et desarme un `-p` qui marchait.
            for _m in ("pytest_asyncio.plugin", "pytest_mock", "pytest_timeout"):
                if _has(_m):
                    plug += ["-p", _m]
            # TEMP est PARTAGE entre comptes (owner, runner self-hosted, services).
            # pytest derive son basetemp de tempfile.gettempdir() et balaie les anciens
            # `pytest-of-<user>` : si le dossier appartient a un AUTRE compte, il meurt
            # en PermissionError AVANT le premier test. Mesure 2026-07-28 : CI rouge sur
            # "[WinError 5] Acces refuse: D:\\Temp\\pytest-of-user" quand la meme suite
            # passait 100/100 en local.
            #
            # 2026-08-10 : ancrer DANS le checkout a bien tue le TEMP partage, mais a
            # produit l'inverse — actions/checkout ne peut plus nettoyer le workspace au
            # run SUIVANT : `git clean -ffdx` sort "Permission denied" puis
            # "EPERM: operation not permitted, scandir ...\\sandbox\\pytest_basetemp",
            # le dossier ayant ete cree par le job precedent sous un AUTRE compte.
            # Mesure du jour : 4 runs rouges sur 8, checkout en echec sur ui-acceptance
            # et notify-failure pendant que `gates` PASSAIT — donc un rouge d'INFRA lu
            # comme un rouge de CODE. RUNNER_TEMP est la variable prevue pour ce cas :
            # propre au JOB, HORS du checkout, purgee par le runner lui-meme. Repli sur
            # le checkout en local, ou RUNNER_TEMP n'existe pas et ou le compte est un.
            _rt = os.environ.get("RUNNER_TEMP")
            # 2026-09-03 : un basetemp PARTAGE entre comptes ne peut pas marcher, et le
            # hub lance ses jobs sous un compte de SERVICE (LaForgeSbxOffline, ou Online
            # avec network, ou LaForgeTrusted via trusted_script). Mesure : 7 731
            # « failed on setup » et 30 929 refus d'acces — la suite n'a RIEN execute,
            # parce que sandbox/pytest_basetemp appartenait a l'owner. La meme suite
            # passe 66/66 sous le compte de service des qu'on lui donne un basetemp
            # inscriptible : ce n'etait donc pas une affaire de droits a obtenir, mais
            # de repertoire a ne pas partager. RUNNER_TEMP reglait le cas GitHub ; le
            # SUFFIXE PAR COMPTE regle tous les autres — sans avoir a choisir le bon
            # compte a l'appel, ce qui serait un savoir a retenir plutot qu'un defaut
            # corrige.
            _qui = "".join(c for c in (os.environ.get("USERNAME") or "anon")
                           if c.isalnum() or c == "_") or "anon"
            # Tous les artefacts du gate vivent dans le MEME dossier par compte : le
            # rapport JUnit se calcule en `_btmp.parent`, donc l'ancrer ici suffit.
            # Mesure 2026-09-03 : le basetemp par compte avait supprime les 7 731
            # « failed on setup », mais le JUnit partait toujours dans `sandbox/`, que
            # le compte ne peut pas ecrire -> « rapport illisible », et le gate refusait
            # (a juste titre) de racheter sans preuve. Corriger la moitie d'un chemin
            # d'ecriture ne corrige rien : c'est la preuve elle-meme qui manquait.
            _art = _racine_artefacts(_qui)
            _btmp = (Path(_rt) / "pytest_basetemp") if _rt else (_art / "pytest_basetemp")
            # Le verdict ne doit pas dependre d'un FLUX. Mesure 2026-08-26 (runs
            # 32957444508, 32958735437, 32972075477) : le processus meurt APRES avoir
            # tout execute, sans imprimer « N passed » -- tous les fichiers verts dans
            # le journal, rc=1, et la CI rouge trois fois de suite pour un travail
            # entierement fait. Le rapport JUnit, lui, est ECRIT PAR pytest a la fin de
            # la session, donc AVANT le shutdown de l'interpreteur : il survit a la
            # fermeture des flux. On tranche dessus, et le rc ne sert plus que de
            # signal secondaire.
            _xml = _btmp.parent / "pytest_pur_junit.xml"
            # Traces de plantage natif des processus pytest (voir `_rapporter_faulthandler`) : a cote du JUnit,
            # videes avant le run -- jamais juger sur les traces du run precedent.
            _fh_dir = _btmp.parent / "faulthandler"
            try:
                for _f in _fh_dir.glob("faulthandler_*.log"):
                    _f.unlink()
            except OSError:  # muet-ok : un reste illisible sera DIT par _rapporter_faulthandler
                pass

            # MODE TURBO (opt-in) — mesures du 2026-09-04, selection reelle de la CI :
            #   sequentiel                 299,8 s   0 echec
            #   xdist --dist=loadscope      96 s     16 a 19 echecs, INSTABLE a arbre
            #                                        constant (38 puis 32) : inutilisable
            #                                        comme gate, un verdict ne peut pas
            #                                        bouger sans que le code bouge
            #   xdist --dist=loadfile       98,5 s   4 echecs, REPRODUCTIBLE (deux runs
            #                                        a la seconde et au test pres)
            # `loadfile` garde un fichier entier dans un worker : la pollution etant
            # intra-fichier, elle devient deterministe au lieu de suivre le voisinage.
            #
            # Les 4 echecs restants tiennent a un ARTEFACT WINDOWS connu depuis le
            # 2026-08-27 (indexe par forge_symptom_index) : sous capture, pytest rend
            # des « ValueError: I/O operation on closed file » sans rapport avec le code
            # teste — 2700 faux positifs mesures le 01/09. Son seul remede est `-s`, que
            # xdist REFUSE. Ces fichiers sont donc joues A PART, en sequentiel et sans
            # capture. Ils ne sont PAS exemptes : ils sont joues integralement, dans un
            # second processus, et leur verdict compte autant que l'autre.
            _ARTEFACT_CAPTURE = (
                "tests/test_self_patcher_thymus.py",
                "tests/test_predict_impact_sr.py",
            )
            _turbo = bool(getattr(a, "turbo", False)) and _has("xdist")
            _profil_ref = (getattr(a, "reference", None) is None
                           and _profil_infra["profil_reference_requis"])
            if _profil_ref:
                _turbo = bool(_has("xdist"))
                _btmp = _profil_infra["basetemp"]
                _xml = _btmp.parent / "pytest_pur_junit.xml"
                _fh_dir = _btmp.parent / "faulthandler"
                print("  \033[1;36m[pre-controle] PROFIL REFERENCE APPLIQUE (%s)\033[0m : "
                      "basetemp %d car. (>= ref %d), xdist=%s"
                      % (("diff ILLISIBLE traite comme infra: %s" % _etat_diff)
                         if _profil_infra["diff_illisible"]
                         else "infra: " + ", ".join(_profil_infra["fichiers_infra_touches"]),
                         _profil_infra["profondeur_basetemp"],
                         _profil_infra["profondeur_reference"],
                         _turbo), flush=True)
            elif _turbo:
                # LONGUEUR DE CHEMIN (mesure 2026-10-14, 1re reference en turbo sur ce23f35a8) : xdist ajoute
                # `popen-gwN\` (10 car.) au basetemp ; sous le worktree de reference
                # (`...\nokido_proof\ci-reference-<h>\artefacts\<compte>\pytest_basetemp\`), 7 tests qui creent
                # des worktrees et des clones git ont franchi la limite : « fatal: '$GIT_DIR' too big », WinError
                # 183. Le sequentiel, 10 caracteres plus court, passait. `bt` (13 car. de moins que
                # `pytest_basetemp`) rend les chemins turbo PLUS COURTS que les sequentiels.
                _btmp = _btmp.parent / "bt"
                _xml = _btmp.parent / "pytest_pur_junit.xml"
                _fh_dir = _btmp.parent / "faulthandler"
            # Les BLOCS ISOLES sortent du processus principal QUEL QUE SOIT le mode.
            # `_a_part` ne les couvrait pas : il n'existe qu'en turbo, et son motif est
            # tout autre (artefact de capture sous xdist). Deux raisons distinctes
            # d'isoler, deux listes -- les fondre ferait disparaitre un motif.
            _ISOLES = tuple(chemin for chemin, _motif in BLOCS_ISOLES)
            _isoles_presents = [t for t in present if t in _ISOLES]
            _reste = [t for t in present if t not in _ISOLES]
            _a_part = [t for t in _reste if t in _ARTEFACT_CAPTURE] if _turbo else []
            _paralleles = ([t for t in _reste if t not in _ARTEFACT_CAPTURE]
                           if _turbo else _reste)

            # Liste des tests passee par FICHIER (`@`) : voir `_args_depuis_fichier`. Hors du basetemp, que
            # pytest vide au demarrage ; a cote du JUnit, dans le dossier d'artefacts du compte.
            _liste_pur = _btmp.parent / "pytest_pur_tests.txt"
            _env_liste = {}
            _args_tests = []
            _cmd = []
            if _turbo:
                # TURBO INCHANGE : un seul processus xdist, une seule liste. Le decoupage par blocs
                # est sequentiel (lot 2026-11-14) ; le parallelisme reste le mode turbo.
                try:
                    _liste_pur.parent.mkdir(parents=True, exist_ok=True)
                    _args_tests, _env_liste = _args_suite_pure(_paralleles, _liste_pur, _turbo)
                except OSError as _eliste:
                    # Non inscriptible : l'aptitude ci-dessous le dira (meme dossier que le JUnit). Repli sur la
                    # forme en ligne, que le lanceur NOMME (WinError 206) si elle depasse le plafond.
                    print("  [pytest] liste @ non inscriptible (%s) -- arguments en ligne"
                          % type(_eliste).__name__, flush=True)
                    _args_tests = list(_paralleles)
                _cmd = [PY, "-m", "pytest", *_args_tests, *_impacte_args, "-q", "--tb=short",
                        *_options_cache_pytest(_impacte_args), "--basetemp=%s" % _btmp,
                        "--junitxml=%s" % _xml, *plug]
                # `--capture=no` est INCOMPATIBLE avec xdist : ne pas le passer ici. Le
                # verdict continue de se lire sur le JUnit, ecrit par pytest AVANT la
                # fermeture des flux — c'est deja la parade retenue le 2026-08-26, elle
                # couvre donc le besoin que `--capture=no` couvrait.
                _cmd += ["-p", "xdist", "-n", str(_workers_turbo(getattr(a, "turbo_workers", None))),
                         "--dist=loadfile"]
                if _has("pytest_timeout"):
                    _cmd += ["--timeout=30"]
                try:
                    _xml.unlink()        # jamais juger sur le rapport du run precedent
                except OSError:  # muet-ok : absent = l'etat voulu est deja atteint
                    pass
            else:
                # HORS TURBO : la suite pure est DECOUPEE en blocs (lot 2026-11-14). Chaque bloc a
                # son propre pytest et son propre JUnit ; un bloc tue n'emporte plus la preuve des
                # autres. Le lanceur de blocs ecrit la liste de chaque bloc lui-meme.
                try:
                    _liste_pur.parent.mkdir(parents=True, exist_ok=True)
                except OSError as _eliste:
                    print("  [pytest] dossier d'artefacts non inscriptible (%s) -- l'aptitude "
                          "ci-dessous le dira" % type(_eliste).__name__, flush=True)
            # APTITUDE AVANT VERDICT. Mesure 2026-09-03 : lance par le hub (compte
            # de service), pytest a rendu 7 731 « failed on setup » et 30 929 refus
            # d'acces — la suite n'a RIEN execute, et le resume affichait pourtant
            # « pytest ❌ / NE PAS pousser ». Deux torts en un : on juge ce qu'on n'a
            # pas pu lancer, et on impute au depot un defaut d'environnement. Un gate
            # qui crie a faux finit desarme. Le verdict reste BLOQUANT — on ne publie
            # pas sans avoir teste — mais il dit « non execute », pas « en echec ».
            # Bail CI_REFERENCE pris SUR la pile de main() : rendu par le `with` de main() sur toute
            # sortie (exception, Ctrl-C), et au plus tot par _rendre_bail() apres la suite.
            if (getattr(a, "reference", None) is None) and _profil_infra["bail_requis"]:
                _pris = _prendre_bail(_bail_precontrole(
                    "Pre-controle turbo (%s)" % (
                        "diff illisible" if _profil_infra["diff_illisible"]
                        else ", ".join(_profil_infra["fichiers_infra_touches"]))))
                print("  [pre-controle] bail de priorite : %s" % _dire_bail(_pris), flush=True)
            _bt = _btmp
            _blocs = {}
            _bilans = {}
            _inapte = ""
            try:
                _bt.mkdir(parents=True, exist_ok=True)
                _sonde = _bt / (".aptitude_%d" % os.getpid())
                _sonde.write_text("x", encoding="utf-8")
                _sonde.unlink()
            except OSError as _e:
                _inapte = "%s: %s" % (type(_e).__name__, str(_e)[:120])
            if _inapte:
                print("  ⚠ NON EXECUTE : %s n'est pas inscriptible sous ce compte "
                      "(%s). La suite ne peut pas demarrer : ce resultat n'est ni "
                      "vert ni rouge. Relancer ci_local depuis une console OWNER."
                      % (_bt.name, _inapte), flush=True)
                if _demande("pytest"):
                    results.append(("pytest (suite pure) [NON EXECUTE — compte inapte]", False))
                _verdict, _nom = True, ""
            else:
                _telemetrie("avant: suite pure")
                _n_vieux = _ranger_vols_precedents(_fh_dir)
                if _n_vieux:
                    print("  [vol] %d journal(aux) de runs precedents ranges dans %s"
                          % (_n_vieux, _fh_dir / "precedents"), flush=True)
                # 09/12 (decision owner, 3 CI aveugles en 24 h) : le turbo passe par les SHARDS isoles (blocs
                # paralleles, un pytest + un JUnit + un basetemp chacun) ; un worker mort ne fige plus toute la
                # suite. L'ancien controleur xdist unique reste joignable : NOKIDO_CI_TURBO_XDIST=1.
                if _controleur_xdist(_turbo):
                    _nom, _verdict, _coupables_figes = _suite_avec_reprise(lambda _c: _run(
                        "pytest (suite pure)%s" % (" [turbo]" if _turbo else ""),
                        _c, blocking=True,
                        env={"PYTHONPATH": str(ROOT / "app"),
                             "LAFORGE_SQLITE_BUSY_MS": "9000",
                             "NOKIDO_FAULTHANDLER_DIR": str(_fh_dir),
                             "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", **_env_liste, **_impacte_env},
                        # 10/11 : un worker mort fige le controleur xdist A VIE -> arreter et NOMMER.
                        veilleur=(300, lambda _d=_fh_dir: _diag_worker_mort(_d))),
                        _cmd, lambda: _run.__dict__.get("dernier"),
                        avant=lambda: _ranger_vols_precedents(_fh_dir),
                        # seul un os._exit PROUVE compte ici : quand xdist plante, il arrete ses autres workers en
                        # plein test (« sans os._exit ») -- les accuser fabriquerait de faux coupables.
                        diag_mort=lambda: (lambda _d: _d if _d and "(os._exit)" in _d else None)(
                            _diag_worker_mort(_fh_dir)))
                    # Pre-vol 4 (R1) : depuis l'integration des blocs ce _run est seul dans sa
                    # branche ; l'echantillon commun plus bas n'est pas un VOISIN direct.
                    _telemetrie("apres: suite pure [turbo]")
                else:
                    # HORS TURBO : un bloc = un pytest = un JUnit. Le verdict du gate est
                    # l'agregat `verdict_suite` ; un bloc tue vaut TIMEOUT/UNKNOWN, jamais PASS.
                    _nom = "pytest (suite pure)"
                    _verdict = True
                    if _demande(_nom):
                        _blocs_purs = _decouper_blocs(_paralleles)
                        print("  [pytest] %d fichier(s) -> %d bloc(s) de <= %d "
                              "(NOKIDO_CI_TAILLE_BLOC)"
                              % (len(_paralleles), len(_blocs_purs), _taille_bloc()),
                              flush=True)
                        _shards, _resa = _reserver_ram_suite(_shards_suite_pure(_turbo), attente_max_s=15.0)
                        if _shards > 1:
                            print("  [shards] %d bloc(s) en %d processus pytest isoles (JUnit et basetemp par bloc)"
                                  % (len(_blocs_purs), _shards), flush=True)
                        # CI-RAM-SHARD-002 : meme 1 shard ne tient pas -> NON lancee, BLOQUANT ; sinon lancee puis
                        # la reservation est rendue (decision isolee pour etre jouee par un NR).
                        _v_ram, _n_ram, _res_blocs = _jouer_suite_pure_sous_ram(
                            _shards, _resa,
                            lancer=lambda _n: _lancer_blocs_suite_pure(
                                ROOT, _blocs_purs, _btmp.parent, _btmp, plug,
                                {"PYTHONPATH": str(ROOT / "app"),
                                 "LAFORGE_SQLITE_BUSY_MS": "9000",
                                 "NOKIDO_FAULTHANDLER_DIR": str(_fh_dir),
                                 "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", **_impacte_env},
                                nom=_nom, timeout=30, args_extra=_impacte_args,
                                veilleur=(300, lambda _d=_fh_dir: _diag_worker_mort(_d)),
                                fusion=_xml, paralleles=_n,
                                collecter=_collecter_attendus),
                            rendre=_rendre_ram_suite, inconclus=_INCONCLUS, results=results)
                        if not _shards:
                            _verdict, _nom = _v_ram, _n_ram
                        else:
                            _PREUVE_TESTS.clear()
                            _PREUVE_TESTS.update(_res_blocs)
                            _blocs = dict(_res_blocs["blocs"])
                            _bilans = dict(_res_blocs["bilans"])
                            _verdict = _res_blocs["verdict"]
                    else:
                        _nom = _NON_DEMANDE
                _telemetrie("apres: suite pure")
                _rapporter_faulthandler(_fh_dir)
                try:
                    import forge_vol_worker as _vol
                    _vol.rapporter(_fh_dir)
                except Exception as _evol:  # noqa: BLE001 - un rapport ne decide jamais du verdict
                    print("  [vol] rapport impossible (%s)" % type(_evol).__name__)
                _dernier_principal = dict(_run.__dict__.get("dernier") or {})
                if _turbo and _a_part:
                    # Second processus, sequentiel et SANS capture : les fichiers que
                    # l'artefact Windows rend illisibles en parallele. Le gate n'est
                    # vert que si les DEUX passent — sauter ce run rendrait le mode
                    # turbo plus rapide en ne testant simplement pas tout.
                    _xml2 = _btmp.parent / "pytest_pur_junit_apart.xml"
                    _cmd2 = [PY, "-m", "pytest", *_a_part, "-q", "--tb=short",
                             "-p", "no:cacheprovider", "--basetemp=%s" % _btmp,
                             "--junitxml=%s" % _xml2, *plug, "--capture=no"]
                    if _has("pytest_timeout"):
                        _cmd2 += ["--timeout=30"]
                    # Trouve NU par le NR d'atteignabilite : ce bloc turbo
                    # n'etait pas encadre. Je n'avais cable que les deux
                    # frontieres que je croyais exister.
                    _telemetrie("avant: fichiers hors parallele")
                    _n2, _v2 = _run("pytest (fichiers hors parallele)", _cmd2,
                                    blocking=True,
                                    env={"PYTHONPATH": str(ROOT / "app"),
                                         "LAFORGE_SQLITE_BUSY_MS": "9000",
                                         "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"})
                    _telemetrie("apres: fichiers hors parallele")
                    _verdict = _verdict and _v2
            # ---- LA PREUVE EST PAR BLOC ---------------------------------------
            # Chaque bloc isole tourne dans SON processus avec SON rapport. Le gate
            # reste aussi exigeant : ces fichiers sont joues INTEGRALEMENT et leur
            # verdict compte autant que celui de la suite. Ce qui change, c'est
            # qu'un fichier coupe n'emporte plus que le sien.
            if _nom and _nom != _NON_DEMANDE:
                _verdict, _blocs_f, _bilans_f = _issue_suite_fusionnee(
                    _turbo, _verdict, _xml, _dernier_principal)
                _blocs.update(_blocs_f)
                _bilans.update(_bilans_f)
                for _i, _chemin in enumerate(_isoles_presents, 1):
                    _xmli = _btmp.parent / ("pytest_isole_%d_junit.xml" % _i)
                    try:
                        _xmli.unlink()   # jamais juger sur le rapport du run precedent
                    except OSError:  # muet-ok : absent = l'etat voulu est atteint
                        pass
                    _cmdi = [PY, "-m", "pytest", _chemin, "-q", "--tb=short",
                             "-p", "no:cacheprovider", "--basetemp=%s" % _btmp,
                             "--junitxml=%s" % _xmli, *plug, "--capture=no"]
                    if _has("pytest_timeout"):
                        _cmdi += ["--timeout=30"]
                    _telemetrie("avant: %s" % _chemin)
                    _ni, _vi = _run("pytest [isole] %s" % os.path.basename(_chemin),
                                    _cmdi, blocking=True,
                                    env={"PYTHONPATH": str(ROOT / "app"),
                                         "LAFORGE_SQLITE_BUSY_MS": "9000",
                                         "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"})
                    # Pris AVANT le `continue` : un bloc non demande encadre quand
                    # meme le suivant, et un trou dans la serie se lirait comme une
                    # panne de la sonde.
                    _telemetrie("apres: %s" % _chemin)
                    if _ni == _NON_DEMANDE:
                        continue
                    _di = _run.__dict__.get("dernier") or {}
                    _bilans[_chemin] = _lire_junit(_xmli)
                    _blocs[_chemin] = verdict_bloc(_di.get("rc"), _di.get("sortie"),
                                                   _bilans[_chemin],
                                                   bool(_di.get("delai_depasse")))
                    _verdict = _verdict and _vi
            if _blocs:
                _agg = verdict_suite(_blocs)
                for _b, _v in _agg["blocs"].items():
                    print("  [bloc] %-52s %s" % (_b[:52], _v), flush=True)
                if _agg["etat"] == "SUITE_INCOMPLETE":
                    print("  SUITE_INCOMPLETE : %d bloc(s) sans preuve (%s). Une suite "
                          "incomplete n'est JAMAIS verte -- on ne publie pas ce qu'on "
                          "n'a pas mesure, et un bloc coupe n'est pas un bloc en echec."
                          % (len(_agg["sans_preuve"]), ", ".join(
                              os.path.basename(_s) for _s in _agg["sans_preuve"])),
                          flush=True)
                # LE VERDICT SE CHIFFRE. Sans ces nombres, « pytest OK » ne dit ni
                # sur quel arbre, ni combien de cas ont reellement tourne.
                _bp = bilan_preuve(_blocs, _bilans, _absents, _sha_courant())
                if _bp.get("incoherence"):
                    print("  ❌ PREUVE INCOHERENTE : %s -- gate BLOQUANT" % _bp["incoherence"], flush=True)
                    _verdict = False
                if _selection is not None and _selection["mode"] != "TOUT":
                    # Une partielle ne peut pas rendre SUITE_COMPLETE : ce serait le
                    # faux vert parfait — vert sur ce qu'on a choisi de jouer. Elle
                    # porte son denominateur, comme toute borne de ce depot.
                    _bp["etat"] = "SUITE_PARTIELLE"
                    _bp["selection"] = {k: _selection[k] for k in
                                        ("total", "ecartes", "raison", "modules_touches")}
                global _ETAT_SUITE
                _ETAT_SUITE = _bp["etat"]
                print("  [preuve] sha=%s  executes=%d  skipped=%d  echecs=%d  "
                      "erreurs=%d  timeouts=%d  blocs_sans_preuve=%d  "
                      "declares_absents=%d  etat=%s"
                      % (_bp["sha"][:12], _bp["executes"], _bp["skipped"],
                         _bp["echecs"], _bp["erreurs"], len(_bp["timeouts"]),
                         len(_bp["sans_preuve"]), len(_bp["declares_absents"]),
                         _bp["etat"]), flush=True)
                # CE QUI N'EST PAS DANS LE SHA ET ENTRE POURTANT DANS LE VERDICT.
                # Sans cette ligne, deux runs du meme commit qui divergent ne se
                # comparent qu'a la main : c'est ce qui a coute une heure le
                # 2026-09-14, pour un `MEMORY.md` reecrit entre les deux.
                try:
                    _ctx = empreinte_contexte()
                    print("  [contexte] compte=%s  python=%s  angles_morts=%d"
                          % (_ctx["compte"], _ctx["interpreteur"],
                             len(_ctx["NON_COUVERT"])), flush=True)
                    for _n, _d in _ctx["postes"].items():
                        print("    %-26s %-10s %s"
                              % (_n[:26], _d["etat"],
                                 str(_d["empreinte"])[:16]), flush=True)
                except Exception as _ec:  # noqa: BLE001
                    # L'observabilite ne casse jamais le gate -- mais elle ne se
                    # tait pas non plus : un contexte absent se lirait « rien a
                    # signaler », ce qui est precisement le defaut combattu ici.
                    print("  [contexte] NON MESURE (%s) — deux verdicts de ce "
                          "sha ne seront pas comparables" % type(_ec).__name__,
                          flush=True)
                # CONTROLE POSITIF DU PRODUCTEUR, execute en production. Le chemin
                # « rc nul + rapport absent -> UNKNOWN » n'est emprunte par aucun
                # run spontanement : on le fabrique, avec les fonctions reelles.
                _ap = auto_preuve(_btmp)
                print("  [auto-preuve] %s%s"
                      % (_ap["etat"],
                         (" — " + _ap["motif"]) if _ap.get("motif") else ""),
                      flush=True)
                if _ap["etat"] == "DEFAUT":
                    # L'instrument qui juge tous les autres gates ne distingue
                    # plus une preuve d'une absence de preuve. Aucun verdict de ce
                    # run ne peut etre tenu pour fiable -- y compris un vert.
                    print("  ⚠ L'INSTRUMENT DE PREUVE NE DISTINGUE PLUS : le "
                          "verdict de ce run ne vaut rien, quel qu'il soit.",
                          flush=True)
                    _verdict = False
                elif _ap["etat"] == "NON EXECUTABLE":
                    # Ni vert ni rouge : on n'a pas pu verifier l'instrument. On
                    # le DIT -- un controle muet se lit comme un controle passe.
                    print("  [auto-preuve] le chemin negatif n'a PAS ete observe "
                          "sur ce run ; ne pas lire son silence comme une preuve.",
                          flush=True)
                # L'agregat ne peut que DURCIR : il n'a aucun chemin qui rende vert
                # ce que le gate tenait pour rouge.
                _verdict = _verdict and not _agg["bloquant"]
            # `_nom` vient de `_run`, qui a deja consulte la selection : quand le gate
            # n'est pas demande il rend la sentinelle. Le test la nomme pour que la
            # couverture soit VISIBLE, et pas seulement vraie par effet de bord.
            if _nom and _nom != _NON_DEMANDE:
                results.append((_nom, _verdict))
            _rendre_bail()
        else:
            print("\n\033[90m[skip] aucun test whitelist présent\033[0m")

    # ── pip-audit (WARN) : supply-chain CVE sur deps installées
    if _has("pip_audit"):
        # CACHE EXPLICITE — sans lui, ce gate n'a JAMAIS rien mesure.
        # Mesure 2026-09-06 : sous le compte des jobs, HOME vaut C:\Users\Default, donc
        # pip-audit tente `C:\Users\Default\AppData\Local\pip-audit\Cache` et meurt en
        # FileNotFoundError AVANT le premier paquet. Duree observee : 1,4 s -- impossible
        # pour un audit OSV de plusieurs centaines de paquets, et c'est ce chiffre qui a
        # trahi la panne. Le gate etant `warn`, son rc non nul passait pour un simple
        # avertissement : un domaine pourtant declare CRITIQUE (_DOMAINES_CRITIQUES) n'a
        # jamais eu de verdict, et personne ne l'a vu.
        _cache_audit = ROOT / "sandbox" / "pip_audit_cache"
        try:
            _cache_audit.mkdir(parents=True, exist_ok=True)
        except OSError as _e_cache:
            print("[pip-audit] cache non creable (%s) : l'audit dira lui-meme s'il a pu "
                  "mesurer" % type(_e_cache).__name__)
        # TROIS ETATS, pas deux : MESURE+sain -> PASS · MESURE+CVE -> WARN/FAIL ·
        # PAS MESURE -> UNKNOWN. `pip-audit` rend 1 pour les deux derniers, donc on
        # lit sa SORTIE. Sans ca il affichait ✅ sans avoir audite un seul paquet.
        # BORNE : 300 s. Elle est PREVENTIVE et non curative -- contrairement a ce que
        # j'ai d'abord ecrit : mesure du 2026-09-09, ce gate finit en UNKNOWN presque
        # aussitot sous ce compte (pas d'egress), il ne consommait PAS les 18 minutes
        # qu'on lui a attribuees a tort. La borne reste juste : sur un compte AYANT du
        # reseau, un audit de 226 paquets peut durer, et le budget du job est de 20 min.
        # La mesure DEPORTEE le supplee juste apres, avec sa date -- c'est elle le
        # verdict, pas l'attente.
        results.append(_run("pip-audit",
                            [PY, "-m", "pip_audit", "--progress-spinner=off",
                             "--cache-dir", str(_cache_audit)],
                            blocking=False, timeout_s=300,
                            motifs_non_mesure=(
                                "NewConnectionError",
                                "Max retries exceeded",
                                "Failed to establish a new connection",
                                "requests.exceptions.ConnectionError",
                                "Failed to read from cache directory")))
        # La mesure DIRECTE a echoue (compte sans egress) : on juge alors la mesure
        # DEPORTEE. Ce n'est un suppleant que s'il est FRAIS -- et on le NOMME avec sa
        # date, au lieu de declarer un suppleant de principe. `.github/workflows/
        # ci-selfhosted.yml` n'en est pas un : il INSTALLE pip-audit sans jamais le
        # lancer (mesure 2026-09-07).
        if _INCONCLUS and _INCONCLUS[-1][0] == "pip-audit":
            _frais, _detail = _mesure_pip_audit_deportee()
            if _frais:
                _INCONCLUS[-1] = ("pip-audit", False, _detail)
                print("  ↳ mesure directe impossible sous ce compte ; %s" % _detail)
            else:
                print("  ↳ et AUCUNE mesure deportee exploitable : %s" % _detail)
    else:
        print("\n\033[90m[skip] pip-audit absent — pip install pip-audit\033[0m")

    # ── gitleaks (WARN) : gitleaks.yml
    if which("gitleaks"):
        results.append(_run("gitleaks", ["gitleaks", "detect", "--source", ".", "--no-banner", "--redact"], blocking=False))
    else:
        print("\n\033[90m[skip] gitleaks absent (pre-commit secret-guard couvre déjà)\033[0m")

    # ══ opt-in : jobs dispatch-only des workflows ══════════════════════════════
    # ── integration (WARN) : ci-selfhosted job integration
    if a.integration and _has("pytest"):
        results.append(_run(
            "intégration (hub/e2e)",
            [PY, "-m", "pytest", "tests/", "-q", "-k", "integration or hub or e2e", "--timeout=60"],
            blocking=False, env={"PYTHONPATH": str(ROOT / "app")}))

    # ── ui-acceptance : contrat forge_ui_campaign sur web_hub :7400.
    #    Playwright headless + login (LAFORGE_ADMIN_TOKEN via env runner ; vault si runner=owner).
    #    exit 1 du script = contrat rouge. Requiert :7400 up + python py314.
    #
    # AUTO-DETECTION (2026-09-09). Ce gate figure dans `_DOMAINES_CRITIQUES` et etait
    # pourtant garde derriere `--ui-gate`, un drapeau que la CI standard ne passe
    # jamais : il ne tournait DONC JAMAIS. Le domaine le plus visible du systeme
    # n'etait mesure par personne, et le registre de vitalite criait son anergie sans
    # bloquer. Un vert par absence est pire qu'un rouge : il ressemble a un verdict.
    # Mesure du jour : :7400 LISTENING, GET /health 200 en 18 ms, GET / 401 (middleware
    # actif). Le gate POUVAIT tourner ; rien ne le demandait.
    #
    # DEUX REGIMES, volontairement distincts :
    #   --ui-gate explicite -> BLOQUANT, comme avant : la demande engage.
    #   auto-detection      -> NON BLOQUANT, il OBSERVE. Ce gate a un historique
    #                          (« 4 runs rouges sur 8, checkout en echec ») et on
    #                          observe avant d'enforcer, comme pour `anatomie` --
    #                          un gate promu bloquant d'emblee se fait desarmer.
    # Ce gate n'emprunte pas `_run` (il pilote un sous-processus Playwright), donc le
    # selecteur ne l'atteint pas tout seul : il le consulte explicitement. C'est le
    # SEUL gate dans ce cas, et c'est precisement lui que `--only ui-acceptance` sert
    # a lancer depuis le workflow -- l'oublier ici viderait le correctif de son objet.
    _ui_demande = bool(_ONLY) and _demande("ui-acceptance")
    _ui_auto = False
    # `a.fast` et NON `partiel` : ce dernier est le parametre de `_summary`, pas une
    # variable de `main`. Pose ici le 2026-09-09, il levait un NameError qui tuait
    # `main()` dans son cas nominal -- invisible au parse, invisible aux NR qui ne
    # traversent pas le point d'entree, et masque par le fait que la CI de reference
    # qui l'a « valide » tournait sur un sha ANTERIEUR a son commit. Meme ambiguite
    # d'ancre que la greffe du 2026-09-08, posee dans `_summary` au lieu de `main` :
    # les deux fonctions se ressemblent, et l'ancre seule ne dit pas laquelle on vise.
    if not a.ui_gate and not _ui_demande and not a.fast:
        _ui_ok, _ui_motif = _webhub_repond()
        _ui_auto = _ui_ok
        if not _ui_ok:
            print("\n\033[90m[skip] ui-acceptance : interface injoignable (%s) — "
                  "NON MESURE, ce n'est pas un succes\033[0m" % _ui_motif)
    _ui_auto_permis = os.environ.get("LAFORGE_UI_AUTO", "1").strip() != "0"
    _lancer_ui, _ui_pourquoi = _ui_doit_tourner(
        bool(a.ui_gate), _ONLY, _ui_demande, _ui_auto, bool(a.fast), _ui_auto_permis)
    if not _lancer_ui and (_ui_auto or _ONLY):
        print("\n\033[90m[ui-acceptance] non lance — %s\033[0m" % _ui_pourquoi)
    if _lancer_ui:
        _laf_py, _laf_src = _python_ui()
        _campagne = ROOT / "tools" / "forge_ui_campaign.py"
        if _campagne.exists() and _laf_py:
            name = "ui-acceptance (contrat web_hub :7400)"
            print(f"\n\033[1;36m── {name} ──\033[0m  (bloquant si disponible)")
            cmd = [_laf_py, "tools/forge_ui_campaign.py"]
            e = dict(os.environ)
            e["PYTHONDONTWRITEBYTECODE"] = "1"
            e["PYTHONIOENCODING"] = "utf-8"
            e["LAFORGE_UI_HEADED"] = "0"
            # PASSE DE CLIC ACTIVEE. Mesure 2026-08-26 : la campagne la laisse ETEINTE
            # par defaut (`if LAFORGE_UI_CLICKS == "1" or "--clicks" in sys.argv`), et le
            # gate ne la demandait pas. Le contrat verifiait donc la PRESENCE de textes,
            # jamais qu'un bouton FASSE quelque chose — sur une interface dont l'owner
            # signalait justement qu'« on ne peut rien saisir ».
            # Sans risque : la campagne enumere les controles, ne clique que ceux qu'elle
            # classe SURS et saute les destructifs (mesure : 4 cliques, 6 sautes — Scan
            # ADB, Shell, Screenshot, « Lancer un swarm »... tous ecartes).
            e["LAFORGE_UI_CLICKS"] = "1"
            # ── COFFRE : ce qui manque au login n'est pas un secret, c'est un CHEMIN ──
            # MESURE 2026-09-17. En `--reference`, ROOT est un worktree DETACHE et
            # `data/` est gitignore : `data/machine_vault.dat` y est ABSENT.
            # `forge_secrets` descend alors sa cascade jusqu'a `os.environ`, ne
            # trouve rien, et la campagne rend AUTH_FAILURE — « on a vu le
            # formulaire de login, pas les pages ». Ca se lit comme un defaut de
            # l'INTERFACE alors que c'est un defaut de LOCALISATION du coffre.
            # Exactement le defaut corrige le 2026-09-16 cote runner GitHub, ou
            # `LAFORGE_VAULT_PATH` avait ete pose en variable de depot ; la CI
            # LOCALE, elle, ne le posait toujours pas.
            # On transmet un CHEMIN, jamais une valeur : le coffre est
            # CRYPTPROTECT_LOCAL_MACHINE, donc tout compte de la machine le
            # dechiffre, et l'override est LECTURE SEULE par construction.
            if not e.get("LAFORGE_VAULT_PATH"):
                _cof = _coffre_de_l_installation()
                if _cof:
                    e["LAFORGE_VAULT_PATH"] = str(_cof)
                    print("  \033[90m[ui] coffre : %s\033[0m" % _cof)
                else:
                    print("  \033[33m[ui] coffre INTROUVABLE — le login du gate "
                          "echouera (AUTH_FAILURE). Ce n'est pas un defaut de "
                          "l'interface, c'est un defaut de chemin.\033[0m")
            # Resoudre ne suffit pas : c'est le SOUS-PROCESSUS qui lance le
            # navigateur. On ne surcharge pas un reglage deja pose par l'appelant.
            if not e.get("PLAYWRIGHT_BROWSERS_PATH"):
                _magasin, _magasin_src = _magasin_playwright()
                if _magasin:
                    e["PLAYWRIGHT_BROWSERS_PATH"] = _magasin
                else:
                    print("  \033[90m[ui] magasin de navigateurs introuvable — %s\033[0m"
                          % _magasin_src)
            _t_ui0 = time.time()
            rc = _executer_gate_ui(cmd, ROOT, e)
            _emettre_temoin_ui(rc, _t_ui0, _ONLY, _ui_demande)
            if rc == 0:
                print("  → OK (CONFORME — contrats UI valides) (rc=0)")
                results.append((name, True))
            elif rc == 2:
                # TROISIEME ETAT, et il ne vaut PAS un vert. MESURE 2026-08-26 :
                # `results.append((..., True))` faisait passer « je n'ai pas pu regarder »
                # pour « le contrat est tenu » — sur un domaine pourtant declare CRITIQUE
                # (`_DOMAINES_CRITIQUES` contient "ui-acceptance"). L'owner signalait une
                # UI cassee pendant que ce gate affichait vert : il n'avait rien juge.
                # Le mecanisme d'inconclusion existait deja quelques lignes plus haut,
                # dans `_run` ; ce chemin-ci ne l'empruntait simplement pas.
                print("  " + _message_unknown_ui(_lire_rapport_ui()))
                _INCONCLUS.append(
                    (name, _gravite_inconclusion(name, a.ui_gate or _ui_demande), None))
                results.append((f"{name} [NON JUGE]", True))
            elif rc == 4:
                # DEGRADE : les routes ont bien ete SERVIES, et elles sont en
                # defaut sur un des quatre signaux que la campagne mesure depuis
                # le 2026-08-29 -- page vide, mot d'erreur rendu, exception JS non
                # benigne, API en 4xx/5xx. Elle les collectait, les imprimait en
                # drapeaux, et les jetait : une page rendant « Traceback » sortait
                # CONFORME, et dix routes sur vingt n'etaient jugees sur rien.
                # OBSERVER AVANT D'ENFORCER, meme discipline que le gate
                # `anatomie` : un gate promu bloquant d'emblee se fait desarmer
                # sur son premier faux positif, et c'est le garde ENTIER qu'on
                # perd, pas seulement son bruit.
                # Mais ce qu'on differe est l'ENFORCEMENT, PAS le signal : la
                # campagne rend un code distinct et un « NON livrable », et le
                # detail par route est imprime tel quel juste au-dessus. Promouvoir
                # ne reecrira rien -- il suffira de lever l'interrupteur, une fois
                # le bruit mesure sur quelques runs reels.
                _degr_bloque = os.environ.get(
                    "LAFORGE_UI_DEGRADE_BLOQUANT", "0").strip() == "1"
                print("  → DEGRADE (rc=4) — des routes ont ete servies "
                      "et sont en defaut : page vide, mot d'erreur rendu, "
                      "exception JS ou API>=400. Detail route par route au-dessus."
                      + ("" if _degr_bloque else
                         " OBSERVATION : ce gate ne fait pas encore rougir ce run "
                         "(LAFORGE_UI_DEGRADE_BLOQUANT=1 pour l'enforcer)."))
                results.append((name, False) if _degr_bloque
                               else (f"{name} [DEGRADE - OBSERVATION]", True))
            elif rc == 5:
                # CINQUIEME ETAT (cliquet du 2026-09-16, soir). Le defaut EXISTE
                # mais ne se reproduit pas a chaque passe : cinq passes de la
                # campagne ont rendu cinq compositions du verdict, et une route
                # est sortie du defaut sans que rien n'ait ete corrige.
                #
                # Il ne devient PAS vert pour autant -- « parfois casse » n'est
                # pas « conforme », et se servir des passes pour faire
                # disparaitre un defaut echangerait un faux rouge contre un faux
                # vert. Ce qui change, c'est ce qu'on DEMANDE ensuite : un
                # defaut stable se corrige sur le champ, un defaut intermittent
                # se documente d'abord (log, horodatage, charge) parce qu'un
                # fait TEMPOREL ne se diagnostique pas sur une lecture unique.
                _int_bloque = os.environ.get(
                    "LAFORGE_UI_INTERMITTENT_BLOQUANT", "0").strip() == "1"
                print("  → INTERMITTENT (rc=5) — des routes sont en defaut sur "
                      "CERTAINES passes seulement ; le taux (k/n) est imprime "
                      "au-dessus. NON livrable, mais a instruire par un LOG "
                      "avant toute correction."
                      + ("" if _int_bloque else
                         " OBSERVATION : ce gate ne fait pas encore rougir ce run "
                         "(LAFORGE_UI_INTERMITTENT_BLOQUANT=1 pour l'enforcer)."))
                results.append((name, False) if _int_bloque
                               else (f"{name} [INTERMITTENT - OBSERVATION]", True))
            elif rc == 3:
                # QUATRIEME ETAT, et c'est le cliquet du 2026-09-16. Distinct du
                # rc=2 : la, le service ne repondait pas ; ici il repond tres bien
                # et c'est le GATE qui n'a pas pu s'authentifier. Les routes ont
                # donc affiche le formulaire de login, pas les pages demandees --
                # ni contrat tenu, ni contrat viole : RIEN n'a ete juge.
                # MESURE qui l'a impose (CI de reference du jour, jobs
                # job_f34603d549ba et job_b334189da2bc) : 17 routes sur 20 dans ce
                # cas, et ce gate a rendu VERT « CONFORME ». La campagne ecrivait
                # pourtant INDISPONIBLE dans son rapport -- mais elle sortait en
                # rc=0, et c'est le rc que ce chemin-ci lit. Un vert avec 17 trous
                # ressemble a un verdict, c'est pire qu'un rouge.
                # Le remede se nomme, parce qu'il n'est PAS celui du rc=2 :
                # reparer le login du gate, pas le service.
                print("  → UNKNOWN — login du gate NON etabli, contrat "
                      "NON JUGE (rc=3). Ce n'est pas un succes : on a vu le "
                      "formulaire de login, pas les pages. Verifier "
                      "LAFORGE_ADMIN_TOKEN et le profil de navigateur.")
                _INCONCLUS.append(
                    (name, _gravite_inconclusion(name, a.ui_gate or _ui_demande), None))
                results.append((f"{name} [NON JUGE]", True))
            elif _ui_auto and not a.ui_gate:
                # OBSERVATION : le contrat est viole, on le DIT en toutes lettres, mais
                # on ne fait pas rougir un run qui ne l'avait pas demande. La promotion
                # en bloquant se decidera sur la mesure du bruit, pas d'avance.
                print("  → VIOLÉ (rc=1) — contrat UI non tenu. OBSERVATION : ce gate "
                      "s'est declenche par auto-detection, il ne bloque pas encore ce "
                      "run. Relancer avec --ui-gate pour un verdict engageant.")
                results.append((f"{name} [OBSERVATION]", True))
            else:
                print("  → FAIL (VIOLÉ — contrat UI non tenu sur interface disponible) (rc=1)")
                results.append((name, False))
        else:
            # TROIS ETATS, PAS DEUX. « A ou B absent » confondait trois causes
            # (script absent · interpreteur absent · HOME etranger) sous un seul mot,
            # et ne nommait AUCUN chemin : indiagnosticable depuis un log de CI.
            if not _campagne.exists():
                _quoi = "tools/forge_ui_campaign.py introuvable (%s)" % _campagne
            else:
                _quoi = "interpreteur du gate UI introuvable — %s" % _laf_src
            print("\n\033[90m[skip] ui-acceptance NON MESURE : %s "
                  "(declenchement : %s)\033[0m" % (_quoi, _ui_pourquoi))

    # ── docker build (WARN) : docker-publish.yml (validation Dockerfile, sans push)
    if a.docker:
        if which("docker") and (ROOT / "docker" / "laforge" / "Dockerfile").exists():
            results.append(_run(
                "docker build",
                ["docker", "build", "-f", "docker/nokido/Dockerfile", "-t", "nokido:ci-local", "."],
                blocking=False))
        else:
            print("\n\033[90m[skip] docker ou docker/nokido/Dockerfile absent\033[0m")

    # ── uv build + twine check (WARN) : release.yml job build
    if a.release_build:
        if which("uv"):
            results.append(_run("uv build", ["uv", "build"], blocking=False))
            dist_files = [str(p) for p in (ROOT / "dist").glob("*")] if (ROOT / "dist").exists() else []
            if which("uvx") and dist_files:
                results.append(_run("twine check", ["uvx", "twine", "check", *dist_files], blocking=False))
        else:
            print("\n\033[90m[skip] uv absent — pip install uv\033[0m")

    # ── build-dist pyarmor (WARN) : ci-selfhosted job build-dist
    if a.build_dist:
        if (ROOT / "tools" / "build_dist.py").exists():
            results.append(_run(
                "build-dist (pyarmor)",
                [PY, "tools/build_dist.py", "--backend", "pyarmor", "--mode", "groups"],
                blocking=False))
        else:
            print("\n\033[90m[skip] tools/build_dist.py absent\033[0m")

    return _summary(results, args=a)


def _verdict_sans_mesure(n_resultats: int, only) -> tuple:
    """(rc, motif) — NE RIEN AVOIR MESURE N'EST PAS UN SUCCES.

    MESURE 2026-09-09 (job_9b956666182d) : `ci_local.py --only ui-acceptance` a rendu
    rc=0 avec un resume VIDE et « Tous les gates bloquants passent ». Zero gate
    execute, zero mesure, verdict de succes -- le gate UI n'avait pas pu demarrer
    (`forge_ui_campaign.py ou python py314 absent`, le compte du job ayant
    HOME=C:/Users/Default). Une generation STABLE a meme ete produite sur ce vide.

    C'est le « vert par absence » que le corps combat partout, fabrique par le
    selecteur lui-meme : branche dans le workflow, le job ui-acceptance serait passe
    au vert SANS JAMAIS tester l'interface.

    On ne se mele PAS du cas sans `--only` : un resume vide y releve d'un autre
    probleme, et ce garde ne doit pas changer le comportement par defaut.
    """
    if only and n_resultats == 0:
        return 2, ("aucun gate n'a produit de mesure sous `--only %s` — nom inconnu, "
                   "ou gate incapable de demarrer dans ce contexte. Un run qui ne "
                   "mesure RIEN ne conclut pas." % ", ".join(only))
    return 0, ""


def _summary(results: list[tuple[str, bool]], partiel: bool = False, args=None) -> int:
    # Les gates ecartes par `--only` ne figurent pas au resume : ils n'ont RIEN
    # mesure, et les afficher en vert dirait le contraire. Ils ne sont pas non plus
    # comptes en echec -- on ne leur a simplement rien demande.
    results = [r for r in results if r and r[0] != _NON_DEMANDE]
    _rc_vide, _motif_vide = _verdict_sans_mesure(len(results), _ONLY)
    if _rc_vide:
        print("\n\033[1;31m═══ AUCUNE MESURE ═══\033[0m")
        print("\033[1;31m  %s\033[0m" % _motif_vide)
        print("\033[90m  Aucune generation n'est capturee sur un run qui n'a rien "
              "mesure.\033[0m")
        return _rc_vide
    print("\n\033[1;36m═══ RÉSUMÉ ═══\033[0m")
    failed = [n for n, ok in results if not ok]
    inconclus = {n for n, _b, _s in _INCONCLUS}
    # LE LIBELLE SERT DE CLE, et c'est ce qui a fait afficher VERT un gate NON JUGE
    # le 2026-09-14. `results` porte des suffixes d'etat que `_INCONCLUS` n'a pas :
    # on apparie donc par CLE normalisee, puis on rajoute les libelles complets
    # correspondants. `_cle_garde` existait deja et n'etait employee qu'a un seul
    # des deux sites -- une primitive juste, appliquee a moitie.
    _cles_inconclues = {_cle_garde(n) for n in inconclus}
    inconclus = inconclus | {n for n, _ok in results
                             if _cle_garde(n) in _cles_inconclues}
    for n, ok in results:
        marque = "❔" if n in inconclus else ("✅" if ok else "❌")
        print(f"  {marque} {n}")
    # Un UNKNOWN n'est JAMAIS un succes : on le nomme, toujours.
    for n, bloquant, suppleant in _INCONCLUS:
        if suppleant:
            print(f"\n\033[1;33m  ❔ {n} : non mesure — supplee par {suppleant}\033[0m")
        else:
            print(f"\n\033[1;33m  ❔ {n} : NON MESURE (aucun supplement declare)\033[0m")
    bloquants_inconclus = [n for n, b, _s in _INCONCLUS if b]

    # Vitalite : ce que ce run vient de mesurer met a jour le cliquet ; ce que
    # PERSONNE ne mesure plus depuis _ANERGIE_JOURS se met a crier.
    jour = date.today().isoformat()
    registre = _maj_vitalite(results, _charger_vitalite(), jour)
    # L'ECRITURE du registre est DIFFEREE apres la capture (2026-09-09) : voir plus
    # bas. Le calcul reste ici, l'affichage d'anergie qui suit en depend.
    anergie = _anergiques(registre, jour)
    if _VITALITE_ETAT != "LU":
        # ABSTENTION. Un registre qu'on n'a pas pu lire ne prouve PAS que les gardes
        # se taisent : il prouve qu'on ne sait pas. Declarer l'anergie ici rendrait
        # la CI rouge sur une absence de mesure DE LA MESURE.
        print("\n\033[1;33m  ⚠ vitalite %s (%s) : anergie NON EVALUEE — un registre "
              "illisible n'est pas un corps sans verdict\033[0m"
              % (_VITALITE_ETAT, _VITALITE_SOURCE or "aucun fichier"))
        anergie = []
    elif _VITALITE_FRAICHEUR != "FRESH" or _VITALITE_PERIMETRE != "FULL":
        # SIGNALER sans bloquer. Un registre STALE ne distingue pas « le garde se
        # tait » de « le registre n'a pas ete rejoue » ; un registre PARTIAL ne
        # couvre pas tous les gardes, donc une absence n'y prouve rien.
        print("\n\033[1;33m  ⚠ vitalite fraicheur=%s perimetre=%s (%s) : anergie "
              "SIGNALEE mais NON BLOQUANTE — FRESH n'est pas COMPLETE\033[0m"
              % (_VITALITE_FRAICHEUR, _VITALITE_PERIMETRE,
                 _VITALITE_SOURCE or "?"))
    for cle, ecart, crit in anergie:
        age = "jamais" if ecart < 0 else f"{ecart} j"
        print(f"\n\033[1;33m  💤 {cle} : ANERGIQUE — aucun verdict réel depuis {age}"
              f"{' (domaine CRITIQUE)' if crit else ''}{_anergie_detail(cle)}\033[0m")
    # Vitalite des pipelines officiels (config/pipelines_officiels.json, owner 23/11) :
    # meme principe d'anergie / etat CASSE que les gates de ci_local. Signale, ne bloque pas.
    try:
        try:
            from nokido_agent.app.forge_pipelines_gate import (  # noqa: PLC0415
                enregistrer_invocation_si_reel as _enreg_pipe,
                ligne_anergie_pipelines as _ligne_pipe,
            )
        except ImportError:
            from app.forge_pipelines_gate import (  # noqa: PLC0415
                enregistrer_invocation_si_reel as _enreg_pipe,
                ligne_anergie_pipelines as _ligne_pipe,
            )
        if args is not None and bool(getattr(args, "impacte", False)) and not os.environ.get("CI"):
            _ok_imp = (not failed) and (not bloquants_inconclus)
            _enreg_pipe("ci_impacte", _ok_imp,
                        erreur="" if _ok_imp else f"failed={len(failed)} inconclus={len(bloquants_inconclus)}")
        _lp = _ligne_pipe(jour=jour)
        if _lp:
            print(f"\n\033[1;33m  💤 {_lp}\033[0m")
    except Exception as _e_pipe:  # noqa: BLE001 - jamais bloquant, mais NOMME
        print(f"\n\033[1;33m  ⚠ [pipelines] vitalite non evaluee ({type(_e_pipe).__name__})\033[0m")
    # Un run partiel (--fast) annonce deja qu'il ne mesure qu'une fraction :
    # il NOMME l'anergie mais ne bloque pas dessus.
    _vit_sur = (_VITALITE_ETAT == "LU" and _VITALITE_FRAICHEUR == "FRESH"
                and _VITALITE_PERIMETRE == "FULL")
    anergie_bloquante = ([c for c, _e, crit in anergie if crit]
                         if (not partiel and _vit_sur) else [])

    if failed:
        print(f"\n\033[1;31m{len(failed)} gate(s) bloquant(s) en échec — NE PAS pousser.\033[0m")
        # A3 : la preuve NEGATIVE existe aussi. Ecrite AVANT le return, elle ne
        # masque pas l'echec originel — elle le NOMME dans un artefact portable.
        # EXG-22 (SPEC CI rev5, 12/12) : sur 11 GATE_FAILURE des 08-12/12, la preuve ne disait que le
        # COMPTE -- le nom ne vivait que dans le journal, donc gate fautif ILLISIBLE a posteriori.
        _ecrire_ci_proof("NO_CAPTURE",
                         failure_stage=("GATE_FAILURE: %d gate(s) bloquant(s) : %s"
                                        % (len(failed), ", ".join(failed)))[:300],
                         gates_fautifs=_gates_fautifs(failed, "FAIL"))
        return 1
    if bloquants_inconclus:
        print(f"\n\033[1;31m{len(bloquants_inconclus)} gate(s) CRITIQUE(S) non mesure(s) : "
              f"{', '.join(bloquants_inconclus)}\n  Une absence de mesure sur un domaine "
              f"critique n'est pas un succes. Installer l'outil, ou declarer son "
              f"suppleant dans _SUPPLEANTS.\033[0m")
        _ecrire_ci_proof("NO_CAPTURE",
                         failure_stage="GATE_NON_MESURE: %s"
                                       % ", ".join(bloquants_inconclus)[:100],
                         gates_fautifs=_gates_fautifs(bloquants_inconclus, "NON_MESURE"))
        return 1
    if anergie_bloquante:
        print(f"\n\033[1;31m{len(anergie_bloquante)} gate(s) CRITIQUE(S) ANERGIQUE(S) — "
              f"aucun verdict réel depuis plus de {_ANERGIE_JOURS} j : "
              f"{', '.join(anergie_bloquante)}\n  Un garde qui ne se prononce plus "
              f"n'est pas un garde vert : le relancer, ou le retirer du registre "
              f"({VITALITE.name}) s'il est mort pour de bon.\033[0m")
        _ecrire_ci_proof("NO_CAPTURE",
                         failure_stage="GATE_ANERGIQUE: %s"
                                       % ", ".join(anergie_bloquante)[:100],
                         gates_fautifs=_gates_fautifs(anergie_bloquante, "ANERGIQUE"))
        return 1
    # VERDICT VERT -> point de retour restaurable. Un etat qui passe la CI merite
    # de redevenir atteignable sans qu'on ait a re-deduire « quel commit marchait ».
    # Deux precautions : idempotence par sha (relancer la CI sur le meme etat ne
    # cree pas de doublon), et working tree PROPRE (sinon le sha ne represente pas
    # ce qui vient d'etre teste -- capturer la serait mentir sur l'etat mesure).
    _inscrire_generation(results, partiel)

    # ── LE JOURNAL DU RUN VIENT APRES LA MESURE DU CODE (2026-09-09) ────────────
    # `tests/nr/vitalite_gardes.json` est un fichier SUIVI. L'ecrire AVANT
    # `_inscrire_generation` salissait l'arbre que la capture s'apprete a juger : la
    # CI se retirait a elle-meme le droit de capturer son propre sha.
    #
    # Le defaut est reste invisible parce qu'une ACL le masquait : dans l'arbre
    # principal `tests/nr/` n'est pas inscriptible par les comptes sandbox, donc
    # l'ecriture echouait et la mesure partait dans `sandbox/vitalite_en_attente/`
    # (non suivi). L'arbre restait propre PAR ACCIDENT. T0 l'a rendu systematique --
    # le worktree de reference vit sous `sandbox/`, ou `tests/nr/` EST inscriptible :
    # 16 gates verts, 8599 tests sans echec, et « 1 fichier(s) SUIVI(s) modifie(s) —
    # pas de capture » (mesure du 2026-09-09 sur e20ab0182).
    #
    # L'ordre juste decoule du SENS : la generation date le CODE teste, le registre
    # date le RUN. Un instrument ne modifie pas ce qu'il mesure avant de l'avoir
    # mesure. Garde : tests/nr/test_capture_avant_vitalite_nr.py
    _ecrire_vitalite(registre, partiel)

    if inconclus:
        print(f"\n\033[1;32mTous les gates bloquants passent\033[0m "
              f"\033[1;33m({phrase_non_mesures(_INCONCLUS)})\033[0m")
        _fermeture_si_demandee(args, partiel)
        return 0
    _afficher_chrono()
    print("\n\033[1;32mTous les gates bloquants passent.\033[0m")
    _fermeture_si_demandee(args, partiel)
    return 0


def _fermeture_si_demandee(args, partiel: bool) -> None:
    """Enchaine CI verte -> commit. Le refus est TOUJOURS dit, jamais silencieux.

    Ne change PAS le code de retour de la CI : un commit qui echoue ne rend pas rouge
    un run qui etait vert — il le DIT, et l'etat mesure reste l'etat mesure.
    """
    fichiers = [f.strip() for f in (getattr(args, "commit_fichiers", "") or "").split(",")
                if f.strip()]
    sujet = getattr(args, "commit_si_vert", None)
    # `--reference` a `nargs="?"` : sa presence se lit sur `is not None`, jamais sur
    # la verite de la valeur -- `--reference` seul vaut la chaine vide.
    _ref = getattr(args, "reference", None) is not None
    # Relecture du temoin fige au depart : ce qu'on s'apprete a committer est-il
    # encore ce qui a ete mesure ?
    _bouges, _indetermines = fermeture_encore_valide(_EMPREINTES_FERMETURE, ROOT)
    ok, motif = decider_commit(sujet, fichiers, partiel, ROOT, reference=_ref,
                               bouges=_bouges, indetermines=_indetermines)
    if not ok:
        if sujet:  # demandee mais refusee : le motif doit ETRE LU
            print("\033[1;33m[fermeture] pas de commit — %s\033[0m" % motif)
        return
    print("\033[1;36m[fermeture] %s\033[0m" % motif)
    _fermer_par_commit(sujet, fichiers, getattr(args, "commit_corps", None), ROOT)


# Sorties DECLAREES du protocole de preuve. Liste BLANCHE : tout ce qui n'y figure
# pas fait refuser la capture. On ne « ignore » donc rien -- on declare ce que la
# mesure a le droit de produire, et le defaut reste le refus.
SORTIES_DE_PREUVE = (
    "tests/nr/vitalite_gardes.json",   # registre ecrit par _ecrire_vitalite
    "docs/generations/",               # captures ecrites par _inscrire_generation
    "sandbox/",                        # zone de travail : rapports, junit, basetemp
)


def _lire_porcelain(texte: str) -> list:
    """[(statut, chemin)] depuis `git status --porcelain`, renommages resolus."""
    entrees = []
    for ligne in (texte or "").splitlines():
        if len(ligne) < 4:
            continue
        statut, chemin = ligne[:2], ligne[3:].strip().strip('"')
        if " -> " in chemin:            # R  ancien -> nouveau
            chemin = chemin.split(" -> ", 1)[1]
        entrees.append((statut, chemin))
    return entrees


def classer_modification(statut, chemin) -> str:
    """PRODUIT | PREUVE | INATTENDU — la nature d'une entree de `git status`.

    PRODUIT    fichier suivi hors sortie declaree : c'est l'objet mesure, il ne
               bouge pas, sinon le sha ne represente plus ce qui a ete teste.
    PREUVE     sortie declaree du protocole : la mesure a le DROIT de l'ecrire.
    INATTENDU  fichier non suivi hors sortie declaree : on ne sait pas ce que
               c'est, donc on ne capture pas. Ce troisieme etat est ce qui empeche
               de passer de « tout auto-output est rejete » a « tout ce qui
               RESSEMBLE a un output est accepte ».
    """
    c = (chemin or "").replace("\\", "/").lstrip("./")
    for decl in SORTIES_DE_PREUVE:
        if c == decl or (decl.endswith("/") and c.startswith(decl)):
            return "PREUVE"
    return "INATTENDU" if (statut or "").strip() == "??" else "PRODUIT"


def capture_autorisee(entrees) -> tuple:
    """(autorisee, motif) — l'arbre ne porte-t-il QUE des sorties de la mesure ?

    MESURE 2026-09-09 : quatre CI vertes d'affilee n'ont capture aucun sha. Le
    fichier qui salissait l'arbre de reference etait `tests/nr/vitalite_gardes.json`
    -- LE REGISTRE QUE LA CI VENAIT D'ECRIRE. La procedure de preuve prenait ses
    propres sorties pour une alteration adverse :

        elle mesure un SHA dans un worktree detache
          -> elle y ecrit son registre
            -> `git status` n'est plus vide
              -> elle refuse de capturer ce qu'elle vient de mesurer

    Le critere de sortie de la phase 0 -- un statut FERME PAR COMMIT -- etait donc
    INATTEIGNABLE PAR CONSTRUCTION, quel que soit le code teste. Ce n'etait pas un
    arbre mal prepare : c'etait une erreur de definition de l'objet mesure.
    `git status == clean` est incompatible avec une procedure qui produit ses
    preuves dans son propre worktree.

    Le refus NOMME chaque fichier : une borne doit dire COMBIEN et LESQUELS, pas
    seulement TROP.
    """
    classees = [(classer_modification(s, c), c) for s, c in (entrees or [])]
    bloquants = [(nature, c) for nature, c in classees if nature != "PREUVE"]
    if not bloquants:
        return True, ("%d sortie(s) de preuve, aucune modification du produit"
                      % len(classees))
    return False, ("%d modification(s) hors sortie de preuve declaree : %s"
                   % (len(bloquants),
                      ", ".join("%s [%s]" % (c, n) for n, c in bloquants)))


def capture_depuis_worktree(proof_root, target_sha=None, execution_id=None) -> tuple:
    """(autorisee, motif, contexte) — juge un WORKTREE DE PREUVE, pas l'arbre partage.

    POURQUOI (mesure du 2026-09-11) : `capture_autorisee` lit la racine du POSTE.
    Or cette racine est partagee par Claude, AGY, Codex et la veille, et elle porte
    en permanence des dizaines de fichiers non suivis qui n'ont aucun rapport avec
    le code juge — 119 entrees ce jour-la, dont 72 bloquantes. Un agent qui n'avait
    RIEN pousse empechait donc de capturer le sha d'un commit deja publie et vert.

    Le remede n'est pas d'excuser ces fichiers (liste blanche sans fin, et fausse :
    `tests/nr/_socle_capabilites_comptes.json` est un NON SUIVI qui est LU par un
    test, donc un non-suivi PEUT changer un resultat). Le remede est de changer de
    PERIMETRE : ici, ces fichiers n'existent pas.

    LE GARDE N'EST PAS ASSOUPLI, il est deplace. `capture_autorisee` reste le juge,
    a l'identique — seul l'arbre qu'on lui donne change. Un intrus dans le worktree
    de preuve bloque donc toujours, et c'est ce qui distingue un garde repare d'un
    garde desarme.

    TROIS REFUS DISTINCTS, parce qu'ils n'ont pas le meme sens :
      - arbre absent          : on n'a rien a juger ;
      - HEAD != target_sha    : le juge se trompe de SUJET, pire que pas de juge —
                                un verdict serait attribue a un sha jamais mesure ;
      - HEAD attachee         : une branche BOUGE, donc ce n'est pas un etat
                                immuable et la capture promettrait plus qu'elle ne
                                peut tenir.

    `execution_id` n'est pas utilise pour decider : il est porte dans le contexte
    pour que la preuve reste rattachable a QUI l'a produite (l'identite d'execution
    composite est le P1 suivant, pas celui-ci).
    """
    import subprocess as _sp
    racine = Path(proof_root)
    ctx = {"proof_root": str(racine), "target_sha": target_sha,
           "execution_id": execution_id, "head": None, "detached": None}

    if not racine.is_dir():
        return False, "worktree de preuve absent : %s" % racine, ctx

    def _g(args):
        return _sp.run(["git", "-c", "safe.directory=*", *args], cwd=str(racine),
                       capture_output=True, text=True, errors="replace", timeout=60)

    tete = _g(["rev-parse", "HEAD"])
    if tete.returncode != 0:
        return False, ("worktree de preuve illisible par git : %s"
                       % (tete.stderr or "").strip()[:160]), ctx
    ctx["head"] = tete.stdout.strip()
    # L'arbre voyage avec la preuve : un autre sha du MEME contenu pourra la reprendre (owner 2026-11-10).
    # Illisible -> None, et la reprise ne se fera alors que par le sha.
    _arbre = _g(["rev-parse", "HEAD^{tree}"])
    ctx["tree"] = _arbre.stdout.strip() if _arbre.returncode == 0 else None
    # PROV-GIT-001 : les parents du commit juge voyagent avec la preuve. [] = commit racine MESURE ; illisible -> None.
    _par = _g(["rev-parse", "HEAD^@"])
    ctx["parents"] = _par.stdout.split() if _par.returncode == 0 else None
    ctx["detached"] = _g(["symbolic-ref", "-q", "HEAD"]).returncode != 0

    if target_sha and not ctx["head"].startswith(str(target_sha).strip()):
        return False, ("sha juge different du sha demande : worktree sur %s, demande %s"
                       % (ctx["head"][:12], str(target_sha)[:12])), ctx

    if not ctx["detached"]:
        return False, ("HEAD attachee a une branche : une preuve doit porter un etat "
                       "immuable, or une branche bouge (utiliser --detach)"), ctx

    porcelain = _g(["status", "--porcelain"])
    if porcelain.returncode != 0:
        return False, ("git status illisible dans le worktree de preuve : %s"
                       % (porcelain.stderr or "").strip()[:160]), ctx
    entrees = _lire_porcelain(porcelain.stdout)
    ctx["entrees"] = len(entrees)
    ok, motif = capture_autorisee(entrees)
    return ok, motif, ctx


def verdicts_pour_generation(results, inconclus) -> dict:
    """Traduit les verdicts de gate pour la PREUVE. TROIS etats, jamais deux.

    `_run` rend `True` pour un gate qui n'a PAS PU se prononcer. C'est juste pour
    le code de retour -- une absence de mesure n'est pas un echec du CODE -- mais
    ce booleen ECRASE l'information. Sans relire `_INCONCLUS`, la generation
    inscrivait PASS pour un gate qui n'a rien mesure : le resume disait
    honnetement « non mesure, supplee par... » pendant que la PREUVE disait
    « PASS ». Deux representations du meme verdict, et la preuve retenait la plus
    flatteuse.

    `NON_MESURE` n'est pas invente pour l'occasion : `forge_generation` le
    documente depuis toujours ({suite: "PASS"|"FAIL"|"NON_MESURE"}). Le
    certificateur possedait le vocabulaire et ne s'en servait pas -- ce qui est
    pire qu'un format trop pauvre, parce que rien ne le signalait.

    UN SUPPLEANT NE CONVERTIT PAS EN PASS. Un gate supplee reste NON MESURE : le
    suppleant dit qu'on accepte de ne pas mesurer ici et maintenant, pas que la
    mesure a eu lieu. Confondre les deux, c'est exactement ce que cette fonction
    existe pour empecher.

    Fonction PURE, extraite pour etre eprouvable : la version precedente vivait au
    milieu d'une chaine d'entrees-sorties qu'aucun test ne pouvait traverser, et
    c'est pour cela que le defaut a vecu si longtemps. Releve par un audit externe
    le 2026-09-14 sur le sha b3ed1cc50d5c.
    """
    non_mesures = {n for n, _bloquant, _suppleant in (inconclus or [])}
    return {nom: ("NON_MESURE" if nom in non_mesures
                  else ("PASS" if ok else "FAIL"))
            for nom, ok in results}


def _gates_fautifs(noms, etat: str) -> list:
    """EXG-22 : chaque gate bloquant NOMME dans la preuve, avec son etat brut (jamais converti).

    `results` ne porte que (libelle, ok) : le motif detaille et l'artefact de chaque gate ne sont PAS
    transportes jusqu'ici -- ils sont declares INCONNU plutot que devines (motif = journal du run)."""
    return [{"nom": str(n), "etat": etat, "motif": "INCONNU (journal du run)", "artefact": None}
            for n in (noms or [])]


_EXECUTION_ID_LOCAL = None


def _execution_id_local() -> str:
    """PROV-EXEC-001 (lot C2, correctif 17/12) : identifiant d'execution d'une CI locale lancee SANS
    NOKIDO_EXECUTION_ID. Sans lui la preuve (schema 3, `execution_id` requis) ne serait jamais certifiable. uuid4,
    UN par process (un run = un identifiant). Jamais ecrit dans os.environ : la variable bascule `basetemp_reference`
    et `basetemp_exclusif` en mode preuve."""
    global _EXECUTION_ID_LOCAL
    if not _EXECUTION_ID_LOCAL:
        import uuid as _uuid
        _EXECUTION_ID_LOCAL = str(_uuid.uuid4())
    return _EXECUTION_ID_LOCAL


def _ecrire_ci_proof(process_state, failure_stage=None, ctx=None,
                     target_sha=None, execution_id=None, gates_fautifs=None) -> None:
    """A3 — le verdict devient un ARTEFACT PORTABLE, sur TOUS les chemins de sortie.

    Mesure 2026-09-19 : cette fonction n'etait appelee qu'APRES une capture
    reussie, donc jamais sur un run rouge — `main` rend 1 bien avant. Ses NR
    passaient en l'appelant DIRECTEMENT : fausse couverture de production. Sur
    90 executions, ZERO `ci_proof.json` ecrit, y compris pour un run qui avait
    mesure 10 892 tests et nomme trois blocs coupes. Toute cette information ne
    vivait que dans un journal.

    `ctx` est OPTIONNEL et DECLARE PARTIEL : sans capture on ne connait ni
    `observed_head` ni le nombre d'entrees, et c'est precisement ce qu'il faut
    dire plutot que de laisser croire qu'on a mesure le sujet.

    Ne rougit JAMAIS un run et ne masque JAMAIS l'echec originel : si l'ecriture
    echoue, la cause principale reste l'echec de CI et l'on signale a part.
    """
    import os as _os
    ctx = ctx or {}
    target_sha = target_sha or _os.environ.get("NOKIDO_TARGET_SHA")
    execution_id = execution_id or _os.environ.get("NOKIDO_EXECUTION_ID") or _execution_id_local()
    try:
        from forge_ci_proof import (certifie, ecrire, hash_canonique, hash_contrat,
                                    hash_plan, manifeste)
    except ImportError as e:  # muet-ok : dit juste en dessous
        print("\033[33m  [ci-proof] NON ECRIT (%s) — la preuve reste dans le "
              "journal, donc non portable\033[0m" % type(e).__name__)
        return
    # Resolu A L'APPEL, pas fige a l'import : une globale d'import ne voit pas la
    # configuration effective du run. Et AUCUN repli sur le worktree — `PROOF_DIR`
    # existe precisement pour dissocier la preuve de l'arbre juge (defaut 09/09).
    dossier = _os.environ.get("NOKIDO_PROOF_DIR") or _PROOF_DIR
    if not dossier:
        print("\033[33m  [ci-proof] NON ECRIT : aucun repertoire de preuve "
              "(NOKIDO_PROOF_DIR absent) — on ne replie PAS sur l'arbre juge\033[0m")
        return
    if _os.environ.get("PYTEST_CURRENT_TEST"):
        # P0-A3 : sous pytest, jamais le VRAI repertoire (defaut ou lanceur parent) ; pas de repli.
        def _res(p):
            try:
                return str(Path(p).resolve())
            except (OSError, ValueError):
                return str(p)
        _session = _os.environ.get("NOKIDO_PROOF_DIR_SESSION")
        _interdits = {_res(p) for p in (_PROOF_DIR, _os.environ.get("NOKIDO_PROOF_DIR_LANCEUR")) if p}
        if _session:
            _interdits.discard(_res(_session))
        import tempfile as _tf
        _tmp = _res(_tf.gettempdir())
        _cible = _res(dossier)
        # un dossier temporaire (tmp_path des tests, session conftest) n'est jamais le vrai repertoire
        _sous_tmp = _cible == _tmp or _cible.startswith(_tmp + _os.sep)
        # CI-PROOF-BASETEMP : un bloc de suite pure tourne avec SON --basetemp, souvent hors de gettempdir() ;
        # le tmp_path d'un test y vit, ce n'est pas le vrai repertoire de preuve.
        _bt = _os.environ.get("NOKIDO_PYTEST_BASETEMP")
        if _bt and not _sous_tmp:
            _bt = _res(_bt)
            _sous_tmp = _cible == _bt or _cible.startswith(_bt + _os.sep)
        if _cible in _interdits and not (_sous_tmp and _cible != _res(_os.environ.get("NOKIDO_PROOF_DIR_LANCEUR") or "")):
            print("\033[33m  [ci-proof] NON ECRIT : sous pytest, la cible %s est le "
                  "repertoire de preuve reel — jamais de repli\033[0m" % dossier)
            return
    contrat, illisibles = hash_contrat([ROOT / c for c in _CONTRAT_CI], racine=ROOT)
    # B2 : le lock dit ce qui est REQUIS, la reconciliation dit si l'environnement
    # y correspond. Sans elle, `dependency_lock_hash` affirmerait quelque chose
    # sur un FICHIER. Avec un laforge_py314 PERMANENT partage avec le hub vivant,
    # c'est exactement l'ecart a mesurer.
    _lock_hash, _lock_hash_v2, _match = None, None, None
    # Le DETAIL voyage avec la preuve (2026-10-14) : le runner du poste sortait DIVERGENT sans qu'on puisse dire
    # pourquoi -- l'ecart n'etait qu'imprime, et le journal GitHub n'est lisible qu'apres coup, tronque. Un verdict
    # qui ne nomme pas son ecart oblige a le re-mesurer ailleurs, sous un autre compte, donc a cote.
    _dependances = None
    try:
        from forge_ci_lock import fermeture, hash_lock, hash_lock_v2, lire_lock, reconcilier
        _lock, _motif_lock = lire_lock(_lock_juge())
        if _lock is None:
            _match = "ILLISIBLE"
            print("\033[33m  [ci-lock] %s — environnement NON reconcilie\033[0m"
                  % _motif_lock)
        else:
            _lock_hash = hash_lock(_lock)
            _lock_hash_v2 = hash_lock_v2(_lock)  # PROV-LOCKH-001 : v1 gelee, v2 couvre --hash= et index
            if _ENV_LOCK is not None:
                # CI-ENV-PREUVE-003 : on reconcilie l'env QUI A SERVI, pas celui du process.
                _match, _det = _ENV_LOCK["match"], _ENV_LOCK["details"]
                _det = {"attendus": len(_lock["paquets"]), "ecarts": {}, "manquants": [],
                        "hors_lock": [], **(_det if isinstance(_det, dict) else {})}
            else:
                _match, _det = reconcilier(_lock, fermeture()["paquets"])
            print("\033[90m  [ci-lock] %s — %d attendu(s), %d ecart(s), %d "
                  "manquant(s), %d hors lock\033[0m"
                  % (_match, _det["attendus"], len(_det["ecarts"]),
                     len(_det["manquants"]), len(_det["hors_lock"])))
            for _n, _d in sorted(_det["ecarts"].items())[:8]:
                print("\033[33m     ECART %-26s lock=%-12s installe=%s\033[0m"
                      % (_n, _d["lock"], _d["installe"]))
            for _n in sorted(_det["manquants"])[:8]:
                print("\033[33m     MANQUANT %s\033[0m" % _n)
            if _match != "CONFORME":
                _dependances = {"ecarts": dict(sorted(_det["ecarts"].items())),
                                "manquants": sorted(_det["manquants"]),
                                "hors_lock": len(_det["hors_lock"])}
    except ImportError as _el:  # muet-ok : dit juste au-dessus/au-dessous
        _match = "ILLISIBLE"
        print("\033[33m  [ci-lock] INDISPONIBLE (%s) — environnement NON "
              "reconcilie\033[0m" % type(_el).__name__)
    # Liste BLANCHE prise chez le producteur du vocabulaire, jamais recopiee :
    # une copie en dur ecrasait `SUITE_PARTIELLE` (produit par `--impacte`) en
    # `NON_CERTIFIANT`, confondant « on a choisi de ne jouer qu'un sous-ensemble »
    # avec « on n'a pas pu mesurer ». Une valeur inconnue tombe bien du cote non
    # certifiant : c'est la liste blanche qui le garantit, pas une enumeration.
    from forge_ci_proof import CERTIFICATION_STATES as _ETATS_CERT
    _cert_state = _ETAT_SUITE if _ETAT_SUITE in _ETATS_CERT else "NON_CERTIFIANT"
    if process_state != "CAPTURED":
        # Une suite « complete » sans capture ne certifie rien : l'etat de preuve
        # prime sur l'etat de test, et la contradiction serait declaree sinon.
        _cert_state = "NON_CERTIFIANT" if _cert_state == "SUITE_COMPLETE" else _cert_state
    _extra_tests = {}
    if _PREUVE_TESTS.get("attendus") is not None:
        from forge_ci_proof import etat_arbre as _etat_arbre, extra_test_absent as _extra_ta
        _extra_tests = _extra_ta(_PREUVE_TESTS, _etat_arbre(str(ROOT)))
    # Un seul releve du contexte : le hash complet (compte compris) et sa projection de reprise HORS compte
    # (SPEC_CI_ACCELEREE l.104) decrivent le MEME instant.
    from forge_ci_proof import contexte_reprise as _contexte_reprise
    _ctx_env = empreinte_contexte()
    m = manifeste(
        target_sha=target_sha,
        observed_head=ctx.get("head"),
        observed_tree=ctx.get("tree"),
        observed_parents=ctx.get("parents"),
        process_state=process_state,
        certification_state=_cert_state,
        failure_stage=failure_stage,
        test_plan_hash=hash_plan(PURE_TESTS, BLOCS_ISOLES),
        ci_contract_hash=contrat,
        # A2 : l'empreinte d'environnement REJOINT la preuve. Elle existait et
        # n'etait qu'imprimee — un contexte affiche puis perdu ne permet pas de
        # comparer deux verdicts du meme sha.
        environment_fingerprint=hash_canonique(_ctx_env),
        contexte_reprise_hash=_contexte_reprise(_ctx_env),
        proof_root=ctx.get("proof_root"), execution_id=execution_id,
        dependency_lock_hash=_lock_hash, dependency_match=_match,
        dependency_lock_hash_v2=_lock_hash_v2,
        contrat_illisible=illisibles,
        # D : la telemetrie VOYAGE avec la preuve. Un journal affiche puis perdu
        # ne permet pas de comparer deux runs du meme sha — c'est exactement ce
        # qui manquait pour attribuer les 3 timeouts sur 4 runs.
        extra=({"telemetrie": list(_TELEMETRIE)} if _TELEMETRIE else {})
              | ({"dependances": _dependances} if _dependances else {})
              | ({"env_lock": {k: _ENV_LOCK.get(k) for k in ("cle", "etat", "empreinte", "lock_hash", "duree")}}
                 if _ENV_LOCK else {})
              | ({"gates_fautifs": list(gates_fautifs)} if gates_fautifs else {})
              | _extra_tests or None)
    cible = Path(dossier) / "ci_proof.json"
    ok, motif = ecrire(cible, m)
    if not ok:
        print("\033[33m  [ci-proof] NON ECRIT (%s)\033[0m" % motif)
        return
    _cert, _pourquoi = certifie(m)
    print("\033[90m  [ci-proof] %s — %s/%s plan=%s contrat=%s env=%s%s\033[0m"
          % (cible.name, m["process_state"], m["certification_state"],
             m["test_plan_hash"][:12], m["ci_contract_hash"][:12],
             m["environment_fingerprint"][:12],
             "" if _cert else " — NON CERTIFIANT : %s" % _pourquoi))
    for _i in m.get("incoherences") or []:
        print("\033[33m     INCOHERENCE : %s\033[0m" % _i)
    if m["non_couvert"]:
        print("\033[90m     non couvert : %s\033[0m" % ", ".join(m["non_couvert"]))


def _inscrire_generation(results, partiel: bool, proof_root=None, target_sha=None,
                         tests_root=None) -> None:
    """Inscrit une generation depuis les verdicts de gate, best-effort.

    Ne bloque JAMAIS la CI : une capture qui echoue ne doit pas rougir un run vert.
    Un run partiel (--fast) ne mesure qu'une fraction : il ne pretend pas au STABLE,
    donc on ne capture pas -- une reference batie sur une mesure partielle est un
    faux point sûr.

    ETAPE 4 (2026-09-11) — LE JUGE REGARDE LE BON ARBRE. Jusqu'ici cette fonction
    lisait la racine du POSTE, partagee par Claude, AGY, Codex et la veille. Le
    worktree de preuve existait (P0, commit b8c2c9336) et la capacite de le juger
    aussi (phase 3, 241825864), mais rien ne les CONSOMMAIT : un mecanisme present
    et non cable est une dette de cablage, jamais une securite.

    AUCUN REPLI SUR LA RACINE PARTAGEE. Sans `proof_root`, on ne capture pas et on
    le DIT (`PROOF_ROOT_MISSING`). Un repli silencieux serait le vrai danger :
    il rendrait un verdict certifiant depuis l'arbre partage sans que personne ne
    le voie. Mesure du 2026-09-11 : avec le juge espionne et les 70 bloquants
    neutralises, l'ancien chemin allait jusqu'a inscrire GEN-00013 -- seule une ACL
    l'a arrete. Le faux vert etait donc ATTEIGNABLE, pas theorique.

    ET ON NE CERTIFIE PAS UN ARBRE OU RIEN N'A TOURNE. Tant que les tests
    s'executent ailleurs que dans le worktree juge (c'est le cas aujourd'hui :
    l'execution dans le proof est la phase 7), capturer un sha depuis un arbre
    propre serait PIRE que le blocage actuel -- la CI certifierait un etat qui n'a
    jamais vu passer un test. L'ecart est donc nomme (`TESTS_HORS_PROOF`) au lieu
    d'etre capture.
    """
    if partiel:
        # Un run partiel ne pretend pas au STABLE, mais il laisse une trace : sans
        # elle, « pas de fichier » signifierait a la fois « --fast » et « rien n'a
        # tourne ». La regle « tout chemin de sortie ecrit sa preuve » n'a ainsi
        # AUCUNE exception — et une regle sans exception est un garde plus fort.
        _ecrire_ci_proof("NO_CAPTURE", failure_stage="PARTIAL_RUN: --fast ne "
                         "mesure qu'une fraction, il ne pretend pas certifier")
        return
    try:
        import os as _os

        _proof = proof_root or _os.environ.get("NOKIDO_PROOF_WORKTREE")
        _sha = target_sha or _os.environ.get("NOKIDO_TARGET_SHA")
        _tests = Path(tests_root) if tests_root else ROOT

        if not _proof:
            print("\033[90m  [generation] pas de capture — PROOF_ROOT_MISSING : le juge "
                  "exige un worktree de preuve explicite (NOKIDO_PROOF_WORKTREE), il ne "
                  "retombe jamais sur l'arbre de travail partage\033[0m")
            _ecrire_ci_proof("NO_CAPTURE", failure_stage="PROOF_SETUP_FAILURE: "
                             "NOKIDO_PROOF_WORKTREE absent")
            return

        if Path(_proof).resolve() != _tests.resolve():
            print("\033[33m  [generation] pas de capture — TESTS_HORS_PROOF : les tests ont "
                  "tourne dans %s alors que l'arbre a juger est %s ; certifier un arbre ou "
                  "rien n'a ete execute serait un faux vert\033[0m" % (_tests, _proof))
            _ecrire_ci_proof("NO_CAPTURE", failure_stage="TESTS_HORS_PROOF",
                             target_sha=_sha)
            return

        _ok_capture, _motif_capture, _ctx = capture_depuis_worktree(
            _proof, target_sha=_sha, execution_id=_os.environ.get("NOKIDO_EXECUTION_ID"))
        if not _ok_capture:
            print("\033[90m  [generation] pas de capture — %s\033[0m" % _motif_capture)
            # La preuve NEGATIVE est ecrite : un refus d'identite n'est pas un
            # echec de test, et l'absence d'artefact ne doit plus servir a
            # representer l'echec quand le contrat est de le CONSERVER.
            _ecrire_ci_proof("CAPTURE_REFUSED", failure_stage=_motif_capture[:120],
                             ctx=_ctx, target_sha=_sha,
                             execution_id=_os.environ.get("NOKIDO_EXECUTION_ID"))
            return
        # Une borne doit dire COMBIEN, pas seulement TROP : ce que la trace n'inclut
        # pas est imprime avec la capture.
        _hors = int(_ctx.get("entrees") or 0)
        _ecrire_ci_proof("CAPTURED", ctx=_ctx, target_sha=_sha,
                         execution_id=_os.environ.get("NOKIDO_EXECUTION_ID"))
        sys.path.insert(0, str(ROOT))
        from nokido_agent.app import forge_generation as _gen

        tests = verdicts_pour_generation(results, _INCONCLUS)
        # CAPACITES MESUREES (2026-10-01) : sans elles, une generation ne peut plus se dire
        # meilleure (fitness par capacite, d2ffaf64a). Mesure : forge_bench_beir --capacite.
        r = _gen.capturer_si_absent(tests=tests, capacites=_gen.capacites_mesurees(), agent="CI_LOCAL",
                                    note="capture auto au verdict vert de ci_local")
        if r.get("skip"):
            print(f"\033[90m  [generation] etat deja capture ({r['skip']})\033[0m")
        elif r.get("inscription_differee"):
            # MESUREE mais NON INSCRITE. Ne jamais afficher ce cas comme un succes :
            # l'ACL est une raison legitime de differer, pas de mentir.
            _d = r["inscription_differee"]
            print("\033[33m  [generation] %s MESUREE mais NON INSCRITE — %s\033[0m"
                  % (r["generation"], _d["motif"]))
            print("\033[90m     cible refusee  : %s\033[0m" % _d["cible"])
            print("\033[90m     mesure deposee : %s\033[0m" % _d["depot"])
            print("\033[90m     inscription = chemin gouverne, puis RELECTURE du "
                  "fichier cible pour conclure (jamais l'absence d'erreur)\033[0m")
        else:
            if _hors:
                # « non suivie(s) » n'est pas un detail de style : ces entrees sont
                # tolerees PARCE QUE ce sont des sorties declarees, mais elles ne
                # sont dans AUCUN commit. Une borne dit COMBIEN et de QUOI, sinon la
                # trace ne dit pas ce qu'elle n'inclut pas.
                print("\033[90m  [generation] %d entree(s) non suivie(s) toleree(s) dans "
                      "l'arbre juge (sorties declarees, dans aucun commit)\033[0m" % _hors)
            print(f"\033[1;32m  [generation] {r['generation']} inscrite "
                  f"({r['statut']})\033[0m")
    except Exception as _e:  # noqa: BLE001 - la capture ne rougit jamais un run vert
        # Le TYPE seul ne dit pas ce qui etait inaccessible : trois runs de suite ont
        # repete « PermissionError » sans jamais nommer le fichier refuse. Un echec
        # se NOMME -- type, chemin, errno -- sinon il faut le re-instruire a chaque
        # fois. Chemin d'erreur muet, paye le 2026-09-07.
        _det = [type(_e).__name__]
        for _champ in ("filename", "errno", "strerror"):
            _v = getattr(_e, _champ, None)
            if _v:
                _det.append("%s=%s" % (_champ, _v))
        if len(_det) == 1:
            _det.append(str(_e)[:160])
        print("\033[90m  [generation] capture ignoree (%s)\033[0m" % " ".join(_det))


if __name__ == "__main__":
    raise SystemExit(main())
