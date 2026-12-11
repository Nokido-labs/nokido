# Tri des demandes et pistes owner — Export ChatGPT (2026-11-22)

> **Statut** : Proposition pour arbitrage owner uniquement (aucune écriture effectuée dans le tableau noir ni dans les fichiers `docs/roadmap*`).
> **Source** : `sandbox/demandes_chatgpt_pertinentes_20261122.json` (1 335 éléments extraits sur 83 conversations).
> **Référentiel de couverture** : `docs/ROADMAP.md`, `docs/ROADMAP_GLOBALE_2026-09-06.md`, `docs/roadmap_plan_cognitif_2026-09-13.md`, `docs/roadmap_product_4phases.md`, `docs/roadmap_ameliorations_veille.md`, `docs/roadmap_arbre.json`, `docs/ROADMAP_V15_SYNC.md`, `docs/roadmap_edge_inference_fleet.md`, `docs/roadmap_event_mesh_neural.md`, `docs/roadmap_forge_swarm.md`, ainsi que les zones blackboard `roadmap` (33 faits) et `demandes_owner` (1 000 faits lus, dont 43 `demande_bilan_cgw_*`).

---

## 1. Tableau des demandes et pistes NOUVELLES (triées par valeur décroissante)

Les 21 entrées ci-dessous (17 `DEMANDE`, 4 `PISTE` — issues de 28 éléments bruts après regroupement des quasi-doublons) ne sont pas encore portées explicitement comme items dans la roadmap ni dans `blackboard:roadmap`.

