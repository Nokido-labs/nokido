# Audit du dépôt Nokido — 2026-12-12

## Synthèse exécutive

Nokido est un projet de recherche/ingénierie ambitieux : un runtime local-first d’orchestration d’agents et de modèles, avec hub MCP, mémoire RAG, routage multi-fournisseurs, régulation de ressources et contrôles d’accès. La documentation assume explicitement le statut **alpha** et distingue plusieurs capacités expérimentales ou partielles. Le projet est donc mieux évalué comme une plateforme d’expérimentation avancée que comme un produit prêt à être déployé sans expertise sur des environnements sensibles.

**Priorités recommandées :** (P0) fermer l’autorité non authentifiée de la gateway lorsqu’elle est exposée ; (P1) aligner les deux configurations Docker et borner les ports publiés ; (P1) rendre reproductibles les images ; (P2) séparer les suites d’observation des gates de livraison ; (P2) réduire le nombre de services actifs simultanément et formaliser leurs contrats/SLO.

## Périmètre et limites

Revue statique du snapshot de `main` (`347c37556124e415d5c61f2fcd55feaedc1f3f30`), centrée sur README, politique de sécurité, configurations Docker, workflow de suite pure et gateway de routage. La revue de sécurité a été effectuée sans exploitation ni contact de services réels. Aucun build, test complet, test dynamique, revue exhaustive de chaque module, audit de dépendances, analyse de données de production ou évaluation médicale/réglementaire n’a été réalisé. Les constats ci-dessous ne valent donc pas certification de sécurité ou de conformité.

## Résumé des vulnérabilités relevées

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | `app/forge_router_gateway.py` | 324-349, 357 | Endpoints d’autorité sans authentification ; `X-Agent-ID` falsifiable et transfert MASTER_DEV non protégé si la gateway est exposée | 9/10 |

### 1. Prise d’autorité de la gateway sous condition d’exposition — MEDIUM

Les routes `/authority/transfer` et `/authority/acquire` reposent sur l’identité reçue via `X-Agent-ID`, sans authentification cryptographique de l’appelant. Le transfert ne vérifie pas le détenteur actuel. Le même identifiant fourni peut ensuite satisfaire la vérification de rôle de `/generate`. La gateway écoute par défaut sur `127.0.0.1`, ce qui réduit fortement l’exposition par défaut ; le risque devient exploitable si `LAFORGE_GATEWAY_HOST` la lie à une interface joignable par un tiers. Cela compromet l’autorité de cette gateway, mais ne prouve pas à lui seul un accès direct à d’autres données ou secrets.

**Correction recommandée :** authentifier toutes les routes sensibles avec une identité non falsifiable (jeton signé/credential de service), autoriser le transfert selon une politique explicite distincte de l’identité déclarée, borner `ttl`/`max_tokens`, et maintenir l’écoute locale par défaut. Ajouter un test négatif couvrant un appel anonyme et un `X-Agent-ID` arbitraire.

## Risques de configuration et de livraison

### 2. Deux profils Docker avec des frontières réseau différentes — risque élevé d’exposition involontaire

Le `docker-compose.yml` à la racine lie les ports publiés à `127.0.0.1`. Le fichier `docker/nokido/docker-compose.yml`, recommandé dans le README pour Docker, publie notamment le hub (`8766:8766`) et Ollama (`11434:11434`) sans adresse hôte explicite. Docker publie alors généralement ces ports sur toutes les interfaces, sous réserve du pare-feu et de la configuration de l’hôte. Cela contredit l’attente documentée d’un hub local-only et augmente la surface d’attaque sur un poste ou serveur connecté au réseau.

**Action :** choisir une source Compose canonique ; lier explicitement les ports locaux à `127.0.0.1` dans le profil destiné au poste local. Documenter séparément tout déploiement distant avec authentification, TLS, filtrage réseau et procédure de vérification effective.

### 3. Images Docker à tags flottants — reproductibilité et chaîne d’approvisionnement

Le Compose modulaire utilise des tags tels que `ollama/ollama:latest`, `denoland/deno:alpine`, `adminer:latest` et `searxng/searxng:latest`. Une reconstruction ultérieure peut donc incorporer des versions différentes sans changement du dépôt, compliquant le diagnostic, le rollback et l’audit de vulnérabilités.

**Action :** épingler versions et digests pour les images de production ; automatiser les mises à jour et scans, puis promouvoir une image testée plutôt que reconstruire implicitement `latest`.

### 4. La suite pure hébergée est explicitement en observation

`.github/workflows/suite-pure.yml` se déclenche sur `essai/**` ou manuellement, passe `--observation` et indique que le code de sortie est forcé à zéro pendant la mesure du bruit. C’est utile comme observateur, mais ce workflow ne constitue pas un gate bloquant de fusion/livraison. Cela ne permet pas de conclure que les autres workflows ne disposent pas de gates.

**Action :** conserver l’observation pour mesurer les faux positifs, puis promouvoir les contrôles stables dans un workflow bloquant sur les branches de livraison, avec artefacts JUnit et critères de réussite documentés.

## Critique par métier

### Pilotage produit et gestion de projet

**Points forts :** le README distingue les niveaux de maturité, donne des mesures d’installation et de ressources, et reconnaît les capacités partielles plutôt que de présenter tous les sous-systèmes comme achevés.

