# Résultats des scans de sécurité

## Exécution examinée

- Branche : `audit/ci-secrets-sast`
- Commit : `9c85626f1a3de90bcb2cdbf9c51a27dfeb6f7c8d`
- Run GitHub Actions : [48989777198](https://github.com/Nokido-labs/nokido/actions/runs/48989777198)
- Conclusion : `action_required`
- Jobs visibles : aucun
- Artefacts visibles : aucun

## Résultats

Les artefacts `semgrep-sarif` et `gitleaks.sarif` ne sont pas disponibles pour
ce run. GitHub a conclu `action_required` avant la création de jobs; aucun
scan n'est donc confirmé.

| Scan | Résultats par règle et gravité | 20 résultats les plus graves | Détail Gitleaks |
|---|---|---|---|
| Semgrep | Indisponible : artefact `semgrep-sarif` absent. Le nombre de résultats est inconnu, et non zéro. | Indisponibles : aucun SARIF à classer. | Sans objet. |
| Gitleaks | Indisponible : artefact `gitleaks.sarif` absent. Le nombre de résultats est inconnu, et non zéro. | Indisponibles : aucun SARIF à classer. | Types de secrets et commits inconnus. Aucune valeur de secret n'est reproduite. |

Ce rapport ne prétend pas que le dépôt est exempt de secrets ou de problèmes
Semgrep. Il ne contient aucun résultat inventé à partir d'une exécution qui
n'a pas eu lieu.

Pour produire les statistiques demandées, il faut qu'un run autorisé exécute
les deux jobs et conserve les artefacts SARIF; ce document pourra alors être
remplacé par le décompte par règle/gravité et le classement des constats.
