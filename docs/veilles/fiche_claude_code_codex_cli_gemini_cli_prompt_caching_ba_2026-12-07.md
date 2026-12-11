## PATTERNS
- Un plafond de dépense atteint peut répondre HTTP 429 sans en-tête `retry-after`. L'erreur se répète alors jusqu'à une date de remise à zéro calendaire, si bien qu'on ne peut pas réessayer après un court délai.
- Les quotas se remettent à zéro selon des horloges différentes suivant le fournisseur : début du mois en UTC, minuit heure du Pacifique pour le RPD, fenêtre glissante de 5 h combinée à un plafond hebdomadaire.
- Le repli se fait en trois couches : abonnement principal, modèles de secours sur la même plateforme, puis clés API payées à l'usage.
- Les lectures de cache ne comptent pas dans l'ITPM pour la plupart des modèles Claude. Le cache sert donc aussi à réduire la pression sur les limites de débit.
- Avant chaque appel au modèle, la taille des résultats d'outils est bornée : les sorties volumineuses sont remplacées par des références.

## NOKIDO_EXISTING
- [OBSERVED] `extraire_delai_rate_limit` lit d'abord `Retry-After` (en secondes ou en date HTTP), puis les en-têtes `x-ratelimit-reset*` ; si aucun n'est exploitable, il n'invente aucun délai (source: tools/forge_free_tier_census.py:174) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Sur un 429, `_appel_free_tier` refait une seule tentative si le délai extrait est inférieur ou égal à 30 s, et appelle `consigner_quota_epuise` au-delà de 30 s (source: tools/forge_free_tier_census.py:1491) (code: C2 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [OBSERVED] Un 429 sans délai exploitable lève `Limite429` sans appeler `consigner_quota_epuise` ; un 402 lève `SANS_SOLDE` (source: tools/forge_free_tier_census.py:1491) (code: C2 @eff4ed995d2b)

