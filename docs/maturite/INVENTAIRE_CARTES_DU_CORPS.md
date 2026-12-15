---
contract: inventaire_cartes_du_corps
version: 1.0
etag_reference: 4067e9b6ce7b9b1e
---

# Inventaire des cartes du corps (Nokido)

Recensement en lecture seule des 14 cartographies du corps, de leurs producteurs, formats, clés d'identification, champs d'état, dates de production et consommateurs connus.

> **Vérification d'intégrité (`etag`)** : les lectures de l'arbre partagé sont validées par passage de `si_etag="4067e9b6ce7b9b1e"` lors des relectures via le hub afin de détecter toute dérive entre le worktree courant et l'arbre de référence.

| carte | fonction productrice (fichier:ligne) | fichier de sortie (chemin) ou « en mémoire » | format | clé par laquelle elle désigne un module | champs qui portent une AFFIRMATION sur l'état | date de production lisible ? (champ ou mtime) | consommateurs connus (fichier:ligne) |
|---|---|---|---|---|---|---|---|
| 1 | `_maj_carte` (`tools/forge_module_census.py:335`), `main` (`tools/forge_module_census.py:473`) | `sandbox/workspace/organ_map_full.json` (+ `module_inventory.md`, `section10.md`, `non_classes.json`) | json (et md) | nom de fichier (`forge_*.py`) dans `module_organ` ; chemin relatif (`app/forge_*.py`) dans `non_classes.json` | appartenance à un organe dans `module_organ`, absence dans `non_classes.json` (`? non classe`) | oui : champ `generated_at` (ISO UTC) + mtime fichier | `tools/forge_module_census.py:355` (fusion), `app/forge_signal_atlas.py` (`_census_organes`), `app/forge_module_cards.py`, `app/forge_self_awareness.py`, `app/forge_memoire_active.py`, `app/forge_veille_digest.py` |
| 2 | `atlas` (`app/forge_signal_atlas.py:281`), `findings` (`app/forge_signal_atlas.py:470`) | en mémoire (`dict` retourné par `atlas()` / `findings()`) | json / dict (exportable en mermaid/html via `to_mermaid`, `to_html`) | chemin relatif ou nom de module dans `emetteurs` / `consommateurs`, et nom du signal (`signal`) | `verdict` (`COUPLE`, `PRODUCTEUR_SANS_CONSOMMATEUR`, `CONSOMMATEUR_SANS_PRODUCTEUR`, `INERTE`, `SANS_MESURE_EMETTEUR`, `ASSUME`, `ARTEFACT_RESOLVEUR`), `niveau_preuve`, `marque` (`vivant` / `ancien`) | non (calculé à la volée en mémoire) | `app/forge_signal_atlas.py:470` (`findings`), `app/forge_signal_atlas.py` (`to_mermaid`, `to_html`, `to_n8n`, `to_nodered`) |
| 3 | `_liens_atlas` (`app/forge_anatomy_state.py:853`), `_preuve_atlas` (`app/forge_anatomy_state.py:843`) | en mémoire (`dict` retourné par `_liens_atlas`, mis en cache `_ATLAS_CACHE`, alimente `get_anatomy_state`) | json / dict | stem du fichier (`Path(fichier).stem`) pour `par_module`, `organe` pour `recensement`, `port` pour `par_port` | `etat` (`OK`, `ABSENT`, `ILLISIBLE`), `directs`, `recensement` (`niveaux`, `res`, `ex`) | oui : `genere_ts` (mtime du fichier `_ATLAS_IR` lu) | `app/forge_anatomy_state.py` (`get_anatomy_state`) |
| 4 | `page_autonome` (`app/forge_graph_explorer.py:281`) + `_build_index` (`app/forge_ast_index.py:83`) | `page_autonome` : chaîne HTML autonome en mémoire ; `_build_index` : en mémoire (`dict`) | html (embarquant json IR + cytoscape) / dict (`forge_ast_index`) | chemin relatif normalisé (`app/forge_*.py`) dans `imports_from`, `imported_by`, `calls` ; `id` / `fichier` dans l'IR | `n_files`, `n_edges`, `imports_from`, `imported_by`, `calls` (présence/absence de liens AST) | oui dans `forge_ast_index` : `built_ts` (`time.time()`) | `app/forge_graph_explorer.py` (`get_orchestration_graph`, routes FastAPI) |
| 5 | `build_atlas` (`app/forge_proprioception.py:454`) | en mémoire (`dict` retourné par `build_atlas()`, écrit dans rapport via `write_report`) | json / dict | nom de module sans `.py` (`mod` dans `ORGAN_MAP`) et `f"{mod}.py"` pour `body_regulation.json` | `alive` (bool), `vitality` (%), `innervation` (%), `regulation` (`ZONE_MORTE`, etc.), `phantom_organs`, `denervated_modules`, `body_dead_zones` | non dans le dict retourné (lit `st_mtime` des modules pour `age_days`) | `app/forge_proprioception.py` (`run_cycle`, `write_report`) |
| 6 | `census` (`app/forge_organ_agents.py:260`), `integrate` (`app/forge_organ_agents.py:357`) | en mémoire (`dict` retourné par `census()`, déclaré dans `forge_keeper_base` via `integrate()`) | json / dict | nom de famille (`family`) et liste d'organes (`organs`), pas par fichier module | `status`, `missing_wiring`, `by_status`, `critical_points` | non | `app/forge_nervous_map.py:109` (`organ_agents`), `app/forge_keeper_base.py` (via `integrate()`) |
| 7 | `organ_agents` (`app/forge_nervous_map.py:94`) | en mémoire (`dict` retourné par `organ_agents()`, agrégé dans `nervous_map` / `snapshot`) | json / dict | noms de `keepers`, `flow_control` (agents), `organ_families` | présence dans les listes `keepers`, `flow_control`, `organ_families` (et `liveness` / `drift` dans `forge_nervous_map.py`) | non dans `organ_agents()` | `app/forge_nervous_map.py` (`nervous_map`, `snapshot`, `integrate`) |
| 8 | `atlas_donnees` (`tools/forge_savoir_census.py:544`) | en mémoire (`dict` retourné par `atlas_donnees()`, affichable/sérialisable via `main`) | json / dict | nom du magasin (`nom`) et chemin (`chemin`) | `lacunes`, `integrite_mesure`, `fraicheur_mesure`, `_etat_chemin` | oui : champ `genere` (`%Y-%m-%d %H:%M:%S`) | `tools/forge_savoir_census.py` (`main`) |
| 9 | `_rapport` (`tools/forge_ui_nervous_census.py:745`) | en mémoire (`str` Markdown généré par `_rapport`, écrit par `main`) | md | nom de surface (`web_hub`, `graph`, `netcfg_ui`), URL de page et élément DOM | `verdict` (`CABLE`, `CABLE_AUTH`, `MORT`, `INCERTAIN`, `EXTERNE`, `PRUDENCE`, `JS_OPAQUE`, `VISUEL`, `CONTROLE`), `invisible_agent`, `socket` | oui : paramètre `date` dans le titre du rapport | `tools/forge_ui_nervous_census.py` (`main`) |
| 10 | `capacite` (`tools/forge_skill_capability_graph.py:245`) | en mémoire (`_INDEX` de `Capacite` indexé par `skill::mode`) | objet Python en mémoire | `cle = "%s::%s" % (skill, mode)` | `Effet` (nature, garantie), `Fait` (`hors_controle`) | non | `tools/forge_skill_capability_graph.py` (`planifier`, `vers_action_goap`) |
| 11 | `build_mermaid_from_graph` (`app/forge_panorama_builder.py:253`) ; `generate_mermaid` (`app/forge_mermaid_gen.py:141`) | en mémoire (`str` Mermaid ; `dict` `{ok, code, type, elapsed_ms, source, error}`) | mermaid (et dict/json wrapper) | nom court de module (`_short(mod)`) | topologie des dépendances sortantes (`A --> B`) ; `ok` (validation syntaxe Mermaid) | non | `app/forge_panorama_builder.py` (`build_panorama`) |
| 12 | `census` (`tools/forge_log_surface.py:215`) | en mémoire (`dict` retourné par `census()`, fusionnable via `fusion`) | json / dict | famille (`depot`, `nssm`, `docker`, `lmstudio`, `wsl`, `windows`) et chemin/clé de fichier de log | `etat` par fichier (`_etat_fichier`), agrégé dans `resume[fam][etat]` | oui : `ts` (`time.time()`) | `tools/forge_log_surface.py` (`fusion`, `main`) |
| 13 | `analyser` (`tools/forge_reachability_ledger.py:241`) ; `verifier` (`tools/forge_capability_contracts.py:140`) | en mémoire (`dict` retourné par `analyser()` / `verifier()`) | json / dict | `analyser` : `nom` (symbole/constituant) + `depot` + `fichier` ; `verifier` : nom de contrat (`CONTRATS`) | `analyser` : `vivant` (bool), `etat` (`REVENU`, `DISPARU`, etc.), `surface_observable` ; `verifier` : `etat` par contrat dans `resume` | non (lit `date_suppr` pour les disparus) | `tools/forge_reachability_ledger.py` (`main`), `tools/forge_capability_contracts.py` (`main`) |
| 14 | `censer` (`tools/forge_history_census.py:57`), `main` (`tools/forge_history_census.py:284`) | `sandbox/history_census.json` (ou `--out`) | json | chemin relatif git (`chemin` / `rel`) et nom de dépôt (`nom`) | `hors_suivi` (vivant sur disque mais hors git), `morts_reelles`, `faux_departs`, `survie_par_mois` (`nes`, `sur_place`, `migres`, `morts_reels`) | oui : `genere` (`%Y-%m-%dT%H:%M:%S`) + `premier` / `dernier` (dates commits) | `tools/forge_history_census.py` (`main` affiche le résumé) |

