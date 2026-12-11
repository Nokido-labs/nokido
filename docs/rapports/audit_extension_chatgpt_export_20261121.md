# Lot 9a : audit chaîne d'approvisionnement de thekester/chatgpt-export (21/11/2026)

Lecture seule via l'outil hub `github`. Rien n'a été installé ni exécuté. Le code lu est une donnée.

## SHA audité

- Branche par défaut : `main`, commit `13568bf75688de74a5af563b20d5ccd28f4ad532` (24/10/2026, « Fix JSX source rendering in exports », non signé).
- Blobs : `src/background.js` c0a16bd6, `src/content.js` f754274a (101 382 o), `src/picker.js` eba95046 (52 995 o), `src/render.js` 8e40014d (64 271 o), `src/zip.js` 051d7c71 (8 324 o).

## Ce qui a été lu, et ce qui ne l'a pas été

| Fichier | Taille | Lu |
|---|---|---|
| `manifest.json` | 1 443 o | **en entier** |
| `src/background.js` | 1 204 o | **en entier** |
| `src/zip.js` | 8 324 o | début seulement (générateur ZIP/TAR, aucun réseau dans la partie lue) ; la fin (TAR, exports) est tronquée par l'outil : ILLISIBLE |
| `src/content.js` | 101 382 o | **ILLISIBLE** (l'outil tronque vers 8 Ko et n'a ni offset ni plage) |
| `src/picker.js` | 52 995 o | **ILLISIBLE** |
| `src/render.js` | 64 271 o | **ILLISIBLE** |
| `popup/`, `lib/marked.umd.js` | n/d | **ILLISIBLE** (non listés ni lus ; `marked.umd.js` est une dépendance embarquée minifiée) |

Au total, environ 11 Ko sur environ 230 Ko de code ont été lus. La recherche de code GitHub n'est pas une preuve : elle ne donne pas de numéro de ligne, est tronquée, et ne se substitue pas à la lecture. Ses résultats sont notés « indice », jamais « OK ».

## 1. manifest.json (lu en entier)

