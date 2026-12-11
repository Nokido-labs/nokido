# Juge unique des documents de la réconciliation (09/12/2026)

Critère appliqué : `docs/ci/RECONCILIATION_BRANCHES_2026-12-09.md` § 2.3 (strict : mesure ou décision qu'aucun document d'alpha ne porte ; jamais à la racine ; jamais `docs/specs/`). Contrôle « contenu privé » : tout document contenant le chemin du compte utilisateur (`grep user`, chemins `file:///C:/Users/...`) est ABANDONNE, car la copie doit être à l'identique.

## Totaux par verdict

| Verdict | Nombre |
|---|---|
| INTEGRE (copié sous `docs/`) | 9 |
| INTEGRE_A_COPIER (retenu par le critère, copie NON faite dans ce tour) | 12 |
| DEJA_INTEGRE | 3 |
| DOUBLON | 1 |
| ABANDONNE | 45 |

## Réserves de ce tour (à lire)

1. **Copie par retranscription.** Le bac n'autorise ni redirection ni copie de blob (`git show > f` demande approbation, `git show --output` crée un fichier vide). Les 9 INTEGRE ont été réécrits avec `governed_edit` à partir de `git show <sha>:<chemin>`. Le contenu est repris en entier ; les sauts de ligne entre un `head` et un `tail` de lecture sont rétablis à la main, donc l'identité octet à octet n'est pas prouvée. À vérifier par l'orchestrateur : `git diff <sha>:<chemin> HEAD:<arrivée>`.
2. **12 documents retenus restent à copier** (verdict INTEGRE_A_COPIER) : la copie est mécanique, le jugement est fait. Tout document retenu à copier a été lu en tête et passe le contrôle « contenu privé ».
3. La présence en alpha a été cherchée par `git ls-files` sur `docs/` et par grep de phrases caractéristiques sur HEAD du worktree ; les 3 DEJA_INTEGRE sont présents sous le même nom (identité non vérifiée).
4. Plusieurs documents écartés pour « contenu privé » portent de vraies mesures (autopsie des boucles autonomes 133,9 h / 87,7 h, audit zai, fiches absentes du RAG 374, cognition centralisée 1 382 fiches, etc.) : ils sont à relivrer assainis (chemins relatifs) par leur branche, pas à copier tels quels.
5. Hors périmètre documents, non jugés ici : `2cf3cab12ba4`, `35b2edb25c9e`, `8116499ea6d6`, `90242a61b55a` (code/config), `a13228101fba` (`panel_B_20261127.py`, 1140 lignes + `sandbox/.gitignore`, reste NON_TRANCHE), `1d53b50410d8` (NON_INTEGRE_PRIVE, § 2.3). Les `.py`/tests des lots code ne sont pas touchés.

## Verdicts (branche, sha, chemin d'origine, verdict, arrivée ou motif)

