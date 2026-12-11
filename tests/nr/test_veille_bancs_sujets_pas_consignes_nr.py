"""NR : un axe de banc donne un SUJET de recherche, jamais la consigne brute (guillemets, exemples, valeurs)."""
import json
from pathlib import Path

from nokido_agent.app import forge_epistemic_veille as v


def _bancs():
    return json.loads((Path(__file__).resolve().parents[2] / "config" / "bancs_amelioration.json")
                      .read_text(encoding="utf-8"))


def test_redaction_dlp_sujets_sans_consigne_brute():
    b = _bancs()["redaction_dlp"]
    sujets = v.sujets_axes_banc("redaction_dlp", b)
    assert len(sujets) == len(b["axes"])
    consignes = [a["description"] for a in b["axes"]]
    for s in sujets:
        assert s not in consignes
        assert '"' not in s and "'" not in s and "..." not in s
        assert "redaction dlp" in s


def test_tous_les_bancs_aucun_sujet_ne_reprend_une_description():
    for nom, b in _bancs().items():
        if not isinstance(b, dict):
            continue
        for s in v.sujets_axes_banc(nom, b):
            assert '"' not in s
            assert not any(str(a.get("description")) in s for a in b.get("axes") or () if isinstance(a, dict))


def test_collecter_bancs_pistes_sont_des_sujets_pas_des_consignes(monkeypatch):
    """Chemin reel (point d'entree de la soif) : les pistes ecrites pour une lacune de banc ne
    reprennent jamais la description d'un axe. Base 71c10d45a : pistes = descriptions brutes -> rouge."""
    b = _bancs()["redaction_dlp"]
    store = {}
    monkeypatch.setattr(v, "_instrument_banc_amelioration", lambda spec: {"ok": True, "score": 0.5})
    monkeypatch.setattr(v, "ouvrir_lacune", lambda q, cov, critere=None: {"ok": True, "cle": "k"})
    monkeypatch.setattr(v, "lire_lacunes", lambda: {"k": dict(store.get("k") or {})})
    monkeypatch.setattr(v, "_ecrire_lacunes", lambda d: store.update(d))
    out = v.collecter_bancs({"redaction_dlp": b})
    assert out["ouvertes"] == ["redaction_dlp"]
    pistes = store["k"]["pistes"]
    assert pistes, "aucune piste ecrite"
    consignes = {a.get("description") for a in b["axes"] if isinstance(a, dict)}
    assert not consignes.intersection(pistes)
    assert all('"' not in p for p in pistes)


def test_banc_sans_axe_exploitable_n_emet_rien():
    assert v.sujets_axes_banc("x", {"axes": []}) == []
    assert v.sujets_axes_banc("x", {"axes": [{"description": "consigne seule"}, None, {"nom": ""}]}) == []
