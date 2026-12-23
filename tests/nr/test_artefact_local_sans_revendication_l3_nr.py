"""SLSA-ARTEFACTS-001 : un artefact construit localement ne revendique jamais la provenance L3."""
import json

from tools import forge_release_assets as fra


def _manifeste(tmp_path):
    a = tmp_path / "pack.zip"
    a.write_bytes(b"x")
    return json.loads(fra.write_manifest(tmp_path, "1.0.0", "main", [a]).read_text(encoding="utf-8"))


def test_positif_artefact_local_nomme_sa_chaine_sans_l3(tmp_path):
    m = _manifeste(tmp_path)
    assert fra.revendications_l3_illegitimes(m) == []
    assert m["assets"][0]["chaine_de_preuve"] == "LOCAL_SHA256SUMS_SANS_PROVENANCE_SLSA"


def test_negatif_revendication_l3_locale_refusee():
    m = {"assets": [{"name": "a.zip", "chaine_de_preuve": "LOCAL_SHA256SUMS_SANS_PROVENANCE_SLSA",
                     "slsa_level": "L3"}]}
    assert fra.revendications_l3_illegitimes(m) == ["a.zip"]
    assert fra.revendications_l3_illegitimes({"assets": [{"name": "b"}]}) == ["b"]  # chaine non nommee
