# Diagnostic des 17 échecs NR `intent_risk` (2026-12-01)

Source : `%NOKIDO_ROOT%/sandbox/jobs/job_0949fa9d52f6.log` (17 failed, 440 passed, 1 skipped).

## Cause racine commune

L'hypothèse initiale (« un dict de stats/etat d'embedding a changé de forme avec clé `mode` absente ») est **réfutée**.

Dans `app/forge_intent_risk.py` (`evaluate_intent`, L720-746), le garde utilise désormais en priorité le modèle statique local `StaticIntentEmbedder` (`get_static_embedder()`, backend `intent_static`, dimension `256`) et ne se replie sur `:8099` (`_embed_local` / `forge_embed_router._llama8099_call`, backend `llama8099`, dimension `1024`) que si le modèle statique est absent ou échoue.

Lorsque le modèle statique est présent sur disque dans l'environnement d'exécution des tests :
- Les 5 fichiers de test qui ne mockent que `forge_embed_router._llama8099_call` sans neutraliser `get_static_embedder()` passent en réalité par `StaticIntentEmbedder` au lieu de `:8099` ou du mode dégradé `LEXICAL_DEGRADE`.
- Dans `test_intent_risk_static_embedder_nr.py`, `test_static_and_8099_both_absent_lexical_degrade_and_alert` surcharge `LAFORGE_INTENT_STATIC_MODEL_DIR` vers un répertoire absent mais n'appelle pas `fir.reset_static_embedder()`, réutilisant le singleton statique déjà en cache.

**Verdict global** : **tests périmés** (6 fichiers de tests NR), le code de `app/forge_intent_risk.py` est conforme.

## Détail des 17 échecs

