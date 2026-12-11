"""NR 30/11 : tempete git du reconciliateur de worktrees.

Mesure (audit Security 4688, 3 h, commande owner cmd-75ee59163f5d) : 41 140 processus crees par des parents python,
dont ~7 500 `git status --porcelain -z --untracked-files=all` + ~7 300 `rev-parse alpha` + ~7 300
`rev-list --count alpha..HEAD`, soit ~123 git/min. Cause : `reconcilier_orphelins_boucle` gardait son intervalle
(30 s) dans une variable PROPRE au processus ; chaque executeur balayait donc tous les worktrees toutes les 30 s
(le verrou fichier n'empechait que la simultaneite). Interrupteur coupe : 123 -> 2 git/min (job_4db1854f4e5e).
Suspect principal de la retention FMfn du pool noyau (projet fuite pool noyau).

Contrat : l'intervalle est PARTAGE entre processus (horodatage fichier sous le verrou), son defaut est >= 300 s
(reglable par NOKIDO_RECONCILIATEUR_INTERVALLE_S), et un balayage ne lance qu'UN `rev-parse alpha`.
"""
from __future__ import annotations

import os
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.forge_worktree as fw  # noqa: E402


def _compter_balayages(monkeypatch):
    appels = []
    monkeypatch.setattr(fw, "balayer_et_reconcilier",
                        lambda root=None: appels.append(1) or {"actif": True, "retenu": False, "lots": []})
    return appels


def test_intervalle_partage_entre_processus(tmp_path, monkeypatch):
    appels = _compter_balayages(monkeypatch)
    monkeypatch.setattr(fw, "_DERNIER_PASSAGE_BOUCLE", 0.0)
    fw.reconcilier_orphelins_boucle(root=tmp_path, intervalle_min_s=300)
    # Un AUTRE executeur : sa memoire de processus est vierge, seul l'horodatage partage peut le retenir.
    monkeypatch.setattr(fw, "_DERNIER_PASSAGE_BOUCLE", 0.0)
    r2 = fw.reconcilier_orphelins_boucle(root=tmp_path, intervalle_min_s=300)
    assert len(appels) == 1, "deux processus ont balaye dans le meme intervalle : cadence non partagee"
    assert r2.get("saute_intervalle") is True


def test_intervalle_partage_echu_rebalaye(tmp_path, monkeypatch):
    appels = _compter_balayages(monkeypatch)
    monkeypatch.setattr(fw, "_DERNIER_PASSAGE_BOUCLE", 0.0)
    fw.reconcilier_orphelins_boucle(root=tmp_path, intervalle_min_s=300)
    stamp = tmp_path / "sandbox" / "reconciliateur_boucle.dernier"
    assert stamp.is_file(), "l'horodatage partage n'est pas ecrit"
    vieux = time.time() - 1000
    os.utime(stamp, (vieux, vieux))
    monkeypatch.setattr(fw, "_DERNIER_PASSAGE_BOUCLE", 0.0)
    fw.reconcilier_orphelins_boucle(root=tmp_path, intervalle_min_s=300)
    assert len(appels) == 2


def test_intervalle_par_defaut_et_reglage(monkeypatch):
    monkeypatch.delenv("NOKIDO_RECONCILIATEUR_INTERVALLE_S", raising=False)
    assert fw._intervalle_boucle_s() >= 300
    monkeypatch.setenv("NOKIDO_RECONCILIATEUR_INTERVALLE_S", "45")
    assert fw._intervalle_boucle_s() == 45
    monkeypatch.setenv("NOKIDO_RECONCILIATEUR_INTERVALLE_S", "illisible")
    assert fw._intervalle_boucle_s() >= 300


def test_un_seul_rev_parse_alpha_par_balayage(tmp_path, monkeypatch):
    root = tmp_path / "Nokido"
    (root / "sandbox").mkdir(parents=True)
    (root / "sandbox" / "reconciliateur_boucle.switch").write_text("on", encoding="utf-8")
    wt_base = tmp_path / "nokido_worktrees"
    for nom in ("agent_aaa", "agent_bbb", "agent_ccc"):
        d = wt_base / "taches" / nom
        d.mkdir(parents=True)
        (d / ".git").write_text("gitdir: ailleurs", encoding="utf-8")

    rev_parse = []

    def faux_git(args, cwd=None, **_kw):
        if list(args[:2]) == ["rev-parse", "alpha"]:
            rev_parse.append(cwd)
            return types.SimpleNamespace(returncode=0, stdout="abc123\n", stderr="")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(fw, "_git", faux_git)
    monkeypatch.setattr(fw, "garde_ressources_au_rouge", lambda *a, **k: False)
    monkeypatch.setattr(fw, "_tache_est_en_vol", lambda *a, **k: (False, None))
    res = fw.balayer_et_reconcilier(root=root, wt_root=wt_base, registre=set(), notifier=lambda *a, **k: "")
    assert res.get("candidats_scannes") == 3
    assert len(rev_parse) == 1, "rev-parse alpha relance par worktree (%d) au lieu d'une fois par balayage" % len(rev_parse)