### INTEGRE (copiés)
| Branche | sha | Origine | Verdict | Arrivée / motif |
|---|---|---|---|---|
| tache/antigravity/07ff10b77b20 | 5c11ce0e4 | `etude_docker_mcp_tasks_20261107.md` (racine) | INTEGRE | `docs/rapports/etude_docker_mcp_tasks_20261107.md` (déplacé de la racine). Mesure : 0 appel aux 8 outils `docker_*` ; décision sur les Tâches MCP (§2), que `rendu_docker_perime_20261107.md` ne porte pas. `audit_mcp_docker.py` : hors périmètre. |
| tache/antigravity/2017ee39eca8 | 2173fbaf3 | `relecture_lanceur_embed_reprise.md` (racine) | INTEGRE | `docs/rapports/relecture_lanceur_embed_reprise.md` (déplacé). Findings `WTSDisconnected`, état INCONNU muet, reprise sale ; 15 NR rejoués. |
| tache/antigravity/22384cbafd88 | 8305283b8 | `relecture_faux_vert_repli.md` (racine) | INTEGRE | `docs/rapports/relecture_faux_vert_repli.md` (déplacé). Fail-open `effet` vide, code d'alpha inchangé. |
| tache/antigravity/2d21e131e6c2 | 59eaace86 | `docs/chantiers/AVIS_VALIDITE_ET_RECOLTE_MEMOIRE.md` | INTEGRE | même chemin. Mesure : juge 1.5b = 28/28 « supersedes », 10 fermetures/22 sur textes différents. |
| tache/antigravity/a7d5efe1332e | 8ff6973a2 | `docs/enquetes/debat_tokens_t14_agy.md` | INTEGRE | même chemin. Mesure 2 458 → 876 car. sur 8 skills. |
| tache/antigravity/f1638d2e70a5 | 80322e3d1 | `docs/enquetes/debat_tokens_t11_agy.md` | INTEGRE | même chemin. Mesure 54,1 % de réinjection (17 segments, 422 appels). |
| tache/antigravity/f46ccbc87d97 | 1089aa99e | `docs/enquetes/debat_tokens_t13_agy.md` | INTEGRE | même chemin. Mesure 81 skills = 29 900 car. = 15,0 % du coût pondéré. |
| tache/antigravity/ff9dad5cd26b | 27ee1a5e6 | `audit_ecritures_github_20261106.md` (racine) | INTEGRE | `docs/audits/audit_ecritures_github_20261106.md` (déplacé). Matrice des chemins d'écriture GitHub et contournements fichier:ligne. |
| tache/antigravity/fc7649c413f1 | 6d9e109f9 | `forme_mesure_parite_20261107.md` (racine) | INTEGRE | `docs/enquetes/forme_mesure_parite_20261107.md` (déplacé). Cause du dépassement RSS 6,28 Go et décision hub/sidecar. |