---

## CLE COMMUNE

La clé qui permet de joindre le plus grand nombre de cartes est **le nom du module Python** (sous forme de nom de fichier `forge_*.py` ou de stem `forge_*`, éventuellement normalisé depuis le chemin relatif `app/forge_*.py` ou `tools/forge_*.py`).

- **Cartes qui la portent (directement ou par normalisation triviale)** :
  1. `forge_module_census.py` (`forge_*.py` dans `module_organ`, `app/forge_*.py` dans `non_classes.json`)
  2. `forge_signal_atlas.py` (chemins/modules dans `emetteurs` / `consommateurs`)
  3. `forge_anatomy_state.py` (`Path(fichier).stem` dans `par_module`)
  4. `forge_ast_index.py` / `forge_graph_explorer.py` (chemin relatif `app/forge_*.py`)
  5. `forge_proprioception.py` (stem `mod` et `f"{mod}.py"`)
  6. `forge_panorama_builder.py` (`_short(mod)`)
  7. `forge_reachability_ledger.py` (`fichier` / `nom`)
  8. `forge_history_census.py` (chemin relatif git `chemin`)

- **Cartes qui ne la portent pas** :
  - `forge_organ_agents.py` (indexé par `family` et `organs`)
  - `forge_nervous_map.py` (`organ_agents` indexé par `keepers`, `flow_control`, `organ_families`)
  - `forge_savoir_census.py` (indexé par magasin de données `nom` / `chemin`)
  - `forge_ui_nervous_census.py` (indexé par surface UI et URL)
  - `forge_skill_capability_graph.py` (indexé par `skill::mode`)
  - `forge_log_surface.py` (indexé par famille système et fichier de log)
  - `forge_capability_contracts.py` (indexé par nom de contrat)

