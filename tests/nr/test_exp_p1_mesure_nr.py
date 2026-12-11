"""NR 05/12 (experience P1, owner « go ») : harnais 3 bras -- regle de decision ecrite avant la mesure et isolation
de l'etat vivant du defi (un run ne doit JAMAIS ecrire le registre ni le journal vivants)."""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools import exp_p1_mesure as X  # noqa: E402
import tools.forge_takehome_evolution as E  # noqa: E402


def _run(bras, final, depart=1000, panne=0.0):
    return {"bras": bras, "statut": "LU", "meilleur_depart": depart, "meilleur_final": final,
            "ameliore": final < depart, "taux_panne": panne, "part_sans_fournisseur": 0.0}


def test_aucune_amelioration_non_concluant_jamais_rejet():
    runs = [_run(b, 1000) for b in X.BRAS for _ in range(3)]
    assert X.decider(runs)["decision"] == "NON_CONCLUANT"


def test_run_illisible_aucune_conclusion():
    runs = [_run(b, 990) for b in X.BRAS] + [{"bras": "C_controleur", "statut": "ILLISIBLE"}]
    assert X.decider(runs)["decision"] == "ILLISIBLE"


def test_mediane_strictement_meilleure_et_gardes_retenu():
    runs = ([_run("A_reference", 1000)] * 3 + [_run("B_collant", 995)] * 3
            + [_run("C_controleur", 980), _run("C_controleur", 985), _run("C_controleur", 1000)])
    d = X.decider(runs)
    assert d["controleur_C_contre_B"]["decision"] == "RETENU"
    assert d["politique_axe_B_contre_A"]["decision"] == "RETENU"


def test_garde_panne_degradee_rejet_malgre_mediane():
    runs = [_run("A_reference", 1000)] * 3 + [_run("B_collant", 995)] * 3 + [_run("C_controleur", 980, panne=0.5)] * 3
    assert X.decider(runs)["controleur_C_contre_B"]["decision"] == "REJET"


def test_egalite_rejet():
    runs = [_run("A_reference", 990)] * 3 + [_run("B_collant", 990)] * 3 + [_run("C_controleur", 990)] * 3
    assert X.decider(runs)["controleur_C_contre_B"]["decision"] == "REJET"


def test_plan_entrelace_tous_les_bras_par_graine():
    p = X.plan([1, 2], list(X.BRAS))
    assert len(p) == 6 and {x["bras"] for x in p[:3]} == set(X.BRAS) and {x["graine"] for x in p[:3]} == {1}


def test_iteration_journalise_la_consigne_de_relance():
    """05/12 mesure 1 : notes_relance = 0 dans le bras C parce qu'iteration ne journalisait pas la consigne (aveugle)."""
    import inspect
    assert 'r["consigne_relance"] = consigne_relance' in inspect.getsource(E.iteration)


def test_journal_absent_illisible(tmp_path):
    (tmp_path / "depart.json").write_text(json.dumps({"meilleur_depart": 1000}), encoding="utf-8")
    assert X.lire_run(tmp_path)["statut"] == "ILLISIBLE"


def test_un_run_n_ecrit_jamais_l_etat_vivant(tmp_path, monkeypatch):
    vivant = tmp_path / "vivant"
    vivant.mkdir()
    reg = vivant / "registre_preuves.jsonl"
    reg.write_text('{"vivant": 1}\n', encoding="utf-8")
    for nom, val in (("REGISTRE", reg), ("SSOT_DEBAT", vivant / "debat.json"), ("MAP_ELITES_DIR", vivant / "me"),
                     ("ARCHIVE_MAP_ELITES", vivant / "me" / "archive.json"), ("EVO", vivant / "evolution"),
                     ("JOURNAL", vivant / "evolution" / "journal.jsonl"),
                     ("JOURNAL_MODELE_MONDE", vivant / "mm.jsonl"), ("_ledger", E._ledger)):
        monkeypatch.setattr(E, nom, val)
    monkeypatch.setattr(E, "meilleur_prouve", lambda r: {"cycles": 1000})
    vus = {}

    def faux_main(argv):
        import os
        vus["drapeau"] = os.environ.get("NOKIDO_RELANCE")
        E.EVO.mkdir(parents=True, exist_ok=True)
        E.JOURNAL.write_text(json.dumps({"verdict": "AMELIORE", "banc": {"cycles": 990}, "fournisseur": "f",
                                         "axe": "x"}) + "\n", encoding="utf-8")
        with E.REGISTRE.open("a", encoding="utf-8") as f:
            f.write('{"run": 1}\n')
        vus["ledger"] = E._ledger().observer_evidence()
        return 0
    monkeypatch.setattr(E, "main", faux_main)
    monkeypatch.setenv("NOKIDO_RELANCE", "0")
    d = tmp_path / "run"
    assert X.un_run(d, "C_controleur", 1, 2) == 0
    assert reg.read_text(encoding="utf-8") == '{"vivant": 1}\n'
    assert not (vivant / "evolution").exists()
    assert vus["drapeau"] == "1" and vus["ledger"] == {"neutre": True}
    m = X.lire_run(d)
    assert m["statut"] == "LU" and m["meilleur_final"] == 990 and m["ameliore"] and m["iter_1re_amelioration"] == 1
    random.seed()
