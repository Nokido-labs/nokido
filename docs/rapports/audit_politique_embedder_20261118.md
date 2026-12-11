# Audit en lecture seule — Politique d'indisponibilité de l'embedder `:8099`

**Date** : 2026-11-18  
**Question owner** : La coupure des embedders du 01/09 est-elle une **politique explicite lisible** par chaque appelant, ou un appelant la vit-il comme une **panne** (attente, retry, alerte) ?  
**Distinctions constitutionnelles** : `DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE` ; `UNKNOWN != NO` ; une source muette = `ILLISIBLE`.

---

## 1. Où vit la décision du 01/09 et qui la lit

### Source de vérité
- **Fichier** : `config/pillar_policy.json` (lignes 1–35)
- **Clés et valeurs** :
  - `"maj": "2026-09-01"` (ligne 3)
  - `"piliers"."embed.wanted"` (lignes 14–18) : `"accorde": true`, `"substitut": "cloudflare"`, `"motif": "Directive owner 2026-09-06 : « reparer l'embedding local ». Le pilier local est REOUVERT parce que les deux causes de son ecartement du 2026-09-01 sont mesurees et traitees..."`
  - `"backends"."embed"` (ligne 21) : `["llama8099", "cloudflare", "modal"]`

### Qui la lit
1. **`app/forge_pillar_arbiter.py`** : lit `config/pillar_policy.json` avec un cache de 20 s (`_FRAICHEUR_S = 20.0`, L58) et expose `reclamer()`, `backends_autorises()`, `backend_autorise()` selon 3 états (`ACCORDE`, `REFUSE`, `INCONNU`).
2. **`app/forge_embed_router.py`** :
   - `_role_embed_local_autorise()` (L629–645) : appelle `backend_autorise("embed", "llama8099")`.
   - `embed()` (L1253–1275) : appelle `backends_autorises("embed")`.
   - `_politique_embed()` (L1319–1329) : appelle `backends_autorises("embed")` pour `embed_batch_fast()`.
3. **Autres politiques distinctes** (ne lisent pas `config/pillar_policy.json`) :
   - `app/forge_autonomous_loops.py` (`_politique_des_ports()`, L1008) lit `proxy_deno/core/services.toml` (L1003).
   - `app/forge_nudge_embed.py` (`nudge_embed()`, L92+) lit `_PORTS_RETIRES` (précédent `4f21a0fc4d36`).

---

## 2. Table par appelant de `forge_embed_router`

| Appelant (`fichier:ligne`) | `BLOQUE_PAR_POLITIQUE` | `SERVICE_UNAVAILABLE` / `ERROR` / `TIMEOUT` | Distingué ou confondu ? | Délai avant abandon (s) | Alerte émise ? |
|---|---|---|---|---|---|
| `app/forge_embed_router.py:1236` (`embed`) | Filtré en amont via `backends_autorises("embed")` (L1255). Non tenté. | Confondus en `None` (L1316). `_embed_llama8099` (L780) appelle `declare_embed_wanted()` et loggue en `debug`. | Politique filtrée en amont ; les 3 pannes sont **confondues** (`None`). | 0 s sur politique ; `_CB_TIMEOUT_PROVIDER.get(name, 20.0)` s par provider. | `warning` seulement si aucun provider ne correspond à la politique (L1265). |
| `app/forge_embed_router.py:1208` (`embed_batch`) | `_role_embed_local_autorise()` (L1222) -> bascule immédiate vers `embed_batch_fast(texts)` (L1226). | Confondus dans `except Exception` (L1231) -> fallback `[embed(t) or [] for t in texts]`. | Politique filtrée en amont ; pannes **confondues**. | 0 s sur politique ; `timeout=60.0` s sur `:8099` puis timeouts `embed()`. | `debug` uniquement (L1232). |
| `app/forge_embed_router.py:1510` (`embed_batch_fast`) | `_politique_embed()` + `_essais_selon_politique()` (L1557). Non tenté. | Confondus dans `except Exception` (L1562) -> fallback `[embed(t) for t in batch_texts]`. | Politique filtrée en amont ; pannes **confondues**. | 0 s sur politique ; timeouts des backends batch puis `embed()`. | `debug` sur échec batch (L1563) ; `warning` si `ThreadPoolExecutor` échoue (L1583). |
| `app/forge_metier_dispatch.py:75` (`_embed_batch`) | Reçoit le résultat de `embed_batch_fast(texts)`. | Reçoit `[None, ...]` ou attrape `Exception` (L87) -> `[None] * len(texts)`. | **Tout est confondu** en `None` côté appelant. | 0 s sur politique (via `embed_batch_fast`). | Aucune (`# muet-ok : repli lexical`, L87). |
| `app/forge_semantic_routes.py:47` (`_embed`) | Reçoit le résultat de `embed(text)`. | Reçoit `None`. | **Tout est confondu** en `None` côté appelant. | 0 s sur politique (via `embed`). | Aucune. |

