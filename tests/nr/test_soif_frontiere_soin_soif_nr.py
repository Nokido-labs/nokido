"""NR 30/11 (owner) : frontiere SOIN vs SOIF de la soif a couches, gravee dans le contrat d'`etat_banc`.

SOIN = integrite de l'instrument (capteur, oracle, dependance, tuyauterie casse, absent ou desaligne du reel).
SOIF = lacune epistemique sur un banc SAIN. Le SOIN preempte et gele la SOIF sur la couche : un thermometre muet
ou casse ne lance jamais ni veille ni hypothese. Avant ce NR, un champ absent rendait OUVERT avec
`emettre_soif=True` (fausse soif sur un capteur muet) et aucun emetteur ne nourrissait `etat_banc` (etat fige).
"""

from __future__ import annotations

import hashlib
import json
import time

import tools.forge_epistemic_daemon as daemon
from nokido_agent.app import forge_soif_instruments_prives as sip

COUCHES_ISA = ["ORDONNANCEMENT", "ALGEBRE", "ESPACE_ISA"]


def _etat_sain(**surcharges) -> dict:
    etat = {
        "cible": "banc_generique", "sens": "min", "couches": list(COUCHES_ISA), "couche": "ORDONNANCEMENT",
        "realise": 100.0, "borne_locale": {"valeur": 100.0, "source": "borne_locale_test"},
        "seuil_ecart": 0.0, "fenetres_inconnues": 0,
        "ports_oisifs": [{"moteur": "m0", "taux": 0.2, "audite": False, "opcodes_freq_zero": ["op_x"]}],
        "oracle": {"source": "lean", "diverge": 0, "illisible": 0},
    }
    etat.update(surcharges)
    return etat


def _classes(res: dict) -> set:
    return {s["classe"] for s in res.get("soins") or []}


# --- evaluer_banc_couches : le SOIN preempte -------------------------------------------------------------------

def test_champ_absent_est_soin_missing_emitter_jamais_soif():
    etat = _etat_sain()
    del etat["realise"]
    res = sip.evaluer_banc_couches(etat)
    assert res["transition"] == sip.TRANSITION_SOIN
    assert res["emettre_soif"] is False and res["soif_bloquee"] is True
    assert res["classe_soin"] == sip.SOIN_MISSING_EMITTER
    assert any(s["champ"] == "realise" for s in res["soins"])


def test_fenetres_ou_ports_illisibles_sont_soin_pas_escalade():
    for surcharge in ({"fenetres_inconnues": None}, {"ports_oisifs": "pas une liste"}):
        res = sip.evaluer_banc_couches(_etat_sain(**surcharge))
        assert res["transition"] == sip.TRANSITION_SOIN, surcharge
        assert res["emettre_soif"] is False
        assert sip.SOIN_MISSING_EMITTER in _classes(res)


def test_etat_non_dict_est_soin():
    res = sip.evaluer_banc_couches(None)
    assert res["transition"] == sip.TRANSITION_SOIN
    assert res["classe_soin"] == sip.SOIN_MISSING_EMITTER


def test_oracle_diverge_est_oracle_drift_grave():
    res = sip.evaluer_banc_couches(_etat_sain(oracle={"source": "lean", "diverge": 10, "illisible": 2}))
    assert res["transition"] == sip.TRANSITION_SOIN
    assert sip.SOIN_ORACLE_DRIFT in _classes(res)
    assert res["gravite"] == "high"


def test_soins_emis_par_l_emetteur_preemptent_un_banc_par_ailleurs_sain():
    etat = _etat_sain(soins=[{"classe": sip.SOIN_STALE_STATE, "champ": "borne_locale", "motif": "mesure perimee"}])
    res = sip.evaluer_banc_couches(etat)
    assert res["transition"] == sip.TRANSITION_SOIN
    assert res["classe_soin"] == sip.SOIN_STALE_STATE
    assert res["gravite"] == "medium"


def test_banc_sain_au_plafond_local_escalade_en_soif():
    res = sip.evaluer_banc_couches(_etat_sain())
    assert res["transition"] == sip.TRANSITION_ESCALADE
    assert res["emettre_soif"] is True and not res.get("soins")


# --- classer_verdict_juge : ILLISIBLE_ENV (SOIN) != INCONNUE (SOIF) --------------------------------------------

def test_classer_verdict_juge():
    assert sip.classer_verdict_juge({"verdict": "INCONNU", "timeout": True}) == "SOIF:INCONNUE"
    assert sip.classer_verdict_juge({"verdict": "ILLISIBLE", "motif": "juge absent : z3"}) == "SOIN:ILLISIBLE_ENV"
    assert sip.classer_verdict_juge({"verdict": "INCONNU", "oom": True}) == "SOIN:ILLISIBLE_ENV"
    assert sip.classer_verdict_juge({"verdict": "TROUVE"}) == "TRANCHE"
    assert sip.classer_verdict_juge({"verdict": "IMPOSSIBLE"}) == "TRANCHE"
    assert sip.classer_verdict_juge(None) == "SOIN:ILLISIBLE_ENV"


# --- emettre_etat_banc_takehome : emetteur VIVANT, jamais un vert a vide ---------------------------------------

