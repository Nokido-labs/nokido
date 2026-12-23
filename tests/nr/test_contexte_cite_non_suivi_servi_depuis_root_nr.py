"""NR -- un document cite NON SUIVI par git (brouillon de veille) est servi depuis ROOT au delegue (17/12).

Mesure logs/task_executor_antigravity.log 17/12 13:55 (job_8a1f5df7) : « 0 document(s) servi(s), 1 refuse(s)
[...worktree...\\docs\\veilles\\brouillons\\brouillon_wj_07e0263f2d_... (introuvable : ni sous <worktree> ...)] ».
Le pre-controle d'assignation (racines [ROOT]) l'avait VALIDE ; au lancement, `_absolutiser_chemins` rattache le chemin
cite au WORKTREE avant `servir_documents_cites`, ou un fichier non suivi n'existe pas -> refuse, alors que ROOT est
dans les racines autorisees. Effet : 3 delegations voie 2 sans leur brouillon, candidat refuse par le jury (aucune
preuve E<n> citee). Contrats :
  1. chemin absolu sous le worktree, absent du worktree, present sous ROOT au meme chemin relatif : SERVI (ROOT) ;
  2. absent des deux : refuse « introuvable » (contrat du 30/11) ;
  3. present dans le worktree : la version du worktree gagne.
"""
# pylint: disable=protected-access,wrong-import-position,import-error  # NR de l'interne de l'executeur
import sys
from pathlib import Path

ROOT_DEPOT = Path(__file__).resolve().parents[2]
for _p in (ROOT_DEPOT / "tools", ROOT_DEPOT / "app", ROOT_DEPOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as fte  # noqa: E402

_REL = Path("docs") / "veilles" / "brouillons" / "brouillon_wj_test.md"


def _monter(monkeypatch, tmp_path, dans_root=True, dans_wt=False):
    root = tmp_path / "root"
    wt = tmp_path / "wt"
    for base, present in ((root, dans_root), (wt, dans_wt)):
        (base / _REL).parent.mkdir(parents=True, exist_ok=True)
        if present:
            (base / _REL).write_text("brouillon %s E1 E2" % base.name, encoding="utf-8")
    monkeypatch.setattr(fte, "ROOT", root)
    consigne = "Lire `%s` puis rediger." % (wt / _REL)
    return root, wt, consigne


def test_non_suivi_servi_depuis_root(monkeypatch, tmp_path):
    """Absent du worktree, present sous ROOT : servi depuis ROOT."""
    root, wt, consigne = _monter(monkeypatch, tmp_path)
    valides, refuses, _ = fte.controler_documents_cites(consigne, wt, [root, wt], "AGY")
    assert [Path(v).resolve() for v in valides] == [(root / _REL).resolve()]
    assert refuses == []


def test_absent_partout_reste_refuse(monkeypatch, tmp_path):
    """Absent des deux : refuse, motif introuvable."""
    root, wt, consigne = _monter(monkeypatch, tmp_path, dans_root=False)
    valides, refuses, _ = fte.controler_documents_cites(consigne, wt, [root, wt], "AGY")
    assert valides == []
    assert refuses and "introuvable" in refuses[0]


def test_worktree_gagne(monkeypatch, tmp_path):
    """Present dans le worktree : sa version est servie."""
    root, wt, consigne = _monter(monkeypatch, tmp_path, dans_wt=True)
    valides, _refuses, _ = fte.controler_documents_cites(consigne, wt, [root, wt], "AGY")
    assert [Path(v).resolve() for v in valides] == [(wt / _REL).resolve()]
