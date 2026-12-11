"""NR -- cliquet d'audit securite au pre-push (owner 2026-12-09).

Choix owner : harness de vulnerabilites = cliquet DETERMINISTE au pre-push (sans LLM, non bloquant) +
hunt asynchrone apres le push. Le cliquet dit quand le diff pousse touche un fichier portant un finding
OUVERT de docs/AUDIT_SECURITE_REGISTRE.md, et DIT quand il n'a pas pu mesurer (registre ou diff
illisible) au lieu de se taire.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_prepush_cliquets as P  # noqa: E402

REGISTRE = """
| # | classe | finding | ÉTAT | trace |
|---|---|---|---|---|
| CS-1 | XSS DOM | `GET /api/vital/<signal>` → `nokido_vitals.js:37` fetch | `OUVERT` — `needs_validation` | `forge_vitals_tools.py:66` · `sandbox/audit/run-8-lot1/findings.json` |
| CS-9 | SSRF | `app/forge_x.py:12` | `CORRIGÉ` | — |
| R9 | piste mesurée, non construite | à évaluer | `OUVERT` |
"""
A, B, NUL = "a" * 40, "b" * 40, "0" * 40


def test_findings_ouverts_par_fichier_sans_artefacts_ni_pistes():
    o = P.findings_ouverts(REGISTRE)
    assert o == {"nokido_vitals.js": ["CS-1"], "forge_vitals_tools.py": ["CS-1"]}   # CS-9 corrige, R9 sans fichier


def test_le_diff_qui_touche_un_finding_ouvert_est_signale(tmp_path):
    reg = tmp_path / "reg.md"
    reg.write_text(REGISTRE, encoding="utf-8")
    vus = []

    def git(a, b):
        vus.append((a, b))
        return ["app/web_hub/static/nokido_vitals.js", "README.md"]

    av = P.audit_du_diff("refs/heads/alpha %s refs/heads/alpha %s\n" % (B, A), git_noms=git, registre=reg)
    assert vus == [(A, B)]                                   # distant..local
    assert len(av) == 1 and "nokido_vitals.js" in av[0] and "CS-1" in av[0]


def test_branche_neuve_bornee_au_dernier_commit_et_dite():
    vus = []
    f = P.fichiers_pousses("refs/heads/x %s refs/heads/x %s\n" % (B, NUL),
                           git_noms=lambda a, b: vus.append((a, b)) or ["t.py"])
    assert vus == [(B + "~1", B)] and f == ["(borne)", "t.py"]


def test_suppression_de_branche_ne_diffe_rien():
    assert P.fichiers_pousses("(delete) %s refs/heads/x %s\n" % (NUL, A), git_noms=lambda a, b: 1 / 0) == []


def test_registre_ou_diff_illisible_est_dit_jamais_muet(tmp_path):
    assert "NON MESURE" in P.audit_du_diff("", registre=tmp_path / "absent.md")[0]
    reg = tmp_path / "reg.md"
    reg.write_text(REGISTRE, encoding="utf-8")

    def git_ko(a, b):
        raise RuntimeError("fatal: bad revision")

    av = P.audit_du_diff("r %s r %s\n" % (B, A), git_noms=git_ko, registre=reg)
    assert len(av) == 1 and "NON MESURE" in av[0] and "bad revision" in av[0]


def test_le_cliquet_d_audit_ne_bloque_jamais_le_push(monkeypatch, capsys):
    monkeypatch.setattr(P, "audit_du_diff", lambda t: ["audit : x.py porte le(s) finding(s) OUVERT CS-1"])
    monkeypatch.setattr(P, "shas_a_verifier", lambda t: [])
    assert P.main("", lancer=lambda c: (0, "")) == 0
    assert "non bloquant" in capsys.readouterr().err


def test_le_vrai_registre_se_lit_et_vise_des_fichiers():
    o = P.findings_ouverts(P.REGISTRE_AUDIT.read_text(encoding="utf-8"))
    assert o, "registre reel : aucun finding OUVERT rattache a un fichier -- format change ?"
