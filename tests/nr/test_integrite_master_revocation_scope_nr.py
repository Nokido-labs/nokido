# -*- coding: utf-8 -*-
"""
tests/nr/test_integrite_master_revocation_scope_nr.py
======================================================
NR hermétique pour les constats 24 et 25 sur app/forge_integrity.py :
- 24 : is_master() et require_master() consultent _raison_revocation(token).
- 25 : require_master() exige le scope 'master' ('*' ou action) pour ring=MASTER,
       sans l'exiger pour ring=SYSTEM admis via sentinel_ok=True.
"""
from __future__ import annotations

import pytest

from forge_integrity import IntegrityManager, IntegrityRing

_SECRET = "nr_test_secret_32chars_long_enough!"


@pytest.mark.nr
@pytest.mark.security
class TestMasterRevocationEtScope:
    """Constats 24 & 25 — révocation et scope master dans is_master / require_master."""

    def test_master_valide_non_revoque_scope_wildcard_admis(self):
        mgr = IntegrityManager(_SECRET)
        tok = mgr.create_master_token("MASTER_TEST")

        assert mgr.is_master(tok) is True
        ok, raison = mgr.require_master(tok, "purge_all")
        assert ok is True
        assert raison == ""

    def test_master_valide_scope_explicite_admis(self):
        mgr = IntegrityManager(_SECRET)
        tok = mgr.create_manifest(
            agent_id="MASTER_SCOPED",
            ring=IntegrityRing.MASTER,
            scopes={"master": ["purge_all"]},
            duration_s=60,
        )

        assert mgr.is_master(tok) is True
        ok, raison = mgr.require_master(tok, "purge_all")
        assert ok is True
        assert raison == ""

    def test_system_sentinel_ok_admis_sans_scope_master(self):
        mgr = IntegrityManager(_SECRET)
        sys_tok = mgr.create_manifest(
            agent_id="SYSTEM_SENTINEL",
            ring=IntegrityRing.SYSTEM,
            scopes={"fs": ["read"]},
            duration_s=60,
        )

        assert mgr.is_master(sys_tok) is False
        ok, raison = mgr.require_master(sys_tok, "purge_all", sentinel_ok=True)
        assert ok is True
        assert raison == ""

    def test_system_sans_sentinel_ok_refuse(self):
        mgr = IntegrityManager(_SECRET)
        sys_tok = mgr.create_manifest(
            agent_id="SYSTEM_SENTINEL",
            ring=IntegrityRing.SYSTEM,
            scopes={"fs": ["read"]},
            duration_s=60,
        )

        ok, raison = mgr.require_master(sys_tok, "purge_all", sentinel_ok=False)
        assert ok is False
        assert "MASTER" in raison

    def test_master_revoque_refuse_par_is_master_et_require_master(self):
        mgr = IntegrityManager(_SECRET)
        tok = mgr.create_master_token("MASTER_REVOKE")
        mgr.revoke("MASTER_REVOKE")

        assert mgr.is_master(tok) is False
        ok, raison = mgr.require_master(tok, "purge_all")
        assert ok is False
        assert "révoqué" in raison.lower()

    def test_master_sans_scope_master_refuse(self):
        mgr = IntegrityManager(_SECRET)
        tok = mgr.create_manifest(
            agent_id="MASTER_NO_SCOPE",
            ring=IntegrityRing.MASTER,
            scopes={"fs": ["*"]},
            duration_s=60,
        )

        ok, raison = mgr.require_master(tok, "purge_all")
        assert ok is False
        assert "master:purge_all" in raison

    def test_master_scope_autre_action_refuse(self):
        mgr = IntegrityManager(_SECRET)
        tok = mgr.create_manifest(
            agent_id="MASTER_OTHER_SCOPE",
            ring=IntegrityRing.MASTER,
            scopes={"master": ["rollback"]},
            duration_s=60,
        )

        ok, raison = mgr.require_master(tok, "purge_all")
        assert ok is False
        assert "master:purge_all" in raison
