# -*- coding: utf-8 -*-
"""NR -- journal_commits sert le journal d'ALPHA LOCAL filtre, pas seulement les commits publies.

Decision owner 18/11 (« pourquoi ChatGPT en ring 2 n'a pas vu tout cela ? ») : le pair ring 2 doit
voir le journal d'ALPHA LOCAL -- le sien (origin/alpha) s'arrete au 11/11 alors que lire_vivant lit
deja le code au SHA d'alpha. Contrat : `branche="alpha"` (DEFAUT) lit `git log alpha` (local),
`branche="publie"` lit `git log origin/alpha` ; chaque ligne portant un sujet prive est RETIREE
(primitive forge_git_egress.sujets_prives, la meme que _refus_sujet_prive) et `retires` est rendu ;
liste illisible ou invalide = refus fail-closed, AUCUNE ligne servie. Pur : depot git factice dans
tmp_path, sujets factices (monkeypatch de sujets_prives) -- rien du depot reel n'est lu ni modifie.
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUJETS = {"chemins": [], "mots": [r"projet\s*zeta"], "caviarder": [], "retirer": [], "erreurs": []}


def _git(d, *args):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(d), *args],
                          capture_output=True, text=True, errors="replace", check=True)


def _poser_sujets(monkeypatch, fake):
    """Pose la primitive sujets_exposition (celle que _sujets importe a chaque appel)."""
    import nokido_agent.app.forge_git_egress as egress
    monkeypatch.setattr(egress, "sujets_exposition", fake)


@pytest.fixture()
def pair(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_journal_alpha",
                                                  ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    # Depot factice : A (ordinaire) est l'ancetre de D (publiee sur origin/alpha) ; sur alpha,
    # deux commits prives P1+P2 au-dessus de A. alpha local = [P2, P1, A], origin/alpha = [D, A].
    _git(tmp_path, "init", "-q", "-b", "alpha")
    _git(tmp_path, "config", "user.email", "nr@test")
    _git(tmp_path, "config", "user.name", "nr")
    (tmp_path / "ordinaire.txt").write_text("a\n", encoding="utf-8")
    _git(tmp_path, "add", "ordinaire.txt")
    _git(tmp_path, "commit", "-q", "-m", "ajout du module ordinaire")
    _git(tmp_path, "checkout", "-q", "-b", "publication")
    (tmp_path / "publie.txt").write_text("p\n", encoding="utf-8")
    _git(tmp_path, "add", "publie.txt")
    _git(tmp_path, "commit", "-q", "-m", "publication de la doc publique")
    sha_publie = _git(tmp_path, "rev-parse", "HEAD").stdout.strip()
    _git(tmp_path, "checkout", "-q", "alpha")
    (tmp_path / "prive1.txt").write_text("x\n", encoding="utf-8")
    _git(tmp_path, "add", "prive1.txt")
    _git(tmp_path, "commit", "-q", "-m", "wip: Projet Zeta vault en cours")
    _git(tmp_path, "commit", "--allow-empty", "-q", "-m", "brouillon Projet Zeta bis")
    _git(tmp_path, "update-ref", "refs/remotes/origin/alpha", sha_publie)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    _poser_sujets(monkeypatch, lambda chemin=None: dict(SUJETS))
    return m


def test_par_defaut_le_journal_est_alpha_local_et_filtre(pair):
    r = pair.lire_journal_commits()
    assert r["ok"] is True
    assert r["branche"] == "alpha (local)"
    assert r["commits_retires"] == 2
    assert r["fichiers_retires"] == 0
    assert len(r["commits"]) == 1 and "ordinaire" in r["commits"][0]["sujet"]
    assert "zeta" not in json.dumps(r, ensure_ascii=False).lower()


def test_branche_publie_lit_origin_alpha(pair):
    r = pair.lire_journal_commits(branche="publie")
    assert r["ok"] is True
    assert r["branche"] == "origin/alpha (publie)"
    assert r["commits_retires"] == 0
    assert r["fichiers_retires"] == 0
    assert len(r["commits"]) == 2 and any("publication" in c["sujet"] for c in r["commits"])
    assert "zeta" not in json.dumps(r, ensure_ascii=False).lower()


def test_distingue_publie_local_provenance_et_filtre_fichiers_prives(pair, monkeypatch):
    tmp_path = pair.ROOT
    sha_ordinaire = _git(tmp_path, "rev-parse", "alpha~2").stdout.strip()
    _git(tmp_path, "notes", "--ref=laforge-agent", "add", "-m", "agent:claude", sha_ordinaire)
    (tmp_path / "public.txt").write_text("ok\n", encoding="utf-8")
    (tmp_path / "secret_zeta.txt").write_text("priv\n", encoding="utf-8")
    _git(tmp_path, "add", "public.txt", "secret_zeta.txt")
    _git(tmp_path, "commit", "-q", "-m", "commit local avec fichier prive")
    _poser_sujets(monkeypatch, lambda chemin=None: {**SUJETS, "chemins": ["secret_*"]})

    r = pair.lire_journal_commits()
    assert r["ok"] is True
    assert len(r["sha_lu"]) == 40
    assert r["commits_retires"] == 2
    assert r["fichiers_retires"] == 1
    par_sujet = {c["sujet"]: c for c in r["commits"]}
    c_local = par_sujet["commit local avec fichier prive"]
    assert c_local["statut"] == "local"
    assert c_local["provenance"] == "ILLISIBLE"
    assert c_local["fichiers"] == ["public.txt"]
    c_pub = par_sujet["ajout du module ordinaire"]
    assert c_pub["statut"] == "publie"
    assert c_pub["provenance"] == "agent:claude"
    assert c_pub["fichiers"] == ["ordinaire.txt"]
    assert "zeta" not in json.dumps(r, ensure_ascii=False).lower()


@pytest.mark.parametrize("sujets", [None, {**SUJETS, "erreurs": ["ligne 1 : entree invalide"]}])
def test_sujets_prives_illisible_refus_fail_closed(pair, monkeypatch, sujets):
    def illisible(chemin=None):
        if sujets is None:
            raise OSError("liste illisible")
        return dict(sujets)

    _poser_sujets(monkeypatch, illisible)
    r = pair.lire_journal_commits()
    assert r["ok"] is False and "fail-closed" in r["motif"]
    assert "commits" not in r
    assert "zeta" not in json.dumps(r, ensure_ascii=False).lower()
