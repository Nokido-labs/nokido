# Lot H : quel outil pour récupérer l'historique ChatGPT Web sans attendre l'export officiel ? (21/11/2026)

Rôle : architecte d'intégration de la mémoire épisodique. Étude seulement : aucun des six outils n'a été installé ni lancé, et aucun code n'a été écrit.

Révision du 21/11 (reprise) : elle répond à l'avis A_CORRIGER du conseiller. L'adaptation est maintenant **spécifiée ligne à ligne** (§ Recommandation). Elle est **juste dans les deux formes de ZIP possibles** (agrégat unique, ou un JSON par conversation), et une forme imprévue ne peut plus être marquée `INDEXE` en silence. La souveraineté locale est traitée à part (§ Local-first).

## Sources lues et leurs limites

- **RAG** : pour chaque dépôt, seule la fiche `github:<owner>/<repo>/FICHE_DEPOT.md` est dans la base (environ 800 caractères : le début du README et l'arborescence). Je les ai lues en entier par clé primaire (`rag_chunks.id` : 8c0a6e1bac40cc7e, 31f9ebd84f8de0d5, 26e505eeea9d6f22, 5b27876219232f98, 191234158491ce2e, ce4c0b2625fa63ab). Je n'ai trouvé aucun autre fichier source de ces dépôts dans la base.
- **API GitHub** (outil hub `github`, lecture seule) : `info` sur les six dépôts (licence, `pushed_at`), ainsi que `README.md` de linktozk et de thekester. Pour thekester, j'ai aussi lu `files src/`, `commits` et **le début de `src/content.js`** (environ 8 Ko sur 101 Ko : l'outil tronque la suite).
- **Recherche de code GitHub dans thekester** : `"conversation.json"` → 0 résultat, `"conversations.json"` → 0 résultat. `raw.json` ne renvoie que `README.md`, et le passage concerné se trouve dans la partie tronquée de la lecture. `opts.json` renvoie `src/content.js`, sans le numéro de ligne. WebFetch (lecture du fichier brut) m'a été **refusé** dans cette session.
- **Code de Nokido** : `tools/forge_guet_exports.py:30-105` (relu en entier) et `tools/forge_conv_exports.py:81-102, 137-154, 183-212`.
- **ILLISIBLE** veut dire « non lu », pas « absent ». Une case ILLISIBLE ne prouve pas que la fonction manque.
- Le « plan conseillé » joint à l'assignation (date de 2024 pour linktozk, lecture du localStorage, sortie `conversations.json` identique, licence GPL-3.0 pour gpt-history-mcp) est **contredit par les sources**. Il a été écarté et la grille ci-dessous ne s'en sert pas.

## Ce que le guet sait lire aujourd'hui

- `forge_guet_exports.membre_conversations` (l.30-47) repère le contenu d'un zip à partir de ses fichiers `.json`. Il prend d'abord `conversations.json` (tri l.36-37), puis le premier `.json` dont les 64 premiers Kio contiennent `"mapping"` (l.40-44). Il le classe alors en `chatgpt`, et **ne renvoie qu'UN seul membre**.
- `traiter` **n'extrait que ce membre** (`z.extract(membre, dest)`, l.98). Il l'indexe (`indexer(dest / membre, …)`, l.100), puis écrit `INDEXE` **sans regarder le compte** (l.101). Ce verdict est **terminal** (l.73) : le zip n'est plus jamais rejoué.
- `forge_conv_exports.conversations` (l.81-89) accepte trois formes : un tableau, un objet `{"conversations": …}` ou **une conversation seule** (l.88-89). `plateforme` (l.98) classe en ChatGPT tout objet dont **le premier niveau** contient la clé `mapping`.
- L'identifiant d'un fragment (l.191) est `sha256(plat|fil|role|ts|texte normalisé)`, avec `fil = conversation_id or id` (l.154). Il ne dépend ni du nom du fichier ni du dossier. Un même message lu dans le ZIP thekester puis dans l'export officiel aura donc le même id, et `INSERT OR IGNORE` l'ignorera la seconde fois. Cela vaut à condition que `conversation_id` (ou `id`), `create_time` et le texte soient identiques dans les deux sources ; ce point n'a pas été vérifié sur un vrai ZIP thekester.

