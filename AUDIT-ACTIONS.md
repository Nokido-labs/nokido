# Audit des GitHub Actions

Références vérifiées le 2026-12-12 via l'API GitHub. Les SHA pointent sur des commits
immuables; les références `uses:` des workflows sont épinglées sur ces SHA.

| Action | Tag vérifié | SHA |
|---|---|---|
| `actions/checkout` | `v7` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | `v7` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/upload-artifact` | `v7` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `actions/download-artifact` | `v8` | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| `astral-sh/setup-uv` | `v7` (release `v7.6.0`) | `37802adc94f370d6bfd71619e3f0bf239e1f3b78` |
| `pypa/gh-action-pypi-publish` | `v1.14.3` (current `release/v1`) | `7245906fb61fa33a13554f9d5fb856fe61758086` |
| `Nokido-labs/cla-action` | `v2.6.1` | `ca4a40a7d1004f18d9960b404b97e5f30a505a08` |

Dependabot vérifie chaque semaine les mises à jour de l'écosystème GitHub Actions
(`.github/dependabot.yml`).