def _sources(tmp_path, *, oracle=True, sha_lean=None, borne=True, borne_age_s=0.0, trace=True):
    lean = tmp_path / "VLIW.lean"
    lean.write_text("-- modele formel de test\n", encoding="utf-8")
    sha = hashlib.sha256(lean.read_bytes()).hexdigest()[:12]
    src = {"vliw_lean": str(lean),
           "realise": str(tmp_path / "realise.json"),
           "oracle": str(tmp_path / "oracle.json"),
           "borne": str(tmp_path / "borne.json"),
           "trace": str(tmp_path / "trace.json"),
           "catalogue_opcodes": {"m0": ["op_a", "op_b"]}}
    (tmp_path / "realise.json").write_text(json.dumps({"valeur": 100, "source": "test"}), encoding="utf-8")
    if oracle:
        (tmp_path / "oracle.json").write_text(json.dumps({
            "nb_concorde": 5, "nb_diverge": 0, "nb_illisible": 0, "sha12_vliw_lean": sha_lean or sha}),
            encoding="utf-8")
    if borne:
        (tmp_path / "borne.json").write_text(json.dumps({
            "couche": "ORDONNANCEMENT", "valeur": 100, "source": "borne_test", "fenetres_inconnues": 0,
            "mesure_ts": time.time() - borne_age_s}), encoding="utf-8")
    if trace:
        (tmp_path / "trace.json").write_text(json.dumps([
            {"name": "thread_name", "ph": "M", "pid": 0, "tid": 1, "args": {"name": "m0"}},
            {"name": "op_a", "ph": "X", "pid": 0, "tid": 1, "ts": 0, "dur": 4}]), encoding="utf-8")
    return src


def _tous_presents(*_requis):
    return {"z3": True, "sympy": True, "abc": True}


def test_emetteur_sources_absentes_rend_missing_emitter(tmp_path):
    src = _sources(tmp_path, oracle=False, borne=False, trace=False)
    etat = sip.emettre_etat_banc_takehome(sources=src, sonde_juges=_tous_presents)
    champs = {s["champ"] for s in etat["soins"] if s["classe"] == sip.SOIN_MISSING_EMITTER}
    assert {"oracle", "borne_locale", "ports_oisifs"} <= champs
    res = sip.evaluer_banc_couches(etat)
    assert res["transition"] == sip.TRANSITION_SOIN and res["emettre_soif"] is False


def test_emetteur_oracle_d_un_autre_modele_est_stale(tmp_path):
    etat = sip.emettre_etat_banc_takehome(sources=_sources(tmp_path, sha_lean="000000000000"),
                                          sonde_juges=_tous_presents)
    assert any(s["classe"] == sip.SOIN_STALE_STATE and s["champ"] == "oracle" for s in etat["soins"])


def test_emetteur_borne_trop_vieille_est_stale(tmp_path):
    etat = sip.emettre_etat_banc_takehome(sources=_sources(tmp_path, borne_age_s=30 * 86400.0),
                                          sonde_juges=_tous_presents, ttl_s=7 * 86400.0)
    assert any(s["classe"] == sip.SOIN_STALE_STATE and s["champ"] == "borne_locale" for s in etat["soins"])


def test_emetteur_juge_requis_absent_est_illisible_env(tmp_path):
    etat = sip.emettre_etat_banc_takehome(sources=_sources(tmp_path),
                                          sonde_juges=lambda: {"z3": False, "sympy": True, "abc": True})
    assert any(s["classe"] == sip.SOIN_ILLISIBLE_ENV and "z3" in s["motif"] for s in etat["soins"])


def test_emetteur_banc_sain_escalade_vers_algebre(tmp_path):
    etat = sip.emettre_etat_banc_takehome(sources=_sources(tmp_path), sonde_juges=_tous_presents)
    assert etat["soins"] == []
    res = sip.evaluer_banc_couches(etat)
    assert res["transition"] == sip.TRANSITION_ESCALADE
    assert res["couche_suivante"] == "ALGEBRE"
    assert res["emettre_soif"] is True


def test_sonde_abc_cherche_yowasp_dans_son_venv_et_seulement_si_requis(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_YOWASP_PYTHON", str(tmp_path / "absent" / "python.exe"))
    assert "abc" not in sip.sonder_juges(("z3", "sympy"))            # ALGEBRE seule : wasm jamais sonde
    r = sip.sonder_juges(("abc",))
    assert r["abc"] is False and r["abc_interpreteur"].endswith("python.exe")


def test_catalogue_absent_derive_du_probleme_officiel(tmp_path, monkeypatch):
    monkeypatch.setattr(sip, "catalogue_isa_officiel",
                        lambda: ({"m0": ["op_a", "op_b"]}, "frozen_problem.py sha12=test (AST)"))
    src = _sources(tmp_path)
    src["catalogue_opcodes"] = str(tmp_path / "catalogue_absent.json")
    etat = sip.emettre_etat_banc_takehome(sources=src, sonde_juges=_tous_presents)
    assert etat["soins"] == []
    assert etat["sources"]["catalogue_opcodes"].startswith("frozen_problem.py")
    assert etat["ports_oisifs"][0]["opcodes_freq_zero"] == ["op_b"]


def test_instrument_banc_couches_branche_l_emetteur(tmp_path, monkeypatch):
    src = _sources(tmp_path, oracle=False)
    monkeypatch.setattr(sip, "sonder_juges", _tous_presents)
    res = sip._instrument_banc_couches({"instrument": "banc_couches",
                                        "critere": {"emetteur": "takehome", "sources": src}})
    assert res["transition"] == sip.TRANSITION_SOIN
    assert res["score"] == "SOIN"


# --- demon : la gravite suit la classe (MISSING_EMITTER n'emprunte pas la voie algedonique) ---------------------

def test_router_soin_banc_gravite_suit_la_classe(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon, "_ETAT_SOIN", tmp_path / "etat_soin.json")
    recus = []
    mesure = {"transition": "SOIN", "cible": "b", "classe_soin": "MISSING_EMITTER", "gravite": "medium",
              "motif": "oracle absent"}
    assert daemon.router_soin_banc("cle", {}, mesure, proposer_soin=recus.append)
    assert recus[-1]["severity"] == "medium"
    assert "MISSING_EMITTER" in recus[-1]["fault"]