Conséquences :
- un objet brut du backend (clés `mapping` et `current_node` au premier niveau) est déjà lisible par le lecteur ;
- un zip qui contient **plusieurs** de ces objets n'est indexé que pour **une** conversation, puis marqué `INDEXE` pour toujours ;
- un JSON **enveloppé** (par exemple `{"conversation": {…mapping…}}`) passe le repérage (`"mapping"` figure dans la tête), puis tombe en `INCONNU` au lecteur. Le guet écrit quand même `INDEXE` avec 0 fragment.

## Grille

| Outil | Récupération sans export manuel | Couverture (conversations, Projects, branches, pièces jointes, dates) | Sortie et écart avec le guet | Windows | Licence | Sécurité (jeton, destination, API) | Entretien |
|---|---|---|---|---|---|---|---|
| **linktozk/chatgpt-context-mcp** | **Partielle** : il importe une URL `/c/{id}` à la fois. « Not supported: Bulk history export » (README.md, § Supported Scope). | Une conversation par URL. « Not supported: ChatGPT Projects », « Attachment, image, or Canvas downloads » (README.md, § Supported Scope). Branches et dates : ILLISIBLE. | Cache local `$HOME/.cache/chatgpt-context-mcp/`, en JSON, Markdown et messages (README.md, § Cache and Privacy). Pas de zip, donc **rien que le guet voie** ; la forme du JSON en cache est ILLISIBLE. | Non garanti : le lanceur `scripts/start-mcp.sh` et `chmod` (README, § Token Setup) supposent un shell POSIX. Node 20 | MIT (API GitHub `license.spdx_id`) | Jeton bearer **copié à la main depuis les DevTools**, rangé dans l'environnement ou dans `~/.config/chatgpt-context-mcp/env`. « The server does not write bearer tokens to disk ». **API privée** : « private, non-public ChatGPT web backend APIs » (README, § Disclaimer). | `pushed_at` 2026-06-20, créé le même jour, 1 étoile. Pratiquement à l'abandon |
| **YunosukeYoshino/gpt-history-mcp** | **Non pour un import en masse** : il lit le catalogue synchronisé par l'**application de bureau** ChatGPT, puis va chercher le texte d'une conversation à la demande. L'auteur demande de ne pas s'en servir pour un téléchargement en masse (FICHE_DEPOT, avertissement 「一括ダウンロードには使わないでください」). | Recherche par titre hors ligne, texte récupéré à l'unité. Projects, branches, pièces jointes : ILLISIBLE. | Serveur MCP stdio, sans fichier exporté. **Aucun zip** à donner au guet. | ILLISIBLE : il dépend de l'emplacement du catalogue de l'application de bureau, non lu | MIT (API GitHub) | **API interne non publique** `chatgpt.com/backend-api` (FICHE_DEPOT, avertissement), avec un risque CGU signalé par l'auteur. L'origine du jeton est ILLISIBLE. | `pushed_at` 2026-11-12, 2 étoiles, 2 tickets ouverts |
| **thekester/chatgpt-export** | **Oui** : extension de navigateur, avec l'option « Entire history: everything, or only the N most recent conversations » (README.md, § Usage, point 4) et un export incrémental (§ Features). | Historique accessible, « Optional export of branches and regenerations », images, pièces jointes et fichiers générés (`images/` et `files/`), « Local HTML index with full-text search, dates, projects » (README.md, § Features et § Main options). | ZIP en Markdown, HTML ou JEX. L'option **« Raw JSON data: Adds the source conversation JSON »** (README, § Main options) ajoute le JSON du backend. Les options du code incluent `json:!!opts.json` et `branches:!!opts.branches` (`src/content.js`, `resetDiagnostics`). **Écart** : le nom et l'organisation des JSON dans le zip (un par conversation ou un agrégat), ainsi que la présence de `mapping` au premier niveau, sont ILLISIBLES (fin de `src/content.js` et `src/zip.js` non lus ; la recherche `conversations.json` ne trouve rien). L'adaptation ci-dessous ne dépend pas de ce point. | Oui : Chrome, Chromium, Edge et Firefox (README, § Quick installation). Chargement « Load unpacked » en mode développeur, sauf si une version publiée sur le store existe (ILLISIBLE) | MIT (API GitHub) | Il utilise la **session du navigateur connecté** : `pageFetch('/api/auth/session', {credentials:'include'})`, avec un repli sur les cookies si `accessToken` manque (`src/content.js`, `getSession`). Le journal de diagnostic masque `Bearer …`, les jetons des URL et les contenus (`redactDiagnosticText`, `diagnosticDetails`). Il passe par l'« internal API », avec un repli sur le DOM (README, § Features). « without an intermediary server » (README) ; une absence d'envoi hors de ChatGPT n'est **pas vérifiée** dans le reste du code. **Attention** : les options de suppression des conversations après export (README, § Usage, point 4) sont désactivées par défaut. | Dernier commit 2026-10-24 (« Fix JSX source rendering in exports », 13568bf). `content.js` v0.6.34 (ligne 1) ; le README cite encore 0.6.15. 44 étoiles, 11 forks, 0 ticket ouvert |
| **pinguarmy/ai-chat-exporter** | Probablement : la description GitHub annonce « bulk download ». Le détail est ILLISIBLE. | ChatGPT, Gemini, Claude, DeepSeek, Grok (FICHE_DEPOT). Projects, branches, pièces jointes, dates : ILLISIBLE. | PDF, Markdown ou ZIP (FICHE_DEPOT). **Pas de JSON `mapping` annoncé**, donc un second lecteur serait nécessaire. Une option JSON brut est ILLISIBLE. | Oui : extension Chrome et Firefox (FICHE_DEPOT, badges) | MIT (API GitHub) | Extension de navigateur ; jeton et API : ILLISIBLE. Annonce « No accounts. No tracking. » (FICHE_DEPOT) | `pushed_at` 2026-11-17, 25 étoiles, 432 fichiers |
| **1ch1n/mychatarchive** | **Non** : il importe des **exports** ChatGPT, Claude et Grok (description GitHub). Il faut donc l'export officiel. | Celle de l'export officiel | Archive SQLite et embeddings avec MCP. Il fait doublon avec guet + indexeur, ce qui serait **un second importeur** | Python 3.10+ (FICHE_DEPOT) ; Windows : ILLISIBLE | **AGPL-3.0** (badge, FICHE_DEPOT) ; l'API GitHub répond `NOASSERTION`. Copier son code dans un dépôt public MIT n'est pas compatible (le projet a déjà retenu une réécriture en salle blanche le 14/10, conv_claude_m/7f39f6bd…). | Sans objet : il travaille sur un export local | `pushed_at` 2026-08-05, 72 étoiles, 6 tickets ouverts |
| **CyberArchitecta/session-archive** | **Non** : « Import ChatGPT and Claude exports », « ChatGPT/Claude conversations.json » (FICHE_DEPOT, § Features) | Celle de l'export officiel | Archive locale avec MCP en lecture seule. **Second importeur**, en doublon avec le guet | ILLISIBLE (projet JavaScript, `package.json`) | MIT (API GitHub) | Sans objet : il travaille sur un export local | `pushed_at` 2026-09-22, le jour de sa création, 0 étoile |

