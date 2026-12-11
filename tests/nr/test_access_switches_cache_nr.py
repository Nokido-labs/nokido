"""NR 07/12 (interrupteur Moltbook, owner « desactivable » + « aucune faille ») : le cache des interrupteurs ne se
rechargeait que si MAX(version) changeait, or chaque ligne naissait version=1. (1) un DENY pose par un AUTRE processus
n'etait jamais vu ; (2) une expiration n'etait evaluee qu'au chargement : un ALLOW temporaire restait accorde ;
(3) le cache ignorait la base : deux bases de meme version partageaient leurs regles."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_access_switches as S  # noqa: E402


def _base(tmp_path, nom="sw.db"):
    """Base avec une regle sans rapport DEJA presente : MAX(version) vaut 1 avant le geste teste (sur une base vide,
    la 1re insertion fait passer MAX de 0 a 1 et masque le defaut -- rouge rate job_eb2cbe2df83d)."""
    db = str(tmp_path / nom)
    S.init_db(db)
    S.create_switch("AUTRE", "ailleurs/*", "read", True, "owner", db_path=db)
    return db


def test_deny_pose_par_un_autre_processus_est_vu(tmp_path):
    db = _base(tmp_path)
    assert S.check_access("MOLTBOOK", "moltbook:home", "home", 2, db)[0] is None
    vu = S._cache_version
    S.create_switch("*", "moltbook:*", "*", False, "owner", grant_reason="test", db_path=db)
    S._cache_version = vu  # ce processus-ci n'a PAS recu l'invalidation : comme le hub quand l'owner coupe ailleurs
    ok, raison = S.check_access("MOLTBOOK", "moltbook:home", "home", 2, db)
    assert ok is False and raison.startswith("deny_switch:")


def test_allow_temporaire_expire_meme_en_cache(tmp_path):
    db = _base(tmp_path)
    S.create_switch("X", "r/*", "read", True, "owner", expires_in_seconds=1, db_path=db)
    assert S.check_access("X", "r/a", "read", 2, db)[0] is True
    time.sleep(1.3)
    assert S.check_access("X", "r/a", "read", 2, db)[0] is None, "un ALLOW expire ne doit plus accorder"


def test_expirer_reactive_sans_rien_supprimer(tmp_path):
    db = _base(tmp_path)
    sw = S.create_switch("*", "moltbook:*", "*", False, "owner", db_path=db)
    assert S.check_access("A", "moltbook:x", "x", 2, db)[0] is False
    vu = S._cache_version
    assert S.expirer_switch(sw["id"], "owner", db_path=db)["ok"] is True
    S._cache_version = vu  # autre processus
    assert S.check_access("A", "moltbook:x", "x", 2, db)[0] is None
    import sqlite3  # list_switches ne montre que l'actif : la trace se lit en base
    ligne = sqlite3.connect(db).execute("SELECT expires_at, grant_reason FROM access_switches WHERE id = ?",
                                        (sw["id"],)).fetchone()
    assert ligne and ligne[0] and "expire par owner" in ligne[1], "trace gardee (rien n'est supprime en base)"


def test_cache_distinct_par_base(tmp_path):
    a, b = _base(tmp_path, "a.db"), _base(tmp_path, "b.db")
    S.create_switch("*", "moltbook:*", "*", False, "owner", db_path=a)
    assert S.check_access("A", "moltbook:x", "x", 2, a)[0] is False
    assert S.check_access("A", "moltbook:x", "x", 2, b)[0] is None