---

## CONTRADICTIONS POSSIBLES

1. **`forge_proprioception.py` (`build_atlas`) vs `forge_module_census.py` (`_maj_carte`)**
   - `forge_proprioception` peut marquer un module `alive: True` mais `regulation: "ZONE_MORTE"` (et l'ajouter à `denervated_modules`) s'il est absent ou mort dans `body_regulation.json`, alors que `forge_module_census` le classe activement dans `module_organ` sous un organe vivant.
2. **`forge_signal_atlas.py` (`atlas`) vs `forge_ast_index.py` (`_build_index`)**
   - `forge_signal_atlas` peut émettre `verdict: "INERTE"` ou `"PRODUCTEUR_SANS_CONSOMMATEUR"` sur un signal/module si aucune lecture dynamique ou AST spécifique n'est détectée, alors que `forge_ast_index` montre des arêtes actives dans `imported_by` / `calls` pour le même fichier.
3. **`forge_history_census.py` (`censer`) vs `forge_reachability_ledger.py` (`analyser`)**
   - `forge_history_census` classe un fichier présent sur disque mais non suivi par git dans `hors_suivi` (angle mort git), tandis que `forge_reachability_ledger` (qui s'appuie sur `git ls-files` via `index_references` / `noms_vivants`) peut ne pas le voir vivant ou le laisser en `DISPARU` selon son état git.
4. **`forge_module_census.py` (`_maj_carte`) vs `forge_anatomy_state.py` (`_liens_atlas`)**
   - `forge_module_census` conserve les anciennes entrées de `module_organ` (fusion sans écrasement) et peut donc rattacher un module à un organe historique, alors que `_liens_atlas` lit `n.get("organe")` depuis l'IR courant (`_ATLAS_IR`) et peut attribuer le module à un autre organe ou ne pas le relier (`par_module`).
5. **`forge_proprioception.py` (`build_atlas`) vs `forge_signal_atlas.py` (`atlas`)**
   - `forge_proprioception` calcule `innervation` uniquement sur `ORGAN_MAP` (~45 organes canoniques) et `body_regulation.json`, pouvant afficher un organe sain (`vitality: 100`), alors que `forge_signal_atlas` révèle des signaux `CONSOMMATEUR_SANS_PRODUCTEUR` ou `SOURCE_ILLISIBLE` sur les modules de ce même organe.
