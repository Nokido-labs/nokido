"""NR : politique TOFU Paramiko (ssh_configurer_paramiko) sur les 3 sites SSH."""
from __future__ import annotations

from pathlib import Path

import paramiko
import pytest


def test_tofu_premiere_vue_puis_verification(monkeypatch, tmp_path):
    """Premiere connexion -> cle enregistree ; meme cle -> acceptee ; cle changee -> refusee."""
    kh = tmp_path / "known_hosts"
    monkeypatch.setenv("LAFORGE_SSH_KNOWN_HOSTS", str(kh))

    from nokido_agent.app.forge_core_models import (
        ssh_configurer_paramiko,
        ssh_epingler_ligne,
    )

    key1 = paramiko.RSAKey.generate(1024)
    key2 = paramiko.RSAKey.generate(1024)

    # 1. Premiere vue : la politique TOFU enregistre la cle
    c1 = paramiko.SSHClient()
    ssh_configurer_paramiko(c1)
    policy = c1._policy
    assert not isinstance(policy, paramiko.AutoAddPolicy)
    assert not isinstance(policy, paramiko.WarningPolicy)

    policy.missing_host_key(c1, "switch-test.local", key1)
    assert kh.exists()
    contenu = kh.read_text(encoding="utf-8")
    assert "switch-test.local" in contenu
    assert key1.get_base64() in contenu

    # 2. Connexion suivante avec la meme cle : acceptee
    c2 = paramiko.SSHClient()
    ssh_configurer_paramiko(c2)
    assert c2.get_host_keys().check("switch-test.local", key1) is True

    # 3. Connexion avec une cle differente (MITM) : refusee
    assert c2.get_host_keys().check("switch-test.local", key2) is False
    assert (
        ssh_epingler_ligne(
            kh, "switch-test.local", f"{key2.get_name()} {key2.get_base64()}"
        )
        is False
    )


@pytest.mark.parametrize(
    "rel_path",
    [
        "app/forge_web_service.py",
        "app/legacy/boitaswitch.py",
        "app/forge_network.py",
    ],
)
def test_sites_ssh_utilisent_ssh_configurer_paramiko(rel_path):
    """Aucun des 3 sites SSH ne doit utiliser AutoAddPolicy ou WarningPolicy."""
    racine = Path(__file__).resolve().parents[2]
    src = (racine / rel_path).read_text(encoding="utf-8")
    assert "ssh_configurer_paramiko(" in src
    assert "AutoAddPolicy(" not in src
    assert "WarningPolicy(" not in src