| Élément | Constat |
|---|---|
| `manifest_version` | 3, version **0.6.59** |
| `permissions` | `storage`, `scripting` |
| `host_permissions` | `https://chatgpt.com/*`, `https://chat.openai.com/*` : conforme |
| `optional_host_permissions` | **`<all_urls>`** : CONSTAT. Optionnelle (le navigateur doit demander à l'utilisateur), mais elle sert à `background.js` pour aller chercher des images sur n'importe quel hôte |
| `content_scripts` | uniquement chatgpt.com et chat.openai.com, `document_idle` : `lib/marked.umd.js`, `src/zip.js`, `src/render.js`, `src/content.js`, `src/picker.js` |
| `background` | `scripts` **et** `service_worker` pointent tous deux vers `src/background.js` (mixte Chrome/Firefox, ceci est un défaut de compatibilité, pas de sécurité) |
| CSP | **aucun `content_security_policy`** : la politique MV3 par défaut s'applique (`script-src 'self'`, pas d'`eval`, pas de script inline, pas de script distant dans les pages d'extension). Cela ne laisse pas passer `eval`. Mais elle ne couvre pas les content scripts, qui s'exécutent dans le monde isolé de la page |
| `gecko.id` | présent (identifiant masqué dans la lecture) |

Verdict : **CONSTAT** (`<all_urls>` optionnelle, `scripting` dont l'usage est non lu).

## 2. Appels réseau

| Fichier:ligne | Appel | Hôte | Statut |
|---|---|---|---|
| `src/background.js:17` (corps de l'écouteur `cgx-fetch`) | `fetch(msg.url, {credentials:"omit", referrerPolicy:"no-referrer"})` | **toute URL fournie par le message**, sans liste blanche | **CONSTAT bloquant** |
| `src/content.js` (`pageFetch`, `getSession`, vus dans la partie lue lors de l'étude) | `fetch` | `/api/auth/session` et API interne de chatgpt.com (origine de la page) | partie lue : OK ; le reste du fichier : ILLISIBLE |
| `src/content.js` après ~8 Ko, `src/picker.js`, `src/render.js` | inconnu | inconnu | **ILLISIBLE** |

Détail de `background.js` (lu en entier) :
- le relais renvoie au demandeur le corps de la réponse en base64 et le type MIME ;
- `credentials:"omit"` et `no-referrer` limitent la fuite de cookies, ce qui est un point favorable ;
- **aucun contrôle de l'expéditeur** (`_sender` est ignoré) ni de l'hôte ni du schéma de `msg.url` ; le seul filtre est `msg.type === "cgx-fetch"` ;
- le risque est donc double : (a) un envoi de données vers un hôte arbitraire **dans l'URL** (chemin ou paramètres) est possible pour tout code qui peut envoyer ce message ; (b) accès à des hôtes du réseau local (SSRF) dès que `<all_urls>` est accordée.
- Qui envoie `cgx-fetch` et avec quelles URL : **ILLISIBLE** (dans `content.js`/`picker.js`). Sans cette lecture, l'absence d'envoi vers un hôte tiers n'est pas établie.
- Les commentaires du fichier annoncent un usage légitime (miniatures de recherche et images de produits hébergées hors de chatgpt.com). C'est une intention déclarée, pas une preuve.

Indice de recherche (non probant) : `sendBeacon`, `XMLHttpRequest` : 0 résultat ; `fetch(` : `background.js` et `content.js` seulement. `WebSocket`, images ou scripts injectés, `navigator.*` : non cherchés de façon concluante, donc ILLISIBLE.

Tout hôte autre que chatgpt.com, chat.openai.com ou oaiusercontent est un constat bloquant : **le relais de `background.js` en est un**, par construction.

## 3. Jeton de session

| Point | Verdict |
|---|---|
| Lecture : `getSession` appelle `/api/auth/session` avec `credentials:'include'` (partie de `content.js` lue lors de l'étude du lot H) | OK pour la partie lue |
| Stockage : le manifest déclare `storage` ; que le jeton y soit écrit : **ILLISIBLE** | ILLISIBLE |
| Sortie du navigateur : rien dans `background.js` n'utilise le jeton (il ne le reçoit pas, `credentials:"omit"`) ; dans `content.js`, **ILLISIBLE** | ILLISIBLE |
| Masquage dans le journal de diagnostic (`redactDiagnosticText`) | indiqué par l'étude, non revérifié |

## 4. Suppression de conversations

Le README (étude lot H) annonce des options de suppression après export, désactivées par défaut. Les fonctions, la confirmation et la valeur par défaut dans le code : **ILLISIBLE** (recherche `delete_conversation`, `is_visible`, `deleteAfter` : 0 résultat, non probant). Réglage conseillé quoi qu'il arrive : ne jamais cocher ces options.

## 5. Code dynamique, dépendances, minification

| Point | Verdict |
|---|---|
| `eval`, `new Function`, import distant | recherche `eval(` : 0 résultat (indice) ; `background.js` et la partie lue de `zip.js` n'en ont pas ; le reste : **ILLISIBLE** |
| Dépendance embarquée `lib/marked.umd.js` (bibliothèque Markdown, minifiée) | **ILLISIBLE** ; version et intégrité non vérifiées. Il s'exécute dans la page chatgpt.com à chaque chargement |
| Commits non signés | CONSTAT mineur |

## Revue du conseiller : ce qui est confirmé

1. Relais sans liste blanche : **confirmé** (`background.js`), voir § 2. Précision : `credentials:"omit"`, et la réponse revient au demandeur du message.
2. `<all_urls>` : **confirmé**, mais en `optional_host_permissions` (grant explicite requis). `scripting` : **confirmée**, usage non lu. La suppression d'`<all_urls>` casserait le téléchargement des images externes : à arbitrer.
3. Absence de CSP : **confirmée** ; en revanche, l'affirmation d'un risque `eval`/`unsafe-inline` via la politique par défaut est **inexacte** : le défaut MV3 interdit les deux pour les pages d'extension. Une CSP explicite ne ferait que redire le défaut.
4. Version : **confirmée** (manifest 0.6.59 contre `content.js` v0.6.34 cité par l'étude, README 0.6.15). Je n'ai pas pu relire la ligne 1 de `content.js` ici. Le décalage prouve seulement que l'étude citait un état plus ancien ou une constante de version distincte. Le texte de l'avis est tronqué au point 4 : la suite est ignorée.

## VERDICT GLOBAL : **à ne pas charger en l'état**

Motifs :
- un constat bloquant établi (relais `fetch` vers n'importe quelle URL, § 2) ;
- plus de 95 % du code, dont tout ce qui manipule le jeton, les envois et les suppressions, n'a pas pu être lu. ILLISIBLE n'est pas « propre » ;
- une dépendance minifiée embarquée non vérifiée.

Ce que je n'ai **pas** trouvé : aucune exfiltration avérée, aucune obfuscation dans les fichiers lus, un auteur identifié, une licence MIT, 44 étoiles. Cela ne vaut pas preuve de bonne foi.

Pour passer à « chargeable avec réglages » (à décider par l'owner) :
1. lire intégralement `content.js`, `picker.js`, `render.js`, `popup/` et vérifier `marked.umd.js` contre la version amont, par un clonage fait **dans un dossier vide isolé**, sans rien exécuter (le hub `github` n'expose pas de lecture par plage) ;
2. relever chaque émetteur de `cgx-fetch` et la liste des hôtes visés ;
3. épingler le commit `13568bf7…` (« Load unpacked » depuis ce commit, pas de mise à jour automatique) ;
4. réglages : refuser l'autorisation `<all_urls>` au navigateur, ne jamais activer la suppression après export, utiliser un profil de navigateur dédié.