## Recommandation

**Outil : thekester/chatgpt-export**, lancé par l'owner dans son navigateur Windows, avec « Entire history » + « Raw JSON data » + « All branches ». La suppression automatique doit rester **désactivée**. Le ZIP arrive dans Téléchargements, là où le guet regarde déjà.

C'est le seul des six qui réunit les trois conditions demandées :
- il récupère tout l'historique sans export officiel ;
- il couvre les branches, les pièces jointes, les Projects et les dates ;
- il produit le JSON source du backend, c'est-à-dire la forme `mapping` que lisent déjà `forge_conv_exports.plateforme` (l.98) et `messages_chatgpt` (l.137).

Il est aussi le mieux entretenu (44 étoiles, dernier commit le 24/10) et il est sous licence MIT. Les deux serveurs MCP ne fournissent pas d'historique en masse : linktozk l'exclut explicitement, et l'auteur de YunosukeYoshino le déconseille. Les deux archiveurs (mychatarchive, session-archive) attendent justement l'export qu'on ne veut pas attendre.

### Adaptation minimale : un seul fichier, `tools/forge_guet_exports.py`, pas de second importeur

Ni le lecteur (`forge_conv_exports.py`) ni l'indexeur (`forge_conv_indexer.py`) ne changent. Le changement porte sur deux points.

