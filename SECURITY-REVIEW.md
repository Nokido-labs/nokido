# Synthese de la revue de securite — execution et deserialisation

Branche : `audit/exec-dangereux`
Base auditee : `main` (`347c37556124e415d5c61f2fcd55feaedc1f3f30`)
Inventaire detaille et perimetre : [`AUDIT-EXEC.md`](AUDIT-EXEC.md)

Revue statique seulement. Aucun code applicatif n'a ete modifie ni execute.
Les chemins d'entree « inconnu » n'etablissent pas une exposition exploitable;
les niveaux reflechissent le sink observe et ses controles connus.

| # | Severite | Fichier:ligne | Atteignable de l'exterieur | Resume |
|---|---|---|---|---|
| 1 | HIGH | `tools/forge_docset_sync.py:126` | Oui, conditionnel | Archive distante extraite sans filtre explicite; traversal possible sur Python 3.12-3.13 si source/artefact compromis. |
| 2 | HIGH | `tools/ollama_cloud_proxy_agent.py:100` | Oui | Commande fournie par le service cloud executee via `shell=True`; confirmation commentee. |
| 3 | HIGH | `app/patch.py:317` | Inconnu | Parametre de l'outil MCP atteint `exec` avec builtins complets; transport/deploiement non etabli. |
| 4 | HIGH | `app/forge_mcp_safe.py:58` | Oui | Action MCP `python` atteint `exec` avec builtins complets; controles amont presents, contournement non demontre. |
| 5 | MEDIUM | `tools/forge_terminal_bench_runner.py:689` | Oui, conditionnel | Commande extraite d'une reponse LLM lancee via `shell=True`. |
| 6 | MEDIUM | `tools/forge_free_tier_census.py:1046` | Oui, conditionnel | Code de reponse modele execute par `exec` dans un processus Python. |
| 7 | MEDIUM | `app/forge_heartbeat.py:637,641` | Inconnu | PID issu d'un fichier/mmap interpole dans deux commandes shell sans validation de type observee. |
| 8 | MEDIUM | `tools/forge_contexte_par_source.py:390` | Non | Commande de configuration MCP executee via `shell=True`; chemin d'entree local. |
| 9 | MEDIUM | `app/forge_docker_transient.py:95` | Inconnu | Commande transmise a `Popen(shell=True)` dans un conteneur; appelant externe non etabli. |
| 10 | MEDIUM | `app/bootstrap.py:314` | Non | `exec` du code des options CLI/fichier locaux; pas de source distante trouvee. |
| 11 | MEDIUM | `app/forge_darwinian_arena.py:293` | Inconnu | `exec` du contenu d'un candidat local; les filtres Python ne sont pas un confinement OS. |
| 12 | MEDIUM | `app/forge_hub_worker.py:142` | Inconnu | `exec` du code de la file de requetes; appelant externe non trouve. |
| 13 | MEDIUM | `app/forge_ollama_bridge.py:391` | Inconnu | `exec` de l'argument d'un outil modele; point d'entree externe non etabli. |
| 14 | MEDIUM | `tools/forge_mutation_classifier.py:229` | Non | `pickle.load` d'un artefact local remplaçable. |
| 15 | MEDIUM | `tools/forge_mutation_predictor.py:52` | Non | `pickle.load` d'un artefact local remplaçable. |
| 16 | MEDIUM | `app/forge_meta_tools.py:473` | Oui pour l'action, artefact local | Action MCP charge un pickle local susceptible d'avoir ete altere. |
| 17 | LOW | `app/Nokido.py:3761,3763` | Non | `os.system` interpole `settings.rag_dir` dans des commandes d'ouverture locales. |
| 18 | LOW | `app/forge_events.py:122,124` | Non | Meme motif `os.system` avec chemin local `settings.rag_dir`. |
| 19 | LOW | `app/forge_mixin_ui.py:931,933` | Non | Alias de `os.system` interpole le chemin local des reglages. |
| 20 | LOW | `app/forge_runner.py:85` | Oui via orchestration MCP | `exec` dynamique; appelant inspecte construit un code fixe et serialise l'intention. |
| 21 | LOW | `app/forge_handlers.py:1133,1142` | Non | `shell=True`/`os.system` avec PID local; PID enfant verifie par `isdigit()`. |
| 22 | LOW | `app/forge_resource_manager.py:3250` | Non | `shell=True` sur la commande constante `docker info`. |
| 23 | LOW | `tools/forge_lmstudio_server.py:47` | Non | `shell=True` sur commandes constantes. |
| 24 | LOW | `tools/forge_proxy_reload.py:26` | Non | `shell=True` avec PID convertis en entiers par le parseur local. |
| 25 | LOW | `tools/forge_swe_smoke_restart.py:11` | Non | `shell=True` sur commande WMIC constante. |
| 26 | LOW | `tools/cleanup_nokido.py:19` | Non | `os.system` avec executable local et commande d'installation citee. |
| 27 | LOW | `tools/forge_broker_probe.py:93`; `tools/forge_tui.py:160` | Non | `os.system` choisit seulement entre `cls` et `clear`. |
| 28 | LOW | `tools/nokido_launcher.py:87,1214` | Non | `os.system` utilise les commandes constantes `cls`, `clear`, `color`. |
| 29 | LOW | `app/_internal/_sandbox_nlu.py:39,46,54` | Non | `exec` de blocs extraits du fichier source local versionne. |
| 30 | LOW | `app/legacy/nokido_testable.py:220` | Non | `exec` de code extrait d'une source locale du depot. |
| 31 | LOW | `tools/forge_library_shifter.py:149` | Non | `exec` de snippets issus d'un mapping constant. |
| 32 | LOW | `tools/forge_ui_design_cover.py:50` | Non | `exec` de code genere localement apres parsing AST. |
| 33 | LOW | `tools/forge_ui_repo_cover.py:53` | Non | `exec` de module assemble depuis schemas et formulaires locaux. |
| 34 | LOW | `tools/forge_ui_vitals_cover.py:57` | Non | `exec` de module genere depuis metadonnees locales et modele fixe. |
| 35 | LOW | `tools/forge_composants.py:166` | Archive externe, integrite verifiee | `ZipFile.extractall`; `zipfile` sanitise les chemins de traversal dans la version inspectee. |
| 36 | LOW | `tools/forge_composants.py:173` | Non, flux d'installation inspecte | `tarfile.extractall` utilise `filter="data"`. |
| 37 | LOW | `tools/forge_dist_install_probe.py:143` | Non | Archive locale issue de `git archive HEAD`. |
| 38 | LOW | `tools/forge_dist_publish.py:797` | Non | Archive Git locale extraite avec `filter="data"`. |
| 39 | LOW | `tools/forge_lean_provision.py:108` | Inconnu | `ZipFile.extractall` vers un repertoire temporaire; sanitisation de chemins par `zipfile`. |
| 40 | LOW | `tools/forge_lean_provision.py:111` | Non | `tarfile.extractall` utilise `filter="data"`. |
| 41 | LOW | `tools/bench/mesure_profil_client.py:83` | Non | Archive Git locale extraite avec `filter="data"`. |

## Resultats negatifs

Aucun cas dangereux qualifie pour `os.popen`, `eval()` direct, `yaml.load`
sans `SafeLoader` ou `marshal.loads`. Les correspondances `.eval()` et les
motifs regex de scanners ont ete ecartees.

## Limites de couverture

L'analyse a porte sur les appels directs et alias reperes dans les fichiers
Python du perimetre, en excluant les six fichiers demandes. Elle ne garantit
pas l'exhaustivite pour les alias construits dynamiquement, la reflexion, le
code genere hors des callsites directs ou les wrappers non Python. Voir
`AUDIT-EXEC.md` pour les conditions, provenance et explications par cas.
