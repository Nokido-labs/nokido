"""NR — SPEC constitution rev3, EXG-C11 : le mode dev se prouve par une attestation SIGNEE (Ed25519), verifiable sans
secret ; toute falsification, expiration ou incertitude rend « non arme ». Le gate en panne admet l'ecriture de
l'owner seulement sous attestation valide."""
import io
import json
import sys
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import forge_dev_mode as dm  # noqa: E402
import forge_tool_gate as gate  # noqa: E402

pytest.importorskip("cryptography")


@pytest.fixture
def cles(tmp_path):
    priv, pub = tmp_path / "priv.pem", tmp_path / "pub.pem"
    dm.init_cle(priv, pub, proteger=lambda p: (True, ""))
    return {"priv": priv, "pub": pub, "att": tmp_path / "att.json", "dir": tmp_path}


def _emettre(c, iat, exp):
    ok, motif = dm.emettre_attestation(iat, exp, cle_privee=c["priv"], sortie=c["att"])
    assert ok, motif


def _verifier(c, maintenant=None, pub=None):
    return dm.verifier_attestation(maintenant, attestation=c["att"], cle_publique=pub or c["pub"])


def test_attestation_valide_arme(cles):
    t = int(time.time())
    _emettre(cles, t, t + dm.TTL_S)
    arme, reste, motif = _verifier(cles)
    assert arme and 0 < reste <= dm.TTL_S, motif


def test_attestation_expiree_non_armee(cles):
    t = int(time.time())
    _emettre(cles, t - dm.TTL_S - 10, t - 10)
    assert _verifier(cles)[0] is False


def test_attestation_datee_du_futur_non_armee(cles):
    t = int(time.time())
    _emettre(cles, t + 3600, t + 3600 + 60)
    assert _verifier(cles)[0] is False


def test_echeance_prolongee_a_la_main_casse_la_signature(cles):
    t = int(time.time())
    _emettre(cles, t - 1000, t - 10)
    d = json.loads(cles["att"].read_text(encoding="utf-8"))
    d["exp"] = t + 600
    cles["att"].write_text(json.dumps(d), encoding="utf-8")
    arme, _r, motif = _verifier(cles)
    assert arme is False and "signature" in motif


def test_attestation_signee_par_une_autre_cle_non_armee(cles, tmp_path):
    autre_priv, autre_pub = tmp_path / "autre_priv.pem", tmp_path / "autre_pub.pem"
    dm.init_cle(autre_priv, autre_pub, proteger=lambda p: (True, ""))
    t = int(time.time())
    ok, _ = dm.emettre_attestation(t, t + 60, cle_privee=autre_priv, sortie=cles["att"])
    assert ok and _verifier(cles)[0] is False


def test_duree_superieure_au_ttl_non_armee(cles):
    t = int(time.time())
    _emettre(cles, t, t + dm.TTL_S + 3600)
    assert _verifier(cles)[0] is False


def test_cle_publique_ou_attestation_absente_non_armee(cles):
    t = int(time.time())
    _emettre(cles, t, t + 60)
    assert _verifier(cles, pub=cles["dir"] / "absente.pem")[0] is False
    cles["att"].unlink()
    assert _verifier(cles)[0] is False


def test_attestation_illisible_non_armee(cles):
    cles["att"].write_text("{pas du json", encoding="utf-8")
    assert _verifier(cles)[0] is False


def test_init_cle_refuse_d_ecraser_et_ne_garde_rien_sans_protection(cles, tmp_path):
    with pytest.raises(SystemExit):
        dm.init_cle(cles["priv"], cles["pub"], proteger=lambda p: (True, ""))
    priv2 = tmp_path / "priv2.pem"
    with pytest.raises(SystemExit):
        dm.init_cle(priv2, tmp_path / "pub2.pem", proteger=lambda p: (False, "icacls rc=5"))
    assert not priv2.exists()


def test_cle_privee_absente_n_emet_rien(tmp_path):
    ok, motif = dm.emettre_attestation(1, 2, cle_privee=tmp_path / "rien.pem", sortie=tmp_path / "a.json")
    assert ok is False and "init-cle" in motif and not (tmp_path / "a.json").exists()


def test_disarm_retire_l_attestation(monkeypatch, tmp_path):
    att, jeton = tmp_path / "att.json", tmp_path / "jeton"
    att.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(dm, "ATTESTATION_FILE", att)
    monkeypatch.setattr(dm, "TOKEN_FILE", jeton)
    dm.disarm()
    assert not att.exists()


def _gate_en_panne(monkeypatch, capsys, outil, atteste):
    def panne(*a, **k):
        raise RuntimeError("import casse")
    monkeypatch.setattr(gate, "decide", panne)
    monkeypatch.setattr(gate, "mode_dev_atteste", lambda: atteste)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cli": "claude", "tool_name": outil,
                                                              "tool_input": {}})))
    gate.main()
    return json.loads(capsys.readouterr().out.strip().splitlines()[-1])["hookSpecificOutput"]


def test_gate_en_panne_admet_l_owner_sous_attestation_valide(monkeypatch, capsys):
    out = _gate_en_panne(monkeypatch, capsys, "Write", (True, 1200, "attestation valide"))
    assert "permissionDecision" not in out
    # 20/12 : depuis le filtre des sorties muettes (19/12), l'admission sous mode dev ne disait plus rien --
    # le motif existait mais n'etait jamais emis : une PANNE du garde de securite devenait invisible.
    assert "mode dev atteste" in out.get("additionalContext", "")


def test_gate_en_panne_lecture_admise_dit_la_panne(monkeypatch, capsys):
    out = _gate_en_panne(monkeypatch, capsys, "Read", (False, 0, "non arme"))
    assert "permissionDecision" not in out
    assert "garde indisponible" in out.get("additionalContext", "")


def test_gate_en_panne_refuse_sans_attestation(monkeypatch, capsys):
    out = _gate_en_panne(monkeypatch, capsys, "Bash", (False, 0, "aucune attestation (non arme)"))
    assert out["permissionDecision"] == "deny"


def test_verificateur_casse_vaut_non_arme(monkeypatch):
    monkeypatch.setattr(dm, "verifier_attestation", lambda *a, **k: 1 / 0)
    assert gate.mode_dev_atteste()[0] is False
