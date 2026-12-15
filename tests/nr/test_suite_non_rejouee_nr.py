"""NR CI-PUSH-SUITE-001 (matrice R13, owner 12/12) : un push non certifie ne rejoue plus la suite pure sur le poste.

Positif : preuve reprenable -> 0, rien rejoue. Negatif : aucune preuve + --reprise-ou-arret -> 3, SUITE_NON_REJOUEE,
suite NON lancee. Temoin : sans le drapeau, la decision rend None (la suite continue comme avant).
Workflow : drapeau pose sur push seulement, et le run sans suite est ROUGE.
Hermetique : la reprise est remplacee par un faux ; le chemin reel n'est joue que sur les cas qui s'arretent AVANT tout
gate (rc 0 ou 3) ; le temoin passe par la decision pure `_issue_reprise`, jamais par la suite reelle.
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import ci_local  # noqa: E402

ARGV = ["ci_local.py", "--only", "pytest", "--reprendre-preuve", "--reprise-ou-arret"]


def _chemin_reel(monkeypatch, reprise):
    monkeypatch.setattr(sys, "argv", list(ARGV))
    monkeypatch.setattr(ci_local, "_reprendre_preuve_suite_pure", lambda ref="HEAD": reprise)
    return ci_local._main_impl()


def test_preuve_reprenable_rend_zero_sans_rejeu(monkeypatch):
    assert _chemin_reel(monkeypatch, 0) == 0


def test_sans_preuve_avec_drapeau_rend_3_et_dit_suite_non_rejouee(monkeypatch, capsys):
    assert _chemin_reel(monkeypatch, None) == 3
    assert "SUITE_NON_REJOUEE" in capsys.readouterr().out


def test_decision_pure():
    assert ci_local._issue_reprise(0, reprise_ou_arret=True) == 0
    assert ci_local._issue_reprise(0, reprise_ou_arret=False) == 0
    assert ci_local._issue_reprise(None, reprise_ou_arret=True) == 3
    # temoin : sans le drapeau, l'absence de preuve ne s'arrete PAS (None = la suite est rejouee comme avant)
    assert ci_local._issue_reprise(None, reprise_ou_arret=False) is None


def _etape_suite_pure():
    wf = yaml.safe_load((ROOT / ".github/workflows/ci-selfhosted.yml").read_text(encoding="utf-8"))
    return next(e for e in wf["jobs"]["pytest-pur"]["steps"] if "Suite pure" in (e.get("name") or ""))


def test_workflow_pose_le_drapeau_sur_push_seulement():
    etape = _etape_suite_pure()
    run = etape["run"]
    assert "--reprise-ou-arret" in run, "le job pytest-pur doit s'arreter sans preuve sur un push"
    assert "github.event_name" in str(etape.get("env")), "le drapeau depend de l'evenement, lu dans env"
    assert "'push'" in run, "drapeau pose sur push seulement, jamais sur un dispatch"


def test_workflow_dit_suite_non_rejouee_en_erreur():
    run = _etape_suite_pure()["run"]
    assert "SUITE_NON_REJOUEE" in run and "::error" in run, "un run sans suite doit etre ROUGE et le DIRE"
    assert "exit $LASTEXITCODE" in run or "exit $rc" in run, "le code 3 doit remonter au job (jamais avale)"