---

## 3. Sites qui réattendent un délai sur un état de POLITIQUE

- **Aucun site** dans `forge_embed_router.py` ne réattend un délai sur `BLOQUE_PAR_POLITIQUE` : les trois portes vers `:8099` (`_embed_llama8099` L784, `_llama8099_call` L801, `embed_batch` L1222) et la cascade `embed()` / `embed_batch_fast()` consultent `forge_pillar_arbiter` **avant** tout appel réseau.
- **Angle mort restant** : `forge_embed_router` retourne `None` (ou `[]`) aussi bien lorsque tous les backends sont bloqués par politique que lorsque le service est en panne (`SERVICE_UNAVAILABLE` / `ERROR` / `TIMEOUT`). L'appelant ne dispose pas d'un état explicite `desactive_par_politique` (contrairement à `forge_nudge_embed.nudge_embed()`).

---

## 4. Correctif PROPOSÉ (non appliqué) + NR à écrire

### Correctif proposé
1. Exposer dans `forge_embed_router.py` une fonction compagnon ou un retour structuré optionnel (sur le modèle de `forge_nudge_embed.nudge_embed`, commit `4f21a0fc4d36`) retournant `{"ok": bool, "etat": "ok" | "desactive_par_politique" | "indisponible", "vecteur": ...}` afin que les appelants puissent distinguer `DISABLED_BY_POLICY` de `RESOURCE_UNAVAILABLE`.
2. Conserver `embed()` et `embed_batch_fast()` rétrocompatibles pour les appelants existants, tout en journalisant en `INFO` (une fois par épisode) lorsqu'un backend est écarté par politique.

### NR à écrire
- **Fichier** : `tests/nr/test_embed_router_politique_vs_panne_nr.py` (calqué sur `tests/nr/test_nudge_port_retire_par_politique_nr.py`) :
  1. `llama8099` refusé par `pillar_policy.json` -> `0` appel réseau vers `:8099`, aucun `declare_embed_wanted()`, aucun log `WARNING`.
  2. `llama8099` autorisé mais port fermé -> vraie panne journalisée, `declare_embed_wanted()` appelé.

---

## 5. Verdict de vérification (Claude, 19/11) — correctif NON retenu

`forge_pillar_arbiter.backends_autorises` (L208-221) ne rend JAMAIS une liste vide : `None` = politique illisible
(INCONNU, aucun filtre), sinon une liste NON vide (une liste vide du fichier est lue comme `None`). Une politique ne
coupe donc qu'un backend nommé (`llama8099`), jamais le rôle `embed` entier ; `embed()` garde la cascade autorisée.
Un `None` rendu par `embed()` signifie toujours « tous les backends autorisés ont échoué » = indisponible. L'angle
mort du §3 n'a pas d'occurrence réelle : `embed_etat` serait un système parallèle sans objet (constitution : pas de
système parallèle). Rendus rejetés : OPENCODE_GPTOSS `267a90085` (appelait `:8099` hors politique), ANTIGRAVITY
`71dca1eea` (bâti sur le lot rejeté, RED non observé). La garde au ras du socket (`_role_embed_local_autorise`, §1)
reste la vraie frontière, et elle tient.
