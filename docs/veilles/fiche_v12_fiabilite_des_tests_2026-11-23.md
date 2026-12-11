# Fiche de sortie — Veille V12 « Fiabilité des tests : instables, doublures, couplage au code » (2026-11-23)

> LEGACY_UNVERIFIED : promue sans trace du jury des preuves au journal de promotion ; conservee, NON validee par les controles actuels, a rejouer (critique externe 06/12). Retirer cette ligne = reverser.

Contrat : PATTERNS → NOKIDO_EXISTING → EVIDENCE → GAPS → MINIMAL_EXPERIMENT → NR → DECISION. Pipeline B.
Veilles digérées : wj_56e8df8ce4 (tests instables) ; références DORA *Test automation* et *Test data management*, Google *Flaky tests at Google* (2016, ⚠ extrait par ses COMMENTAIRES, l'article lui-même n'a pas été capté).

## 1. PATTERNS

| Pattern | Source (passage réel) |
|---|---|
| Si chaque changement du code oblige à changer plusieurs tests, on dépend trop des doublures ou on n'élague pas la suite | DORA *Test automation* (« If every time you change your code you must also change multiple unit tests, you're probably over-relying on mocking ») |
| Une suite rapide et fiable, retour en moins de dix minutes, sur poste comme en CI | DORA *Test automation* (« Keep the test suite fast … less than ten minutes ») |
| Tests instables : à budget égal, une simple relance détecte aussi bien qu'un outil dédié | arXiv 2609.25528 (Shaker contre ReRun, 137 tests : 37,2 % contre 35,8 %, différence non significative) |
| Relancer un échec une fois, ne le compter rouge que s'il échoue deux fois ; signaler l'instabilité dans le JUnit | Commentaires sous *Flaky tests at Google* (pratiques citées par des lecteurs, pas l'avis de Google) |

## 2. NOKIDO_EXISTING (mesuré le 23/11, job_26cf89ee0368)

- `tools/forge_nr_instables.py` : rejoue N fois (3 par défaut) des NR ciblés, compare le JUnit test par test, trois états STABLE_VERT / STABLE_ROUGE / INSTABLE + ILLISIBLE ; « ce n'est pas une seconde CI » ; NR `tests/nr/test_nr_instables_nr.py`. Outil À LA DEMANDE : `ci_local` ne relance pas les échecs (pytest-rerunfailures et flaky : ABSENTS).
- Doublures : 0 fichier de tests utilise `create_autospec` / `autospec=True` ; 1 142 fichiers (sur 4 352) doublent par `monkeypatch.setattr(…, lambda …)`.
- Lecture du source en texte : 1 105 fichiers de tests appellent `read_text(` (borne HAUTE : ce compte inclut des lectures de fixtures, pas seulement du code).

## 3. EVIDENCE

| Élément | Niveau |
|---|---|
| CI du 23/11 : ~17 des 44 rouges testaient le TEXTE du source (ancres de patch du hub ×10, sous-chaînes, fenêtre de 12 lignes) ; ~11 étaient des doublures à signature figée (`_env_git(agent=)`, `relancer_veille=`, 5 arguments du juge) ; ~6 suivaient un contrat voulu | **MEASURED** (reclassement des JUnit, job_891faa884630) |
| Ces ~28 rouges n'étaient pas des bugs : coût de maintenance pur | **MEASURED** |
| Aucun rouge du 23/11 n'a été attribué à l'instabilité (pas de relance) | **INCONNU** : `forge_nr_instables` n'a pas été rejoué sur les 44 |

## 4. GAPS

1. Doublures sans lien à la signature réelle : la dérive se lit en `TypeError` anonyme, une fois par refonte.
2. Couplage massif au texte du source (ordre de grandeur : un quart des fichiers de tests), y compris les patchs ancrés mot pour mot.
3. L'instabilité ne se détecte qu'à la demande ; une CI rouge ne dit pas si un rouge est instable.

## 5. MINIMAL_EXPERIMENT

1. Rejouer `forge_nr_instables.py --passes 3` sur les fichiers des 44 rouges du 23/11 : combien étaient INSTABLES ?
2. Sur les 11 doublures à signature figée, remplacer la lambda par `create_autospec(fonction_reelle)` dans 2 fichiers et refaire varier la signature : l'écart doit se dire en clair.

## 6. NR

- À écrire : `test_doublure_suit_la_signature_nr` (une doublure posée sur une fonction dont la signature change échoue avec un message qui nomme la fonction).
- À écrire : cliquet descendant `test_cliquet_tests_lisant_le_source_nr` (nombre de tests qui lisent `app/` ou `tools/` en texte : ne peut que baisser ; compter précisément d'abord).

## 7. DECISION

1. ADOPTER l'existant : `forge_nr_instables` sur tout rouge isolé AVANT de le croire (déjà la règle « une sonde unique ne décide pas »).
2. Doublures liées à la signature (autospec) pour tout nouveau test ; migration progressive des 11 cas du 23/11.
3. Tester par le chemin réel ou par l'AST plutôt que par sous-chaîne (modèle : hamilton `66c08d495`).
4. Relance automatique d'un échec dans `ci_local` : DÉCISION OWNER (risque de masquer un vrai rouge ; à cadrer : 1 relance, marquage INSTABLE, jamais compté vert).