### INTEGRE_A_COPIER (retenus, copie à faire à l'identique)
| Branche | sha | Origine | Verdict | Arrivée prévue / motif |
|---|---|---|---|---|
| tache/antigravity/86fe0b466f2f | 5fffed9aa | `docs/enquetes/debat_tokens_t2_agy.md` | INTEGRE_A_COPIER | même chemin. Contrat hub (élargir `_CAP_TOOLS`, archivage CCR), mesures S1 14,8 % / 52 %. |
| tache/antigravity/aee75c210981 | 4ecab4296 | `docs/audits/census_vs_forge_color_20261126.md` | INTEGRE_A_COPIER | même chemin. 1 878 entrées de carte, 174 divergences. |
| tache/antigravity/aee75c210981 | 4ecab4296 | `docs/audits/introspect_couverture_usage_20261126.md` | INTEGRE_A_COPIER | même chemin. Usage 3,86 % (1 145 / 44 317), angles morts chiffrés. |
| tache/antigravity/aee75c210981 | 4ecab4296 | `docs/audits/otel_openobserve_chaine_20261126.md` | INTEGRE_A_COPIER | même chemin. Hiérarchie des spans perdue à l'export, métriques `UNKNOWN` bout en bout. |
| tache/codex/63d3f4b0abf8 | 07ba144b6 | `docs/rapports/telemetrie_silos_20261120.md` | INTEGRE_A_COPIER | même chemin. Cartographie signal → écrivain → lecteur, « partiellement centralisée ». |
| tache/antigravity/dcc235a06eb9 | a0de45fdc | `docs/rapports/audit_surfaces_20261114.md` | INTEGRE_A_COPIER | même chemin. 7 surfaces, 4 compteurs de vitalité. |
| tache/antigravity/32bdaf2d4579 | c8e80d8bc | `docs/rapports/debat_docs_projet_20261108.md` | INTEGRE_A_COPIER | même chemin. Vérification de chiffres (74 outils, ~25 tables, 34 skills), décision lecteur humain / worker. Version retenue contre `eafd3f18aa00`. |
| tache/antigravity/bad4ca39d906 | 6ffc5c126 | `docs/rapports/revue_correctifs_claude_20261122.md` | INTEGRE_A_COPIER | même chemin. Verdict TIENT sur 3 commits. |
| tache/codex/8460147fe8bc | 3aa39c4fa | `docs/rapports/debat_savoir_100pct_codex_20261119.md` | INTEGRE_A_COPIER | même chemin. Ce qui est atteignable ou non, ~701 000 fragments sans vecteur. |
| tache/antigravity/f4b5df49d609 | b35a15b58 | `docs/rapports/organes_candidats_attic_20261108.md` | INTEGRE_A_COPIER | même chemin. Verdicts MORT/VIVANT/INCERTAIN sur 4 modules. |
| tache/antigravity/41c417ff5fe5 | 2152ad50e | `docs/rapports/raccord_agy_app_ide_mcp_20261121.md` | INTEGRE_A_COPIER | même chemin. Cause : pas d'ouverture auto de `/oauth/authorize`, magasins de jetons distincts, rotation sans rejeu. |
| tache/antigravity/8451ef28cc18 | 13f67e642 | `docs/rapports/debat_contexte_servi_agy_tour2_20261108.md` | INTEGRE_A_COPIER | même chemin. Tour 2, réponses owner, révision P1/P2/P3 (alpha n'a que le tour 1). |

### DEJA_INTEGRE
| Branche | sha | Origine | Verdict | Arrivée / motif |
|---|---|---|---|---|
| tache/antigravity/5afd3220e321 | 89d04f424 | `docs/rapports/detecteur_ui_npu_20261121.md` | DEJA_INTEGRE | `docs/rapports/detecteur_ui_npu_20261121.md` |
| tache/claude_headless_oauth/07323fc8e4a5 | eb33b03a5 | `docs/veilles/etude_skills_servies_par_hub_20261208.md` | DEJA_INTEGRE | `docs/veilles/etude_skills_servies_par_hub_20261208.md` |
| tache/claude_headless_oauth/cb26fdc698cd | 675880cd7 | `docs/preuves/preuve_listen_hub_reel_20261208.md` | DEJA_INTEGRE | `docs/preuves/preuve_listen_hub_reel_20261208.md` |

### DOUBLON
| Branche | sha | Origine | Verdict | Motif |
|---|---|---|---|---|
| tache/antigravity/eafd3f18aa00 | 098b63d63 | `docs/rapports/debat_docs_projet_20261108.md` | DOUBLON | même sujet que `c8e80d8bc` (retenu, plus complet : §6 statique/dynamique). |

### ABANDONNE
| Branche | sha | Origine | Verdict | Motif |
|---|---|---|---|---|
| tache/antigravity/0c649e611418 | e70817f9f | `docs/rapports/noosphere_phase0_20261114.md` | ABANDONNE | contenu privé (liens `file:///C:/Users/...`) |
| tache/antigravity/1250d252f4a9 | 2a3538b65 | `foraging_carte_20261106.md` | ABANDONNE | carte contredite par alpha : `rendu_fiche_pattern_20261107.md` et `licences_foraging_20261106.md` constatent `skill_manager.py`, `storm_analysis`, `search_space.py`, `evaluation.py`, `stop/framework.py` ABSENTS ; elle les cite comme existants |
| tache/antigravity/1ccea242bb29 | 43b366f78 | `docs/enquetes/agy_rouges_masques_b_20261105.md` | ABANDONNE | contenu privé |
| tache/antigravity/2937c310085b | 4dde22426 | `moelle_lot_a_20261106.md` | ABANDONNE | verdicts INSPIRER sans mesure ; cite `skill_manager.py:add_skill` et `_arc/search.py` que alpha a constatés absents / licences divergentes |
| tache/antigravity/e22e78be2477 | 40317d6c6 | `moelle_lot_b_20261106.md` | ABANDONNE | même série que le lot A : verdicts sans mesure |
| tache/antigravity/cdf4c97d2877 | 823f2b984 | `moelle_lot_c_20261106.md` | ABANDONNE | même série : comparatif sans mesure propre à Nokido |
| tache/antigravity/2c455f9fd246 | 198939bc2 | `docs/rapports/audit_zai_verifie_20261108.md` | ABANDONNE | contenu privé |
| tache/antigravity/3442dbec6123 | 8c2a16281 | `docs/rapports/autopsie_boucles_autonomes_20261114.md` | ABANDONNE | contenu privé (mesures à relivrer assainies) |
| tache/antigravity/346bc468572e | bc60c14ee | `eval_durcissement_protocoles_20261107.md` | ABANDONNE | contenu privé |
| tache/antigravity/398cd97e6418 | 664a7c441 | `debat_rings_OPUS_20261106.md` | ABANDONNE | débat tranché par l'owner en faveur de (c) (§ 2.3) ; la décision est portée par ce document d'alpha |
| tache/antigravity/e06517a80d9e | 06978f2cf | débat « rings » | ABANDONNE | DEJA_TRANCHE par l'owner (§ 2.3), rien à intégrer |
| tache/antigravity/e49ae492218b | f405a1717 | débat « rings » (Sonnet v2) | ABANDONNE | DEJA_TRANCHE par l'owner (§ 2.3), rien à intégrer |
| tache/antigravity/99b689565362 | f59fdf557 | `debat_metriques_angles_morts_20261124.md` | ABANDONNE | liste de manques sans mesure ni décision |
| tache/antigravity/9a5886040b24 | fb4c1f833 | `docs/rapports/revues_externes_verifiees_20261108.md` | ABANDONNE | contenu privé |
| tache/antigravity/aee75c210981 | 4ecab4296 | `docs/audits/README.md` | ABANDONNE | index sans apport propre ; ses liens visent des tests non intégrés |
| tache/antigravity/afeca23b189e | e6624d0ff | `docs/enquetes/debat_tokens_t6_agy.md` | ABANDONNE | contenu privé |
| tache/antigravity/ba6cf91790af | bc4301d3b | `avis/vectorisation_fluidifier_20261117.md` | ABANDONNE | gains « estimés », non mesurés ; sujet couvert par `consultation_vectorisation_free_tier_*_20261119.md` |
| tache/antigravity/c072f60ad0ce | 72d10a76e | `docs/debats/debat_soif_physiologie_agy_20261103.md` | ABANDONNE | contenu privé |
| tache/antigravity/c2f6cd5c0a1c | 28755ed3e | `docs/rapports/worktrees_antigravity_illisibles_20261120.md` | ABANDONNE | contenu privé |
| tache/antigravity/c40545cf3dd5 | d8ae08a6f | `docs/rapports/debat_cognition_centralisee_20261108.md` | ABANDONNE | contenu privé (mesure 1 382 fiches à relivrer assainie) |
| tache/antigravity/e27308b08bd9 | 35708030e | `docs/rapports/gpu_repli_glm_20261108.md` | ABANDONNE | contenu privé |
| tache/antigravity/eb8ebf60cca9 | 01b1571fd | `docs/specs/orchestrator_patterns_spec.md`, `supervisor_phase8_plan.md` | ABANDONNE | `docs/specs/` = rétro-spécification générée, interdit ; fichiers déjà dans alpha |
| tache/antigravity/f0c845d78c53 | 139d99977 | `guide_cout_claude_agy_20261106.md` | ABANDONNE | synthèse de documentation officielle ; la mesure -24 % est déjà portée par `debat_economie_tokens_20261105.md` et le blackboard |
| tache/antigravity/f6301cfe8690 | 2977d782f | `docs/rapports/fiches_absentes_rag_20261108.md` | ABANDONNE | contenu privé (mesure 374 fiches à relivrer assainie) |
| tache/claude_headless_oauth/033431185cbc | 289c777ca | `REVIEW.md` (racine) | ABANDONNE | fichier fonctionnel racine lu par un NR, pas un rapport ; relève des lots code |
| tache/claude_headless_oauth/21f3e9ee75d5 | bc58d6698 | `docs/veilles/kaggle_mesure_seule_20261208.md` | ABANDONNE | aucune mesure : « Mesure NON faite », porte ILLISIBLE |
| tache/claude_headless_oauth/6ab3b4940416 | cd3a4b1ce | `docs/veilles/etude_advisor_outils_a_la_demande_20261208.md` | ABANDONNE | contenu privé |
| tache/claude_headless_oauth/963693f121dd | e1e04c2c3 | `docs/experiences/exp_p1_controleur_relance_2026-12-05.md` | ABANDONNE | contenu privé (lien `file:///C:/Users/...`) |
| tache/claude_headless_oauth/963693f121dd | e1e04c2c3 | `rapport.json` (racine) | ABANDONNE | déchet, sans lecture |
| tache/opencode_defaut4/1ae150d0db31 | 9b678adfd | `docs/reconciliation/lot5_tri_08.md` | ABANDONNE | instrument de tri, 39 ARCHIVER ; l'unique INTEGRER `b87fb09943` (`_route_cowork`, `tools/forge_acp_server.py`) est du code, à traiter par les lots code |
| tache/opencode_defaut4/ee4537e27b6d | 9586e8ce1 | `docs/reconciliation/lot5_tri_03.md` | ABANDONNE | instrument de tri ; INTEGRER `c616b23e2f`, `d0725aebf8`, `3da27e646d` sont du code, à traiter par les lots code |
| tache/opencode_glm/480522db468b | 5d5b2fa19 | `docs/rapports/codex_mcp_approbation_20261120.md` | ABANDONNE | contenu privé |
| tache/opencode_glm/aefeb21f7371 | 4ffa7146a | `FINAL_RESPONSE.json` | ABANDONNE | déchet, sans lecture |
| tache/opencode_glm/aefeb21f7371 | 4ffa7146a | `task_completion.json` | ABANDONNE | déchet, sans lecture |
| tache/antigravity/2505ef642ea1 | 386d676a9 | `modeles_repointage_20261107.md` (racine) | ABANDONNE | contenu privé ; plan périmé à confirmer par l'owner |
| tache/antigravity/6cf4c4e0e7e4 | 8659a7c40 | `docs/rapports/verification_boucles_2_3_8_agy_20261120.md` | ABANDONNE | contenu privé |
| tache/antigravity/7bf3d486bdf4 | 2772841af | `docs/rapports/debat_contexte_servi_agy_tour3_20261108.md` | ABANDONNE | propositions sans mesure ni décision ; cadrage porté par le tour 1 (alpha) et le tour 2 (retenu) |
| tache/antigravity/9079fb4fbfe5 | 783610086 | `enquete_embed_trace_20261107.md` (racine) | ABANDONNE | contenu privé ; `tools/enquete_inspector.py` hors périmètre |
| tache/antigravity/9f45f3b9e603 | e91e8ce67 | `rapport_sous972.md` (racine) | ABANDONNE | contenu privé |
| tache/antigravity/9f45f3b9e603 | e91e8ce67 | `test_probe.py` (racine) | ABANDONNE | déchet de racine, non document |
| tache/antigravity/a708508cd98b | e9286bced | `verif_avis_protocoles_20261107.md` (racine) | ABANDONNE | contenu privé |
| tache/claude_headless_oauth/309006349c7e | 6e37e0a1b | `docs/rapports/cause_ecriture_arbre_partage_mammouth_20261122.md` | ABANDONNE | verdict ILLISIBLE (auteur non prouvé), aucune mesure ni décision |
| tache/claude_headless_oauth/7c9cd3cd49fb | 2237e34c2 | `docs/audits/prompt_audit_cli_2_1_339_20261208.md` | ABANDONNE | audit partiel, « rien n'est appliqué », CLAUDE.md parent non audité : aucune décision |
| tache/mistral/069cdab34e27 | 217a36303 | `docs/rapports/banc_import_linter_20261115.md` | ABANDONNE | nombres génériques non vérifiables (`app/main.py:10`, `app/utils.py:15`…), ligne JSON de fin de session restée dans le document |
| tache/opencode_defaut5/c4ee35b61896 | 9f1bea0ba | `roles_exigences_analyse_20261107.md` (racine) | ABANDONNE | constats fichier:ligne du 07/11 non revérifiés, sans mesure ni décision |
