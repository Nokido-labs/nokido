"""NR -- depots REFUSES a l'ingestion par decision owner (17/11 : « ecarte bien les keepass »).

`lawless-m/Keepass-access-libs` et `scubajorgen/KeepassDecrypt` (clones sous E:/nokido_veille_netcfg) dechiffrent des
bases KeePass : offensifs, jamais au RAG. Une fiche memoire ne suffit pas (owner 15/11 : regle en dur, pas en fiche) :
le refus vit dans le filtre d'entree de veille et l'ingesteur de depots le consulte AVANT tout telechargement.
Chemin reel : main() de forge_ingest_github_repo, fetch factice qui echoue s'il est appele.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _charger(nom, fichier):
    spec = importlib.util.spec_from_file_location(nom, ROOT / "tools" / fichier)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("slug", ["scubajorgen/KeepassDecrypt", "https://github.com/lawless-m/Keepass-access-libs",
                                  "keepassdecrypt", "Keepass-access-libs.git", "scubajorgen_keepassdecrypt"])
def test_les_keepass_sont_refuses_sous_toutes_les_formes(slug):
    assert _charger("nr_filtre_refus", "forge_veille_intake_filter.py").depot_refuse(slug)


@pytest.mark.parametrize("slug", ["napalm-automation/napalm", "netbox-community/netbox", "keepassxreboot/keepassxc-docs"])
def test_les_autres_depots_passent(slug):
    assert not _charger("nr_filtre_refus2", "forge_veille_intake_filter.py").depot_refuse(slug)


def test_l_ingesteur_refuse_avant_tout_telechargement(monkeypatch, capsys):
    m = _charger("nr_ingest_repo_refus", "forge_ingest_github_repo.py")

    def jamais(*a, **k):
        raise AssertionError("telechargement d'un depot refuse")

    monkeypatch.setattr(m, "fetch", jamais)
    monkeypatch.setattr("sys.argv", ["forge_ingest_github_repo.py", "--url", "https://github.com/scubajorgen/KeepassDecrypt"])
    rc = m.main()
    assert rc not in (0, None)
    assert "REFUS" in capsys.readouterr().out.upper()