| Rang | Nature | Énoncé court fidèle (avec regroupements éventuels) | Date | Conversation | Verdict code | Proposition d'item de roadmap (1 ligne) |
|---|---|---|---|---|---|---|
| 1 | `PISTE` | Les *docsets*, le graphe Obsidian et les fiches `.md` créées peinent encore à être exploités intelligemment par les LLM via Nokido (malgré `graph ppr` et le RAG). | 2026-11-21 | Audit profond du PPR (3) | `PRESENT` | **P1 — Exploitation structurée des docsets et du graphe Obsidian/`.md`** : raccorder l'indexation docsets/Obsidian au routage RAG/PPR pour les clients LLM. |
| 2 | `DEMANDE` | Mix modèles locaux Ollama et modèles cloud exposés via Ollama (« Ollama Cloud », toujours non sondé) *(regroupement x2 : 05/03)* | 2026-03-05 | Intégration IA dans VSCode | `PARTIEL` | **P1 — Cascade hybride Ollama local + Ollama Cloud** : sonder les modèles cloud Ollama et les intégrer au routeur/cascade sous gouvernance de confidentialité. |
| 3 | `DEMANDE` | Clôture d'un worktree : ne jamais ingérer les logs verbeux dans l'index actif ; archiver le transcript brut à froid et n'indexer à chaud que le diff validé, les métriques et une fiche vers le test NR. | 2026-11-20 | Vérifier le README vivant | `PRESENT` | **P1 — Contrat de clôture worktree (mémoire chaude vs froide)** : archiver les transcripts bruts à froid et n'indexer en RAG actif que diff validé, métriques et pointeur NR. |
| 4 | `DEMANDE` | Le routage M2M va s'étendre au-delà d'Antigravity : garantir un routage multi-clients avec confidentialité et un blackboard dédié si un SSoT commun est nécessaire. | 2026-09-02 | Comparer lexical et vectoriel | `PRESENT` | **P1 — Routage M2M multi-clients et blackboard SSoT dédié** : généraliser le routage M2M inter-surfaces avec isolation/partage de SSoT par mandat. |
| 5 | `PISTE` | N'appliquer la confidentialité stricte que lorsqu'elle est implicite ; en travail collaboratif multi-agents/surfaces, assouplir sans sur-bloquer. | 2026-09-02 | Comparer lexical et vectoriel | `PRESENT` | **P1 — Politique de confidentialité contextuelle M2M** : distinguer le mode confidentiel implicite (strict) du mode collaboratif ouvert dans les gardes de sortie. |
| 6 | `DEMANDE` | Les capacités réelles découvertes un jour ne seront plus celles du lendemain : le registre des capacités doit être dynamique. | 2026-09-04 | Délibération swarm M2M | `PARTIEL` | **P1 — Inventaire dynamique des capacités** : réactualiser périodiquement les capacités réelles (modèles, outils, surfaces) au lieu d'un registre statique. |
| 7 | `DEMANDE` | Faire tourner les services lourds (type `llama`) sans saturer la RAM en faisant allumer et éteindre les services dans l'ordre du workflow par l'autorégulation *(regroupement x2 : 13/09 → 17/09)* | 2026-09-17 | Invoquer sous agents locaux | `PARTIEL` | **P1 — Ordonnancement séquentiel RAM des services par workflow** : piloter l'allumage et l'extinction étape par étape des services lourds (`llama`/reranker/embedder). |
| 8 | `DEMANDE` | Fiabiliser et corriger l'authentification OAuth du lien MCP ChatGPT Web vers le hub Nokido vivant pour éviter le repli sur le dépôt GitHub public *(regroupement x4 : 18/10 → 18/11)* | 2026-11-18 | Architecture cognitive Nokido | `ABSENT` | **P1 — Fiabilité du connecteur OAuth MCP ChatGPT Web** : corriger le flux OAuth et poser un NR bout-en-bout garantissant l'accès à l'état vivant. |
| 9 | `DEMANDE` | Éviter à l'avenir qu'un push absent d'un agent délégué (AGY) ne bloque l'avancement du pipeline. | 2026-09-11 | Choix version et publishers | `PARTIEL` | **P1 — Tolérance au push absent d'un exécuteur délégué** : découpler le pipeline d'intégration/CI via timeout, reprise asynchrone et bascule de lot. |
| 10 | `PISTE` | Enrichir automatiquement le wiki projet (type Wiki.js / documentation éditoriale humaine) depuis l'observabilité et les fiches vérifiées Nokido. | 2026-09-16 | Outils observabilité agents IA | `PARTIEL` | **P2 — Synchronisation éditoriale vers le wiki** : alimenter automatiquement le wiki projet à partir des faits et rapports vérifiés par Nokido. |
| 11 | `PISTE` | Pour éviter la contention SQLite sur la base RAG/vivante, déporter certaines écritures sur un second disque physique. | 2026-09-23 | Prioriser les veilles Nokido | `PARTIEL` | **P2 — Séparation I/O multi-disques SQLite/RAG** : évaluer et benchmarker la répartition des écritures journaux/index/archives sur un second disque. |
| 12 | `DEMANDE` | Imposer aux agents le passage par Playwright MCP pour les interactions et tests navigateur. | 2026-09-11 | Choix version et publishers | `PARTIEL` | **P2 — Standardisation Playwright MCP** : imposer Playwright MCP comme voie unique d'automatisation navigateur et supprimer les contournements ad-hoc. |
| 13 | `DEMANDE` | Extension navigateur Firefox permettant d'envoyer directement une page web vers le hub MCP local. | 2026-04-28 | Origine du Model Context Protocol | `PRESENT` | **P2 — WebExtension Firefox → Hub MCP** : créer une extension Firefox légère envoyant la page courante au pipeline d'ingestion/analyse du hub local. |
| 14 | `DEMANDE` | Rendre VSCode pilotable via MCP et permettre l'orchestration de rôles d'agents (type INCEPTION/MCP) depuis l'éditeur. | 2026-03-05 | Intégration IA dans VSCode | `PRESENT` | **P2 — Surface VSCode pilotable via MCP** : exposer une intégration VSCode permettant au hub Nokido de piloter l'éditeur et d'y orchestrer des rôles. |
| 15 | `DEMANDE` | Analyser les dépôts/espaces Notion et optimiser leur exploitation par pointeurs plutôt que par duplication. | 2026-08-16 | Documentation et architecture Nokido | `PRESENT` | **P2 — Indexation Notion par pointeurs** : optimiser la passerelle Notion en privilégiant des pointeurs stables et des résumés incrémentaux. |
| 16 | `DEMANDE` | Construire dynamiquement le fichier de configuration JSON MCP adapté à chaque dossier de développement. | 2026-03-09 | Serveur MCP pour dev | `PRESENT` | **P2 — Générateur dynamique de config MCP par projet** : produire automatiquement la configuration MCP (`.mcp.json` / contexte) selon le dépôt cible. |
| 17 | `DEMANDE` | Disposer d'une version ou d'un profil léger « sans RAG » distinct de la version complète « avec RAG ». | 2026-03-02 | Limites code IA | `ABSENT` | **P2 — Profil d'exécution léger sans RAG** : formaliser un mode/distribution autonome sans RAG (empreinte minimale) en plus du mode complet. |
| 18 | `DEMANDE` | Disposer d'une interface graphique web fonctionnelle dédiée au chat et au code (au-delà d'une console JSON ou du seul monitoring) *(regroupement x3 : 27/02)* | 2026-02-27 | Roadmap calcul distribué Ollama | `PRESENT` | **P2 — Vue interactive Chat + Code dans le web hub** : évaluer l'ajout d'une interface conversationnelle et d'édition de code en complément de la TUI. |
| 19 | `DEMANDE` | Générer des vidéos gratuitement via MCP en s'appuyant sur les abonnements existants (Gemini/Claude sans API payante). | 2026-04-23 | Veo et accès MCP | `PRESENT` | **P3 — Outil MCP de génération vidéo sur abonnement** : explorer l'intégration Veo/Gemini via interface authentifiée sans consommation d'API payante. |
| 20 | `DEMANDE` | Disposer d'une base de modèles de diagrammes prête à l'emploi. | 2026-04-24 | Veo et accès MCP | `PARTIEL` | **P3 — Bibliothèque de gabarits de diagrammes** : constituer une base réutilisable de diagrammes d'architecture (Mermaid/exemples) exposée par skill/MCP. |
| 21 | `DEMANDE` | Module d'audit actif type « mini-Metasploit » exploitant le RAG orchestrateur, un connecteur SSH PTY interactif et un proxy sur cible. | 2026-03-06 | Recherche documentation Python | `PRESENT` | **P3 (à arbitrer) — Périmètre audit actif SSH PTY + proxy** : décider si un module de pentest actif est intégré ou strictement cantonné aux fixtures défensives. |

