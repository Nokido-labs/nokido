"""NR 01/12 (ordre owner « ajoute github/docs aux sources officielles ») : 37 fragments legitimes de github/docs
(« bypass deployment protection », « bypass for push protection », « ### System Variables ») etaient refuses comme
injection a l'ingestion (job_d3b0f92f100b). Source officielle = quarantaine relisible (active=0) au lieu d'un rejet sec."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_prompt_guard as pg  # noqa: E402


def test_github_docs_est_officielle():
    assert pg.est_source_doc_officielle("github:github/docs/content/actions/how-tos/deploy/manage-environments.md")
    assert pg.est_source_doc_officielle("github:github/docs/content/code-security/concepts/secret-security/x.md")


def test_autre_depot_github_reste_tiers():
    assert not pg.est_source_doc_officielle("github:github/docs-fork/content/x.md")
    assert not pg.est_source_doc_officielle("github:githubuser/docs/README.md")
