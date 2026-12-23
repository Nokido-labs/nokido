"""NR C12-suite : doc datee des controles source SLSA, privee, et requalification HONNETE de la matrice §4.2.

Positif : le doc existe, est date, porte chacun des 6 controles avec son element concret, ses pointeurs existent ;
les 10 lignes §4.2 du lot ne sont plus INCONNU/MANQUANTE et pointent leur piece + NR.
Negatif : le doc est EXCLU du public (temoin docs/FAQ.md publie) ; les 4 lignes appuyees sur le seul releve
(non rejoue, public seul) ne sont JAMAIS SATISFAITE/PASS ; aucune ligne ne pretend un niveau Source.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_git_egress as E  # noqa: E402

DOC = "docs/ci/CONTROLES_SOURCE_SLSA_2026-12-17.md"
RELEVE = "docs/ci/RELEVE_REGLAGES_GITHUB_2026-12-17.md"
MATRICE = "docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md"

DOCS_6 = ("CHOOSE", "HUMAN-READABLE", "EXPUNGING", "CONTINUITY", "IDENTITY", "CONT-TECH-CONTROLS")
RELEVE_4 = ("REPO-ID", "ACCESS", "HISTORY", "PROTECTED-REFS")


def _public():
    m = json.loads((ROOT / ".git-publish-rules.json").read_text(encoding="utf-8"))
    return m["profiles"]["public"]["blocked_paths"]


def _doc():
    return (ROOT / DOC).read_text(encoding="utf-8")


def _section(t: str, rid: str) -> str:
    m = re.search(r"^### .*SLSA-SRC-%s\b.*?(?=^### |\Z)" % re.escape(rid), t, re.M | re.S)
    assert m, "section SLSA-SRC-%s absente du doc" % rid
    return m.group(0)


def _lignes_42():
    t = (ROOT / MATRICE).read_text(encoding="utf-8")
    debut = t.index("### 4.2 Source (source-requirements.md)")
    fin = t.index("Verdict de niveau", debut)
    rows = {}
    statut = 3
    for ligne in t[debut:fin].splitlines():
        cols = [c.strip() for c in ligne.strip().strip("|").split("|")]
        # 20/12 (garde-pure, rouge) : la matrice a gagne une colonne ID en tete ; l'index fixe 3 lisait la PREUVE (le
        # test positif passait a vide, le negatif voyait un texte). Colonne du statut = celle de l'en-tete « Statut ».
        if ligne.startswith("|") and "`SLSA-SRC-" not in ligne:
            idx = [i for i, c in enumerate(cols) if c.lower().startswith(("statut", "verdict"))]
            if idx:
                statut = idx[0]
            continue
        m = re.search(r"`SLSA-SRC-([A-Z-]+)`", ligne)
        if ligne.startswith("|") and m:
            # cols[3] = statut, quelle que soit la position de la colonne dans la matrice
            rows[m.group(1)] = (cols[:3] + [cols[statut]] + cols[3:], ligne)
    return rows


# ---------- doc : presence, date, contenu concret ----------

def test_doc_present_date_et_dit_ses_limites():
    t = _doc()
    assert "2026-12-17" in t
    assert "PRIVE" in t
    assert "non revendiqu" in t.lower()


def test_doc_porte_les_6_controles_avec_leur_element():
    t = _doc()
    attendus = {
        "CHOOSE": ("GitHub", "Source L3"),
        "HUMAN-READABLE": ("diff",),
        "EXPUNGING": ("1.", "2.", "3.", "jamais exerc"),
        "CONTINUITY": ("2026-12-09", "UNKNOWN"),
        "IDENTITY": ("@user", "nokido-agent[bot]"),
        "CONT-TECH-CONTROLS": ("48d15ba02", "test_workflows_pull_request_target_nr"),
    }
    for rid, mots in attendus.items():
        s = _section(t, rid)
        for mot in mots:
            assert mot in s, "SLSA-SRC-%s : %r manque" % (rid, mot)


def test_pointeurs_cites_existent(monkeypatch):
    from tools import forge_release_gate as RG

    assert (ROOT / "tests/nr/test_workflows_pull_request_target_nr.py").is_file()
    assert "@user" in (ROOT / ".github/CODEOWNERS").read_text(encoding="utf-8")
    sec = (ROOT / "SECURITY.md").read_text(encoding="utf-8").splitlines()
    assert "Not enforced" in sec[91]  # SECURITY.md:92

    appels = []

    def _fake_git(*args):
        appels.append(args)
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            return 0, "alpha", ""
        if args == ("rev-parse", "HEAD"):
            return 0, "sha111", ""
        if args[:2] == ("ls-remote", "origin"):
            return 0, "sha111\trefs/heads/alpha\n", ""
        return 1, "", ""

    monkeypatch.setattr(RG, "_git", _fake_git)
    etat, _ = RG.ctrl_publication()
    assert ("ls-remote", "origin", "refs/heads/alpha") in appels
    assert etat == RG.VERT
    assert (ROOT / RELEVE).is_file()


# ---------- exclusion de la distribution publique ----------

def test_doc_exclu_de_la_distribution_publique():
    assert E._path_blocked(DOC, _public()) is not None


def test_negatif_un_doc_publie_nomme_reste_libre():
    assert E._path_blocked("docs/FAQ.md", _public()) is None


# ---------- matrice §4.2 : requalification ----------

def test_les_10_lignes_sont_requalifiees_avec_piece_et_nr():
    rows = _lignes_42()
    for rid in DOCS_6 + RELEVE_4:
        assert rid in rows, "ligne §4.2 SLSA-SRC-%s non marquee" % rid
        cols, ligne = rows[rid]
        verdict = cols[3]
        assert verdict not in ("INCONNU", "MANQUANTE"), "SLSA-SRC-%s encore %s" % (rid, verdict)
        piece = DOC if rid in DOCS_6 else RELEVE
        assert Path(piece).name in ligne, "SLSA-SRC-%s ne pointe pas %s" % (rid, piece)
        nr = "test_docs_controle_source_nr" if rid in DOCS_6 else "test_releve_reglages_github_nr"
        assert nr in ligne


def test_negatif_aucun_statut_releve_ne_passe_satisfait():
    rows = _lignes_42()
    for rid in RELEVE_4:
        verdict = rows[rid][0][3]
        assert verdict == "PARTIEL", "SLSA-SRC-%s : %s (releve non rejoue, public seul)" % (rid, verdict)


def test_negatif_aucun_niveau_source_revendique():
    t = (ROOT / MATRICE).read_text(encoding="utf-8")
    assert "Source L1 non déclaré" in t
