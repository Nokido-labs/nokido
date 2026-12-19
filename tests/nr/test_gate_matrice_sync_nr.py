"""NR -- un commit qui cite une exigence de matrice met aussi a jour la matrice qui la porte (owner 16/12).

Constat : les correctifs ne remettaient pas a jour les statuts (REL-ORDER-001 « sans statut » apres 92460bf49,
B90-7 « chez AGY » apres c95a460a0). Le gate (stade prepare-commit-msg) le signale ; il refuse seulement arme.
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import forge_git_gate as G  # noqa: E402

INDEX = {
    "REL-ORDER-001": {"docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md"},
    "B90-7": {"docs/audits/AUDIT_ZAI_V0231_REGISTRE_2026-12-15.md"},
}


def test_exigence_citee_sans_sa_matrice_est_signalee():
    r = G.exigences_sans_matrice("feat(rel): REL-ORDER-001 dist-taguer", ["tools/forge_release.py"], INDEX)
    assert r == [("REL-ORDER-001", ["docs/ci/MATRICE_CONFORMITE_CICD_2026-12-09.md"])]


def test_exigence_citee_avec_sa_matrice_passe():
    r = G.exigences_sans_matrice("chore: retrait (B90-7 etape 2)",
                                 ["app/x.py", "docs/audits/AUDIT_ZAI_V0231_REGISTRE_2026-12-15.md"], INDEX)
    assert r == []


def test_identifiant_inconnu_des_matrices_ignore():
    assert G.exigences_sans_matrice("fix: ABC-DEF-999 et BUS-T03", ["a.py"], INDEX) == []


def test_index_lit_les_lignes_de_tableau_des_matrices(tmp_path):
    m = tmp_path / "docs" / "ci"
    m.mkdir(parents=True)
    (m / "MATRICE_TEST.md").write_text(
        "intro REL-PACK-001 hors tableau\n"
        "| REL-SIGN-001 | signer en SHA-256, voir REL-ORDER-001 | FAIL |\n"
        "| BUS-T03 | kind fiable | PARTIEL |\n", encoding="utf-8")
    idx = G.index_exigences(tmp_path)
    # seule la colonne ID compte : ni SHA-256 ni REL-ORDER-001 cites plus loin dans la ligne
    assert idx == {"REL-SIGN-001": {"docs/ci/MATRICE_TEST.md"}, "BUS-T03": {"docs/ci/MATRICE_TEST.md"}}


def test_observation_par_defaut_refus_seulement_arme(monkeypatch, capsys):
    monkeypatch.setattr(G, "index_exigences", lambda racine=None: INDEX)
    monkeypatch.delenv("NOKIDO_MATRICE_SYNC_ARME", raising=False)
    assert G._matrice_sync_warn(["tools/x.py"], "REL-ORDER-001 fait") == 0
    assert "[matrice] REL-ORDER-001" in capsys.readouterr().out
    monkeypatch.setenv("NOKIDO_MATRICE_SYNC_ARME", "1")
    assert G._matrice_sync_warn(["tools/x.py"], "REL-ORDER-001 fait") == 1
