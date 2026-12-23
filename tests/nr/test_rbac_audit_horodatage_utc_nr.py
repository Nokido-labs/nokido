"""NR 19/12 : l'audit RBAC est horodate en epoch POSIX VRAI.

`datetime.utcnow().timestamp()` interpretait l'heure UTC naive comme une heure LOCALE : chaque ligne de
`rbac_mapping_audit.ts` etait decalee du fuseau (-3600 s a Paris en hiver). Trouve par la DeprecationWarning
remontee pendant la fermeture de warnings_fixed (OpenSSF).
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from app import forge_rbac_mapping as m

SRC = Path(m.__file__)


def test_audit_creation_horodate_en_epoch_vrai(tmp_path):
    db = tmp_path / "rbac.db"
    avant = time.time()
    m.create_mapping("agent_horodatage_nr", ring_level=4, actor="nr", reason="nr", db_path=db)
    apres = time.time()
    with sqlite3.connect(db) as c:
        (ts,) = c.execute("SELECT ts FROM rbac_mapping_audit WHERE entity_id=?", ("agent_horodatage_nr",)).fetchone()
    assert avant - 2 <= ts <= apres + 2, f"ts decale de {ts - avant:+.0f} s (fuseau local applique a une heure UTC)"


def test_set_at_reste_au_format_historique(tmp_path):
    r = m.create_mapping("agent_format_nr", ring_level=4, actor="nr", db_path=tmp_path / "rbac.db")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["os_account"]["set_at"])


def test_plus_aucun_utcnow_dans_le_module():
    assert "utcnow(" not in SRC.read_text(encoding="utf-8")


def test_famille_aucun_epoch_tire_de_utcnow():
    """Cliquet de FAMILLE : `utcnow().timestamp()` vaut time.time() moins le decalage du fuseau (-3600 s mesure,
    job_f69239b415ae). Sites corriges le 19/12 : forge_rbac_mapping (x2), forge_rbac (octroi)."""
    racine = SRC.parent.parent
    fautifs = [f"{p.relative_to(racine)}:{i}"
               for d in ("app", "tools") for p in (racine / d).rglob("*.py")
               for i, l in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
               if re.search(r"utcnow\(\)\s*\.timestamp\(\)", l)]
    assert not fautifs, fautifs
