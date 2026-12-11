# Organisation des roadmaps v2 — qui fait quoi (22/11/2026)

Demande owner (22/11 ~23 h 15) : « reconstruire l'organisation des roadmaps en prenant en compte toute l'intelligence à
dispo, lien de dépendance, MCTS, GOAP et sous-GOAP ». Préalable (23 h 20) : « faire parler tous les historiques de
sessions […] de manière chronologique […] pour reconstituer l'arborescence des réflexions ».

Règle : **aucun moteur parallèle**. Chaque étape est portée par une brique qui existe déjà ; on l'étend.

## Chaîne

```
historiques (toutes surfaces)          forge_conv_indexer  -> rag_chunks conv_* (famille = surface)
        |
énoncés owner datés + surface          forge_intent_verifier._enonces (plages d'index, jamais de scan)
        |  tri parole / collage        _accumuler + est_collage_chatgpt_web  (L3 : contexte d'agent collé)
        v
arbre des réflexions                   _supersessions (remplace) + _filiation (raffine, L2) + _fils_de_reflexion
        |                              _graphe_universel : UniversalGraph, PPR, communautés
        v
items roadmap unifiés                  forge_roadmap_keeper.structurer / migrer_structurer (zone bb `roadmap`)
        |  dépendances                 contraintes_item (apres, pas_avant, exclusif, remplace, palier, echeance)
        |                              + task depend_de + empreintes_collision (mêmes fichiers)
        v
vagues                                 forge_roadmap_keeper.vagues (+ _trouver_cycles)
priorité                               forge_roadmap_keeper.plan_puct (MCTS/PUCT, bonus épistémique)
sous-GOAP par item                     app/forge_goap.decompose_goal -> PlanTree / SubGoal
allocation                             forge_roadmap_keeper.allouer_lecture -> task assign (DAG depend_de)
clôture                                preuve_cloture / exiger_preuve_cloture (commit + test)
vue                                    forge_roadmap_keeper.arbre -> docs/roadmap_arbre.json
```

## Étape 0 — mesures du 22/11 (sans balayage : seeks sur idx_rag_source couvrant)

| Surface (famille) | Sessions | Dernière | Note |
|---|---|---|---|
| Claude Code `conv_claude` + `conv_claude_m` | 254 + 659 | 21/11 | couvert |
| AGY `conv_agy` | 900 | 16/11 | nocturne 22/11 : 485 sessions sur disque, 0 insérée — transcriptions des slots headless hors `AGY_HISTORY` ? (hypothèse, L4) |
| Codex `conv_codex` (+ `codex`) | 100 (+32) | 21/11 | couvert |
| Gemini CLI `conv_gemini` | 30 | 05/06 | fin normale (remplacé par AGY) |
| ChatGPT `conv_chatgpt` | 1180 | ? | `created_at` vide : dates à reprendre de l'export (L4) |
| claude.ai `conv_claude_desktop`, `conv_gemini_web` | 91, 17 | ? | sans date ; exports introuvables au nocturne (L4) |
| OpenCode, Mammouth | 0 | — | non indexés (L4) |

Énoncés owner : 9 775 datés (`sandbox/demandes_verifiees.json`). Bruit relevé : des lignes de CLAUDE.md (tableaux)
comptées comme demandes (61× pour une seule) → L3.

## Lots (DAG `task assign depend_de`)

| Lot | Brique | Livrable + NR | Dépend de | Exécutant |
|---|---|---|---|---|
| L1 | forge_intent_verifier | surface conservée + repli sandbox des sorties — FAIT `b08d6dd2c` | — | Claude |
| L2 | forge_intent_verifier | `_filiation`, `_fils_de_reflexion`, arête `raffine` | L1 | AGY L |
| L3 | forge_intent_verifier | exclusion des lignes de fichiers d'instructions collés (CLAUDE.md, RULES_SHARED, AGENTS, GEMINI, skills) | L2 (même fichier) | OpenCode |
| L4 | forge_conv_indexer | trous : AGY slots, OpenCode, Mammouth, dates ChatGPT/claude.ai | — | enquête puis correctif |
| R0 | rapport | `docs/rapports/arbre_reflexions_<date>.md` : fils datés, surfaces, intentions vivantes vs remplacées | L2, L3 | Claude vérifie |
| L5 | forge_roadmap_keeper | unifier les sources éclatées (ROADMAP*.md, roadmap_*.md, zones `roadmap`/`demandes_owner`) en items structurés | R0 | AGY L |
| L6 | forge_roadmap_keeper | dépendances explicites : fils de réflexion -> tags `apres`/`remplace` ; collisions de fichiers -> `exclusif` | L5 | OpenCode |
| L7 | forge_roadmap_keeper + forge_goap | sous-GOAP : `decompose_goal` par item ouvert, persisté (`persist_plan`), lien item -> plan_id | L5 | AGY L |
| L8 | forge_roadmap_keeper | régénérer `arbre`, `vagues`, `plan_puct` ; vue unique | L6, L7 | job |

## Invariants

- Une intention remplacée (`recouverte_par`) ne commande plus : elle reste visible, marquée, jamais supprimée.
- `UNKNOWN` ≠ `NO` : une surface non indexée rend ses intentions ILLISIBLES, pas absentes.
- Aucune lecture du RAG hors plages d'index ; jamais `RAGEngine` dans un script.
