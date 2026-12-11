# Relecture : Faux vert et Repli Quota

## Volet A : `_statut_livraison` et `_clore_delegation`
1. **Livrables avec fichier ou `pointer_ref`** : Préservés (`test_fichier_rendu_reste_success`, `test_pointeur_vers_artefact_reste_success`). L'accès à `_a_pointer_ref(effet)` ou `fichiers non commites > 0` garantit `SUCCESS`.
2. **Effet illisible ou vide** : `_statut_artefact(effet)` renvoie `(None, None)` si la regex ne matche pas. Par suite, `_statut_artefact(effet) == (0, 0)` est `False` : un texte libre / ask sans pattern standard ne bascule pas arbitrairement à `False` !
3. **FAIL-OPEN critique (L2617)** : Si `effet` est vide (`""`), `_statut_artefact("")` vaut `(None, None) != (0, 0)`. Donc une tâche qui renvoie `effet=""` sans pattern passe à travers le filtre `_statut_artefact(effet) == (0, 0)` et sort `SUCCESS` ! L'absence complète d'effet observe est fail-open si elle ne contient pas la chaîne `commits produits : 0`.

## Volet B : `_opencode_hors_quota`
1. **Confusion Ollama Local / Cloud (L5209)** : `couple[0].lower().startswith("ollama")` matche à la fois `"ollama"` (local) et `"ollama_cloud"`. Si Ollama Cloud est épuisé mensuellement (`surface_est_indisponible("OLLAMA_CLOUD")`), une instance locale sous `ollama/llama3` se voit faussement déclarer hors quota et disqualifiée. Le test ne couvrait que `"ollama_cloud/..."`.
2. **Exécution des tests NR** : `job_e4bdf1ecf77b` (rc 0) et `job_515aeb42589d` (rc 0).