## EVIDENCE
- [DECLARED] Les 429 liés au plafond de dépense mensuel Claude n'ont pas d'en-tête retry-after et échouent sans interruption jusqu'au 1er du mois suivant à 00:00 UTC ou jusqu'à un changement de tier (preuve: E221, E228, E249)
- [DECLARED] Le RPD quotidien de l'API Gemini se remet à zéro à 00:00 heure du Pacifique (preuve: E258, E263)
- [DECLARED] Google Antigravity applique un double plafond : une fenêtre glissante de 5 heures et un plafond hebdomadaire (preuve: E257, E260, E265)
- [DECLARED] Le routage de repli en trois couches sépare l'abonnement principal IDE/CLI, les modèles de repli non principaux sur la même plateforme et les clés API payées à l'usage (preuve: E259, E260)
- [DECLARED] Pour la plupart des modèles Claude, les lectures de cache ne comptent pas dans l'ITPM, contrairement aux jetons placés après le dernier point de cache et aux jetons de création de cache (preuve: E216, E220, E226)
- [DECLARED] `applyToolResultBudget` limite la taille de chaque message en remplaçant les sorties volumineuses par des références de contenu, avant les autres étapes de compactage (preuve: E145 -- PARTIALLY_SUPPORTED)
## GAPS
- [UNKNOWN] Un 429 sans retry-after n'est pas classé comme plafond de dépense mensuel avec une échéance au 1er du mois à 00:00 UTC (recherche: spend_cap; plafond_mensuel dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] L'échéance de remise à zéro du RPD Gemini à minuit heure du Pacifique n'est pas calculée (recherche: America/Los_Angeles; reset_rpd dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (DESACCORD : jury en desaccord : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=SUPPORTED)
- [UNKNOWN] La fenêtre glissante de 5 h et le plafond hebdomadaire d'Antigravity ne sont pas modélisés (recherche: fenetre_glissante_5h; plafond_hebdo dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)
- [UNKNOWN] Aucun budget ne borne la taille des résultats d'outils avant compaction (recherche: applyToolResultBudget; tool_result_budget dans app/,tools/) -- recherche non probante : 0 occurrence ne prouve que l'absence des motifs (NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## MINIMAL_EXPERIMENT
- Test pytest : remplacer (monkeypatch) `urllib.request.urlopen` dans `_appel_free_tier` pour qu'il lève un `HTTPError` 429 avec des en-têtes vides.
- Résultat attendu : `consigner_quota_epuise` est appelé avec le motif `spend_cap` et l'échéance « 1er du mois suivant, 00:00 UTC » pour les fournisseurs Anthropic.
- Variante Gemini : l'échéance consignée est le prochain 00:00 heure du Pacifique.
- Modification limitée à la branche `delai is None` (lignes 1522-1528) : aucun nouveau module, `Limite429` est toujours levée.
- Critère de réussite : le fournisseur est sauté par `verifier_et_sauter_fournisseur` jusqu'à l'échéance consignée.

## NR
- Un 429 avec retry-after inférieur ou égal à 30 s donne toujours exactement une nouvelle tentative après `time.sleep(delai)`.
- Un 429 avec retry-after supérieur à 30 s appelle toujours `consigner_quota_epuise` avec `HTTP 429 retry-after=<n>s`.
- Un 402 lève toujours `RuntimeError("HTTP 402 : SANS_SOLDE")`.
- `extraire_delai_rate_limit` garde exactement les mêmes sorties : `Retry-After`, puis `x-ratelimit-reset*`, puis la forme `1m26s`, puis `None`.

## DECISION
valeur: EXPERIENCE
- Veille wj_1754a89675 : le seul apport actionnable est le traitement des 429 sans retry-after (plafond de dépense) et des échéances de remise à zéro par fournisseur ; les autres motifs (boucle d'agent, permissions, extensions) n'apportent rien à Nokido dans ce lot.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 3 partielles, 3 non couvertes, 0 illisibles.

- [PARTIELLE] Quels sont les mécanismes exacts de routage multi-provider pour basculer dynamiquement entre Claude Code, Codex CLI et Gemini CLI en cas d'erreur 429 ? (affirmations: 1, 4)
- [PARTIELLE] Quelles sont les conditions d'activation et d'optimisation du prompt caching sur les différentes API (Anthropic, OpenAI, Google) pour réduire la consommation de tokens en 2026 ? (affirmations: 5)
- [PARTIELLE] Quelles sont les limites techniques et opérationnelles des quotas et des free tiers imposés par chaque fournisseur sur ces outils CLI ? (affirmations: 1, 2, 3)
- [NON_COUVERTE] Quel est le coût comparatif par million de tokens entre l'utilisation des appels unitaires et l'utilisation de l'API batch pour chaque fournisseur ?
- [NON_COUVERTE] Quels algorithmes de backoff (exponentiel, jitter) offrent la meilleure résilience face aux rate limits sous forte charge ?
- [NON_COUVERTE] Comment les architectures local-first et les stratégies de cache inter-fournisseurs se comparent-elles en termes de latence et de souveraineté des données ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 6/6 ; code 2/5, hors sujet 2 ; lacunes 0/4 gardees ; couverture PARTIAL ; detail : journal de promotion, ligne du 2026-12-07T03:46:45.238327+00:00

> Couverture de la matiere : PARTIAL -- 13/256 fragments cites, 33/256 montres en entier au modele ; non cites : E1, E2, E3, E4, E5, E6, E7, E8, E9, E10, E11, E12, E13, E14, E15, E16, E17, E18, E19, E20, E21, E22, E23, E24, E25, E26, E27, E28, E29, E30, E31, E32, E34, E36, E37, E38, E39, E40, E41, E42 ; tronques : E36 ; NON montres au modele : E37, E38, E39, E40, E41, E42, E43, E44, E45, E46, E47, E48, E49, E50, E51, E52, E53, E54, E55, E56, E57, E58, E59, E60, E61, E62, E63, E64, E65, E66, E67, E68, E69, E70, E71, E72, E73, E74, E75, E76
