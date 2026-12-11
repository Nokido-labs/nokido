# Migration Python 3.14 → 3.15 — étude mesurée (16/11/2026)

Demande owner : « une éventuelle migration avec gain possible vers 3.15 ? », avec en contexte une note de Gemini web
(hypothèses, confrontées ici aux sources officielles). Sources : What's New 3.15 (archive texte FR officielle,
ingérée dans le RAG, domaine `python_docs_fr`), What's New 3.16 (en ligne), journal des versions SQLite
(`sqlite.org/changes.html`), API JSON de PyPI. Jobs : `job_e1e5bf2c65b0`, `job_b2b6bb2640b5` ; données brutes
`C:/tmp/etude_py315_20261116.json`, `C:/tmp/etude_py315_passe2_20261116.json`.

## Verdict

**Ne pas migrer l'environnement principal maintenant.** Quatre dépendances au cœur du corps n'ont **aucune roue
`cp315` pour Windows** : `onnxruntime` 1.32.0 et `onnxruntime-directml` 1.24.4 (embedder, NPU), `faiss-cpu` 1.16.0,
`tree-sitter` 0.26.1. Le reste est prêt : aucun retrait de 3.15 ne touche le code Python du dépôt.

Rebasculer dès que ces quatre roues existent (veille PyPI, ci-dessous).

## Ce qui est réel (confirmé par le What's New 3.15 officiel)

| Nouveauté | PEP | Gain pour Nokido |
|---|---|---|
| Imports paresseux explicites (`lazy import`) | 810 | démarrage des CLI, hooks et exécuteurs ; RAM au repos |
| Profileur Tachyon (`profiling.sampling`) | 799 | échantillonnage à chaud par PID — recouvre en partie py-spy (déjà installé) |
| `frozendict` intégré | 814 | schémas d'outils MCP et configurations immuables, hachables |
| `sentinel` intégré | 661 | remplace les `object()` « non fourni » |
| `TypedDict` fermés (`closed`, `extra_items`) | 728 | validation statique des charges d'outils |
| UTF-8 par défaut | 686 | fin des `cp1252`/`cp850` sur les tubes Windows (payé encore aujourd'hui : `UnicodeDecodeError` dans `job_c3dcc2de5573`) |
| ABI stable free-threading (`abi3t`) | 803 | extensions Rust (PyO3) sans GIL |
| Fichiers `.start` de démarrage de paquet | 829 | sans impact : aucun `.pth` exécutable dans le dépôt |
| Interpréteur tail-calling dans les binaires Windows officiels | — | gain d'interprétation sans changer le code |
| JIT expérimental amélioré | — | 7-8 % en moyenne géométrique (pyperformance), de -15 % à +100 % selon le cas |
| `__cached__` ignoré | — | aucun usage dans `app/` ni `tools/` |

3.16 (alpha) : `eager_tasks` pour `asyncio.run()` / `asyncio.Runner` **confirmé** ; la PEP 828 (`yield from` dans les
générateurs asynchrones) avancée par Gemini **n'apparaît pas** dans le What's New 3.16 consulté : non confirmée.

## SQLite et le bug « WAL-reset »

Réel : le journal officiel le corrige en **3.51.3** (13/03/2026) et en **3.53.0** (09/04/2026). Le Python de Nokido
(`laforge_py314`, 3.14.4) embarque **SQLite 3.53.0** : déjà protégé. **Non mesuré** : les autres moteurs du corps
(Python de base de miniforge, Deno, binaires Go/Rust) — le compte du job ne les atteint pas ; à mesurer sous le compte
owner avant de conclure.

`BEGIN CONCURRENT`, MVCC ligne (Turso/libSQL) : hors stdlib, à traiter comme un chantier d'infrastructure dédié, pas
comme un effet de la migration.

## Roues mesurées (PyPI, 16/11)

Prêtes (`cp315` Windows) : numpy 2.5.5, torch 2.15.0, aiohttp, cryptography, orjson, pyzmq, sqlalchemy, lxml,
pydantic-core, msgpack ; abi3 : litellm, psutil, tree-sitter-python ; une trentaine en pur Python.
**Bloquantes** : onnxruntime, onnxruntime-directml, faiss-cpu, tree-sitter.

## Suite proposée

1. Veille : réinterroger PyPI pour les quatre bloquantes à chaque cycle de veille ; bascule dès qu'elles existent.
2. Avant la bascule : environnement `laforge_py315` à côté, suite pure rejouée dessus (CI de référence sur GO owner).
3. Limite de cette étude : la recherche d'impact couvre `app/`, `tools/` et `proxy_deno/` en Python ; les retraits de
   l'API C ne concernent que les extensions compilées (à recompiler, `rust_ext/forge_bm25`).
