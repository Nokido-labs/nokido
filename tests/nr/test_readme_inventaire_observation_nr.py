"""NR -- regle 8 (inventaire des preuves) INACTIVE : le CLI ne dit jamais CONFORME sans annoncer ce qu'elle trouverait.

Regression prouvee (job_7f4818fd05df, 15/12) : sur le vrai README, `forge_readme_conformite.py` affichait
« CONFORME : 16 fichier(s), 0 ecart(s) » alors que verifier_inventaire_preuves, appelee en direct (job_0ba72df962f2),
rendait des ecarts (RAM 24 GB, Disk 60 GB, lignes ✅ sans preuve) : le drapeau INVENTAIRE_ACTIF=False eteignait la
regle EN SILENCE. Une regle eteinte par choix (DISABLED_BY_POLICY) se DIT : ses ecarts sortent en observation, non
bloquants, et le verdict nomme la regle inactive.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_readme_conformite as frc  # noqa: E402


def _faux(monkeypatch, ecarts_regle8):
    def verifier(racine, version=None, inventaire=None):
        actif = frc.INVENTAIRE_ACTIF if inventaire is None else inventaire
        return list(ecarts_regle8) if actif else []
    monkeypatch.setattr(frc, "verifier", verifier)
    monkeypatch.setattr(frc, "P", SimpleNamespace(fichiers=lambda r: ["README.md"]))


def test_regle_inactive_annonce_ses_ecarts_en_observation(monkeypatch, capsys):
    monkeypatch.setattr(frc, "INVENTAIRE_ACTIF", False)
    _faux(monkeypatch, [frc.Ecart(8, "README.md", "inventaire preuve (RAM) : ligne sans colonne Proof")])
    rc = frc.main(["--racine", "."])
    sortie = capsys.readouterr().out
    assert rc == 0                                   # non bloquant
    assert "INACTIVE" in sortie and "1 ecart(s) en observation" in sortie
    assert "inventaire preuve (RAM)" in sortie
    verdict = [l for l in sortie.splitlines() if l.startswith("CONFORME")]
    assert verdict and all("INACTIVE" in l for l in verdict)   # jamais le CONFORME nu


def test_regle_inactive_sans_ecart_le_dit_aussi(monkeypatch, capsys):
    monkeypatch.setattr(frc, "INVENTAIRE_ACTIF", False)
    _faux(monkeypatch, [])
    assert frc.main(["--racine", "."]) == 0
    assert "INACTIVE" in capsys.readouterr().out


def test_regle_active_bloque(monkeypatch, capsys):
    monkeypatch.setattr(frc, "INVENTAIRE_ACTIF", True)
    _faux(monkeypatch, [frc.Ecart(8, "README.md", "inventaire preuve (Disk)")])
    assert frc.main(["--racine", "."]) == 1
    assert "NON CONFORME" in capsys.readouterr().out
