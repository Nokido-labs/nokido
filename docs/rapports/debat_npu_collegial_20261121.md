# Débat collégial NPU XDNA1 — conclusion mesurée (21/11/2026)

Demande owner : « un débat collégial avec tous les modèles joignables pour bien trancher, il doit forcément y avoir un
rôle possible » — hypothèse éprouvée, pas présumée. Matériel : Ryzen 7 8700G (Phoenix, XDNA1), SDK Ryzen AI 1.7.1
(`ryzen-ai-final`), aucun GPU dédié.

## Panel
- Par `ask` (job, 3 tours, sortie brute `C:/tmp/laforge_jobs/out/debat_npu_collegial/`) : gemini, groq, cohere,
  openrouter_free, cerebras, ollama local (réponse dégénérée, écartée). Écartés à la sonde : mistral (403 offre),
  grok (clé invalide 400), deepseek (402 solde), lmstudio (non chargé), gemini_cli / codex_cli / copilot_cli
  (`SESSION_ONLY`, `app/forge_resolver.py:38` : un CLI à abonnement par `ask` exige la session de l'owner ; joignables
  par TÂCHE, profil OAuth de l'exécuteur).
- Par tâche, avec accès au code : AGY (`docs/rapports/debat_npu_position_antigravity_20261121.md`). Codex : tâche
  réaffectée à MISTRAL, rien produit.
- Contradicteur externe : ChatGPT web (collé par l'owner) : chercher les calculs perceptifs déportables, pas un petit
  LLM ; mesurer la vision sur capture réelle sans câbler ; piste temporelle = hypothèse de recherche.
- La synthèse automatique du panel (groq) INVENTAIT du contexte (IMU/audio 100 Hz, Vitis AI 3.5, `xrt::run`,
  fichiers cités inexistants) : écartée ; synthèse faite par l'intégrateur sur les réponses brutes.

## Mesures (toutes sur la machine)
| Charge | CPU p50 / CPU consommé par inférence | NPU p50 / CPU consommé | Placement NPU | Job |
|---|---|---|---|---|
| CNN quicktest 32×32 | 7,9 ms / 64,8 ms | 2,5 ms / ~0 | 398/2, 1 sous-graphe | job_c0be9117d65a |
| **YOLOv8m AMD 640×640** | 299,5 ms / 2 339 ms | **28,5 ms / 0,5 ms** | 1 293/4, 1 sous-graphe | job_fb8813b37c33 |
| **YOLOv5s AMD 640×640** | 99,5 ms / 767 ms | **9,6 ms / 1,0 ms** | 910/4, 1 sous-graphe | job_fb8813b37c33 |
| MiniLM-L12 QDQ XINT8 | 15,9 ms / 127,5 ms (FP32) | 112,8 ms / 947 ms | 1 282/227, 74 sous-graphes ; cosinus 0,67 | job_5e888addf9c9 |
| MiniLM INT8 dynamique | — | 0 op. NPU | rejeté (IPU_PHX) | job_3d6ea14c41c9 |
| Temporel Conv2d 1×k (16×512, 6 couches), quark | 0,21 ms / 1,9 ms | 0,38 ms / 0 | 44/2, 1 sous-graphe | job_fb8813b37c33 |
| Temporel Conv1d natif | 0,11 ms / 1,6 ms | quark ÉCHOUE ; ORT QDQ → 0 op. NPU | non exploitable en 1.7.1 | job_fb8813b37c33 |
| TCN dilaté (Conv2d) | — | 0 op. NPU | dilatation non placée | job_4eff0ed5c1c4 |
| CNN texte (Conv2d 1×k) | 0,13 ms / 1,25 ms | 0,42 ms / 0,08 ms | 32/2, 1 sous-graphe | job_4eff0ed5c1c4 |

Règles de placement établies : quark XINT8 (échelles puissance de 2) requis — ORT QDQ ordinaire n'est pas placé ;
convolutions non dilatées en Conv2d ; Transformers fragmentés et infidèles.

## Verdicts
| Rôle | Verdict | Fondement |
|---|---|---|
| **Sens visuel par CNN** (détection d'éléments d'interface, état d'écran ; `tools/forge_vision_som.py:37-58` = ébauche) | **ÉTABLI comme rôle naturel du NPU** | ×10 en latence et ~2,3 s de CPU économisés par image (YOLOv8m), 1 sous-graphe. Reste à câbler un organe RÉEL (décision owner ; ChatGPT : pas avant de valider la qualité de détection sur captures réelles). |
| Perception temporelle des signaux du corps (Conv2d 1×k) | **HYPOTHÈSE DE RECHERCHE** | Faisable sur NPU (1 sous-graphe), gain = délestage CPU seulement à cette taille ; la QUALITÉ face aux seuils n'est pas démontrée (NEURO-3 négatif sur RAM seule) — à prouver sur données tenues à l'écart. |
| Embeddings / Transformers / LLM | **REJETÉ** | Mesuré : plus lent, fragmenté, infidèle (Phoenix). |
| Audio (préfiltre VAD/mot de réveil) | Exploratoire | Aucun flux audio câblé ; whisper NPU = Ryzen AI 300, pas Phoenix. |

Conclusion : l'hypothèse de l'owner est **vérifiée pour la vision** — le NPU XDNA1 est un substrat sensoriel
périphérique pour les CNN lourds (×10, CPU libéré), pas un second cerveau. Il n'est pas indispensable au corps
aujourd'hui ; il le devient dès qu'un sens visuel réel est câblé.

## Défauts trouvés pendant le débat (à corriger)
- `ask(gemini_cli)` depuis le hub rend `ok: true` avec `"status":"ERROR"` dans le texte (authentification échouée,
  65 s) : faux vert.
- Clés/fournisseurs hors service : grok (clé invalide), deepseek (solde), mistral (offre).
