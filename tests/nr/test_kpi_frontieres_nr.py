"""NR -- frontieres de l'instrument KPI (P1-P6, P8, audit_frontieres_seuils_kpi_20261121.md)."""
import json
import os
import sys

import pytest

_TOOLS = os.path.join(os.path.dirname(__file__), "..", "..", "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import forge_kpi_methode as K  # noqa: E402

Z = "echecs=0 erreurs=0 timeouts=0 blocs_sans_preuve=0 declares_absents=0"
G = "Tous les gates bloquants passent"


def _j(preuve_suffixe=Z, gates=G, etat="SUITE_COMPLETE", prefixe="debut"):
    return f"{prefixe}\n[preuve] sha=abc1234 etat={etat} {preuve_suffixe}\n{gates}\n"


def test_p1_gates_interrogative_ou_negative_jamais_vert():
    assert K.verdict_journal(_j(gates=G + "-ils ?")) == "ROUGE"
    assert K.verdict_journal(_j(gates=G + " : NON")) == "ROUGE"


def test_p1_gates_absente_apres_preuve_saine_rend_illisible():
    assert K.verdict_journal(_j(gates="")) == "ILLISIBLE"


def test_p2_illisible_avant_vert_ne_compte_pas_premier_passage():
    r = K.lots_premier_passage(["ILLISIBLE", "VERT"])
    assert (r["lots_clos"], r["verts_premier_passage"], r["illisibles"]) == (1, 0, 1)
    r2 = K.lots_premier_passage(["ROUGE", "VERT"])
    assert (r2["lots_clos"], r2["verts_premier_passage"], r2["illisibles"]) == (1, 0, 0)


def test_p3_compteurs_parses_en_entier_et_non_numerique_illisible():
    assert K.verdict_journal(_j(Z.replace("echecs=0", "echecs=0,"))) == "VERT"
    assert K.verdict_journal(_j(Z.replace("echecs=0", "echecs=00"))) == "VERT"
    assert K.verdict_journal(_j(Z.replace("echecs=0", "echecs=abc"))) == "ILLISIBLE"
    assert K.verdict_journal(_j(Z.replace("echecs=0", "echecs=1"))) == "ROUGE"


def test_p4_etat_connu_autre_rouge_et_inconnu_illisible():
    assert K.verdict_journal(_j(etat="SUITE_INCOMPLETE")) == "ROUGE"
    v, raison = K.verdict_journal_detail(_j(etat="suite_complete"))
    assert v == "ILLISIBLE"
    assert raison and "etat" in raison


def test_p5_plusieurs_lignes_preuve_contradictoires_illisible():
    texte = (
        f"[preuve] sha=abc1234 etat=SUITE_COMPLETE {Z.replace('echecs=0', 'echecs=1')}\n"
        f"[preuve] sha=abc1234 etat=SUITE_COMPLETE {Z}\n"
        f"{G}\n"
    )
    assert K.verdict_journal(texte) == "ILLISIBLE"


def test_p6_ordre_passages_par_horodatage_journal_pas_mtime(tmp_path, monkeypatch):
    p1 = tmp_path / "ci_complete_aaa.txt"
    p2 = tmp_path / "ci_complete_bbb.txt"
    p1.write_text(_j(prefixe="2026-11-20T10:00:00", gates=G), encoding="utf-8")
    p2.write_text(_j(Z.replace("echecs=0", "echecs=1"), prefixe="2026-11-20T09:00:00"), encoding="utf-8")
    # Inverser les mtime : p2 plus recent que p1 sur disque, mais p2 est anterieur dans le journal
    os.utime(p1, (1000, 1000))
    os.utime(p2, (2000, 2000))
    monkeypatch.setattr(K, "_commits", lambda depuis: [])
    sortie = tmp_path / "kpi.json"
    assert K.main(["--journaux", str(tmp_path), "--sortie", str(sortie)]) == 0
    r = json.loads(sortie.read_text(encoding="utf-8"))
    # p2 (ROUGE, 09:00) puis p1 (VERT, 10:00) -> 0/1 au premier passage
    assert [x["journal"] for x in r["detail"]] == ["ci_complete_bbb.txt", "ci_complete_aaa.txt"]
    assert r["ci"]["verts_premier_passage"] == 0


def test_p8_argparse_strict_et_dossier_absent_illisible(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        K.main(["--inconnu", "val"])
    monkeypatch.setattr(K, "_commits", lambda depuis: [])
    absent = tmp_path / "inexistant"
    sortie = tmp_path / "kpi.json"
    assert K.main(["--journaux", str(absent), "--sortie", str(sortie)]) == 0
    r = json.loads(sortie.read_text(encoding="utf-8"))
    assert "illisible" in r["ci"]
