"""NR 30/11 (owner : « otel et openobserve ne doivent pas avoir de zone d'ombre » ; « étends aux métriques windows ») :
l'attribution RAM voit TOUS les processus (tous comptes) et le DETAIL du noyau par tag de pool.

Mesure du 30/11 : depuis le compte bac a sable, psutil levait AccessDenied sur les processus des autres comptes
(« illisibles »), « descendant de hub 6,1 Go » restait sans detail, et le noyau (13,2 + 5,2 Go) sans tag. Le capteur
de tags du 9/11 vivait dans C:/tmp et avait disparu. NtQuerySystemInformation (classe 5 : processus, classe 22 : tags
de pool) ne demande aucun droit d'administration.
"""

from __future__ import annotations

import os
import struct
import sys

import pytest

from nokido_agent.app import forge_resource_manager as rm


def _entree_processus(suivant: int, pid: int, ppid: int, handles: int, prive: int, ws: int) -> bytearray:
    b = bytearray(256)
    struct.pack_into("<I", b, 0, suivant)
    struct.pack_into("<Q", b, 80, pid)
    struct.pack_into("<Q", b, 88, ppid)
    struct.pack_into("<I", b, 96, handles)
    struct.pack_into("<Q", b, 144, ws)
    struct.pack_into("<Q", b, 200, prive)
    return b


def test_parser_processus_tampon_synthetique():
    e1 = _entree_processus(256, 4, 0, 21000, 10 * 1024 ** 2, 1024 ** 2)
    e2 = _entree_processus(0, 7777, 4, 15854, 3 * 1024 ** 3, 2 * 1024 ** 3)
    procs = rm._parser_processus(bytes(e1 + e2), noms=False)
    assert [p["pid"] for p in procs] == [4, 7777]
    assert procs[1]["ppid"] == 4 and procs[1]["handles"] == 15854
    assert procs[1]["prive_gb"] == pytest.approx(3.0) and procs[1]["ws_gb"] == pytest.approx(2.0)


def test_parser_tags_pool_tampon_synthetique():
    def tag(nom, pa, pf, pu, na, nf, nu):
        return nom.encode("ascii") + struct.pack("<II4xQIIQ", pa, pf, pu, na, nf, nu)
    corps = tag("FMfn", 100, 10, 4 * 1024 ** 3, 0, 0, 0) + tag("File", 0, 0, 0, 50, 5, 1024 ** 3)
    buf = struct.pack("<I4x", 2) + corps
    tags = rm._parser_tags_pool(buf, n=10)
    assert tags[0]["tag"] == "FMfn" and tags[0]["pagine_mo"] == pytest.approx(4096.0)
    assert tags[0]["allocs_vivantes"] == 90
    assert tags[1]["tag"] == "File" and tags[1]["non_pagine_mo"] == pytest.approx(1024.0)


def test_tampon_illisible_ne_devient_jamais_zero():
    assert rm._parser_tags_pool(b"\x00", n=10) is None
    assert rm._parser_processus(b"", noms=False) is None


@pytest.mark.skipif(sys.platform != "win32", reason="NtQuerySystemInformation : Windows seulement")
def test_lecture_reelle_tous_comptes_et_tags():
    procs = rm.processus_systeme()
    assert procs and any(p["pid"] == os.getpid() for p in procs)
    assert any(p["handles"] > 0 for p in procs)
    tags = rm.tags_pool_noyau(force=True)
    assert tags and all(len(t["tag"]) == 4 for t in tags)


def test_attribution_porte_le_detail_noyau_et_descendants(monkeypatch):
    monkeypatch.setattr(rm, "tags_pool_noyau", lambda **k: [{"tag": "FMfn", "pagine_mo": 4096.0}])
    out = rm.attribuer_pression(force=True)
    assert out.get("pool_tags") == [{"tag": "FMfn", "pagine_mo": 4096.0}]
    assert "detail_soi" in out
