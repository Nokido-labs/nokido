# -*- coding: utf-8 -*-
"""NR -- servir_documents_cites ne sert JAMAIS un document prive au contexte d'un executeur.

MESURE 16/11 (job_1f9d830b6ccc, preuve locale) : une consigne citant `config/sujets_prives.txt` recevait
le CONTENU integral de la liste des sujets prives (+2 887 car., dont la description du defi de
recrutement) dans « [CONTEXTE SERVI par Nokido] » -- prompt destine a un modele cloud. La membrane du
ledger ne classait pas ce fichier prive et `_caviarder` ne retirait pas les mots. Un modele de la liste
blanche (cloud aussi) l'aurait recu.

CONTRAT : un document cite n'est pas servi s'il est la liste des sujets prives, un fichier de secrets,
ou si son contenu declenche le detecteur de sujet prive ; le refus est NOMME dans le manifeste ; un
document public cite reste servi.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_task_executor as TE  # noqa: E402

MOT = "motsecretdetest"


def _bac(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "config" / "sujets_prives.txt").write_text("# liste\n%s\n" % MOT, encoding="utf-8")
    (tmp_path / "docs" / "prive.md").write_text("Notes sur %s, a ne pas servir.\n" % MOT, encoding="utf-8")
    (tmp_path / "docs" / "public.md").write_text("Guide public sans rien de sensible.\n", encoding="utf-8")
    (tmp_path / ".env").write_text("CLE=valeur\n", encoding="utf-8")
    monkeypatch.setattr(TE, "_consigne_sujet_prive", lambda t: MOT in (t or "").lower())
    return tmp_path


def _servir(tmp_path, consigne):
    return TE.servir_documents_cites(consigne, workdir=tmp_path, racines_autorisees=[tmp_path],
                                     ledger_db=tmp_path / "ledger.db")


def test_la_liste_des_sujets_prives_n_est_jamais_servie(tmp_path, monkeypatch):
    t = _bac(tmp_path, monkeypatch)
    sortie, manifeste = _servir(t, "Lire config/sujets_prives.txt puis agir.")
    assert MOT not in sortie.lower(), "la liste des sujets prives a ete servie au contexte"
    assert any("sujets_prives.txt" in r for r in manifeste.get("refuses", [])), manifeste


def test_un_document_au_contenu_prive_n_est_pas_servi(tmp_path, monkeypatch):
    t = _bac(tmp_path, monkeypatch)
    sortie, manifeste = _servir(t, "Voir docs/prive.md pour le contexte.")
    assert MOT not in sortie.lower(), "un document au contenu prive a ete servi"
    assert any("prive.md" in r for r in manifeste.get("refuses", [])), manifeste


def test_un_fichier_de_secrets_n_est_pas_servi(tmp_path, monkeypatch):
    t = _bac(tmp_path, monkeypatch)
    sortie, manifeste = _servir(t, "Comparer avec .env et docs/public.md.")
    assert "CLE=valeur" not in sortie, "un fichier de secrets a ete servi"


def test_un_document_public_reste_servi(tmp_path, monkeypatch):
    t = _bac(tmp_path, monkeypatch)
    sortie, _ = _servir(t, "Voir docs/public.md.")
    assert "Guide public" in sortie, "le document public n'est plus servi (regression)"
