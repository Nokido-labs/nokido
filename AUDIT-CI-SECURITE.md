# CI de sécurité — mode observation

Workflow : `.github/workflows/securite.yml`, déclenché sur `push` et
`pull_request`. Il est non bloquant pendant la mesure initiale du bruit :
`continue-on-error: true` est défini sur les deux jobs. Il ne publie pas les
résultats dans GitHub Code Scanning.

| Job | Détection | Rapport |
|---|---|---|
| Gitleaks | Secrets et identifiants connus dans l'historique Git; `fetch-depth: 0` fournit tout l'historique. L'image officielle du binaire est épinglée par digest; `--redact` évite d'écrire les valeurs détectées dans le rapport. | `gitleaks.sarif`, téléversé en artefact Actions même si le scan échoue. Aucune licence d'organisation requise. |
| Semgrep | Règles des packs `p/python`, `p/secrets` et `p/command-injection` exécutées localement dans l'image conteneur épinglée par digest. | `semgrep.sarif`, téléversé en artefact Actions même si le scan échoue. |

Les deux artefacts sont des rapports de détection, pas des preuves d'absence
de vulnérabilité. La configuration ne définit pas `SEMGREP_APP_TOKEN` et
n'envoie pas le code à Semgrep App; `--metrics=off` désactive la télémétrie.
Semgrep peut télécharger les packs de règles depuis son registre public, mais
le scan et le traitement du code s'exécutent dans le runner GitHub. Le job
Gitleaks n'utilise plus l'action sous licence et ne commente pas les PR. Les
deux rapports sont archivés comme artefacts, sans publication dans GitHub Code
Scanning.

## Passer en mode bloquant

1. Mesurer les faux positifs et les échecs de configuration sur plusieurs
   cycles `push` / `pull_request`, puis corriger les règles ou la configuration.
2. Vérifier que les deux rapports sont produits et conservés comme attendu.
3. Retirer `continue-on-error: true` des deux jobs; garder l'upload Semgrep
   sous `if: always()` afin de préserver le rapport d'un échec.
4. Rendre les checks de ces jobs obligatoires dans la protection de branche
   après confirmation de leurs noms de checks et de leur stabilité.

## Références épinglées

Vérifiées via l'API GitHub et Docker Hub le 2026-12-12 :

| Composant | Tag observé | SHA / digest |
|---|---|---|
| `ghcr.io/gitleaks/gitleaks` | `v8.30.1` | `sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f` |
| `actions/checkout` | `v7` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/upload-artifact` | `v7` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `semgrep/semgrep` | `latest` | `sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8` |
