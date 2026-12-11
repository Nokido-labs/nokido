# Réconciliation des branches `tache/*` et worktrees (09/12/2026, lecture seule)

Méthode : `git log alpha --grep "reconcilie <sha>"`, `git diff <sha> alpha -- <fichiers>`, `git grep` sur alpha.
Aucune intégration, fusion, suppression ni push n'a été faite. Le lot est PARTIEL : les 13 branches des 7 derniers jours
sont tranchées une à une ; le reste (plus ancien) est regroupé et NON tranché faute de mesure par branche dans ce bac.

## 1. Branches des 7 derniers jours (13)

| Branche (tête) | Verdict | Preuve / action |
|---|---|---|
| `tache/claude_headless/11b70eafb778` (ebe91765c) | DEJA_INTEGRE | Les 3 fichiers sont dans alpha (promotion intermédiaire incrémentale, refus chemin privé). `test_promotion_refuse_chemin_prive_ou_secret_nr.py` est identique ; `forge_dist_publish.py` et l'autre test ont seulement évolué après, via 8b920cdca (reconcilie 2b6f38dd9). À confirmer par l'orchestrateur. |
| `tache/claude_headless/3ffa330e5797` (df28ef6f9) | DEJA_INTEGRE | 92fafd2fa (reconcilie df28ef6f9) |
| `tache/claude_headless/bd9bdb53d3d5` (e05295582) | ABANDONNE | Correction à l'intégration (orchestrateur) : v1 REJETÉE à la relecture (supprimait la protection des fichiers préposés). Remplacée par la v3, intégrée 7385f8a5e (reconcilie 791069909 : empreinte des préposés à l'ouverture). |
| `tache/claude_headless/849379ab3cb8` (764a2e29f) | DEJA_INTEGRE | c24ddf405 (reconcilie 764a2e29f) |
| `tache/claude_headless/2aacd8acf3d5` (6e3641046) | DEJA_INTEGRE | 36c92d7eb (reconcilie 6e3641046) |
| `tache/claude_headless/4f50db2d4adc` (125399ae0) | DEJA_INTEGRE | 4c01fce69 (reconcilie 125399ae0) |
| `tache/claude_headless/43e7fcf6ce33` (5e018deb0) | DEJA_INTEGRE | 7933850c3 (reconcilie 5e018deb0) |
| `tache/claude_headless/b98d316d93cf` (ebd10e8c1) | DEJA_INTEGRE | 16a87d8e2 (reconcilie ebd10e8c1) |
| `tache/claude_headless/01abed7f2c1c` (f88c6c56b) | DEJA_INTEGRE | dae67c7a0 (reconcilie f88c6c56b) |
| `tache/claude_headless/1bf21af1a6e8` (2056611e8) | ABANDONNE | Ne touche que `sandbox/cache/callgraph_index.json`, cache généré et régénérable. |
| `tache/claude_headless/4c63da7c9780` (684b40bd2) | DEJA_INTEGRE | Contenu de `forge_pair_quarantaine.py` (`_epurer`, délibération non latente, client vide refusé) présent dans alpha (`git grep _epurer`) ; même objet que dae67c7a0. |
| `tache/opencode_glm/essai9a35ac6` (87fdf9b6d) | DEJA_INTEGRE | Même sujet « pair : délibération grand modèle » : dae67c7a0. Alpha a depuis réécrit `forge_pair_quarantaine.py` (diff non vide, non fusionné). |
| `tache/opencode_gptoss/essai8498416` (0add969fb) | ABANDONNE | Commit « INACHEVE, session en échec » sur `forge_dist_publish.py` et `run_tests.py` ; la reprise (promotion incrémentale) est dans alpha. |

## 2. Branches plus anciennes (hors 7 jours), groupées

