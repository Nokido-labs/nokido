"""NR 21/12 -- le pre-vol juge la mesure pip-audit que la CI de reference lira AU SHA.

CI de reference 15c9fbbca (21/12 0 h 52) : SUITE_COMPLETE apres ~100 min, puis rc=1 -- le gate critique pip-audit
NON MESURE (ci_local GATE_NON_MESURE) : le worktree au sha ne voyait aucun rapport frais VERSIONNE. Le pre-vol ne
jugeait ni la fraicheur ni le versionnement : 1 h 40 perdues sur un refus connaissable en secondes.

Contrat : `forge_ci_reference._derouler` joue `pip_audit(sha)` (defaut `_pip_audit_au_sha`, injectable comme
`audit`) ; (False, motif) -> REFUS rc=10, aucun etage ; une lecture qui leve -> refus, jamais OK (UNKNOWN != NO).
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_reference as ref  # noqa: E402

SHA = "28da5fb5d" + "0" * 31


def _executer(appels):
    def run(cmd, **kw):
        appels.append([str(c) for c in cmd])
        return subprocess.CompletedProcess(cmd, 0, "CHANGELOG a jour", "")
    return run


def _lancer(tmp_path, pip_audit, appels):
    return ref.main(["--sha", SHA, "--pre-vol", "--dossier", str(tmp_path)], executer=_executer(appels),
                    bail=lambda s: None, audit=lambda s: (True, "audit ok"), preflight_actif=False,
                    garde_pure=lambda s: {"etat": "OK", "ajoutes": []}, pip_audit=pip_audit)


def test_mesure_perimee_ou_non_versionnee_refusee_avant_tout_etage(tmp_path, capsys):
    appels = []
    rc = _lancer(tmp_path, lambda s: (False, "rapport NON versionne au sha"), appels)
    sortie = capsys.readouterr().out
    assert rc == 10, sortie
    assert "pip-audit" in sortie and "NON lancee" in sortie, sortie
    assert not appels, "aucune commande (changelog, ci_local) apres un refus pip-audit : %s" % appels


def test_mesure_fraiche_au_sha_laisse_passer(tmp_path, capsys):
    appels = []
    rc = _lancer(tmp_path, lambda s: (True, "mesure deportee frais"), appels)
    sortie = capsys.readouterr().out
    assert rc == 0, sortie
    assert "PRE-VOL OK" in sortie, sortie


def test_lecture_qui_leve_est_un_refus_pas_un_ok(tmp_path, capsys):
    def explose(_sha):
        raise OSError("git injoignable")
    rc = _lancer(tmp_path, explose, [])
    assert rc == 10, capsys.readouterr().out


def _arbre_au_sha(monkeypatch, noms):
    vrai_run = ref.subprocess.run

    def faux(cmd, **kw):
        if "ls-tree" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "".join(n + "\n" for n in noms), "")
        return vrai_run(cmd, **kw)
    monkeypatch.setattr(ref.subprocess, "run", faux)


def test_la_vue_du_sha_decide_pas_l_arbre_courant(monkeypatch):
    """job_e92a1a25e1d3 : sandbox/pip_audit_<jour>.json (non versionne) masquait le rapport versionne du meme jour."""
    import datetime as dt

    jour = dt.date.today().isoformat()
    _arbre_au_sha(monkeypatch, ["sandbox/pip_audit_history/pip_audit_%s.json" % jour, "sandbox/autre.json"])
    ok, motif = ref._pip_audit_au_sha(SHA)
    assert ok is True, motif
    assert "pip_audit_history" in motif, motif


def test_rapport_perime_au_sha_refuse(monkeypatch):
    _arbre_au_sha(monkeypatch, ["sandbox/pip_audit_history/pip_audit_2020-01-01.json"])
    ok, motif = ref._pip_audit_au_sha(SHA)
    assert ok is False and "perime" in motif, motif


def test_aucun_rapport_date_au_sha_refuse(monkeypatch):
    _arbre_au_sha(monkeypatch, ["sandbox/pip_audit.json", "sandbox/pip_audit_history/README.md"])
    ok, motif = ref._pip_audit_au_sha(SHA)
    assert ok is False, motif


def test_le_defaut_reel_existe_et_refuse_un_sha_inconnu():
    """Le lecteur par defaut ne rend jamais OK sur un sha que git ne connait pas (le rapport n'y est pas)."""
    ok, motif = ref._pip_audit_au_sha("f" * 40)
    assert ok is False, motif