**Risque principal :** le périmètre est extrêmement large (hub, mémoire, plusieurs protocoles d’agents, fournisseurs LLM, services polyglottes, régulation et intégrations). Le README mentionne 108 services déclarés, environ 12 Go de mémoire privée pour l’organisme complet et une mémoire RAG d’environ 53 Go. Ce coût opérationnel rend difficile la validation end-to-end et l’expérience d’un nouveau contributeur.

**Recommandation :** piloter par un parcours de valeur vertical et mesurable : profil client minimal, installation reproductible, appel MCP authentifié, routage local, persistance/recherche RAG, puis extensions. Pour chaque jalon, préciser propriétaire, état (déclaré/observé/validé), critères d’acceptation, budget matériel, rollback et SLO.

### Architecture logicielle et IA bio-inspirée

La séparation conceptuelle mémoire / système nerveux / immunité / régulation aide à raisonner sur les responsabilités. Les invariants documentés — notamment séparer transport, application et capacité — sont une bonne discipline épistémique.

La métaphore organique ne doit toutefois pas remplacer les contrats logiciels. Le nombre de services et la diversité Python/Deno/Rust/Go créent des risques de contrats divergents, d’imports croisés, de démarrages partiels et de dépendances circulaires. Il faut que le modèle anatomique corresponde à des interfaces vérifiables, à des propriétaires de modules et à des tests de contrat, pas seulement à une taxonomie.

**Recommandation :** définir le noyau stable (hub, identité/autorisation, routage, mémoire), versionner les contrats inter-services, publier la matrice dépendances/états et garder les prototypes (SNN, inférence active, évolution autonome) derrière des profils opt-in avec métriques et critères d’arrêt.

### Développement logiciel / full stack

Le dépôt couvre un large éventail de surfaces : package Python, hub MCP, clients et configurations, dashboard/service web, Compose, et composants Deno/Rust/Go. Les quick starts et les versions traduites facilitent l’adoption, mais deux fichiers Compose d’usage courant avec des comportements réseau différents sont une source directe de confusion.

**Recommandation :** maintenir un seul chemin d’installation de référence ; tester les commandes copiées du README en CI sur environnements propres ; ajouter un smoke test de bout en bout hub/client et des tests de compatibilité de schémas entre services. Maintenir une matrice supportée (OS, Python, profils, GPU, mémoire) plutôt que laisser les extras déterminer implicitement la compatibilité.

### Processus, exploitation et fiabilité

Les mesures de ressources et les workflows d’observation sont de bons signes d’exploitation réfléchie. En revanche, observation et preuve de livraison doivent rester clairement séparées : un workflow dont le résultat est non bloquant ne prouve pas que le système satisfait les critères de release.

**Recommandation :** avoir un profil minimal dont le démarrage et le health-check sont rapides et déterministes, un profil complet explicitement coûteux, des tests de reprise après arrêt, sauvegarde/restauration RAG, migration et compatibilité de configuration. Définir les SLO de disponibilité, latence, consommation et récupération avant d’augmenter l’autonomie.

### Sécurité

La politique de sécurité est relativement transparente : limites des hooks clients, limites de l’isolation locale, disclosure privé et hypothèses de confiance sont explicites. Le contrôle par identifiant de header dans la gateway est cependant en contradiction avec les principes d’identité non falsifiable décrits ailleurs. Les frontières réseau des Compose doivent également être cohérentes avec la promesse local-first. Les contrôles documentés ne remplacent pas une validation par défaut refusée sur chaque entrée MCP et chaque outil à effet de bord.

**Recommandation :** traiter d’abord l’authentification de la gateway et l’exposition réseau ; puis tester les refus (anonyme, jeton invalide, ring insuffisant, egress interdit, payload invalide), journaliser les décisions sans secrets, et intégrer une revue des dépendances/actions et des images épinglées à la release.

### Usage médical et responsabilité

Aucun élément de cette revue ne permet de qualifier Nokido de dispositif médical ni d’évaluer une quelconque fonction clinique. En l’état de la documentation, il s’agit d’un runtime d’agents et de modèles, pas d’un outil de diagnostic ou de décision thérapeutique. Ne pas l’utiliser pour orienter un diagnostic, un triage ou un traitement. Si une finalité clinique est envisagée, la traiter comme un nouveau projet réglementé : analyse de risques, protection des données de santé, validation clinique indépendante, traçabilité, supervision humaine et qualification réglementaire selon les juridictions visées.

## Plan d’action priorisé

1. **P0 — Sécuriser la gateway** : identité authentifiée et autorisation forte pour toutes les routes d’autorité ; tests négatifs sur la voie HTTP réelle.
2. **P1 — Fermer les écarts de déploiement** : Compose canonique, ports locaux liés à loopback, avertissement explicite pour exposition distante.
3. **P1 — Reproductibilité** : versions/digests d’images et inventaire SBOM vérifié à la release.
4. **P2 — Signaux CI** : garder les observateurs non bloquants tant que nécessaire, mais définir et rendre bloquants les critères de livraison prouvés.
5. **P2 — Réduction du risque système** : publier un profil minimal supporté, contrats inter-services, SLO et étapes de rollback.
6. **P3 — Cadrage d’usage** : maintenir une frontière nette entre plateforme IA générale et tout usage médical/à conséquence élevée.

**Conclusion :** la vision est cohérente et la documentation de maturité est plus honnête que la moyenne des projets de cette ambition. Le risque dominant n’est pas l’absence d’idées ou de sous-systèmes, mais la surface opérationnelle et de confiance très large. La priorité devrait être la sécurisation et la stabilisation du plus petit parcours complet avant d’ajouter des organes ou de revendiquer une maturité supérieure.