---

## 2. Synthèse quantitative par nature (sur les 1 335 éléments)

| Nature | Éléments bruts (JSON) | % du total | Détail après déduplication & rapprochement roadmap |
|---|---:|---:|---|
| **`DEMANDE`** | **70** | 5,2 % | **55 intentions distinctes** : **17 `NOUVELLE`** (24 bruts) · **38 `COUVERTE`** (46 bruts) |
| **`PISTE`** | **11** | 0,8 % | **11 pistes distinctes** : **4 `NOUVELLE`** (4 bruts) · **7 `COUVERTE`** (7 bruts) |
| **`COLLAGE`** | **1 219** | 91,3 % | Textes d'agents (Claude Code, AGY, ChatGPT, logs/hooks/NR) collés par l'owner dans ChatGPT ; écartés |
| **`HORS_SUJET`** | **35** | 2,6 % | Demandes hors Nokido (DNS, satire, benchmarks CP-SAT/VLIW, env perso) et acquittements ponctuels sans valeur roadmap ; écartés |
| **TOTAL** | **1 335** | **100 %** | **66 intentions owner distinctes** : **21 `NOUVELLE`** · **45 `COUVERTE`** |

> **Note de qualité sur le JSON d'entrée** : le champ `nature` automatique du JSON classait 1 256 `demande` et 79 `piste`, mais ~91 % des éléments étaient en réalité des **collages de réponses d'agents** (`« Le hook m'arrête »`, `« Je m'arrête là »`, `« Je vérifie… »`, bilans d'audit). Le tri manuel sur l'ensemble des 1 335 entrées a permis d'isoler les 81 véritables prises de parole/décisions owner (`70 DEMANDE` + `11 PISTE`).

---

## 3. Annexe de traçabilité — Principaux groupes `COUVERTE` (pointeurs roadmap)

Pour vérification sans réouverture d'enquête, les 45 intentions owner déjà couvertes pointent notamment vers :
- **NPU / Organe visuel (`Set-of-Mark` / `forge_vision_som`)** *(x2, 2026-11-21)* → `bb:roadmap/roadmap_npu_xdna1_20261121` (évaluation détecteur UI avant tout câblage).
- **Analogie corps cybernétique autonome / boucle fermée** *(x5, 2025-11 → 2026-11-21)* → `docs/ROADMAP.md` (P0/P1), `bb:roadmap/roadmap_proprioception_20261121`, `bb:roadmap/roadmap_physio_2_signalisation_20261121`.
- **Cœur Nokido central, LLM = clients + transients cognitifs** *(x4, 2026-09-11 → 2026-09-17)* → `docs/roadmap_plan_cognitif_2026-09-13.md` (`C0.3`), `bb:demandes_owner/demande_bilan_cgw_7b93fc9e`.
- **Alignement `CLAUDE.md` / `AGENT.md` émanant de Nokido** *(x2, 2026-09-12)* → `docs/ROADMAP.md` (l.84), `docs/roadmap_arbre.json#P1_installeur_cli_gouvernance_propagee_20261024`, `bb:demandes_owner/demande_bilan_cgw_516563f3`.
- **ACP pour Zed IDE** *(2026-09-12)* → `docs/roadmap_plan_cognitif_2026-09-13.md` (`P1`, l.143-170).
- **Quotas M2M/Swarm dynamiques & spécialisation des modèles** *(2026-09-13)* → `docs/ROADMAP.md` (P0 boucle endocrine→gate) & `docs/roadmap_arbre.json` (`P1_routage_executeur_par_difficulte`).
- **Autorégulation étendue à toute la surface et aux prothèses** *(2026-09-13)* → `docs/roadmap_arbre.json#p1_toute_la_surface_regulable_20261014`, `bb:roadmap/P2_tailscale_prothese_proposee_installation_20261031`.
- **Execute `forge_knowledge_concierge` (fan-out RRF) & voisins de travail PPR** *(2026-11-20/21)* → `bb:demandes_owner/demande_bilan_cgw_09857f79`, `bb:roadmap/roadmap_graph_ppr_saillance_20261121`.
- **Veilles passées réingérées + Soif épistémique** *(2026-09-05, 2026-09-23)* → `bb:roadmap/roadmap_p1_veille_reingestion_driftes_20261114`, `docs/ROADMAP.md` (`Px`), `bb:roadmap/roadmap_p1_noosphere_phase0_sondes_20261114`.
- **Installation / distribution publique (`nokido-agent`, winget) & alertes Dependabot** *(2026-09-09/10)* → `docs/roadmap_product_4phases.md`, `docs/roadmap_arbre.json#P2_distribution_winget_npm_20261021`, `docs/ROADMAP_GLOBALE_2026-09-06.md` (Palier 0).
- **Vibe CLI (contre 429 Mistral), réduction tokens Claude Code, CI complète & `forge_tdd`** *(2026-09 → 2026-10)* → `docs/roadmap_arbre.json#executeurs_cli_supplementaires_vibe_opencode_20261016`, `#P1_contexte_p0_mesure_p1a_diete_hooks_20261020`, `bb:roadmap/roadmap_p0_ci_rapide_deterministe_certifiante_20261114`, `#roadmap_p1_garde_tdd_rouge_dabord_20261016`.
- **Arène darwinienne (`forge_darwinian_arena`), NCCM (`netcfg-agent`), ONNX/Proxy, recherche web autonome** → `docs/roadmap_arbre.json#rfc_darwinian_arena` (`GELE`), `docs/roadmap_product_4phases.md` (Phase 2), `docs/ROADMAP_GLOBALE_2026-09-06.md` (Palier 3), `docs/roadmap_arbre.json#roadmap_organe_recherche_unique_20261110`.
