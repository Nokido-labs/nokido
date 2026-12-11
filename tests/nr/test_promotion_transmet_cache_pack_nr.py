"""NR 11/11 -- la PROMOTION transmet le pack precedent a la construction du pack (reprise des vecteurs).

Recidive : le 1/11 (owner), « la voie de la promotion ne transmettait pas --cache-pack -> 44 797 fragments
revectorises ». Le correctif d'alors a enfile l'argument DANS forge_release_assets, mais
`forge_dist_publish.build_assets` -- l'appel que fait reellement la promotion -- ne le passait toujours pas.
Mesure du 11/11 (promotion 0.21.0, job_cc04d5a63827) : « 45090 fragments (0 repris du cache) », 90 minutes
d'embedder pour un arbre dont l'essentiel n'avait pas change.

Contrats, par le chemin reel (`build_assets`, commande capturee) :
1. un pack natif d'une AUTRE version present dans le dossier des releases est transmis par --cache-pack ;
2. le plus RECENT est choisi ; jamais celui de la version en cours de construction ;
3. aucun pack precedent : pas de drapeau, et c'est DIT (jamais un silence) ;
4. --skip-rag-pack : pas de drapeau (rien a vectoriser).
"""
from __future__ import annotations

import os

import pytest

from nokido_agent.tools import forge_dist_publish as fdp


@pytest.fixture
def commandes(monkeypatch):
    vues = []
    monkeypatch.setattr(fdp, "run", lambda cmd, *a, **k: vues.append(list(cmd)))
    return vues


def _pack(lot, dossier, version, age_s):
    d = lot / dossier
    d.mkdir(parents=True, exist_ok=True)
    f = d / ("nokido_knowledge_pack_v%s.npz" % version)
    f.write_bytes(b"x")
    t = 1_700_000_000 - age_s
    os.utime(f, (t, t))
    return f


def _drapeau(cmd):
    return cmd[cmd.index("--cache-pack") + 1] if "--cache-pack" in cmd else None


def test_le_pack_precedent_le_plus_recent_est_transmis(tmp_path, commandes):
    _pack(tmp_path, "v0.20.9-pack", "0.20.9", age_s=5000)
    recent = _pack(tmp_path, "v0.21.0", "0.21.0", age_s=100)
    _pack(tmp_path, "v0.22.0", "0.22.0", age_s=0)          # la version en cours : jamais son propre cache
    fdp.build_assets("0.22.0", "abc123", tmp_path / "v0.22.0", depot=tmp_path)
    assert len(commandes) == 1
    assert _drapeau(commandes[0]) == str(recent)


def test_aucun_pack_precedent_pas_de_drapeau_et_c_est_dit(tmp_path, commandes, capsys):
    (tmp_path / "v0.22.0").mkdir()
    fdp.build_assets("0.22.0", "abc123", tmp_path / "v0.22.0", depot=tmp_path)
    assert _drapeau(commandes[0]) is None
    assert "aucun pack precedent" in capsys.readouterr().out


def test_skip_pack_pas_de_drapeau(tmp_path, commandes):
    _pack(tmp_path, "v0.21.0", "0.21.0", age_s=100)
    fdp.build_assets("0.22.0", "abc123", tmp_path / "v0.22.0", skip_pack=True, depot=tmp_path)
    assert "--skip-pack" in commandes[0] and _drapeau(commandes[0]) is None
