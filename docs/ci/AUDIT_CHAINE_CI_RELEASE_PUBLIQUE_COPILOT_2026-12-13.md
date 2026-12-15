# Audit de la chaîne CI → release publique — GitHub Copilot (agent GitHub), 13/12/2026

Rendu de l'agent Copilot sur GitHub (lecture seule, consigne `sandbox/consignes/audit_chaine_ci_release_publique_001.md`),
collé par l'owner le 13/12. Références lues par l'agent : public `Nokido-labs/nokido/main` @ `347c375`, privé
`Nokido-labs/nokido-private/alpha` @ `e026580` (l'alpha local était en avance, rien poussé depuis).

## Vérifications locales de Claude (13/12)

| Constat Copilot | Vérification | État |
|---|---|---|
| Deux voies miroir/release de cibles différentes | `tools/forge_release_chaine.py:30` → `Nokido-labs/nokido` ; `tools/launch_public_mirror.py:17,61` → `user/Nokido-public` | CONFIRMÉ |
| `suite-pure --observation` rend 0 même rouge | `tools/forge_suite_pure_portable.py:94,123` | CONFIRMÉ |
| Hook pre-push non installé (`core.hooksPath` vide) | lecture de la config refusée par le garde (secret) | INCONNU en local |
| `release.yml` ne consomme aucune preuve CI locale | déjà relevé par `CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md` | CONNU, NON CORRIGÉ |

## Verdict

La release publique `v0.22.0` existe et le workflow de release a terminé avec succès. **La chaîne exigée — preuve CI
locale du SHA source → snapshot public → CI de ce même SHA → release — n'est pas prouvée.** La release est construite
et testée sur le snapshot `6329f…` ; son commit nomme comme source privée `784db6d…`. Aucun artefact GitHub ne relie
ces deux SHA à une preuve `ci_proof.json` locale signée.

Les blobs des trois workflows partagés concordent privé/public (`suite-pure` `f4553d…`, `release` `e73671…`,
`miroirs-publics` `4e0d0b…`). `ci.yml` public : ILLISIBLE. `SPEC_CI_ACCELEREE_2026-12-12.md` : ILLISIBLE (non poussé).

## Maillons

| Maillon | Artefact observable | État |
|---|---|---|
| CI de référence locale : `tools/forge_ci_reference.py:17-18, 90-93, 208-275` ; manuel `run_job`, GO owner ; contrôle le verdict machine | `ci_proof.json` et journaux locaux ; le dernier `ci-selfhosted` GitHub n'a aucun artefact attaché | INCONNU pour `784db6d…` : preuve locale non publiée |
| Portes avant push : `.githooks/pre-push`, `tools/forge_prepush_cliquets.py:32,168-196`, `tools/forge_pre_push_gate.py:18,57-90`, `tools/forge_changelog.py:15-26` | `ROMPU` bloque, `NON_MESURE` avertit et laisse passer ; changelog = avertissement au pre-push, bloquant seulement via la CI de référence | NON PROUVÉ sur le push de la release ; contournable (`--no-verify`) |
| Miroir public : `tools/forge_public_mirror.py` (ref locale, ne pousse pas), `tools/launch_public_mirror.py` (vise `user/Nokido-public`), `tools/forge_release_chaine.py:30,72-90,144-175` (vise `Nokido-labs/nokido`) | le snapshot `6329f…` cite `784db6d…` dans son message, non signé : texte, pas attestation | NON PROUVÉ (filiation source → snapshot, refs des forges tierces) |
| CI GitHub : `.github/workflows/release.yml:60-71, 203, 217, 244, 706, 731` ; `suite-pure.yml:8-10, 29-42` ; `miroirs-publics.yml:32-52` | run `48895878571` : build, TestPyPI, preuves 3 OS, publication `success` ; `suite-pure` hors dépendances de `release.yml`, `--observation` | PROUVÉ que release a tourné sur `6329f…` ; NON PROUVÉ que le SHA certifié localement est celui testé |
| Release et assets : `release.yml:777-825`, `tools/forge_release_assets.py:717-738,831-837`, `tools/forge_release_lock.py:215-235,324-349,374-418`, `tools/forge_release_gate.py:292,578-615` | `v0.22.0`, tag → `6329f…`, manifestes et SHA-256 ; « SHA certifié » = `GITHUB_SHA` du snapshot ; gate/lock absents du graphe release | PROUVÉ (existence) ; NON PROUVÉ (provenance depuis la CI locale) |

## Continuité du SHA

- SHA source inscrit dans le snapshot : `784db6d3c46d1ee60f196d39475e0572afeef748`.
- Dernier `ci-selfhosted` privé vert : `e02658084c155df9ec8fa03c541bc0c4911df7ef` (≠ source), zéro artefact.
- Snapshot, tag, run de release : `6329f348ed10935ce935a42a364a5f2068a50b5b`.
- Dernier `suite-pure` public : `347c37556124e415d5c61f2fcd55feaedc1f3f30` (workflow_dispatch, hors release).
- SHA poussé = miroir = source CI : aucune preuve ne permet de les égaler.

## Ruptures et NR proposés

| Classe | Rupture | NR + / − |
|---|---|---|
| Bloquante | `release.yml` ne dépend d'aucune preuve CI locale ni de la filiation source → snapshot (`CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md:19-23,47-53,84-85`) | + preuve signée du SHA source consommée et filiation vérifiée avant publication ; − preuve absente, autre SHA, modifiée, signature invalide ⇒ publication bloquée |
| Silencieuse | `suite-pure --observation` vert avec tests rouges ; cliquets `NON_MESURE` non bloquants ; gate/lock hors graphe release | + JSON « tous passés » et portes mesurées ; − test rouge ou `NON_MESURE` injecté ⇒ pas de release certifiée |
| Manuelle | hooks non installés par défaut, contournables ; deux voies de miroir ; `forge_release_chaine` = décision owner + contrôle distant séparé | + hook actif, gates mesurées, changelog couvert, tag/HEAD concordants, refs égales ; − hook absent, `--no-verify`, tag déplacé, destination divergente ⇒ signalé, jamais certifié |
| Provenance des assets | sommes = intégrité, pas origine ; le lock ne scelle pas l'empreinte de `ci_proof` (`MATRICE_CONFORMITE_CICD_2026-12-09.md:941-952`) | + manifeste reliant SHA source, SHA snapshot, preuve CI, digests ; − asset remplacé ou SHA divergent ⇒ refus à la consommation |

Diff proposé (non appliqué) : jobs `verify-source-proof` et `verify-snapshot-lineage` prérequis de `publish` ; publier
séparément « SHA source certifié » et « SHA snapshot testé » et le digest de l'attestation.

```diff
 jobs:
   publish:
-    needs: [verify-testpypi, audit-deps, garde-pack]
+    needs: [verify-testpypi, audit-deps, garde-pack,
+            verify-source-proof, verify-snapshot-lineage]
```

## Dernières exécutions observées (UTC)

| Objet | Dernier vert / publié | SHA |
|---|---|---|
| Release `v0.22.0` | 11/12 23:15:56Z, run `48895878571` | `6329f348…` |
| `suite-pure.yml` public | run `48904588555`, 12/12 00:17:08Z | `347c375…` |
| `miroirs-publics.yml` public | run `48896397522`, 11/12 23:16:18Z | `347c375…` |
| `ci-selfhosted.yml` privé | run `48894712487`, 11/12 23:04:41Z | `e026580…` |
| `ci.yml` privé | run `42980554869`, 11/11 07:35:05Z | `15439d4…` |
| `ci.yml` public | ILLISIBLE | — |
