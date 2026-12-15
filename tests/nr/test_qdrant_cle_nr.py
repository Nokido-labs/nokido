"""NR EXG-C17 etape (a) : les clients Qdrant prennent leur cle a UNE source (forge_rag_store.cle_qdrant), la plus
faible qui suffit, et n'envoient rien tant que la cle n'existe pas (deploiement sans coupure)."""
import re
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
import forge_rag_store as RS  # noqa: E402

CLE_TEST = "cle-de-test-nr"  # valeur factice de test, jamais un secret reel


def _coffre(monkeypatch, valeurs=None, erreur=None):
    def get_secret(nom):
        if erreur:
            raise erreur
        return (valeurs or {}).get(nom)
    faux = types.ModuleType("forge_secrets")
    faux.get_secret = get_secret
    monkeypatch.setitem(sys.modules, "forge_secrets", faux)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secrets", faux)


def test_aucune_cle_aucun_entete(monkeypatch):
    _coffre(monkeypatch, {})
    assert RS.cle_qdrant() == "" and RS.entetes_qdrant() == {}


def test_lecture_et_ecriture_sont_deux_cles(monkeypatch):
    _coffre(monkeypatch, {RS.CLE_QDRANT_LECTURE: CLE_TEST + "-lecture", RS.CLE_QDRANT_ECRITURE: CLE_TEST})
    assert RS.entetes_qdrant() == {"api-key": CLE_TEST + "-lecture"}
    assert RS.entetes_qdrant(ecriture=True) == {"api-key": CLE_TEST}


def test_lecture_seule_ne_retombe_jamais_sur_la_cle_d_ecriture(monkeypatch):
    _coffre(monkeypatch, {RS.CLE_QDRANT_ECRITURE: CLE_TEST})
    assert RS.cle_qdrant() == "", "un client de recherche ne recoit jamais la cle d'ecriture"


def test_coffre_illisible_dit_et_n_invente_rien(monkeypatch, caplog):
    _coffre(monkeypatch, erreur=PermissionError("refus"))
    with caplog.at_level("WARNING"):
        assert RS.cle_qdrant() == ""
    assert "ILLISIBLE" in caplog.text and CLE_TEST not in caplog.text


# Chaque client du serveur local nomme sa cle ; https=False (sans lui, api_key bascule qdrant-client en HTTPS).
CLIENTS = {
    "app/forge_rag_store.py": "cle_qdrant(ecriture=True)",
    "tools/forge_qdrant_sidecar.py": "_cle_qdrant(ecriture=True)",
    "tools/forge_qdrant_fill.py": "_cle_qdrant(ecriture=True)",
    "tools/forge_qdrant_sync_daemon.py": "_cle_qdrant(ecriture=True)",
    "tools/forge_qdrant_parity.py": "_cle_qdrant()",
}


@pytest.mark.parametrize("rel, appel", sorted(CLIENTS.items()))
def test_chaque_qdrantclient_local_porte_sa_cle(rel, appel):
    src = (RACINE / rel).read_text(encoding="utf-8")
    locaux = [m.group(0) for m in re.finditer(r"QdrantClient\((?:[^()]|\([^()]*\))*\)", src)
              if "host=" in m.group(0)]
    assert locaux, f"{rel} : aucun QdrantClient(host=...) trouve"
    for appel_client in locaux:
        assert "api_key=" in appel_client and "https=False" in appel_client, f"{rel} : {appel_client}"
    assert appel in src


def test_requete_qdrant_seulement_pour_qdrant(monkeypatch):
    _coffre(monkeypatch, {RS.CLE_QDRANT_LECTURE: CLE_TEST})
    assert RS.requete_qdrant("http://127.0.0.1:8099/health") == "http://127.0.0.1:8099/health"
    req = RS.requete_qdrant("http://127.0.0.1:6333/readyz")
    assert req.get_header("Api-key") == CLE_TEST


@pytest.mark.parametrize("rel", ["tools/forge_stack_presence_audit.py", "tools/forge_epistemic_daemon.py",
                                 "app/forge_organ_afferent.py"])
def test_sondes_qdrant_portent_la_cle_de_lecture(rel):
    # sans cle, une sonde lirait le 401 de Qdrant comme une mort : UNKNOWN pris pour NO
    assert "urlopen(requete_qdrant(url)" in (RACINE / rel).read_text(encoding="utf-8")


def _serveur(monkeypatch):
    sys.path.insert(0, str(RACINE / "tools"))
    import forge_qdrant_server as QS
    return QS


def test_serveur_ne_transmet_que_les_cles_existantes(monkeypatch):
    QS = _serveur(monkeypatch)
    _coffre(monkeypatch, {})
    assert QS.env_cles() == {}
    _coffre(monkeypatch, {RS.CLE_QDRANT_ECRITURE: CLE_TEST, RS.CLE_QDRANT_LECTURE: CLE_TEST + "-l"})
    assert QS.env_cles() == {"QDRANT__SERVICE__API_KEY": CLE_TEST,
                             "QDRANT__SERVICE__READ_ONLY_API_KEY": CLE_TEST + "-l"}


def test_generer_cles_n_affiche_jamais_et_n_ecrase_pas(monkeypatch, capsys):
    QS = _serveur(monkeypatch)
    coffre = {}
    _coffre(monkeypatch, coffre)
    sys.modules["forge_secrets"].set_secret = lambda k, v: coffre.__setitem__(k, v) or True
    assert QS.generer_cles() == 0
    poses = dict(coffre)
    assert set(poses) == {RS.CLE_QDRANT_ECRITURE, RS.CLE_QDRANT_LECTURE}
    assert poses[RS.CLE_QDRANT_ECRITURE] != poses[RS.CLE_QDRANT_LECTURE]
    sortie = capsys.readouterr().out
    assert all(v not in sortie for v in poses.values()), "une valeur de cle a ete affichee"
    assert QS.generer_cles() == 0 and coffre == poses, "cle existante ecrasee sans --remplacer"
    assert QS.generer_cles(remplacer=True) == 0 and coffre != poses


@pytest.mark.parametrize("rel", ["app/forge_epistemic_veille.py", "tools/forge_veille_moisson.py",
                                 "tools/forge_qdrant_bench.py"])
def test_clients_http_directs_envoient_l_entete_de_lecture(rel):
    src = (RACINE / rel).read_text(encoding="utf-8")
    assert "entetes_qdrant" in src and "entetes_qdrant(ecriture=True)" not in src
