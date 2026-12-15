# Spécification — Conseil multi-rôles pour toutes les surfaces

- **Date** : 2026-12-13
- **Statut** : Phase 1 — Spécification vérifiable + correspondance code (aucun code ni NR écrit)
- **Demande owner** : 13/12 ~23 h 10 — *« tu n'utilises pas assez les rôles métiers pour endosser plusieurs points de vue par LLM ; étends le rôle advisory depuis Nokido à tous les agents possibles »*

---

## 1. État présent (correspondance code)

| Brique | Fonction / symbole | Fichier:ligne | Appelée par | Ce qui manque pour un avis multi-rôles |
|---|---|---|---|---|
| **Point d'entrée conseil** | `conseiller(tache, etape, contexte, max_tokens)` | `app/forge_llm_router.py:L2512-L2526` | Chaîne `use_case="conseil"` via `get_router().call_cascade(...)` | Voix unique générique (*« Tu es un conseiller »*). Aucun paramètre `roles` / `personas`, aucun routage par persona métier, aucun appel multi-fournisseurs. |
| **Chaîne de modèles conseil** | `USE_CASE_CHAINS["conseil"]` | `app/forge_llm_router.py:L958` (utilisée à `L2520`) | `conseiller()` (`app/forge_llm_router.py:L2520-L2521`) | Sert uniquement à la cascade séquentielle d'un appel unique, pas à la répartition de N rôles sur N fournisseurs distincts. |
| **Dispatch métier** | `_engine()`, `_personas_metier(pe)`, `dispatch(task)` | `app/forge_metier_dispatch.py:L47-L50`, `L53-L72`, `L179-L200` | CLI / appelants internes de routage métier | Sélectionne un seul `best` persona (+ `alternatives` non exécutées). Ne pilote pas N avis parallèles ni l'assignation de fournisseurs distincts. |
| **Moteur de personas** | `PersonaEngine.get_persona(name)`, `PersonaEngine.route_intent(task_description)` | `app/forge_persona_engine.py:L117-L118`, `L120-L129` | `forge_metier_dispatch.py` (`_engine`, `_personas_metier`, `dispatch`) | `route_intent` ne fait qu'un choix binaire de modèle (`gemini-3.1-pro-preview` vs `gemini-2.5-flash-lite`), sans multi-rôles ni diversité de fournisseurs. |
| **Pool de fiches métiers** | `_fiche(slug, name, kb_domain, res)` | `tools/forge_metier_pool.py:L107-L134` | Génération du pool de personas métiers | Produit les fiches compatibles `PersonaEngine` (`kb_domain`, `expertise`, `constraints`), mais n'est pas relié à `conseiller()`. |
| **Prismes d'audit** | `build_persona(lens)`, `all_personas()` | `app/forge_audit_personas.py:L107-L112`, `L115-L116` | Auditeurs spécialisés | Fournit des prismes d'audit fixes (`LENSES`), non branchés sur `conseiller()` ni sur les personas métiers. |
| **Rôles dialectiques** | `DebateRole`, `extract_cot`, `anonymise`, `participants_pour`, `ordre_de_parole` | `app/forge_debate_roles.py` (squelette) | Débat dialectique | Protocole de débat tour par tour ; pas d'intégration avec `conseiller()` pour un avis multi-rôles rapide. |
| **Résolution de panel** | `resolve_provider_panel(roles_providers, *, context, fallbacks, status)` | `app/forge_resolver.py:L92-L108` | Appelants de panels multi-rôles | **Brique existante prête** : assigne chaque `(role, provider)` à un fournisseur `LIVE` et substitue les morts par un fallback `live_fb` non encore utilisé (`used`). Non appelée par `conseiller()`. |
| **Supervision scalable** | `_strong_panel(...)`, `oversee(task, output, panel=3)` | `app/forge_scalable_oversight.py:L69-L84`, `L87-L119` | Supervision / audit | Réservé au verdict d'audit (`approve`/`flag`/`reject`) avec `STRONG_PRIORITY` ; n'utilise pas les personas métiers ni `conseiller()`. |
| **Exposition MCP `conseiller`** | Handler MCP / registre | `app/forge_mcp_registry.py:L3977` (schéma de l'outil MCP `conseiller`), `:L2424` (`"conseiller": 3`, ring maximal), `:L9739` (`handle_conseiller`) | Surfaces MCP | Exposé aujourd'hui en mono-rôle à toute surface de ring ≤ 3 (vérifié 14/12 par l'intégrateur) ; le paramètre `roles` reste à ajouter. |

---

## 2. Exigences (contrat vérifiable)

### EX-ADV-01 — Sélection de N rôles issus des personas du corps
- **Exigence** : Un appel à `conseiller()` peut demander `N` rôles (ex. `roles: list[str] | None = None`). Chaque rôle demandé doit correspondre à un persona enregistré du corps (`PersonaEngine` / `_personas_metier` ou prisme `forge_audit_personas.LENSES`), jamais à un prompt inventé à la volée. Si un rôle est inconnu, il est refusé explicitement (`erreur` dite).
- **Critère d'acceptation OBSERVABLE** : NR `tests/nr/test_conseil_multi_roles_nr.py::test_ex_adv_01_personas_du_corps` — vérifier que pour `roles=["<persona_valide_1>", "<persona_valide_2>"]`, les prompts envoyés proviennent de `PersonaEngine.build_system_prompt` / `build_persona`, et qu'un rôle inexistant retourne une erreur explicite sans exécuter de prompt inventé.
- **Menace** : Dérive de rôle / prompt-injection ou dilution de l'expertise métier par des personas ad hoc non gouvernés.
- **Organe porteur EXISTANT** : `app/forge_llm_router.py` (`conseiller`) + `app/forge_persona_engine.py` (`PersonaEngine`) + `app/forge_metier_dispatch.py` (`_personas_metier`).

### EX-ADV-02 — Résolution sur fournisseurs vivants gratuits et rendu par rôle
- **Exigence** : Chaque rôle retenu est résolu sur un fournisseur vivant gratuit via `resolve_provider_panel()` (`app/forge_resolver.py:L92-L108`). La réponse rendue par `conseiller()` inclut les avis **par rôle**, chacun accompagné du `fournisseur` effectivement utilisé (et des éventuelles erreurs/escalades).
- **Critère d'acceptation OBSERVABLE** : NR `tests/nr/test_conseil_multi_roles_nr.py::test_ex_adv_02_resolution_panel_et_rendu_par_role` — avec un mock de `resolve_provider_panel` et du routeur, vérifier que chaque rôle reçoit son propre bloc `{role, avis, fournisseur, erreur}` et que les fournisseurs morts sont substitués.
- **Menace** : Appel sur fournisseur mort/payant non autorisé, ou agrégation opaque masquant quel modèle a produit quel avis.
- **Organe porteur EXISTANT** : `app/forge_resolver.py` (`resolve_provider_panel`) + `app/forge_llm_router.py` (`conseiller`).

### EX-ADV-03 — Diversité des fournisseurs entre rôles
- **Exigence** : Deux rôles d'un même appel ne partagent pas le même fournisseur lorsqu'un autre fournisseur vivant est disponible dans le pool. Si la diversité est impossible (pool vivant plus petit que `N`), le partage est **explicitement dit** dans la réponse (champ dédié / avertissement).
- **Critère d'acceptation OBSERVABLE** : NR `tests/nr/test_conseil_multi_roles_nr.py::test_ex_adv_03_diversite_fournisseurs` — vérifier qu'avec 2 rôles et ≥ 2 fournisseurs vivants, les 2 fournisseurs assignés sont distincts ; avec 2 rôles et 1 seul fournisseur vivant, le partage est signalé explicitement.
- **Menace** : Monoculture de modèle (biais corrélé) déguisée en avis multi-points de vue.
- **Organe porteur EXISTANT** : `app/forge_resolver.py` (`resolve_provider_panel`, suivi `used`).

### EX-ADV-04 — Accès multi-surfaces par le hub, ring et vérité d'échec (`UNKNOWN != NO`)
- **Exigence** : Toute surface (AGY, Codex, OpenCode, Copilot, Mammouth, pairs MCP) peut appeler `conseiller` via le hub avec son `ring` respectif. Tout refus de ring, indisponibilité de fournisseur ou échec d'appel est **dit** (`UNKNOWN != NO`) : jamais un avis vide ou un échec partiel n'est présenté comme un consensus.
- **Critère d'acceptation OBSERVABLE** : NR `tests/nr/test_conseil_multi_roles_nr.py::test_ex_adv_04_surfaces_ring_et_echecs_dits` — vérifier que chaque surface autorisée obtient une réponse structurée, qu'un ring insuffisant retourne un refus explicite, et qu'un fournisseur en échec laisse `avis=""`, `fournisseur=None`, `erreur!=None` sans faux consensus.
- **Menace** : Silence sur panne ou contournement de ring, induisant l'appelant en erreur sur un faux consensus.
- **Organe porteur EXISTANT** : `tools/nokido_hub.py` + `app/forge_mcp_registry.py` + `app/forge_llm_router.py` (`conseiller`).

### EX-ADV-05 — Extension de `conseiller` sans système parallèle
- **Exigence** : La capacité multi-rôles doit être implémentée comme une **extension rétrocompatible** de `conseiller()` dans `app/forge_llm_router.py` (paramètre optionnel `roles=None`), et non comme un module parallèle concurrent. Raison : `conseiller()` porte déjà les bornes (`CONSEIL_CONTEXTE_MAX`, `CONSEIL_AVIS_MAX`), la cascade `use_case="conseil"` et le contrat d'erreur dit.
- **Critère d'acceptation OBSERVABLE** : NR `tests/nr/test_conseil_multi_roles_nr.py::test_ex_adv_05_retrocompatibilite_conseiller` — vérifier qu'un appel historique `conseiller(tache, etape, contexte)` sans `roles` conserve exactement le comportement et les clés de retour existantes.
- **Menace** : Duplication de logique de routage/bornage et divergence des contrats d'erreur entre deux modules.
- **Organe porteur EXISTANT** : `app/forge_llm_router.py` (`conseiller`, `L2512-L2526`).

### EX-ADV-06 — Membrane opsec avant envoi cloud
- **Exigence** : Tout contexte envoyé à un fournisseur cloud par `conseiller()` (en mono-rôle comme en multi-rôles) doit passer par la membrane (`redact_text` + `pre_flight`) avant émission.
- **Critère d'acceptation OBSERVABLE** : NR `tests/nr/test_conseil_multi_roles_nr.py::test_ex_adv_06_membrane_cloud` — injecter un secret synthétique dans `contexte` et vérifier que `redact_text` / `pre_flight` sont appelés et qu'aucun secret brut n'atteint le fournisseur cloud.
- **Menace** : Fuite de secrets ou de données sensibles vers des fournisseurs LLM externes.
- **Organe porteur EXISTANT** : `app/forge_llm_router.py` (`conseiller`) + membrane opsec (`redact_text`, `pre_flight`).

---

## 3. Table d'accessibilité par surface

| Surface | Peut appeler `conseiller` aujourd'hui ? (fichier:ligne \| INCONNU) | Ce qui manque |
|---|---|---|
| **AGY** | Oui en mono-rôle si son ring ≤ 3 : `app/forge_mcp_registry.py:L3977` / `:L9739` (ring de la surface : registre des agents) | Paramètre `roles` (EX-ADV-01..03) et rendu par rôle. |
| **Codex** | Mono-rôle si ring ≤ 3 (même handler) ; ring : registre | Exposition via le hub (`tools/nokido_hub.py`) avec `ring` explicite et rendu multi-rôles. |
| **OpenCode** | Mono-rôle si ring ≤ 3 (même handler) ; ring : registre | Exposition via le hub (`tools/nokido_hub.py`) avec `ring` explicite et rendu multi-rôles. |
| **Copilot** | Mono-rôle si ring ≤ 3 (même handler) ; ring : registre | Exposition via le hub (`tools/nokido_hub.py`) avec `ring` explicite et rendu multi-rôles. |
| **Mammouth** | Mono-rôle si ring ≤ 3 (même handler) ; ring : registre | Exposition via le hub (`tools/nokido_hub.py`) avec `ring` explicite et rendu multi-rôles. |
| **Pairs MCP** | Mono-rôle si ring ≤ 3 (même handler) ; ring : registre | Contrat d'appel MCP unifié sur `conseiller` (paramètre `roles`, diversité fournisseurs, membrane). |
