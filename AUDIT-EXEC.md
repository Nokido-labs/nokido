# Audit des primitives d'execution et de deserialisation

Base auditee : `main` (`347c37556124e415d5c61f2fcd55feaedc1f3f30`).
Perimetre : `app/` et `tools/`, analyse statique uniquement.

Fichiers exclus a la demande : `app/forge_web_service.py`,
`app/forge_spatial_reasoning.py`, `app/forge_sandbox.py`, `app/forge_code.py`,
`app/forge_clawhub_autoinstall.py`, `app/forge_router_gateway.py`.

**Aucun code cible ni payload n'a ete execute.** « Externe » indique si une
donnee issue d'un client, d'un service distant ou d'un artefact externe peut
atteindre le sink observe; cela ne signifie pas qu'une exploitation a ete
demontree. Les severites estiment le risque du chemin observe, y compris ses
conditions d'appel et ses controles amont.

## Constats

| # | Fichier:ligne | Primitive et provenance des donnees | Entree atteignable depuis l'exterieur | Gravite | Constat |
|---|---|---|---|---|---|
| 1 | `tools/forge_docset_sync.py:126` | `tar.extractall(path=self.dest_dir)`; archive telechargee depuis l'URL de flux Kapeli. | Oui, conditionnel | HIGH | Pas de filtre explicite ni de validation des chemins de membres. Sur Python 3.12-3.13, extraction non filtree peut permettre une ecriture hors du repertoire docset si le flux ou l'archive est compromis. |
| 2 | `tools/ollama_cloud_proxy_agent.py:100` | `subprocess.run(cmd, shell=True)`; `cmd` provient de l'argument d'appel d'outil retourne par le service cloud. | Oui | HIGH | Texte de commande retourne par le service execute comme commande shell locale; l'etape de confirmation est commentee. |
| 3 | `app/patch.py:317` | `exec(compile(code, "<mcp_sandbox>", "exec"), _PG)`; outil MCP `python_interpreter` declare ligne 284. | Inconnu | HIGH | Le parametre `code` atteint une execution Python avec builtins complets. L'accessibilite du transport MCP depend du deploiement et n'est pas etablie ici; le controle textuel local n'est pas une sandbox. |
| 4 | `app/forge_mcp_safe.py:58` | `exec(compile(c, "<mcp>", "exec"), ns)`; chemin de l'action MCP `python`. | Oui | HIGH | Execution Python avec builtins complets. Le registre applique SecretGuard et WorkspaceGuard en amont; aucun contournement de ces controles n'a ete demontre. |
| 5 | `tools/forge_terminal_bench_runner.py:689` | `subprocess.run(cmd, shell=True, cwd=cwd, ...)`; commande extraite d'une reponse LLM. | Oui, conditionnel a l'execution du benchmark | MEDIUM | Une suggestion de commande du fournisseur de modele est executee comme l'utilisateur local. `cwd=tmpdir` ne constitue pas un confinement OS. |
| 6 | `tools/forge_free_tier_census.py:1046` | `exec(compile(p["code"], "<reponse>", "exec"), ns)`; code fourni par la reponse du modele a `juge_code()`. | Oui, conditionnel a l'execution du census | MEDIUM | Le code de reponse s'execute dans un processus Python; le repertoire temporaire et les protections Python mentionnees ne sont pas un confinement OS. |
| 7 | `app/forge_heartbeat.py:637,641` | Deux appels `subprocess` avec `shell=True`; `pid` vient d'un fichier/mmap heartbeat et n'est pas type avant interpolation. | Inconnu | MEDIUM | Si cet etat est modifiable par un acteur externe, son contenu peut atteindre la commande shell. Aucun chemin distant vers cet etat n'a ete etabli. |
| 8 | `tools/forge_contexte_par_source.py:390` | `subprocess.run(srv["headersHelper"], shell=True, ...)`; valeur lue dans un fichier de configuration MCP. | Non | MEDIUM | Une configuration locale malveillante peut declencher une commande shell lors de l'execution du helper; aucun chemin distant n'a ete trouve. |
| 9 | `app/forge_docker_transient.py:95` | `Popen(..., shell=True)` dans un wrapper Python genere; commande transmise a `fast_exec(command)`. | Inconnu | MEDIUM | Execution de commandes dans un conteneur Docker. Les appelants trouves etaient internes ou de test; aucun appelant externe ni echappement du conteneur n'a ete etabli. |
| 10 | `app/bootstrap.py:314` | `exec(code, BOOTSTRAP_GLOBALS, loc)` via `run_code()`. | Non | MEDIUM | Les entrees CLI `--code` et fichier peuvent fournir le code; aucune source distante n'a ete trouvee dans le perimetre. |
| 11 | `app/forge_darwinian_arena.py:293` | `exec(cand.code_content, safe_globals, safe_locals)`; candidat issu du magasin local. | Inconnu | MEDIUM | Les chemins de soumission identifies sont internes/demo/test. Les filtres AST et builtins restreints ne sont pas une frontiere de processus. |
| 12 | `app/forge_hub_worker.py:142` | `exec(compile(code, ...), ns, loc)`; code issu de la file de requetes du worker, namespace avec builtins complets. | Inconnu | MEDIUM | Un appelant pouvant alimenter la file atteint une execution arbitraire dans le worker; aucun appelant externe de `get_worker().run()` n'a ete trouve. |
| 13 | `app/forge_ollama_bridge.py:391` | `exec(code, restricted_builtins)`; code issu d'un argument d'outil modele `run_python`. | Inconnu | MEDIUM | Execution en processus. Le chemin local du modele est visible, mais aucun point d'entree externe direct n'a ete etabli. |
| 14 | `tools/forge_mutation_classifier.py:229` | `pickle.load(f)` depuis `shadow_mutation/mutation_classifier.pkl`. | Non | MEDIUM | Un fichier pickle remplace peut executer du code au chargement; aucun chemin d'entree externe du fichier n'a ete trouve. |
| 15 | `tools/forge_mutation_predictor.py:52` | `pickle.load(f)` depuis `shadow_mutation/ml_models/cerberus_predictor.pkl`. | Non | MEDIUM | Un artefact pickle remplace peut executer du code a l'initialisation; aucun chemin d'entree externe de l'artefact n'a ete trouve. |
| 16 | `app/forge_meta_tools.py:473` | `_pk.load(_f)` depuis `shadow_mutation/ml_models/cerberus_predictor.pkl`, dans l'action MCP `execute_action`. | Oui pour l'action; artefact local | MEDIUM | L'action est accessible via MCP; un artefact local altere peut executer du code lors de son chargement. |
| 17 | `app/Nokido.py:3761,3763` | `os.system("open ...")` / `os.system("xdg-open ...")`; chemin provenant de `settings.rag_dir`. | Non | LOW | Valeur de configuration locale inseree dans une commande shell; aucune source distante n'a ete trouvee. |
| 18 | `app/forge_events.py:122,124` | Appels `os.system` equivalents utilisant le chemin `settings.rag_dir`. | Non | LOW | Meme motif d'interpolation d'un chemin local dans une commande shell. |
| 19 | `app/forge_mixin_ui.py:931,933` | Appels alias `os.system` avec `_p` derive de `settings.rag_dir`. | Non | LOW | La valeur de configuration est inseree dans une chaine shell; aucun chemin distant n'a ete etabli. |
| 20 | `app/forge_runner.py:85` | `exec(_code, ...)`; `_code` decode depuis `_LAFORGE_CODE`. | Oui via orchestration MCP; intention utilisateur serialisee en JSON dans l'appelant inspecte | LOW | Execution dynamique presente, mais l'appelant inspecte construit un code fixe et serialise l'intention; aucune injection n'a ete etablie dans ce chemin. |
| 21 | `app/forge_handlers.py:1133,1142` | `subprocess.run(..., shell=True)` puis `os.system`; PID initial issu de `os.getpid()`, PID enfant verifie par `isdigit()`. | Non | LOW | Les valeurs observees sont locales et contraintes; aucune entree externe ne se propage dans ces commandes. |
| 22 | `app/forge_resource_manager.py:3250` | `subprocess.run(..., shell=True)` avec la chaine fixe `docker info`. | Non | LOW | Commande constante. |
| 23 | `tools/forge_lmstudio_server.py:47` | `subprocess.run(cmd, shell=True, ...)`; `cmd` parcourt des chaines de commande fixes. | Non | LOW | Commandes constantes. |
| 24 | `tools/forge_proxy_reload.py:26` | `subprocess.run(cmd, shell=True, ...)`; valeurs PID issues du parseur TCP local en entiers. | Non | LOW | Les valeurs inserees sont converties en entiers par le parseur; aucune donnee distante n'a ete trouvee. |
| 25 | `tools/forge_swe_smoke_restart.py:11` | `subprocess.run(..., shell=True)` avec une commande WMIC fixe. | Non | LOW | Commande constante. |
| 26 | `tools/cleanup_nokido.py:19` | `os.system(...)`; utilise `sys.executable` local et une commande d'installation citee. | Non | LOW | Aucun contenu utilisateur ou distant observe dans la commande. |
| 27 | `tools/forge_broker_probe.py:93`, `tools/forge_tui.py:160` | `os.system("cls" if ... else "clear")`. | Non | LOW | Choix entre commandes constantes. |
| 28 | `tools/nokido_launcher.py:87,1214` | `os.system("cls"/"clear")` et `os.system("color")`. | Non | LOW | Commandes constantes. |
| 29 | `app/_internal/_sandbox_nlu.py:39,46,54` | Trois appels `exec()` sur blocs extraits du fichier local `Nokido.py`. | Non | LOW | Le texte source est celui du module versionne, pas une requete ou un fichier externe. |
| 30 | `app/legacy/nokido_testable.py:220` | `exec(compile(code, ...))`; code extrait d'une source locale du depot. | Non | LOW | Source locale versionnee; aucune entree externe n'a ete trouvee. |
| 31 | `tools/forge_library_shifter.py:149` | `exec(snippet, ...)`; snippets du mapping `LIBRARY_MAPPING` fixe. | Non | LOW | Donnee issue d'une constante du module. |
| 32 | `tools/forge_ui_design_cover.py:50` | `exec(skel["code"], ns)`; code produit par le generateur local apres parsing AST. | Non | LOW | Aucune source distante ou entree utilisateur n'a ete trouvee dans le chemin observe. |
| 33 | `tools/forge_ui_repo_cover.py:53` | `exec(module, ns)`; module assemble depuis schemas et formulaires locaux. | Non | LOW | Code genere depuis des donnees locales; aucun chemin externe observe. |
| 34 | `tools/forge_ui_vitals_cover.py:57` | `exec(module, ns)`; module genere depuis metadonnees locales et modele fixe. | Non | LOW | Code genere depuis des donnees locales; aucun chemin externe observe. |
| 35 | `tools/forge_composants.py:166` | `ZipFile(...).extractall(cible)`; archive de composant telechargee, verifiee par taille et SHA-256. | Oui, archive externe mais integite verifiee | LOW | `zipfile` sanitise les chemins de traversal dans la version inspectee; aucun traversal n'a ete identifie. |
| 36 | `tools/forge_composants.py:173` | `tarfile.extractall(..., filter="data")`. | Non, archive source controlee par le flux d'installation inspecte | LOW | Filtre `data` actif. |
| 37 | `tools/forge_dist_install_probe.py:143` | `tarfile.extractall(src)`; archive generee localement par `git archive HEAD`. | Non | LOW | Source d'archive locale, pas une archive externe. |
| 38 | `tools/forge_dist_publish.py:797` | `tarfile.extractall(dist, filter="data")`; archive Git locale. | Non | LOW | Filtre `data` actif et archive locale. |
| 39 | `tools/forge_lean_provision.py:108` | `ZipFile(...).extractall(tmp)`. | Inconnu | LOW | L'extraction est temporaire; `zipfile` sanitise les chemins de traversal dans la version inspectee. |
| 40 | `tools/forge_lean_provision.py:111` | `tarfile.extractall(tmp, filter="data")`. | Non | LOW | Filtre `data` actif. |
| 41 | `tools/bench/mesure_profil_client.py:83` | `tarfile.extractall(dest, filter="data")`; archive Git locale. | Non | LOW | Filtre `data` actif et archive locale. |

## APIs demandees sans cas dangereux qualifie

- `os.popen` : aucun appel qualifiant trouve.
- `eval()` : aucun appel direct qualifiant trouve.
- `yaml.load` sans `SafeLoader` : aucun cas qualifiant trouve.
- `marshal.loads` : aucun appel qualifiant trouve.

Les correspondances `.eval()` et les motifs regex de scanners n'ont pas ete
traitees comme des appels au builtin `eval`.

## Limites

Analyse statique des appels directs et alias reperes dans les fichiers Python
du perimetre. L'exhaustivite n'est pas garantie pour les alias construits
dynamiquement, la reflexion, le code genere hors des callsites directs ou les
wrappers non Python. Les chemins d'entree marques `inconnu` demandent un
examen du deploiement ou des appelants avant toute conclusion de risque
d'exposition.
