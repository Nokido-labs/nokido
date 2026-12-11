## PATTERNS
- Agent de code local en CLI, distinct d'une variante cloud et d'une intégration IDE.
- Installeur autonome avec un miroir principal et un repli sur GitHub Releases, que l'on peut forcer par une variable d'environnement.
- Plusieurs canaux d'installation : script shell ou PowerShell, npm, Homebrew, binaire précompilé.
- Binaires livrés par triplet de plateforme, chaque archive contenant un seul exécutable à renommer.
- Deux modes d'authentification : compte d'abonnement ChatGPT par défaut, clé API en option.

## NOKIDO_EXISTING
- [OBSERVED] Nokido traite des dumps gitingest de dépôts. Si le manifeste `.processed` est illisible, le tour est INDETERMINE et rien n'est réingéré (source: app/forge_autonomous_loops.py:2283) (code: C1 @eff4ed995d2b)
- [UNKNOWN] Un modèle que le census prouve hors d'usage est refusé et jamais tenté (source: tools/forge_palier_effort.py:143) (code: C5 -- NOT_SUPPORTED : jury : claude-sonnet-5-5=NOT_SUPPORTED ; gemini-4-hydrogen-low=NOT_SUPPORTED)

## EVIDENCE
- [DECLARED] Codex CLI est un agent de code d'OpenAI qui tourne en local sur l'ordinateur de l'utilisateur (preuve: E1)
- [DECLARED] Codex Web est l'agent d'OpenAI hébergé dans le cloud, distinct de Codex CLI (preuve: E2 -- PARTIALLY_SUPPORTED)
- [DECLARED] Les installeurs autonomes téléchargent par défaut depuis le site d'OpenAI et se replient sur GitHub Releases si un téléchargement de métadonnées ou d'artefact échoue. `CODEX_INSTALLER_USE_RELEASES_OPENAI_COM=false` force GitHub Releases (preuve: E3 -- PARTIALLY_SUPPORTED)
- [DECLARED] Codex CLI s'installe aussi par `npm install -g @openai/codex` ou par `brew install cask codex` (preuve: E5)
- [DECLARED] Chaque archive de release contient un seul binaire dont le nom inclut la plateforme, à renommer en `codex` après extraction (preuve: E5, E6)
- [DECLARED] La connexion recommandée passe par un compte ChatGPT (Plus, Pro, Business, Edu, Enterprise) ; l'usage par clé API demande une configuration supplémentaire (preuve: E6)
## GAPS
- [UNKNOWN] neant -- lacune non instrumentee : aucune recherche declaree

## MINIMAL_EXPERIMENT
- Aucune expérience à mener : la matière se limite au README d'installation et de distribution de Codex CLI. Elle ne décrit aucun mécanisme interne (boucle agent, sandbox, outils, contexte) qui pourrait se comparer à un organe de Nokido.

## NR
- Aucun test de non-régression à créer : aucune modification n'est proposée.

## DECISION
valeur: A_ECARTER
- NO_ACTIONABLE_DELTA pour la veille wj_83cb15d97c (openai/codex, ingestion codex-rs). Les fragments E1 à E6 ne couvrent que l'installation, la distribution des binaires et la connexion, ce qui n'apporte aucun motif utilisable par Nokido. Une nouvelle ingestion ciblée sur `codex-rs/` (sources Rust de la boucle agent et de la sandbox) sera nécessaire avant toute nouvelle évaluation.

## COUVERTURE

Questions decoupees du theme AVANT les preuves, jugees sur les seules affirmations certifiees (non bloquant) : 0/6 couvertes, 1 partielles, 5 non couvertes, 0 illisibles.

- [NON_COUVERTE] Quel est le mécanisme exact de ré-ingestion du code source par l'outil CLI codex-rs dans l'architecture OpenAI (2026) ?
- [PARTIELLE] Quelles sont les conditions matérielles, logicielles et d'authentification requises pour activer cette ré-ingestion locale ? (affirmations: 6)
- [NON_COUVERTE] Quelles sont les limites de taille de contexte et de débit de traitement imposées par l'implémentation Rust (codex-rs) ?
- [NON_COUVERTE] Quels sont les coûts induits en tokens, bande passante et latence pour une base de code de taille moyenne (100k lignes) ?
- [NON_COUVERTE] Comment codex-rs se compare-t-il aux approches RAG locales traditionnelles en termes de précision et de consommation de ressources ?
- [NON_COUVERTE] Quels sont les risques de sécurité et de fuite de données associés à la ré-ingestion continue des flux de code ?

> Manifeste : modele claude-opus-5-5 ; code @eff4ed995d2b ; preuves 5/5 ; code 1/5, hors sujet 3 ; lacunes 0/1 gardees ; couverture COMPLETE ; detail : journal de promotion, ligne du 2026-12-07T02:04:54.233628+00:00

> Couverture de la matiere : COMPLETE -- 5/6 fragments cites, 6/6 montres en entier au modele ; non cites : E4