**A. Tous les membres ChatGPT d'un zip, sauf s'il contient un agrégat.**
- Nouvelle fonction `membres_chatgpt(z) -> list[str]`, voisine de `membre_conversations`.
  - Si un membre s'appelle `conversations.json` (comparaison sur le nom final, comme l.37), elle renvoie **ce seul membre**. C'est le comportement d'aujourd'hui, qui couvre l'export officiel et le Scénario A.
  - Sinon, elle renvoie **tous** les `.json` dont les 64 premiers Kio contiennent `"mapping"` (même test que l.40-44), **triés par nom** pour que le résultat soit stable. Cela couvre le Scénario B, et aussi le Scénario A si l'agrégat porte un autre nom (la liste n'a alors qu'un élément).
- `membre_conversations` reste **inchangée**. Elle continue à décider du type (`claude`, `chatgpt`, `grok`, `takeout`, `INCONNU`), donc Claude et Grok gardent un seul membre.
- Dans `traiter`, la branche où `t == "chatgpt"` remplace les l.98-100 :
  - elle extrait chaque membre de `membres_chatgpt(z)` dans `dest`, et `z.extract` garde l'arborescence ;
  - elle appelle `indexer(dest / m, inserer)` pour chaque membre et **additionne** les compteurs clé par clé ;
  - elle écrit `v["membres"] = len(liste)`, pour que l'owner puisse comparer ce nombre à celui des conversations exportées.

  Pour les autres types, les l.98-100 restent identiques.
- Une exception sur un membre fait échouer tout le zip : verdict `ECHEC` (bloc l.102-103, déjà en place). Le zip est alors rejoué au passage suivant. Le rejeu ne crée pas de doublon, puisque l'id d'un fragment ne dépend que du contenu (l.191).

**B. Pas d'`INDEXE` sans conversation reconnue.**
- Après l'indexation, si `t == "chatgpt"` et `compte["chatgpt"] == 0`, le verdict devient `ECHEC`, avec la raison « mapping vu dans la tête mais aucune conversation lue au premier niveau : forme à relever ». Il ne devient pas `INDEXE`.
- Ce garde ferme le cas d'un JSON enveloppé, qui serait sinon marqué `INDEXE` pour toujours avec 0 fragment (l.73 et l.101).
- `ECHEC` n'est pas un verdict terminal. Une fois le lecteur corrigé, le zip sera rejoué sans qu'il faille purger l'état.

**Tests, en TDD, dans le fichier de tests existant du guet.** Chaque test doit échouer avant le changement et réussir après.
1. Un zip synthétique `a/raw.json` + `b/raw.json`, deux conversations seules avec `mapping`, `current_node` et un message d'au moins 40 caractères, donne `compte["chatgpt"] == 2` et `membres == 2`. Aujourd'hui on obtient 1.
2. Un zip qui contient `conversations.json` (un tableau de 2) **et** un `x/raw.json` n'indexe que l'agrégat : `membres == 1`. C'est la non-régression de l'export officiel ; ce test réussit dès aujourd'hui et sert de garde-fou.
3. Un zip avec un seul `c.json` de la forme `{"conversation": {"mapping": {…}}}` donne le verdict `ECHEC`. Aujourd'hui on obtient `INDEXE`.
4. Un zip Claude (`conversations.json` contenant `chat_messages`) garde un seul membre et le même compte qu'avant.

**Exploitation (aucun code)** : le guet n'est lancé par **aucune tâche planifiée** aujourd'hui (consigne). Après avoir déposé le ZIP, l'owner lance `python tools/forge_guet_exports.py` sous son compte, puis lit dans le verdict `membres` et `compte`. Le relevé préalable d'un vrai ZIP n'est **plus un préalable bloquant**. Il reste conseillé pour lever les points ILLISIBLES (nom des fichiers JSON, présence de `mapping` au premier niveau). Le garde B transforme une forme imprévue en `ECHEC` visible au lieu d'une perte silencieuse.

