"""NR -- essai prospectif de routage (jalon 3 owner, 02/12) : tirage pre-enregistre GLM vs GPTOSS.

Contrat : probabilite ECRITE au journal avant toute execution ; refus EXPLICITE (jamais de repli silencieux) pour
tache critique, tache reservee, essai clos (date ou budget), bras indisponible.
"""
import datetime as dt
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE.parent), str(RACINE)]
from tools import forge_rsi_adaptateur_routage as ar  # noqa: E402

E = ar.ESSAI_PROSPECTIF
T0 = dt.datetime(2026, 12, 3, 10, 0, 0)
DISPO = lambda b: False  # noqa: E731


def _tirer(tmp_path, desc="tache neuve", args=None, **k):
    k.setdefault("maintenant", T0)
    k.setdefault("suspendu", DISPO)
    k.setdefault("classe_de", lambda d: "moderee")
    return ar.tirer_affectation_prospective(desc, args or {}, journal=tmp_path / "j.jsonl", **k)


def test_preenregistrement_fige():
    assert E["bras"] == ("OPENCODE_GLM", "OPENCODE_GPTOSS")
    assert E["classe"] == "moderee" and E["budget_taches"] == 40


def test_tirage_ecrit_la_probabilite_avant_l_execution(tmp_path):
    # V2 (02/12) : blocs permutes des le rang 1 -- l'ORDRE du bloc, puis l'affectation, sont ecrits avant l'execution.
    ag, aff, err = _tirer(tmp_path, alea=1)
    assert err is None and ag in E["bras"] and aff["prob"] == 0.5
    lignes = [json.loads(x) for x in (tmp_path / "j.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lignes[0].get("essai_bloc") == E["id"] and lignes[0]["ordre"][0] == ag
    assert lignes[1:] == [aff] and aff["task_id"].startswith("essai_") and aff["rang_essai"] == 1


def test_tirage_reel_reste_dans_les_bras(tmp_path):
    vus = {_tirer(tmp_path)[0] for _ in range(20)}
    assert vus <= set(E["bras"]) and vus


def test_critique_et_reservee_refusees(tmp_path):
    assert _tirer(tmp_path, args={"allow_critical": True})[2]
    assert _tirer(tmp_path, desc="RESERVE A CODEX : x")[2]
    assert not (tmp_path / "j.jsonl").exists()


def test_essai_clos_par_date(tmp_path):
    # amendement owner 02/12 : fin 09/12 -> 23/12 (test_rsi_essai_amendement_nr)
    ag, aff, err = _tirer(tmp_path, maintenant=dt.datetime(2026, 12, 24, 0, 0, 1))
    assert ag is None and "CLOS" in err


def test_essai_clos_par_budget(tmp_path):
    j = tmp_path / "j.jsonl"
    j.write_text("".join(json.dumps({"essai": E["id"]}) + "\n" for _ in range(E["budget_taches"])),
                 encoding="utf-8")
    ag, aff, err = _tirer(tmp_path)
    assert ag is None and "budget" in err


def test_autre_essai_ne_consomme_pas_le_budget(tmp_path):
    j = tmp_path / "j.jsonl"
    j.write_text("".join(json.dumps({"essai": "autre"}) + "\n" for _ in range(60)), encoding="utf-8")
    assert _tirer(tmp_path)[2] is None


def test_classe_hors_essai_refusee_avant_tirage(tmp_path):
    ag, aff, err = _tirer(tmp_path, classe_de=lambda d: "lourde")
    assert ag is None and "hors essai" in err and not (tmp_path / "j.jsonl").exists()


def test_classe_ne_depend_pas_de_l_agent(monkeypatch):
    """La strate se calcule par la consigne seule : estimer_lourdeur recoit agent=None."""
    vus = []
    import importlib
    faux = lambda d, a=None, **k: vus.append(a) or {"lourdeur": "moderee"}  # noqa: E731
    # le code importe `nokido_agent.app.` en premier, `app.` en repli : deux objets module, patcher les deux
    for nom in ("nokido_agent.app.forge_lane_admission", "app.forge_lane_admission"):
        try:
            monkeypatch.setattr(importlib.import_module(nom), "estimer_lourdeur", faux)
        except ImportError:
            pass
    assert ar._classe_sans_agent("x") == "moderee" and vus == [None]


def test_bras_indisponible_refuse_sans_repli(tmp_path):
    ag, aff, err = _tirer(tmp_path, suspendu=lambda b: b == "OPENCODE_GLM")
    assert ag is None and "pas de repli" in err
