# -*- coding: utf-8 -*-
"""NR -- previol_delegation : liste BLANCHE des executeurs avant delegation (reapplique f3875d5a6).

- quota jusqu_a FUTUR -> INDISPONIBLE (motif + echeance) ; jusqu_a PASSE -> DISPONIBLE ;
- binaire introuvable sous ce compte -> ILLISIBLE, JAMAIS INDISPONIBLE ;
- registre / repos / census illisible -> ILLISIBLE (UNKNOWN != NO) ;
- executeur en repos -> INDISPONIBLE ; aucun appel reseau.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)
RACINE = Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))


def _m(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("previol_nr", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    registre = tmp_path / "surfaces_indisponibles.json"
    monkeypatch.setattr(m, "_FICHIER_INDISPO", registre)
    monkeypatch.setattr(m, "_SURFACES_INDISPONIBLES", {})
    coupe = tmp_path / "coupe_circuit.json"
    coupe.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_OPENCODE_COUPE_CIRCUIT_FILE", str(coupe))
    binaire = tmp_path / "opencode.CMD"
    binaire.write_text("", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_OPENCODE_BIN", str(binaire))
    return m, registre


def _ecrire_registre(registre, entrees):
    registre.write_text(json.dumps(entrees, ensure_ascii=False), encoding="utf-8")


def test_quota_jusqu_a_futur_indisponible_avec_motif_et_echeance(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)
    echeance = time.time() + 3600
    _ecrire_registre(registre, {"OPENCODE_GLM": {"marque": time.time() - 60,
                                                 "motif": "quota epuise jusqu'a la prochaine lune",
                                                 "jusqu_a": echeance}})
    res = m.previol_delegation(["OPENCODE_GLM"])
    assert set(res) == {"OPENCODE_GLM"}, res
    info = res["OPENCODE_GLM"]
    assert info["etat"] == "INDISPONIBLE", info
    assert "quota epuise jusqu'a la prochaine lune" in info["motif"], info
    attendu = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(echeance))
    assert attendu in info["motif"], info["motif"]


def test_quota_jusqu_a_passe_redevient_disponible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)
    _ecrire_registre(registre, {"OPENCODE_GLM": {"marque": time.time() - 7200,
                                                 "motif": "quota epuise, remise a zero faite",
                                                 "jusqu_a": time.time() - 3600}})
    assert m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]["etat"] == "DISPONIBLE"


def test_binaire_introuvable_sous_ce_compte_illisible_jamais_indisponible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)
    _ecrire_registre(registre, {"OPENCODE_GLM": {"marque": time.time() - 60, "motif": "quota epuise",
                                                 "jusqu_a": time.time() + 3600}})
    monkeypatch.setattr(m, "_bin_opencode", lambda agent=None: None)
    info = m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]
    assert info["etat"] == "ILLISIBLE", info
    assert "binaire non visible" in info["motif"] and "service" in info["motif"], info


def test_binaire_pointe_vers_un_fichier_absent_illisible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)
    monkeypatch.setenv("LAFORGE_OPENCODE_BIN", str(tmp_path / "opencode_absent.CMD"))
    info = m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]
    assert info["etat"] == "ILLISIBLE", info
    assert "binaire non visible" in info["motif"], info


def test_registre_illisible_illisible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)

    def _boom():
        raise OSError("registre en memoire seule")

    monkeypatch.setattr(m, "_lire_indispo", _boom)
    info = m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]
    assert info["etat"] == "ILLISIBLE", info
    assert "registre illisible" in info["motif"], info


def test_census_illisible_jamais_disponible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)

    def _boom(*a, **k):
        raise OSError("illisible")

    monkeypatch.setattr(m, "_opencode_hors_quota", _boom)
    assert m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]["etat"] == "ILLISIBLE"


def test_repos_illisible_jamais_disponible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)

    def _boom(*a, **k):
        raise OSError("illisible")

    monkeypatch.setattr(m, "executeur_en_repos", _boom)
    assert m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]["etat"] == "ILLISIBLE"


def test_executeur_en_repos_indisponible(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)
    m._fichier_coupe_circuit().write_text(
        json.dumps({"OPENCODE_GLM": {"etat": "OPEN", "open_until": time.time() + 600,
                                     "motif": "2 pannes fournisseur"}}), encoding="utf-8")
    info = m.previol_delegation(["OPENCODE_GLM"])["OPENCODE_GLM"]
    assert info["etat"] == "INDISPONIBLE", info
    assert "repos" in info["motif"].lower(), info


def test_agents_par_defaut_instances_opencode_plus_quatre(monkeypatch, tmp_path):
    m, registre = _m(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "_instances_opencode",
                        lambda: {"OPENCODE_FAKE1": {"modele": "x/y"}, "OPENCODE_FAKE2": {"modele": "a/b"}})
    res = m.previol_delegation()
    attendus = {"OPENCODE_FAKE1", "OPENCODE_FAKE2", "ANTIGRAVITY", "CODEX", "MISTRAL", "CLAUDE_HEADLESS"}
    assert attendus <= set(res), set(res)
    assert all(v["etat"] == "DISPONIBLE" and v["motif"] for v in res.values()), res


def test_previol_sans_appel_reseau_ni_census_http():
    src = (RACINE / "tools" / "forge_task_executor.py").read_text(encoding="utf-8")
    interdits = ("urlopen", "requests", "httpx", "socket", "http://", "https://")
    for nom in ("previol_delegation", "_previol_agent"):
        corps = src.split("def %s(" % nom, 1)[1].split("\ndef ", 1)[0].lower()
        for interdit in interdits:
            assert interdit not in corps, (nom, interdit)


def test_cli_previol_imprime_une_ligne_par_agent(monkeypatch, tmp_path, capsys):
    m, registre = _m(monkeypatch, tmp_path)
    monkeypatch.setenv("NOKIDO_EXECUTEUR_FENETRES", "1")
    monkeypatch.setattr(sys, "argv", ["forge_task_executor.py", "--previol"])

    def _jamais(*a, **k):
        raise AssertionError("run_loop ne doit pas tourner avec --previol")

    monkeypatch.setattr(m, "run_loop", _jamais)
    m.main()
    lignes = [l for l in capsys.readouterr().out.splitlines() if l.strip()]
    attendu = len({k.upper() for k in m._instances_opencode()}
                  | {"ANTIGRAVITY", "CODEX", "MISTRAL", "CLAUDE_HEADLESS"})
    assert len(lignes) == attendu, lignes
    for l in lignes:
        assert any(e in l for e in ("DISPONIBLE", "INDISPONIBLE", "ILLISIBLE")), l