Ce qui n'est **pas** recommandé : écrire un lecteur Markdown/HTML ou intégrer pinguarmy. Ce serait un second importeur, et leur sortie perd la structure `mapping`.

## Local-first (souveraineté)

- **Côté Nokido** : rien ne sort de la machine. Le guet lit Téléchargements, extrait dans `sandbox/exports_conversations/`, et l'indexeur écrit dans la base RAG locale. L'adaptation n'ajoute aucun appel réseau, aucune dépendance et aucun service.
- **Côté collecte** : la seule dépendance externe est le site ChatGPT lui-même, ce qui est inévitable puisque les données y sont. L'extension s'exécute dans le navigateur de l'owner, avec sa session, et selon le README sans serveur intermédiaire. La non-exfiltration n'est **pas vérifiée** dans le code (risque 3).
- Aucun des outils écartés n'est plus local que thekester. linktozk et YunosukeYoshino passent par la même API interne ; mychatarchive et session-archive sont locaux, mais ils supposent l'export officiel.

## Risques

1. **API interne non publique** : thekester (« internal API »), linktozk et YunosukeYoshino passent tous les trois par `chatgpt.com/backend-api`. Elle peut changer sans préavis, et un accès automatisé peut contrevenir aux CGU d'OpenAI (avertissement de YunosukeYoshino). Il faut un seul passage, sur le compte de l'owner, à un rythme humain.
2. **Suppression des conversations** : thekester propose de supprimer les conversations dans ChatGPT après export (README, § Usage), sans confirmation finale en mode « Entire history ». Cette option **doit rester désactivée**. Il ne faut supprimer qu'après une indexation `INDEXE` vérifiée (`membres` et `compte` cohérents) et l'arrivée de l'export officiel.
3. **Extension non auditée** : seul le début de `src/content.js` (environ 8 Ko sur 101 Ko) a été lu. L'absence d'envoi réseau hors de ChatGPT reste ILLISIBLE. Avant le chargement « Load unpacked », relire `src/`, `manifest.json` (permissions, `host_permissions`) et chercher tout `fetch` vers un autre hôte que `chatgpt.com`. On peut aussi utiliser une version publiée sur le store si elle existe (ILLISIBLE).
4. **Forme du ZIP inconnue** : les deux formes plausibles sont couvertes par le point A, et une forme enveloppée devient `ECHEC` grâce au point B. Il reste un cas : si le JSON brut n'est **pas** l'objet du backend (clés renommées, sans `mapping`), le repérage l.40-44 ne le voit pas et le zip tombe en `IGNORE` (verdict terminal, l.73). Ce n'est pas une perte silencieuse, car la raison est écrite dans l'état. Mais le rejeu demandera de purger cette entrée.
5. **Limites du lecteur, qui restent** : `messages_chatgpt` suit le fil `current_node` (l.138-144). Les branches exportées par « All branches » ne seront **pas** indexées. Les messages de moins de 40 caractères et les contenus non textuels (l.150) non plus. Les pièces jointes du ZIP (`images/`, `files/`) ne sont pas lues par le guet.
6. **Déduplication avec l'export officiel** : elle repose sur la stabilité de `conversation_id`/`id`, de `create_time` et du texte entre le backend et l'export officiel (l.154, l.191). Ce point n'est pas vérifié. S'il ne tient pas, des doublons apparaîtront : ils ne seront pas perdus, mais ils seront visibles en recherche.
7. **Taille** : par défaut, thekester découpe en ZIP de 1 Gio (README, § Usage). Chaque partie est un zip distinct, empreinté séparément, ce qui convient au guet. Avec un JSON par conversation, une conversation ne peut pas être coupée entre deux parties, sauf si un seul fichier dépasse 1 Gio. Avec un agrégat, la découpe reste ILLISIBLE.
8. **Licence** : sans objet pour la recommandation, puisqu'on n'intègre aucun code tiers. mychatarchive (AGPL-3.0) ne doit pas être copié dans le dépôt public MIT.