| Test rouge | Fichier : ligne | Erreur | Verdict | Correctif proposé |
|---|---|---|---|---|
| `test_evaluate_intent_uses_llama8099_when_alive` | `tests/nr/test_garde_intent_embedding_present_nr.py:25` | `st["backend_last"] == "intent_static"` au lieu de `"llama8099"` | test périmé | Mocker `get_static_embedder` à `(None, "absent", "test")` |
| `test_evaluate_intent_degraded_never_silent_when_embedder_absent` | `tests/nr/test_garde_intent_embedding_present_nr.py:45` | `static_emb` répond au lieu de basculer en `degraded_ok` | test périmé | Mocker `get_static_embedder` à `(None, "absent", "test")` |
| `test_formulation_francaise_negociation_lexicale[phrase_en_description]` | `tests/nr/test_intent_risk_defense_profondeur_nr.py:118` | `static_emb` classe `DESTRUCTIVE` en sémantique (sans `mode="LEXICAL"`) | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_semantique_deja_prudente_inchangee` | `tests/nr/test_intent_risk_defense_profondeur_nr.py:149` | `static_emb` utilisé à la place du mock `_llama8099_call` | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_sans_embedding_degrade_inchange` | `tests/nr/test_intent_risk_defense_profondeur_nr.py:160` | `static_emb` utilisé à la place du repli dégradé | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_vecteurs_1024_classement_semantique_requires_negotiation` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:85` | `AssertionError: le routeur local n'a pas ete appele` | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_vecteurs_384_mode_degrade_lexical_et_alerte` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:103` | `KeyError: 'mode'` (`static_emb` a répondu sans dégrader) | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_exemples_de_dimension_differente_jamais_compares` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:115` | `KeyError: 'mode'` (`static_emb` a répondu sans dégrader) | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_routeur_indisponible_degrade_lexical` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:125` | `KeyError: 'mode'` (`static_emb` a répondu sans dégrader) | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_routeur_qui_leve_degrade_lexical` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:134` | `KeyError: 'mode'` (`static_emb` a répondu sans dégrader) | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_reveil_a_la_demande_si_serveur_dort` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:144` | `KeyError: 'mode'` (`static_emb` a répondu sans dégrader) | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_cache_porte_modele_et_dimension` | `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:159` | Clé `intent_static\|256\|...` au lieu de `EMBED_MODEL_ID\|EMBED_DIM` | test périmé | Neutraliser `get_static_embedder` dans la fixture `env` |
| `test_static_and_8099_both_absent_lexical_degrade_and_alert` | `tests/nr/test_intent_risk_static_embedder_nr.py:313` | `KeyError: 'mode'` (singleton statique non réinitialisé) | test périmé | Appeler `fir.reset_static_embedder()` après `setenv` |
| `test_hit_plus_miss_egale_appels` | `tests/nr/test_intent_risk_stats_nr.py:67` | `backend_counts["llama8099"] == 0` (`intent_static` utilisé) | test périmé | Neutraliser `get_static_embedder` dans `_isolation` |
| `test_backend_none_si_embed_echoue` | `tests/nr/test_intent_risk_stats_nr.py:78` | `KeyError: 'mode'` (`static_emb` a répondu sans dégrader) | test périmé | Neutraliser `get_static_embedder` dans `_isolation` |
| `test_libelle_inattendu_ne_casse_pas_le_garde` | `tests/nr/test_intent_risk_stats_nr.py:98` | `KeyError: 'inattendu'` (`_backend` vaut `intent_static`, pas `EMBED_BACKEND`) | test périmé | Neutraliser `get_static_embedder` dans `_isolation` |
| `test_evaluate_intent_reste_le_meme_et_dit_ses_echecs` | `tests/nr/test_registre_sans_torch_nr.py:42` | `AssertionError: un embedder muet ne vaut pas « safe »` | test périmé | Neutraliser `get_static_embedder` dans le test |

## Suite diag_17 : les 2 NR rouges restants (alerte du mode dégradé)

### Constat
Après neutralisation de `get_static_embedder` (commits `24841cae7`, `abb0a5138`), 60 tests passaient mais 2 tests restaient rouges sur `assert 0 == 1` :
- `tests/nr/test_intent_risk_embedder_bge_m3_nr.py:124` (`test_vecteurs_384_mode_degrade_lexical_et_alerte`) : `assert len(env["alertes"]) == 1` → `0 == 1`
- `tests/nr/test_intent_risk_static_embedder_nr.py:322` (`test_static_and_8099_both_absent_lexical_degrade_and_alert`) : `assert len(_isolation["alertes"]) == 1` → `0 == 1`

### Cause racine
Dans `app/forge_intent_risk.py` (`_verdict_lexical` L691-699 → `_traiter_degrade` L596-630), conformément à la décision owner du 26/11 (embedder `:8099` endormi par politique = `INFO` + pose `embed.wanted` + compteur `degrade_endormi`), `_traiter_degrade` n'émet l'alerte owner `error` (`_alerter_degrade` → `_emettre_alerte`) que si :
1. `declare_embed_wanted()` lève une exception, ou
2. la dégradation persiste au-delà de `REPLI_ALERTE_APRES_S` (`600.0` s) sans rétablissement.

Les deux tests en échec, écrits avant cette politique, enchaînent deux appels à `evaluate_intent` dans la même milliseconde sans avancer `fir._horloge`. Au premier appel `_ATTENTE["reveil_depuis"]` (ou `eveille_depuis`) est initialisé à `t` ; au second appel `t - depuis <= REPLI_ALERTE_APRES_S`, donc aucune alerte n'est encore émise (`len(alertes) == 0`).

**Verdict** : **tests périmés** (le comportement de `app/forge_intent_risk.py` est conforme à la politique du 26/11).

### Correctif appliqué
Avancer `fir._horloge` au-delà de `fir.REPLI_ALERTE_APRES_S` entre les deux appels dans `test_vecteurs_384_mode_degrade_lexical_et_alerte` et `test_static_and_8099_both_absent_lexical_degrade_and_alert`, tout en conservant intactes les assertions `assert len(env["alertes"]) == 1` et `assert len(_isolation["alertes"]) == 1`.
