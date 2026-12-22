"""NR -- docs/ du public en LISTE BLANCHE (owner 15/12, « Liste blanche des v0.23.2 » + « Valider cette base »).

Constat (job_c7772b5e7d02, job_98747524d88a) : le pack de connaissances v0.23.0/0.23.1 et la branche main publique
portaient ~1 040 documents de docs/, dont la matrice reglementaire de commercialisation « a valider par avocat »,
l'apport d'horodatage INPI, des audits d'identite OAuth, et docs/MANUAL.md obsolete (pip install laforge-agent) qui
donnait un FAUX VERT au juge de la premiere requete. Le pack ne retient que les fichiers publies (dist.publies) :
une seule regle, `blocked_paths` du profil public, couvre main ET le pack. Juge unique : forge_git_egress._path_blocked
(`!chemin` exact, jamais un motif).
"""
from __future__ import annotations

import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
from forge_git_egress import _path_blocked  # noqa: E402

MOTIFS = json.loads((ROOT / ".git-publish-rules.json").read_text(encoding="utf-8"))["profiles"]["public"]["blocked_paths"]


def _suivis() -> list[str]:
    out = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(ROOT), "ls-files"], capture_output=True,
                         text=True, encoding="utf-8", errors="replace").stdout.splitlines()
    if not out:
        pytest.skip("git ls-files illisible : liste des fichiers suivis INCONNUE")
    return out


@pytest.mark.parametrize("chemin", [
    "docs/conformite/MATRICE_REGLEMENTAIRE_COMMERCIALISATION_2026-12-13.md",
    "docs/ci/APPORT_HORODATAGE_INPI_CHATGPT_2026-12-13.md",
    "docs/audits/AUDIT_IDENTITE_OAUTH_AGY_INTERACTIF_2026-12-13.md",
    "docs/audit/AUDIT_COFFRE_CLOISONNE_20261029.md",
    "docs/internal/nouveau.md",
    "docs/rapports/archives_delegues/rendus_racine/x.md",
    "docs/MANUAL.md",
    "docs/archive/COMMERCIAL.md",
    "docs/enquetes/profil_client_ssot_protocole_20261030.md",
    "docs/archive/sessions/Session-2026-05-29.md",
    "docs/un_document_neuf_jamais_classe.md",
    "Docs/CONFORMITE/x.md",
])
def test_interne_ou_inconnu_reste_prive(chemin):
    assert _path_blocked(chemin, MOTIFS), "%s publie : la liste blanche docs/ ne mord pas" % chemin


@pytest.mark.parametrize("chemin", [
    "docs/wiki/02-Quick-Start.md", "docs/README_complet.md", "docs/i18n/README.fr.md", "docs/CLA.md",
    "docs/FAQ.md", "docs/skills/nokido/SKILL.md",
])
def test_doc_utilisateur_reste_publique(chemin):
    assert _path_blocked(chemin, MOTIFS) is None, "%s bloque par %s" % (chemin, _path_blocked(chemin, MOTIFS))


def test_aucune_exception_n_est_un_motif():
    assert not [m for m in MOTIFS if m.startswith("!docs/") and "*" in m]


def test_wiki_et_traductions_entierement_publies():
    """Une page de wiki ou une traduction ajoutee sans son `!chemin` serait retiree du public en silence."""
    oublies = [p for p in _suivis() if p.startswith(("docs/wiki/", "docs/i18n/")) and _path_blocked(p, MOTIFS)]
    assert not oublies, "pages publiques sans exception !chemin : %s" % oublies[:10]


def test_aucun_lien_public_vers_un_doc_prive():
    suivis = _suivis()
    pages = [p for p in suivis if re.fullmatch(r"README[^/]*\.md|docs/i18n/[^/]*\.md|docs/wiki/[^/]*\.md|"
                                              r"docs/README_complet\.md", p)]
    morts = []
    for p in pages:
        for cible in re.findall(r"\]\(([^)#\s]+)", (ROOT / p).read_text(encoding="utf-8", errors="replace")):
            if cible.startswith(("http", "mailto")):
                continue
            n = posixpath.normpath(posixpath.join(posixpath.dirname(p), cible))
            if n.startswith("docs/") and _path_blocked(n, MOTIFS):
                morts.append("%s -> %s" % (p, n))
    assert not morts, "liens publics vers des documents prives : %s" % morts[:10]
