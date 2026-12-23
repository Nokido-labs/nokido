# Nokido governance

> **Status: ACCEPTED (2026-12-16) by the founder, aligned with AGPLv3.**

## Current state, stated plainly

Nokido has **one maintainer** (the founder, see `.github/CODEOWNERS`). The bus factor is 1. The project is open to
contribution and actively looking for a second maintainer.

## Roles

| Role | Can | How to get there |
|---|---|---|
| Contributor | open issues and pull requests against `alpha` | anyone, following [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| Reviewer | review pull requests; their approval counts toward merge | 5 merged pull requests over at least one month, nominated by a maintainer |
| Maintainer | merge into `alpha`, triage security reports, nominate reviewers | reviewer for at least 3 months, then agreement of every existing maintainer |

## Requirements for maintainers

- Two-factor authentication on the forge account and **signed commits** (the project verifies signatures).
- Their own identity everywhere: credentials and vault secrets are never shared between people.
- Public releases stay on the automated release chain (CI proof, signed distribution, then tag): no maintainer
  publishes a release by hand.

## Decisions

- Day-to-day: lazy consensus on the pull request.
- Once there are two or more maintainers, no one merges their own non-trivial change without another maintainer's
  review.
- Disagreements are settled by the founder until there are three maintainers, then by majority of maintainers.

## Inactivity

A maintainer or reviewer without activity for 12 months becomes emeritus and can return on request.

## License (AGPLv3)

- Nokido is distributed under the [GNU AGPLv3-or-later](LICENSE). No role, threshold or decision in this document
  can restrict the freedoms that license grants: anyone may use, study, modify and redistribute Nokido, and fork it.
- Anyone who runs a modified Nokido as a network service must offer its users the corresponding source (AGPLv3 §13).
- Contributions are accepted under the [CLA](docs/CLA.md) described in [`CONTRIBUTING.md`](CONTRIBUTING.md): the
  contributor keeps copyright, the code stays AGPLv3-or-later upstream, and the CLA additionally lets the project
  offer the [commercial license](docs/archive/COMMERCIAL.md). Becoming a reviewer or maintainer requires a signed CLA.
- Maintainers never merge code whose license is incompatible with AGPLv3, and keep license notices intact.

## Security

Vulnerabilities go through [`SECURITY.md`](SECURITY.md), never through public issues.
