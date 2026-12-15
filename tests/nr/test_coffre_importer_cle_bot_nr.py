"""NR `forge_coffre_reserve_provision --importer NOM --pem FICHIER` (owner 12/12).

La cle privee de nokido-agent[bot] etait DECLAREE importee (lot 3) sans qu'aucun outil sache l'ecrire : le hub (SYSTEM)
la lisait ABSENTE (ordre-f9aa9acbd8c3). Contrat : nom dans IMPORTEES seulement ; PEM de cle PRIVEE RSA >= 2048 verifie ;
valeur jamais affichee ; plan par defaut ; --appliquer ecrit sous SYSTEM ; un nom deja present n'est remplace qu'avec
--remplacer ; hors SYSTEM, refus sans ecriture. Hermetique : coffre factice.
"""
import importlib.util
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

ROOT = Path(__file__).resolve().parents[2]
NOM = "NOKIDO_AGENT_APP_PRIVATE_KEY"


def _outil():
    spec = importlib.util.spec_from_file_location("nr_provision_import", ROOT / "tools/forge_coffre_reserve_provision.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pem(tmp_path, cle=None, nom="app.pem"):
    cle = cle or rsa.generate_private_key(public_exponent=65537, key_size=2048)
    p = tmp_path / nom
    p.write_bytes(cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                    serialization.NoEncryption()))
    return p


@pytest.fixture
def env(tmp_path, monkeypatch):
    m = _outil()
    mv = m.mv
    coffre = {}
    monkeypatch.setattr(mv, "_sid_courant", lambda: mv.RESERVE_COMPTE_SID)
    monkeypatch.setattr(mv, "RESERVE_PATH", tmp_path / "reserve" / "coffre_reserve.dat")
    (tmp_path / "reserve").mkdir()
    monkeypatch.setattr(mv, "reserve_list", lambda: (sorted(coffre), mv.RESERVE_TROUVE))
    monkeypatch.setattr(mv, "reserve_set", lambda k, v: coffre.__setitem__(k, v) or True)
    return m, mv, coffre


def test_plan_par_defaut_n_ecrit_rien(env, tmp_path, capsys):
    m, _mv, coffre = env
    assert m.main(["--importer", NOM, "--pem", str(_pem(tmp_path))]) == 0
    assert coffre == {}
    assert "PLAN" in capsys.readouterr().out


def test_appliquer_ecrit_sans_jamais_afficher_la_valeur(env, tmp_path, capsys):
    m, _mv, coffre = env
    p = _pem(tmp_path)
    assert m.main(["--importer", NOM, "--pem", str(p), "--appliquer"]) == 0
    assert coffre[NOM] == p.read_text(encoding="ascii")
    sortie = capsys.readouterr().out
    assert "PRIVATE KEY" not in sortie and coffre[NOM].splitlines()[1] not in sortie
    assert "ECRITE" in sortie


def test_nom_hors_importees_refuse(env, tmp_path):
    m, _mv, coffre = env
    assert m.main(["--importer", "GROQ_API_KEY", "--pem", str(_pem(tmp_path)), "--appliquer"]) == 2
    assert coffre == {}


@pytest.mark.parametrize("contenu", [b"pas une cle", b"-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n"])
def test_pem_invalide_refuse(env, tmp_path, contenu):
    m, _mv, coffre = env
    p = tmp_path / "x.pem"
    p.write_bytes(contenu)
    assert m.main(["--importer", NOM, "--pem", str(p), "--appliquer"]) == 2
    assert coffre == {}


def test_cle_non_rsa_ou_trop_courte_refusee(env, tmp_path):
    m, _mv, coffre = env
    p = tmp_path / "ec.pem"
    p.write_bytes(ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    assert m.main(["--importer", NOM, "--pem", str(p), "--appliquer"]) == 2
    courte = _pem(tmp_path, rsa.generate_private_key(public_exponent=65537, key_size=1024), "court.pem")
    assert m.main(["--importer", NOM, "--pem", str(courte), "--appliquer"]) == 2
    assert coffre == {}


def test_deja_present_exige_remplacer(env, tmp_path):
    m, _mv, coffre = env
    coffre[NOM] = "ancienne"
    p = _pem(tmp_path)
    assert m.main(["--importer", NOM, "--pem", str(p), "--appliquer"]) == 2
    assert coffre[NOM] == "ancienne"
    assert m.main(["--importer", NOM, "--pem", str(p), "--appliquer", "--remplacer"]) == 0
    assert coffre[NOM] == p.read_text(encoding="ascii")


def test_hors_system_refus_sans_ecriture(env, tmp_path, monkeypatch):
    m, mv, coffre = env
    monkeypatch.setattr(mv, "_sid_courant", lambda: "S-1-5-21-1-2-3-1001")
    assert m.main(["--importer", NOM, "--pem", str(_pem(tmp_path)), "--appliquer"]) == 2
    assert coffre == {}


def test_pem_absent_refuse(env, tmp_path):
    m, _mv, coffre = env
    assert m.main(["--importer", NOM, "--pem", str(tmp_path / "absent.pem"), "--appliquer"]) == 2
    assert coffre == {}
