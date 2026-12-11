# Apport OmniRoute -> Nokido : quotas, capteurs, rotation (27/11)

Source : `github:cheaper-inference/OmniRoute` (2 817 fichiers dans V:, lus par `idx_rag_source`, jobs
job_2ec3895e7f87, job_f2611d68b954, job_ea435060b9d5). H: ne contient qu'une citation (pxpipe, generative-ai).

## Symptome Nokido qui motive la lecture (mesure du 27/11)
Pre-vol binaire OK (4 surfaces, 110093) puis, en travail reel : `deepseek-v4.1-flash-free` (13:55:05),
`nemotron-3.5-super-vl-free` (13:55:26), `mimo-v2.6-flash-free` (13:56:29) tous en « limite gratuite » `-32603`,
marques INDISPONIBLES 6 h ; rotation aveugle vers des modeles freres du meme compte. Le veilleur `--task` ne
voyait rien (statut seul). Hypothese (non prouvee : message `-32603` tronque) : pool OpenCode free PARTAGE.

## Ce que fait OmniRoute (fichiers)
| Brique | Fichier | Principe |
|---|---|---|
| Quota lu a la source | `open-sse/services/opencodeQuotaFetcher.ts` | API officielle OpenCode : % d'usage par fenetre (glissante, hebdo, mensuelle), cache 60 s |
| Compteur quand aucune API | `freeModelQuotaFetcher.ts` | requetes comptees sur 5 h et 7 j, corrigees par Retry-After / X-RateLimit-*, sonde |
| Pre-vol de quota | `quotaPreflight.ts` | « troca proativa de conta » : % restant minimal par fenetre, bascule AVANT l'echec |
| Choix par score | `combo/quotaScoring.ts` | restant x pression de reset (poids 5 h 0,45/0,55, hebdo 0,25/0,75, mensuel 0,25/0,75) |
| Portefeuille partage | `accountFallback/sharedWalletCredits.ts` | un 402 de pool commun ne verrouille pas le modele : tourner vers un frere est inutile |
| Classes d'erreur | `creditExhaustionSignals.ts`, `perModelFailureScope.ts` | credit epuise (terminal) / limite de debit (courte, Retry-After) / echec du MODELE (404, 401 unsupported) |
| Plafond de refroidissement | `accountFallback/cooldownCap.ts` | backoff exponentiel toujours borne |
| Journal et sante | `routing/events.ts`, `rateLimitManager/log.ts`, `providerCooldownTracker.ts`, `connectionCircuitBreaker.ts`, tableau `ProviderHealthMatrixCard` / `ProviderHealthAutopilotCard` | evenements temps reel, matrice de sante, ajustement automatique |

## Ecarts Nokido (briques EXISTANTES a etendre, pas de systeme parallele)
1. Pre-vol binaire -> pre-vol de QUOTA : etendre `forge_quota_tracker` (capte deja headers / Retry-After / 429) par
   un lecteur OpenCode (API d'usage) et un compteur a fenetres pour les gratuits sans API.
2. `_reaffecter` / rotation OpenCode : ordre fixe -> score (restant x pression de reset) ; pool partage = ne pas
   tourner vers un frere du meme compte.
3. `-32603` « limite gratuite » = toujours 6 h -> classer (credit epuise / debit / modele) et borner le delai.
4. Veilleur : evenements du journal d'executeur emis (fait 27/11, `forge_job_watch_cli --task`).

## Telemetrie (job_dd13acc0aac4) : `open-sse/services/routing/otel.ts`
Puits OTLP optionnel : chaque evenement de routage = un span aux conventions GenAI (`gen_ai.provider.name`,
`gen_ai.request.model`, `gen_ai.operation.name`, `gen_ai.usage.input_tokens/output_tokens`). Sans SDK (fetch vers
`/v1/traces` OTLP/HTTP JSON) ; `record()` = tampon borne O(1), vidange asynchrone, plus ancien abandonne en
surcharge (jamais de contre-pression) ; inactif sans `OMNIROUTE_OTEL_ENDPOINT` / `OTEL_EXPORTER_OTLP_ENDPOINT` ;
aucun secret ni prompt. Generique OTLP (pas d'OpenObserve en dur).
Transposition (decision owner 24/11 OTLP -> OpenObserve via `forge_otel_export`) : un span GenAI par tentative de
delegation (executeur, modele SERVI, quota, limite, rotation) -> capteur temps reel des executants dans OpenObserve.

## Comparaison avec nos fournisseurs en echec (census sandbox/free_tier_census.json du 20/11, PERIME ; job_3e8789d2c58a)
| Notre echec | Classe OmniRoute | Geste |
|---|---|---|
| Mistral devstral-*/medium/small 429 `limit-req-minute: 0` ; large 403 | modele hors offre (`modelScopedAccessDenial`) | retirer du catalogue de la cle, ne pas retenter |
| groq/cerebras/openrouter/nvidia 404 ; nvidia 410 | modele retire (`perModelFailureScope`) | rafraichir les ids de modeles |
| deepseek 402, hf 402 | credit epuise (`creditExhaustionSignals`) | terminal jusqu'a recharge |
| zai GLM 429 sans Retry-After | Z.ai code 1113 = solde insuffisant en 429 | credit epuise, pas debit |
| openrouter :free 429 | `openrouterFreeWindow` : fenetres comptees localement (API = USD seulement) | compteur local |

Modules cles :
- `opencodeFreeTierSkip.ts` : refus gratuit OpenCode = PORTEE REQUETE, pause ~3 min modele seul (freres eligibles),
  « jusqu'a ce que la forme de la requete change » -> notre 6 h est disproportionne ; la TAILLE de nos requetes
  (consigne + fichier 51 Ko) est une cause possible (hypothese a mesurer, contredit le « pool partage »).
- `antigravityCredits.ts` : sur `quota_exhausted` AGY, re-essai avec `enabledCreditTypes: ["GOOGLE_ONE_AI"]` (credits
  Google One AI des comptes Pro). A verifier : pilotable ou non depuis le CLI `agy`.
- `mistralAmbiguousAuth.ts` : meme 401 nu pour cle revoquee ET quota epuise ; 3 avertissements souples / 1 h puis
  conclusion. Recoupe la confusion cle Vibe / cle Studio du 27/11.
Sans equivalent nomme dans OmniRoute : Mammouth, LM Studio, llama.cpp, Pollinations, Together, HF, Cohere
(ILLISIBLE : peut-etre traites par le chemin generique `genericQuotaFetcher`).

## Hors OmniRoute mais revele le meme jour
Les delegues OpenCode n'executent RIEN : `run` / `oracle_python_repl` en « erreur protocolaire resultType », pas de
shell -> aucune mesure `fb` possible -> livrable = copie de la base (job_0d4e96c9). Un delegue d'optimisation sans
execution ne peut pas mesurer.
