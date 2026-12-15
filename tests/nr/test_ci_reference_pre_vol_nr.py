"""NR 13/12 -- F1 (SPEC_PROVENANCE §3 bis, choix owner « pré-vol puis CI ») : `forge_ci_reference --pre-vol`.

Les refus de `_derouler` (audit pip rc=3, garde-pure rc=6/7, CHANGELOG rc=8, preflight rc=5) tombaient AU LANCEMENT.
Le pre-vol les joue AVANT le GO, en secondes : memes gardes, memes codes, mais aucun etage (ci_local) n'est lance,
aucun bail pris, et aucun verrou ni trace de run n'est pose (un pre-vol n'est pas un run).
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_reference as ref  # noqa: E402

SHA = "6ef33fec1" + "0" * 31


def _executer(appels, rc_changelog=0):
    def run(cmd, **kw):
        appels.append([str(c) for c in cmd])
        return subprocess.CompletedProcess(cmd, rc_changelog, "CHANGELOG a jour", "")
    return run


def _bail_interdit(_sha):
    raise AssertionError("un pre-vol ne prend pas le bail")


def test_pre_vol_vert_ne_lance_aucun_etage(tmp_path, capsys):
    appels = []
    rc = ref.main(["--sha", SHA, "--pre-vol", "--dossier", str(tmp_path)], executer=_executer(appels),
                  bail=_bail_interdit, audit=lambda s: (True, "audit ok"), preflight_actif=False,
                  garde_pure=lambda s: {"etat": "OK", "ajoutes": []})
    sortie = capsys.readouterr().out
    assert rc == 0, sortie
    assert "PRE-VOL OK" in sortie, sortie
    assert not any("ci_local" in " ".join(a) for a in appels), appels


def test_pre_vol_rend_le_meme_refus_que_le_lancement(tmp_path, capsys):
    rc = ref.main(["--sha", SHA, "--pre-vol", "--dossier", str(tmp_path)], executer=_executer([], rc_changelog=1),
                  bail=_bail_interdit, audit=lambda s: (True, "audit ok"), preflight_actif=False,
                  garde_pure=lambda s: {"etat": "OK", "ajoutes": []})
    assert rc == 8, capsys.readouterr().out


def test_pre_vol_reel_ne_pose_ni_verrou_ni_trace(monkeypatch):
    def verrou(*a, **k):
        raise AssertionError("un pre-vol ne pose ni verrou ni trace de run")
    monkeypatch.setattr(ref, "avec_verrou_et_traces", verrou)
    monkeypatch.setattr(ref, "_derouler", lambda a, *r, **k: 42 if a.pre_vol else 0)
    assert ref.main(["--sha", SHA, "--pre-vol"]) == 42
