# Fiche de sortie — Veille V10 « CI : étage rapide, sélection de tests, pipeline à étages » (2026-11-23)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Contrat : PATTERNS → NOKIDO_EXISTING → EVIDENCE → GAPS → MINIMAL_EXPERIMENT → NR → DECISION. Pipeline B.
Veilles digérées : wj_b894b1a47b (sélection de tests), wj_562a182c2c (pipeline à étages), wj_27e01fc2ca (xdist/cache) ; références `watch:ci_cd:*` (DORA CI, Fowler CI et Deployment Pipeline, testmon). Complète P1-P6 de `docs/veille/ci_meilleures_pratiques_agy_20261110.md`.

## 1. PATTERNS

| Pattern | Source (passage réel) |
|---|---|
| Chaque commit déclenche des tests automatiques qui rendent un retour « en quelques minutes » ; tests trop longs → lancés rarement → un échec mêle plusieurs changements | DORA *Continuous integration* (« feedback in a few minutes », « If the tests are run infrequently, then a test failure can originate from many different changes ») |
| Pipeline à étages : un premier étage rapide, puis des étages plus longs, parallélisables | Fowler *Deployment Pipeline* (« Usually the first stage … Later stages … may be parallelized over many machines ») |
| Retour du premier étage en dix minutes au plus | Fowler *Patterns for Managing Source Code Branches* (« usually no more than ten minutes ») |
| Sélection par dépendances réelles : testmon relie chaque test au code exécuté (Coverage.py) et ne rejoue que les tests touchés ; une première exécution complète construit la base | testmon.org (« collecting dependencies between tests and all executed code … comparing the dependencies against changes ») |
| Sélection prédictive (apprise sur l'historique des échecs) | Machalica et al., *Predictive test selection*, ICSE-SEIP 2019 (veille wj_b894b1a47b) |

## 2. NOKIDO_EXISTING (mesuré le 23/11, job_26cf89ee0368)

- `tools/ci_local.py:4314` `_args_selection_impacte` : `--impacte` = moteur testmon (`-p testmon.pytest_testmon --testmon`, base `sandbox/ci/.testmondata`), NON certifiant (`SUITE_PARTIELLE`). testmon et xdist INSTALLÉS.
- `tools/ci_local.py:4332` `_options_cache_pytest` (commit `e5fd521c6`) : garde le cacheprovider quand testmon est actif. Avant ce commit, `--impacte` mourait en `INTERNALERROR KeyError: 'lf'` : il n'avait JAMAIS tourné depuis sa livraison du 10/11.
- `tools/ci_local.py:5577` `_PALIERS_TURBO = ((4.8, 4), (3.6, 3))` : `--turbo` choisit 4/3/2 workers selon la RAM libre.
- `tools/forge_ci_reference.py` : CI de référence en UN étage (`ci_local --reference <sha> --turbo`), journaux `C:/tmp/corrections/ci_<etage>_<sha>.txt`, jamais lancée sans GO owner.
- P1 (court-circuit du miroir par empreinte d'arbre) : `tools/forge_public_mirror.py:261` calcule `write-tree` — usage pour court-circuiter une CI : NON établi. P2 (`pytest-split`) : ABSENT (`setup-uv` seulement dans `release.yml:113`). P3 (`-X importtime`) : seulement dans la veille AGY, aucun outil. P4 (lents en nocturne) : aucun mécanisme trouvé. P5 (timeouts) : `--timeout` posé par `ci_local` (l. 5543-5546), gel xdist « 99 % » documenté (l. 6079).

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| `--impacte` + testmon jamais exécuté du 10/11 au 23/11 (KeyError 'lf') | **MEASURED** (jobs job_ecd4607b1604, job_a983253867e7) |
| `--impacte` réparé : NR rouge puis vert | **VERIFIED** (job_1c6f9aba5aa9 rouge, job_03688473809a vert) |
| La CI complète du 23/11 00 h 02 n'est PAS passée par `forge_ci_reference.py` (aucun `C:/tmp/corrections/ci_*db08de39*`) ; durée ~68 min | **MEASURED** |
| `--turbo` : suite entière 1 104 s → 288 s à 4 workers | **MEASURED** le 14/10 (docstring de `ci_local`) |
| Temps réel de l'étage rapide `--impacte` après correctif | **INCONNU** : la 1re itération réelle a été arrêtée le 23/11 pour laisser la RAM aux veilles |

## 4. GAPS

1. L'étage rapide n'existait pas en pratique (cassé 13 jours, aucun signal) : aucun garde ne dit qu'un pipeline officiel n'a pas tourné (voir V11 et l'audit `pipelines_contournes`).
2. La CI de certification est lancée hors de son outil officiel → ni journal de référence, ni garantie `--turbo`.
3. P2, P3, P4 non faits ; P1 non prouvé.

## 5. MINIMAL_EXPERIMENT (sans écriture RAG)

Sur l'alpha courant : `impacte_depuis.py <base>` (lane ci) une fois pour construire `.testmondata`, puis une seconde fois après une modification d'un seul module : mesurer le nombre de tests choisis et la durée. Attendu : quelques minutes, moins de 10 % de la suite.

## 6. NR

- `test_impacte_testmon_cacheprovider_nr` (existe, vert).
- À écrire : `test_ci_complete_passe_par_forge_ci_reference_nr` — une CI complète lancée hors `forge_ci_reference.py` est signalée (registre des pipelines, cf. V11).

## 7. DECISION

1. ADOPTER l'existant : chaque lot intégré → `--impacte` ; certification → `forge_ci_reference.py --sha` uniquement (`--turbo` inclus).
2. Mesurer l'étage rapide (§5) avant toute nouvelle accélération ; P2-P4 seulement si la mesure le justifie.
3. DÉCISION OWNER : CI de référence quotidienne automatique (leçon O2, reportée après le reboot).
