"""NR -- le pouls de l'executeur porte sa CAPACITE (owner 17/12 : « via le heartbeat tu ne peux pas obtenir cette
info rapidement ? »). Le battement portait deja `taches_en_cours` ; il ne portait pas le parallelisme injecte
(`LAFORGE_TASK_PARALLEL`, connu seulement de services.toml), donc l'etat de flotte exigeait un job ad hoc.
Le pouls doit dire `parallele` et `creneaux_libres` (jamais negatif)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as te  # noqa: E402


def _pouls(tmp_path, monkeypatch, parallele, delegs):
    hb = tmp_path / "task_executor_essai.heartbeat"
    monkeypatch.setattr(te, "LAFORGE_TASK_PARALLEL", parallele)
    monkeypatch.setattr(te, "_pids_enfants", lambda: [])
    monkeypatch.setitem(te._POULS_ETAT, str(hb), {"boucle": {}, "delegations": dict(delegs)})
    assert te._ecrire_pouls(hb, "ESSAI") is True
    return json.loads(hb.read_text(encoding="utf-8"))


def test_pouls_dit_parallele_et_creneaux_libres(tmp_path, monkeypatch):
    d = _pouls(tmp_path, monkeypatch, 3, {"t1": 1.0})
    assert d["parallele"] == 3
    assert d["creneaux_libres"] == 2
    assert d["taches_en_cours"] == ["t1"]


def test_pouls_au_repos_tous_creneaux_libres(tmp_path, monkeypatch):
    d = _pouls(tmp_path, monkeypatch, 2, {})
    assert d["parallele"] == 2 and d["creneaux_libres"] == 2


def test_creneaux_libres_jamais_negatif(tmp_path, monkeypatch):
    d = _pouls(tmp_path, monkeypatch, 1, {"t1": 1.0, "t2": 2.0})
    assert d["creneaux_libres"] == 0
