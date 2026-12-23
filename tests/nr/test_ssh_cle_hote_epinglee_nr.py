"""NR famille « SSH sans verification de cle d'hote » (CodeQL py/paramiko-missing-host-key-validation ; decision
owner 19/12 : epinglage TOFU). Helper : app/forge_core_models.py (ssh_known_hosts_epingle, ssh_configurer_paramiko).

Positif : premier contact epingle, contact suivant verifie contre le fichier ; une cle DIFFERENTE n'est jamais
ecrite (la verification stricte doit echouer) ; cle illisible = ConnectionError (fail-closed).
Cliquet : aucun known_hosts=None (meme en repli conditionnel), aucun AutoAddPolicy/WarningPolicy dans app/ et tools/.
Negatif : le detecteur mord sur les anciennes formes.
"""
from __future__ import annotations

import ast
import asyncio
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RACINES = ("app", "tools")
EXCLUS = {"__pycache__", "legacy_archive", "node_modules", ".venv"}


# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def violations_ssh(arbre) -> list[str]:
    v = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.keyword) and n.arg == "known_hosts":
            if any(isinstance(x, ast.Constant) and x.value is None for x in ast.walk(n.value)):
                v.append("known_hosts=None l.%d" % n.value.lineno)
        if isinstance(n, ast.Attribute) and n.attr in ("AutoAddPolicy", "WarningPolicy"):
            v.append("%s l.%d" % (n.attr, n.lineno))
        if isinstance(n, ast.Name) and n.id in ("AutoAddPolicy", "WarningPolicy"):
            v.append("%s l.%d" % (n.id, n.lineno))
    return v


def _fichiers():
    for r in RACINES:
        for racine, dossiers, noms in os.walk(REPO / r):
            dossiers[:] = [d for d in dossiers if d not in EXCLUS and not d.startswith(".")]
            for nom in noms:
                if nom.endswith(".py"):
                    yield Path(racine) / nom


def test_cliquet_aucune_connexion_ssh_sans_verification():
    tout = []
    for p in _fichiers():
        try:
            arbre = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        tout += ["%s: %s" % (p.relative_to(REPO).as_posix(), x) for x in violations_ssh(arbre)]
    assert tout == [], tout


def test_detecteur_mord_sur_les_anciennes_formes():
    anciens = [
        "async def f(s):\n    await asyncssh.connect(s.h, known_hosts=None)\n",
        "async def f(kh):\n    await asyncssh.connect('h', known_hosts=kh if Path(kh).exists() else None)\n",
        "ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())\n",
        "from paramiko import AutoAddPolicy\nssh.set_missing_host_key_policy(AutoAddPolicy())\n",
    ]
    for src in anciens:
        assert violations_ssh(ast.parse(src)), src
    assert violations_ssh(ast.parse("async def f():\n    await asyncssh.connect('h', known_hosts=kh)\n")) == []


@pytest.fixture
def fcm(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_SSH_KNOWN_HOSTS", str(tmp_path / "kh"))
    from nokido_agent.app import forge_core_models

    return forge_core_models


def test_nom_hote_forme_openssh(fcm):
    assert fcm.ssh_nom_hote("localhost", 22) == "localhost"
    assert fcm.ssh_nom_hote("localhost", None) == "localhost"
    assert fcm.ssh_nom_hote("box", 2222) == "[box]:2222"


def test_une_cle_differente_ne_remplace_jamais_l_epinglee(fcm, tmp_path):
    kh = tmp_path / "kh"
    assert fcm.ssh_epingler_ligne(kh, "h", "ssh-ed25519 AAAA_A") is True
    assert fcm.ssh_epingler_ligne(kh, "h", "ssh-ed25519 AAAA_B") is False
    assert kh.read_text(encoding="utf-8") == "h ssh-ed25519 AAAA_A\n"


def test_asyncssh_epingle_puis_verifie_strictement(fcm, tmp_path, monkeypatch):
    asyncssh = pytest.importorskip("asyncssh")
    cle_a = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    cle_b = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
    appels = []

    async def _cle(host, port):
        appels.append((host, port))
        return cle_a

    monkeypatch.setattr(asyncssh, "get_server_host_key", _cle)
    chemin = asyncio.run(fcm.ssh_known_hosts_epingle("box", 2222))
    assert Path(chemin) == tmp_path / "kh" and appels == [("box", 2222)]
    asyncio.run(fcm.ssh_known_hosts_epingle("box", 2222))
    assert len(appels) == 1, "hote deja epingle : la cle ne doit plus etre relue (sinon TOFU a chaque contact)"
    confiance = asyncssh.read_known_hosts(chemin).match("box", "", 2222)[0]
    publiques = [k.public_data for k in confiance]
    assert cle_a.public_data in publiques and cle_b.public_data not in publiques


def test_asyncssh_cle_illisible_refuse(fcm, monkeypatch):
    asyncssh = pytest.importorskip("asyncssh")

    async def _rien(host, port):
        return None

    monkeypatch.setattr(asyncssh, "get_server_host_key", _rien)
    with pytest.raises(ConnectionError):
        asyncio.run(fcm.ssh_known_hosts_epingle("muet", 22))


def test_paramiko_epingle_au_premier_contact_et_garde_la_cle(fcm, tmp_path):
    paramiko = pytest.importorskip("paramiko")
    cle_a = paramiko.RSAKey.generate(1024)
    cle_b = paramiko.RSAKey.generate(1024)
    c1 = paramiko.SSHClient()
    fcm.ssh_configurer_paramiko(c1)
    c1._policy.missing_host_key(c1, "[box]:2222", cle_a)
    c2 = paramiko.SSHClient()
    fcm.ssh_configurer_paramiko(c2)
    connue = c2.get_host_keys().lookup("[box]:2222")["ssh-rsa"]
    # paramiko leve BadHostKeyException quand la cle connue != cle presentee : c'est ce test qui le garantit
    assert connue == cle_a and connue != cle_b
    c2._policy.missing_host_key(c2, "[box]:2222", cle_b)
    assert (tmp_path / "kh").read_text(encoding="utf-8").count("[box]:2222") == 1