Mesure : 978 branches `tache/*` et 336 autres branches ne sont pas ancêtres d'alpha (1314 au total). Répartition `tache/*` :
`claude_headless` 164, `claude_headless_oauth` 165, `antigravity*` 255, `opencode_defaut*` 111, `opencode_glm` 124, `opencode_gptoss` 83, `codex` 20 (le solde, environ 56, est constitué d'autres préfixes).
### 2.1 Têtes des worktrees de l'inventaire hors alpha (55 têtes, mesurées)

Recherche `git log alpha --grep "reconcilie <sha>"` sur ces 55 têtes : aucune hors celles déjà citées (e5091a7aa, 41524e7ad, 32fc3ff77, 5524f6d28, d3c8accbb, 60df2a0ba : DEJA_INTEGRE, commit « reconcilie » présent dans alpha). Motifs par sujet de tête :
- « preservation orphelin tache » (≈40 têtes : codex, opencode_defaut2/glm/gptoss, antigravity, claude_headless*, mistral) : instantané d'un travail orphelin, un commit, fichiers nouveaux. Mesure par `git diff --stat alpha <sha> -- <fichiers>` sur 4 échantillons :
  - `051fa6876` (codex/0dda1ba240fa, banc snn monitor) : fichiers présents dans alpha, réécrits depuis → DEJA_INTEGRE (évolué).
  - `60a6e366e` (claude_headless/6a33cd156845, `test_routeur_cooldown_par_modele_nr.py`) : présent dans alpha, plus long → DEJA_INTEGRE (évolué).
  - `0569e40eb` (opencode_gptoss, `audit_exposition_B_20261106.md`) : absent d'alpha → A_INTEGRER (doc seule, sans risque).
  - `4ecab4296` (antigravity/aee75c210981, `docs/audits/*` 3 docs + README, `test_ablation_ram_phase_a_nr.py`, `test_otel_export_hierarchie_spans_nr.py`) : absents d'alpha, base ancienne (alpha a supprimé `ENQUETE_TMP_QUI_ECRIT_OU_2026-12-08.md` depuis) → A_INTEGRER, rejouer les seuls fichiers nommés ; le test d'ablation (709 lignes) est à rejouer avant de l'accepter.
  Les ≈36 autres « preservation orphelin » : NON_TRANCHE, même mesure à faire (4 commandes par tête).
- Têtes avec contenu propre, NON_TRANCHE à vérifier une à une : `502c295aa` (test liste blanche llama-server, codex), `36a044c39` (fix juge contrat aucun), `89910a457` et `d88e6c3ee` (executor/mammouth), `4e4feff04` (veille docs orchestrateurs), `3fd287405` (faux amis, glm), `19aa5ba73`, `222fd5600`, `de4fc04ce`, `b1f9dab3e`, `9d4a16c48` (« livraison de la tache », sans « reconcilie » trouvé).
- `c9dfe82ef` (`nokido-deep-rename`, 2026-07-09, renommage cosmétique) : ABANDONNE probable, décision owner (1827 fichiers sales).
Limite : l'outillage du bac n'autorise ni boucle ni script ; la mesure exhaustive de ~979 branches non ancêtres n'a pas pu être faite.

### 2.2 Reste des branches anciennes
Verdict de groupe : **NON_TRANCHE** (non prouvable ici). Le contrat « fichiers nommés seuls » fait que « non ancêtre » ne prouve pas « non intégré ». Il faut un script de l'orchestrateur : pour chaque tête, chercher `reconcilie <sha>` ou un diff vide des fichiers touchés. Les têtes des worktrees de l'inventaire marquées `dans_alpha=True` sont ancêtres d'alpha : DEJA_INTEGRE pour elles.

## 2.3 Décisions owner du 09/12 soir (choix multiple)

- **Documents de branche** (rapports, débats, avis) : critère STRICT. Un document n'entre dans alpha, à son emplacement
  `docs/`, que s'il porte une mesure ou une décision qu'aucun document d'alpha ne porte ; sinon ABANDONNE. Jugement par
  un juge unique sur l'ensemble des lots (cohérence), jamais à la racine du dépôt.
- **`tache/antigravity/1d53b50410d8`** (ff921e9ad, moteur e-graph/Ruler d'un banc déclaré privé) : NON_INTEGRE_PRIVE.
  Reste dans sa branche, non supprimée, hors dépôt alpha.
- **Débat « rings »** (`tache/antigravity/e06517a80d9e` 06978f2cf, `tache/antigravity/e49ae492218b` f405a1717) :
  TRANCHÉ par l'owner en faveur de **(c) : le ring d'un appel est fixé par son effet de bord**, pas « tout en ring 0 ».
  Les deux branches sont closes par cette décision (DEJA_TRANCHE, rien à intégrer).

## 3. Worktrees sales (SALE_A_RECUPERER)

Les fichiers `.nokido.agent` seuls sont le marqueur de worktree : sans valeur, ignorer. À lire par l'orchestrateur :
- `nokido_deep_wt` (branche `nokido-deep-rename`, 1827 fichiers sales, HEAD hors alpha) : renommage massif ; décision owner.
- `antigravity_abc0aca8303e` : `app/forge_github_app.py`, `forge_mcp_registry.py`, `forge_oauth_route.py`, `forge_secrets.py`, `config/nokido_bot.json`, `tests/nr/test_dist_publish_bot_signe_nr.py` (+3 non listés)
- `claude_headless_b15484739659` : `app/forge_tool_annotations.py`, `forge_watch_agent.py`, `tests/nr/imports_morts_socle.json`, `test_trailer_nokido_bot_nr.py`, `tools/forge_dist_publish.py`, `forge_release_assets.py`
- `claude_headless_3078d8e043f5`, `claude_headless_e5e13b51e0f3`, `claude_headless_b90972c92a43` : `tests/nr/test_conv_digestion_nr.py`, `test_rag_contrat_proxy_nr.py` (+ `app/web_hub/app.py`, `tests/test_forge_ui_campaign.py`)
- `claude_headless_11b70eafb778`, `claude_headless_8ec90d5604b5`, `claude_headless_f3d3bb4fcf79` : `tools/forge_dist_publish.py` et tests de promotion
- `claude_headless_ae35e39dfb34` : `tests/nr/test_alerte_se_clot_au_retablissement_nr.py`
- `claude_headless_oauth_828c5f38aa74`, `_b30705b434a3` : `tests/nr/test_demarrage_une_ligne_nr.py`
- `claude_headless_oauth_b0ba928e38e6` : `docs/claude_hooks_expected.json`, `tools/hook_integrity_check.py`, `tests/nr/test_garde_preskillshellcommand_nr.py`
- `claude_headless_oauth_da4b762fae92` : `tests/nr/test_hub_contention_fils_de_fond_nr.py`
- `opencode_glm_2e61b19d3f92` : `tools/forge_golden_rappel.py` (+ fichiers parasites `COMPLETE.json`, `VERDICT.json`…)
- `opencode_gptoss_essaifde69e0` : `tools/forge_golden_rappel.py`, `tests/nr/test_golden_rappel_canaux_nr.py`
- `opencode_defaut3_58702bb7e56d` : `tools/forge_soif_pertinence.py` (+ parasites `FINAL`, `OK_DONE`…)
- `antigravity_8b04a48f7738`, `codex_fefd5be2c6a9` : `sandbox/rendus_delegues/`
- `mutation_wt` : `_ecrire_socle.py` ; `ci_reference_wt` : `tests/nr/vitalite_gardes.json`, `docs/generations/GEN-00013..17.json` (générés)
- `claude_headless_c4acf75abc0d` : ce document (premier essai).

Worktrees dont le HEAD est hors alpha et propres (travail commité, voir la branche) : `rev_lot2_wt`, `wt_verif_securite`, `codex`, `mistral`, `opencode_gptoss` et les worktrees de tâches `dans_alpha=False` : NON_TRANCHE (voir §2). Le worktree `worktree` (fb4065b19) et `claude_headless_oauth_71e16496d848` sont prunables : suppression interdite ici, à confirmer par l'orchestrateur.

## 4. Comptes

| Verdict | Nombre |
|---|---|
| DEJA_INTEGRE | 9 (branches de 7 jours) |
| A_INTEGRER | 1 |
| ABANDONNE | 2 |
| SALE_A_RECUPERER | ~20 worktrees (§3) |
| NON_TRANCHE | ~1300 branches anciennes (§2) + 5 worktrees à HEAD hors alpha |

## 5. A_INTEGRER (ordonné)

1. `e05295582` (`tache/claude_headless/bd9bdb53d3d5`), fichier `tools/forge_task_executor.py`.
   NR à jouer : `run action=integrer sha=e05295582 fichiers=["tools/forge_task_executor.py"] tests=[<NR de livraison vide/prépose de l'exécuteur à désigner>]`.
   Risque : fichier critique modifié depuis dans alpha (16a87d8e2, 810cea0af, 6200d9e50). Le diff touche 1 hunk (`_contenu_livre`), donc rejeu manuel préférable ; dérogation `allow_critical` probable.

2. `0569e40eb` (opencode_gptoss) : `audit_exposition_B_20261106.md`. NR : `run action=integrer sha=0569e40eb fichiers=["audit_exposition_B_20261106.md"] tests=[]`. Risque : nul (fichier nouveau).
3. `4ecab4296` (antigravity/aee75c210981) : `docs/audits/README.md`, `census_vs_forge_color_20261126.md`, `introspect_couverture_usage_20261126.md`, `otel_openobserve_chaine_20261126.md`, `tests/nr/test_ablation_ram_phase_a_nr.py`, `tests/nr/test_otel_export_hierarchie_spans_nr.py`. NR : `run action=integrer sha=4ecab4296 fichiers=[ces 6] tests=["tests/nr/test_ablation_ram_phase_a_nr.py","tests/nr/test_otel_export_hierarchie_spans_nr.py"]`. Risque : base du 26/11, `docs/audits/README.md` modifié ailleurs ; ne pas réintroduire le fichier ENQUETE_TMP supprimé.

Comptes complémentaires §2.1 : DEJA_INTEGRE +8 (6 reconcilie + 2 évolués), A_INTEGRER +2, ABANDONNE probable 1, NON_TRANCHE ≈47 têtes.

La règle « aucune release tant qu'il reste du travail non tranché » n'est PAS satisfaite : §2 reste ouvert.
