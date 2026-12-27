# -*- coding: utf-8 -*-
"""Installeur PRODUIT des composants natifs epingles (tools/forge_composants.py, 2026-10-09).

Avant lui, seul le banc de mesure savait poser llama.cpp, Qdrant, Caddy et Ollama : une installation en une commande
reposait sur un banc de test. Ce qui ne doit pas revenir : une archive acceptee avec une somme ou une taille fausse,
une plateforme sans composant epingle, un dispatcher construit de facon non reproductible.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.timeout(60)
PLATEFORMES = ("windows-x64", "linux-x64", "macos-arm64", "macos-x64")


def _c():
    spec = importlib.util.spec_from_file_location("forge_composants_nr", ROOT / "tools" / "forge_composants.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("plat", PLATEFORMES)
def test_chaque_plateforme_a_tous_ses_composants_epingles(plat):
    m = _c()
    for cid in ("llama-server-%s-cpu" % plat, "qdrant-%s" % plat, "caddy-%s" % plat, "ollama-%s" % plat,
                "go-toolchain-%s" % plat):
        c = m.composant(cid)
        assert c["url"].startswith("https://") and len(c["sha256"]) == 64 and c["taille"] > 0, cid


@pytest.mark.parametrize("sysplat,machine,attendu", [("win32", "AMD64", "windows-x64"),
                                                     ("linux", "x86_64", "linux-x64"),
                                                     ("darwin", "arm64", "macos-arm64"),
                                                     ("darwin", "x86_64", "macos-x64")])
def test_plateforme(monkeypatch, sysplat, machine, attendu):
    m = _c()
    monkeypatch.setattr(m.sys, "platform", sysplat)
    monkeypatch.setattr(m.platform, "machine", lambda: machine)
    monkeypatch.setattr(m, "WIN", sysplat == "win32")
    assert m.plateforme() == attendu


def test_une_archive_a_la_somme_fausse_est_refusee_et_effacee(tmp_path):
    m = _c()
    src = tmp_path / "src" / "arch.zip"
    src.parent.mkdir()
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("bin/outil", "x")
    vrai = hashlib.sha256(src.read_bytes()).hexdigest()
    c = {"id": "essai", "url": src.as_uri(), "sha256": "0" * 64, "taille": src.stat().st_size}
    with pytest.raises(ValueError, match="FAUSSE"):
        m.telecharger(c, tmp_path / "dl")
    assert not (tmp_path / "dl" / "arch.zip").exists(), "une archive refusee ne reste pas sur le disque"
    c["sha256"] = vrai
    arch = m.telecharger(c, tmp_path / "dl")
    m.extraire(arch, tmp_path / "x")
    assert (tmp_path / "x" / "bin" / "outil").read_text() == "x"


class _Flux:
    """Reponse HTTP factice : rend `corps`, puis se tait (coupure du serveur), comme sur le runner Windows du 23/12."""

    def __init__(self, corps: bytes, status: int):
        self._b, self.status = corps, status

    def read(self, n=-1):
        n = len(self._b) if n is None or n < 0 else n
        bloc, self._b = self._b[:n], self._b[n:]
        return bloc

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _serveur(monkeypatch, m, contenu: bytes, coupes: list, accepte_range: bool = True) -> list:
    """`coupes` : nombre d'octets rendus a chaque appel (None = jusqu'au bout). Rend la liste des Range demandes."""
    demandes = []

    def urlopen(req, timeout=None):
        assert timeout, "un telechargement sans delai peut rester pendu"
        plage = req.get_header("Range")
        demandes.append(plage)
        debut = int(plage.split("=")[1].rstrip("-")) if plage and accepte_range else 0
        n = coupes[min(len(demandes), len(coupes)) - 1]
        corps = contenu[debut:] if n is None else contenu[debut:debut + n]
        return _Flux(corps, 206 if plage and accepte_range else 200)

    monkeypatch.setattr(m.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    return demandes


def _composant_factice(contenu: bytes) -> dict:
    return {"id": "essai", "url": "https://exemple.invalid/arch.zip", "taille": len(contenu),
            "sha256": hashlib.sha256(contenu).hexdigest()}


def test_un_telechargement_coupe_reprend_ou_il_s_est_arrete(monkeypatch, tmp_path):
    """23/12, Installation complete Windows : 964 Mo recus sur 1 459, ContentTooShortError, installation perdue."""
    m, contenu = _c(), bytes(range(256)) * 40
    demandes = _serveur(monkeypatch, m, contenu, [6000, None])
    arch = m.telecharger(_composant_factice(contenu), tmp_path / "dl")
    assert arch.read_bytes() == contenu
    assert demandes == [None, "bytes=6000-"]


def test_un_serveur_sans_reprise_fait_repartir_de_zero_sans_melange(monkeypatch, tmp_path):
    m, contenu = _c(), bytes(range(256)) * 40
    _serveur(monkeypatch, m, contenu, [6000, None], accepte_range=False)
    assert m.telecharger(_composant_factice(contenu), tmp_path / "dl").read_bytes() == contenu


def test_un_serveur_qui_coupe_toujours_echoue_en_nombre_borne(monkeypatch, tmp_path):
    m, contenu = _c(), bytes(range(256)) * 40
    demandes = _serveur(monkeypatch, m, contenu, [0])
    with pytest.raises(OSError, match="incomplet"):
        m.telecharger(_composant_factice(contenu), tmp_path / "dl")
    assert 2 <= len(demandes) <= 10
    assert not (tmp_path / "dl" / "arch.zip").exists(), "un fichier partiel ne porte jamais le nom de l'archive"


def test_le_dispatcher_se_construit_de_facon_reproductible(monkeypatch, tmp_path):
    m = _c()
    appels = []
    monkeypatch.setattr(m.shutil, "which", lambda n: "/opt/go/bin/go" if n == "go" else None)

    def faux_sh(cmd, timeout=600, cwd=None, env=None):
        appels.append((cmd, cwd, env))
        Path(cmd[cmd.index("-o") + 1]).write_text("binaire")
        return 0, ""
    monkeypatch.setattr(m, "sh", faux_sh)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    (tmp_path / "go_services" / "forge_dispatcher").mkdir(parents=True)
    ok, detail = m.construire_dispatcher(tmp_path / "dl")
    cmd, cwd, env = appels[0]
    assert ok and detail["go"] == "PATH"
    assert cmd[:2] == ["/opt/go/bin/go", "build"] and "-trimpath" in cmd and "-buildvcs=false" in cmd
    assert env["CGO_ENABLED"] == "0" and Path(env["GOCACHE"]).parent == tmp_path / "sandbox"
    assert "GOFLAGS" not in env, "la construction ne reecrit jamais go.mod"
    assert cwd == tmp_path / "go_services" / "forge_dispatcher"
