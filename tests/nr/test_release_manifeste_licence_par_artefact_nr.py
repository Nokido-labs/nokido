"""NR OSPS-LE-02.02 : chaque artefact de RELEASE_MANIFEST.json declare sa licence et sa preuve.

Mesure 19/12 (matrice, job_dead02885fd7) : la release v0.23.1 publiait 17 packs de documentation tierce sans
qu'aucun manifeste ne declare leur licence d'origine. Liste BLANCHE : la licence vient de
distribution/packs/knowledge.toml (packs) ou de l'appelant (artefacts du projet) ; tout autre artefact sort
NOASSERTION, jamais une licence supposee.
"""
import json

from tools import forge_release_assets as fra

MAN = {"packs": {"knowledge": {"composants": [
    {"id": "knowledge-pack", "construit": "rag_pack", "licence": "AGPL-3.0-or-later"},
    {"id": "knowledge-docset-scipy", "construit": "rag_pack_source", "famille": "docset:SciPy",
     "licence": "BSD-3-Clause", "preuve": "https://github.com/scipy/scipy/blob/main/LICENSE.txt"},
]}}}


def _ecrire(tmp_path, noms):
    chemins = []
    for n in noms:
        p = tmp_path / n
        p.write_bytes(b"x")
        chemins.append(p)
    return chemins


def test_chaque_artefact_porte_licence_et_preuve(tmp_path):
    v = "9.9.9"
    code, lock, npz, pack = _ecrire(tmp_path, ["nokido-%s-src.tar.gz" % v, "vendor.lock",
                                               fra.BUILDERS["rag_pack"].format(version=v),
                                               fra.nom_pack_source("docset:SciPy", v)])
    licences = fra.licences_des_artefacts(v, MAN, projet=[code, lock])
    m = json.loads(fra.write_manifest(tmp_path, v, "alpha", [code, lock, npz, pack], licences).read_text(encoding="utf-8"))
    par_nom = {a["name"]: a for a in m["assets"]}
    assert par_nom[code.name]["licence"] == "AGPL-3.0-or-later"
    assert par_nom[lock.name]["licence"] == "AGPL-3.0-or-later"
    assert par_nom[npz.name]["licence"] == "AGPL-3.0-or-later"
    assert par_nom[pack.name]["licence"] == "BSD-3-Clause"
    assert par_nom[pack.name]["preuve_licence"].startswith("https://")
    assert all(a.get("licence") for a in m["assets"])


def test_artefact_inconnu_sort_noassertion(tmp_path):
    (inconnu,) = _ecrire(tmp_path, ["autre_chose.bin"])
    m = json.loads(fra.write_manifest(tmp_path, "9.9.9", "alpha", [inconnu],
                                      fra.licences_des_artefacts("9.9.9", MAN)).read_text(encoding="utf-8"))
    assert m["assets"][0]["licence"] == "NOASSERTION"


def test_composant_sans_licence_jamais_suppose(tmp_path):
    man = {"packs": {"knowledge": {"composants": [
        {"id": "x", "construit": "rag_pack_source", "famille": "docset:X", "licence": ""}]}}}
    assert fra.nom_pack_source("docset:X", "1.0.0") not in fra.licences_des_artefacts("1.0.0", man)
