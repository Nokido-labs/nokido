"""NR F-48de4f996b (audit Cloudflare CF19C) : /api/acp/sessions recomptait chaque journal ACP
jusqu'a EOF a chaque requete (memoire bornee, cout disque non borne).

Contrat : un second comptage apres ajout ne relit que les octets ajoutes ; un journal tronque ou
remplace est recompte en entier ; le resultat reste exact.
"""
from __future__ import annotations

import builtins

from app.web_hub import acp_views


class _Compteur:
    def __init__(self):
        self.lus = 0

    def ouvrir(self, *a, **k):
        f = builtins.open(*a, **k)
        compteur = self
        lire = f.read

        def read(n=-1):
            bloc = lire(n)
            compteur.lus += len(bloc)
            return bloc

        f.read = read
        return f


def test_comptage_exact_et_incremental(tmp_path, monkeypatch):
    p = tmp_path / "s1.jsonl"
    p.write_bytes(b'{"a":1}\n' * 1000)
    acp_views._CACHE_COMPTE.clear()
    assert acp_views._compter_lignes(p) == 1000

    ajout = b'{"b":2}\n' * 3
    with builtins.open(p, "ab") as f:
        f.write(ajout)
    c = _Compteur()
    monkeypatch.setattr(acp_views, "open", c.ouvrir, raising=False)
    assert acp_views._compter_lignes(p) == 1003
    assert c.lus <= len(ajout), "le second comptage a relu %d octets au lieu des %d ajoutes" % (c.lus, len(ajout))


def test_journal_tronque_recompte(tmp_path):
    p = tmp_path / "s2.jsonl"
    p.write_bytes(b"x\n" * 50)
    acp_views._CACHE_COMPTE.clear()
    assert acp_views._compter_lignes(p) == 50
    p.write_bytes(b"y\n" * 7)
    assert acp_views._compter_lignes(p) == 7


def test_journal_sain_inchange(tmp_path):
    p = tmp_path / "s3.jsonl"
    p.write_bytes(b"")
    acp_views._CACHE_COMPTE.clear()
    assert acp_views._compter_lignes(p) == 0
    assert acp_views._compter_lignes(p) == 0
