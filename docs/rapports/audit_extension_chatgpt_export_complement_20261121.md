# Audit 9a-bis : lecture complète de thekester/chatgpt-export au commit 13568bf7 (21/11/2026)

Complément de `audit_extension_chatgpt_export_20261121.md` (verdict « à ne pas charger en l'état », plus de 95 % du code
non lu). Choix owner : « audit complet d'abord ». Méthode : clone dans un dossier vide isolé
(`C:/tmp/audit_tiers_20261121/chatgpt_export`), épinglé `13568bf75688de74a5af563b20d5ccd28f4ad532`, **rien exécuté** ; trois
balayages statiques déterministes (jobs `job_d35973f813bc`, `job_738f90751238`, `job_118d1285d71d`, scripts
`C:/tmp/laforge_scripts_audit/scan_extension_cgx_*_20261121.py`) puis lecture ciblée.

## Constats

| Point | Constat (fichier:ligne) | Verdict |
|---|---|---|
| Hôtes écrits dans tout le code | `chatgpt.com`, `chat.openai.com`, `github.com` (manifest, en-tête de marked), `www.w3.org` (espace de noms SVG) | OK : aucun hôte d'exfiltration en dur |
| Copies `dist/` | même sha256 que `src/` (ex. `content.js` da1adc548405a77c) | OK |
| Code dynamique | `eval`, `new Function`, import distant : 0 | OK |
| Injection / monde principal | `createElement('script')`, `world:`, `executeScript`, `postMessage` : 0 | OK |
| Appel réseau direct | seul `src/background.js:18` `fetch(msg.url, {credentials:"omit", referrerPolicy:"no-referrer"})` | CONSTAT limité |
| Émetteur du relais | seul `src/content.js:267` (`fetchBytes`, URL de média) ; même origine → `authFetch` (`:263-265`), sinon relais **sans cookie ni jeton** | OK pour le jeton ; fuite possible de l'adresse IP vers l'hôte d'un média externe |
| Requêtes authentifiées | `authFetch` (`:168-176`) via `pageFetch` = alias de `fetch` (`:4`) ; jeton en en-tête `Authorization` seulement (`:174`) | OK |
| Cibles de `authFetch` / `pageFetch` | 10 appels : chemins relatifs (`/api/auth/session` `:124`, `/backend-api/gizmos/...` `:1405`), `u.href` gardé même origine (`:264`), relances internes ; `path` aux lignes `:198` et `:241` non tracé | OK sauf `:198/:241` ILLISIBLE (chemin construit, vraisemblablement relatif) |
| Stockage | une seule écriture `storageSet({'cgx-export-index', 'cgx-last-full-export'})` (`:1293`) ; `localStorage` du popup : options et diagnostic | OK : aucun jeton persisté |
| Suppression | `deleteConversationPermanently` (`:1335-1349`, DELETE puis PATCH `is_visible:false`) appelée par `autoDeleteExported` seulement si `opts.autoDeleteAfterExport` (`:1554-1556`), case du popup avec ligne de confirmation | OK si la case reste décochée |
| `lib/marked.umd.js` | v12.0.2, sha256 identique à `unpkg.com/marked@12.0.2/lib/marked.umd.js` | OK |

## Verdict : **chargeable avec réglages**

1. Charger **ce** commit épinglé (« Load unpacked » sur le dossier du navigateur dans le clone isolé), jamais une mise à
   jour automatique.
2. **Refuser** la permission optionnelle `<all_urls>` : les médias externes ne se téléchargeront pas, le jeton n'en
   dépend pas.
3. **Ne jamais cocher** « auto-delete-after-export » ni « auto-delete-projects ».
4. Options d'export : « Entire history » + « Raw JSON data » + « All branches » ; le zip arrive dans Téléchargements, lu
   par le guet adapté (lot 9b, `tools/forge_guet_exports.py`).
5. Réserve dite : `path` aux lignes `:198` et `:241` de `content.js` reste ILLISIBLE.
