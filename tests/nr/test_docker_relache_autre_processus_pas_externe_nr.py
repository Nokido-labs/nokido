"""NR -- une relache faite par un AUTRE processus n'est pas un « arret externe » (17/12).

Mesure (sandbox/lifecycle_actions.jsonl, 17/12 12:16Z) : le worker des veilles relache Docker
(`release` 12:16:28 « derniere reclamation relachee (wj_07e0263f2d) », puis `verify_stop`), et le keeper
journalise 18 s plus tard `arret_externe` « moteur tombe sans relache du keeper ». Le journal d'audit sert a
nommer l'auteur d'une extinction ; cette ligne accusait un acteur HORS de Nokido d'un arret decide par Nokido.
Cause : `_noter_arret_externe` ne lit que `_relache_keeper`, drapeau du seul processus keeper, alors que
`_release_docker` laisse la trace inter-processus `docker.arret_volontaire`. Contrats :
  1. arret precede d'une trace `docker.arret_volontaire` recente : pas de marque `docker.arret_externe` ;
  2. sans trace (owner, crash) : la marque est posee (contrat du 27/11) ;
  3. une trace PERIMEE (avant la fenetre) ne blanchit pas un arret neuf.
"""
# pylint: disable=protected-access,wrong-import-position,import-error  # NR de l'interne du keeper, chemin amorce
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_docker_keeper as K  # noqa: E402


def _isoler(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "WANT_FLAG", tmp_path / "docker.wanted")
    monkeypatch.setattr(K, "_audit", lambda *a, **k: None)
    monkeypatch.setattr(K, "_etait_up", True)
    monkeypatch.setattr(K, "_relache_keeper", False)


def test_relache_autre_processus_pas_arret_externe(monkeypatch, tmp_path):
    """Trace d'arret volontaire recente (worker, consommateur) : aucune marque d'arret externe."""
    _isoler(monkeypatch, tmp_path)
    K._marquer_arret_volontaire("release_docker")
    K._noter_arret_externe()
    assert not K._arret_externe_path().exists()


def test_arret_sans_trace_reste_externe(monkeypatch, tmp_path):
    """Sans trace (owner quitte Docker, crash) : la marque est posee."""
    _isoler(monkeypatch, tmp_path)
    K._noter_arret_externe()
    assert K._arret_externe_path().exists()


def test_trace_perimee_ne_blanchit_pas(monkeypatch, tmp_path):
    """Une relache ancienne ne couvre pas un arret survenu bien apres."""
    _isoler(monkeypatch, tmp_path)
    K._marquer_arret_volontaire("vieux")
    vieux = time.time() - 10 * K._FENETRE_ARRET_VOLONTAIRE_S
    os.utime(K._arret_volontaire_path(), (vieux, vieux))
    K._noter_arret_externe()
    assert K._arret_externe_path().exists()
