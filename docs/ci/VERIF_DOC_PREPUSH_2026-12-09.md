# Vérification documentaire pré-push 3/4 (2026-12-09)

Périmètre : `origin/alpha..alpha`, 121 commits (7b35bc3d5..16a87d8e2).

## Mis à jour
- `CHANGELOG.md` : section regroupée par thème, **écrite à la main** : le bac n'autorise ni `python tools/forge_changelog.py` ni le gate. À valider par `forge_changelog --check` côté owner.

## Déjà à jour (relu)
- `remplace=` / `motif` : `docs/wiki/06-Hub-API-Reference.md` et `.fr.md`.
- Clés HMAC ≥ 32 octets : `docs/wiki/08-Vault-and-Secrets.fr.md`.

## Reste à faire
- `--interim` : aucune mention dans README ni wiki. Les notes `docs/ci` disent que le delta n'est pas intégré à une voie publique sans tag. Rien à documenter tant qu'il n'est pas livré.
- Nouvelles options CLI sans page wiki : `--turbo`, `--battement`, `--ref refs/tags/<nom>`, `migrate_secrets_to_wcm --depuis-coffre-machine`. Seule la référence modules (générée) les cite.
- Garde HMAC : version anglaise de 08-Vault-and-Secrets non vérifiée.

## Verdict du gate
`forge_release_gate` : **non exécuté** (commande hors liste blanche du bac). Verdict : INCONNU. À lancer par l'owner : `python tools/forge_release_gate.py --json`.
