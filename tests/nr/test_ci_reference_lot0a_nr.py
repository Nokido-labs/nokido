"""NR -- Lot 0a de la SPEC CI rev5 (12/12) : verrou anti-doublon, traces STARTING/TERMINAL, sortie au fil de l'eau,
gates fautifs NOMMES dans la preuve.

Mesure qui a motive le lot (33 CI de reference, 08-12/12) : 16 runs sans aucune preuve (cause ILLISIBLE), 2 doublons
sur le meme sha, journal muet 60 min (la sortie de ci_local etait capturee jusqu'a la fin), 11 GATE_FAILURE dont la
preuve ne nommait pas le gate. Chaque test observe un comportement (fichiers, rc, evenements), jamais le source.
"""
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
ref = importlib.import_module("forge_ci_reference")
cl = importlib.import_module("ci_local")


def _evts(journal: Path) -> list:
    return [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines()] if journal.exists() else []


# ── verrou (EXG-17) ──────────────────────────────────────────────────────────────────────────────────────────────

def test_un_second_lancement_est_refuse_tant_que_le_premier_vit(tmp_path):
    t, j = tmp_path / "temoin.json", tmp_path / "runs.jsonl"
    ok1, _ = ref.acquerir_verrou("a" * 40, t, j, vivant=lambda *_: True)
    ok2, motif = ref.acquerir_verrou("b" * 40, t, j, vivant=lambda *_: True)
    assert ok1 and not ok2 and "DEJA en cours" in motif, motif
    assert json.loads(t.read_text(encoding="utf-8"))["sha"] == "a" * 40, "le temoin du 1er run n'est jamais ecrase"


def test_un_temoin_orphelin_est_archive_puis_remplace(tmp_path):
    t, j = tmp_path / "temoin.json", tmp_path / "runs.jsonl"
    t.write_text(json.dumps({"pid": 999999, "cree": 1.0, "sha": "mort"}), encoding="utf-8")
    ok, _ = ref.acquerir_verrou("c" * 40, t, j, vivant=lambda *_: False)
    assert ok
    archives = [e for e in _evts(j) if e["stage"] == "TEMOIN_ORPHELIN"]
    assert archives and archives[0]["temoin"]["sha"] == "mort", "un orphelin n'est jamais ecrase en silence"


@pytest.mark.parametrize("contenu, vivant", [("{pas du json", lambda *_: False), ('{"pid": 1}', lambda *_: None)])
def test_temoin_ou_vie_illisible_refuse(tmp_path, contenu, vivant):
    t = tmp_path / "temoin.json"
    t.write_text(contenu, encoding="utf-8")
    ok, motif = ref.acquerir_verrou("d" * 40, t, tmp_path / "runs.jsonl", vivant=vivant)
    assert not ok and "ILLISIBLE" in motif, motif
    assert t.read_text(encoding="utf-8") == contenu, "UNKNOWN n'est pas NON : le temoin reste tel quel"


# ── traces (EXG-18) ──────────────────────────────────────────────────────────────────────────────────────────────

def test_run_normal_starting_puis_terminal_et_verrou_libere(tmp_path):
    t, j = tmp_path / "temoin.json", tmp_path / "runs.jsonl"
    rc = ref.avec_verrou_et_traces("e" * 40, tmp_path, lambda: 7, chemin=t, journal=j, vivant=lambda *_: False)
    ev = _evts(j)
    assert rc == 7 and [e["stage"] for e in ev] == ["STARTING", "TERMINAL"]
    assert ev[1]["terminal_state"] == "TERMINE" and ev[1]["rc"] == 7 and not t.exists()


def test_interruption_ecrit_sa_fin_et_libere_le_verrou(tmp_path):
    t, j = tmp_path / "temoin.json", tmp_path / "runs.jsonl"

    def _coupe():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        ref.avec_verrou_et_traces("f" * 40, tmp_path, _coupe, chemin=t, journal=j, vivant=lambda *_: False)
    fin = _evts(j)[-1]
    assert fin["stage"] == "TERMINAL" and fin["terminal_state"] == "INTERROMPU:KeyboardInterrupt" and not t.exists()


def test_un_starting_sans_fin_est_classe_orphelin_illisible(tmp_path):
    t, j = tmp_path / "temoin.json", tmp_path / "runs.jsonl"
    j.write_text(json.dumps({"stage": "STARTING", "run_id": "vieux", "sha": "0" * 40}) + "\n", encoding="utf-8")
    ref.avec_verrou_et_traces("1" * 40, tmp_path, lambda: 0, chemin=t, journal=j, vivant=lambda *_: False)
    orph = [e for e in _evts(j) if e["stage"] == "ORPHELIN"]
    assert orph and orph[0]["run_id"] == "vieux" and orph[0]["classe"] == "ILLISIBLE"
    assert ref.runs_orphelins(j) == [], "un orphelin nomme une fois n'est plus re-signale"


def test_une_ligne_tronquee_du_journal_est_dite_jamais_avalee(tmp_path, capsys):
    j = tmp_path / "runs.jsonl"
    j.write_text('{"stage": "STARTING", "run_id": "coupe"\n'
                 + json.dumps({"stage": "STARTING", "run_id": "ouvert", "sha": "3" * 40}) + "\n", encoding="utf-8")
    assert [o["run_id"] for o in ref.runs_orphelins(j)] == ["ouvert"]
    assert "1 ligne(s) ILLISIBLE(S)" in capsys.readouterr().out


def test_une_mutation_de_l_arbre_pendant_le_run_est_nommee(tmp_path):
    """T0/T_fin (Lot 0a point 2) : l'arbre ou un lockfile qui bouge pendant le run est dit, jamais tu."""
    etats = iter([{"head": "a", "statut": "s", "locks": {"r.lock": "1"}},
                  {"head": "a", "statut": "s", "locks": {"r.lock": "2"}}])
    ref.avec_verrou_et_traces("4" * 40, tmp_path, lambda: 0, chemin=tmp_path / "t.json", journal=tmp_path / "j.jsonl",
                              vivant=lambda *_: False, instantane=lambda _x: next(etats))
    fin = _evts(tmp_path / "j.jsonl")[-1]
    assert fin["arbre"] == "MUTATION: locks", fin


@pytest.mark.parametrize("t0, t_fin, attendu", [
    ({"head": "a", "statut": "s", "locks": {}}, {"head": "a", "statut": "s", "locks": {}}, "INCHANGE"),
    ({"head": "a", "statut": "s", "locks": {}}, {"head": "b", "statut": "s", "locks": {}}, "MUTATION: head"),
    ({"head": None, "statut": "s", "locks": {}}, {"head": None, "statut": "s", "locks": {}}, "NON_MESURE: head"),
])
def test_comparaison_des_instantanes(t0, t_fin, attendu):
    assert ref.comparer_instantanes(t0, t_fin) == attendu


def test_instantane_lit_head_sous_un_compte_autre_que_le_proprietaire(tmp_path):
    """13/12 (job_4377457813d5) : sous LaForgeSbxOffline, git refuse le depot de user (« dubious ownership », rc 128)
    -> head/statut NON_MESURE sur les CI de reference : aucune n'etait liee a son SHA (constat de l'avis Copilot).
    L'instantane leve ce refus pour SA racine seule, jamais par le joker `*`."""
    exception = "safe.directory=%s" % tmp_path.as_posix()

    def faux_git(cmd, **_kw):
        if exception not in cmd or "safe.directory=*" in cmd:
            return subprocess.CompletedProcess(cmd, 128, "", "fatal: detected dubious ownership in repository")
        return subprocess.CompletedProcess(cmd, 0, "abc123\n" if "rev-parse" in cmd else " M x.py\n", "")

    t = ref.instantane_arbre(tmp_path, executer=faux_git)
    assert t["head"] == "abc123" and t["statut"] is not None, t
    assert ref.comparer_instantanes(t, t) == "INCHANGE"


def test_refus_de_verrou_ne_lance_rien_et_laisse_une_trace(tmp_path):
    t, j = tmp_path / "temoin.json", tmp_path / "runs.jsonl"
    t.write_text(json.dumps({"pid": 1, "cree": None, "sha": "vivant"}), encoding="utf-8")
    lance = []
    rc = ref.avec_verrou_et_traces("2" * 40, tmp_path, lambda: lance.append(1) or 0, chemin=t, journal=j,
                                   vivant=lambda *_: True)
    fin = _evts(j)[-1]
    assert rc == 9 and not lance and fin["terminal_state"] == "REFUS_VERROU"
    assert json.loads(t.read_text(encoding="utf-8"))["sha"] == "vivant"


# ── sortie au fil de l'eau (EXG-14) ──────────────────────────────────────────────────────────────────────────────

def _enfant(code: str) -> list:
    return [sys.executable, "-u", "-c", code]


def test_la_sortie_est_relayee_avant_la_fin_avec_battement(tmp_path):
    dits = []
    code = "import time; print('[preuve] etape 1', flush=True); time.sleep(1.5); print('fin', flush=True)"
    r = ref.executer_flux(_enfant(code), tmp_path, None, 30, tmp_path / "flux.txt", battement_s=0.4,
                          ecrire=lambda s, flush=True: dits.append(s))
    assert r.returncode == 0 and "fin" in r.stdout
    assert dits[0].startswith("[ci] [preuve] etape 1"), dits
    assert any(d.startswith("[progression]") for d in dits), "un silence > battement doit produire un signe de vie"
    assert (tmp_path / "flux.txt").read_text(encoding="utf-8").splitlines() == ["[preuve] etape 1", "fin"]


@pytest.mark.parametrize("ligne, cle", [
    ("[preuve] ci_proof ecrit", True),
    ("FAIL (rc=1, 312.1 s)", True),
    ("  [turbo] RAM libre 9.6 Go -> 4 workers", True),
    ("353 |     failed = [r for r in report.cases if not r.passed]", False),
    ("  781 |     # la CI (« Tous les gates bloquants passent »), ecrit apres", False),
    ("tests\\nr\\test_x.py ........", False),
])
def test_seules_les_lignes_de_verdict_sont_relayees(ligne, cle):
    """Mesure CI 732b25de9 (12/12) : des extraits de source cites par un outil passaient pour des verdicts."""
    assert ref.ligne_cle(ligne) is cle


def test_le_delai_tue_l_enfant_et_leve_timeout(tmp_path):
    with pytest.raises(subprocess.TimeoutExpired):
        ref.executer_flux(_enfant("import time; time.sleep(30)"), tmp_path, None, 1, tmp_path / "f.txt",
                          battement_s=0.3, ecrire=lambda *a, **k: None)


# ── gates fautifs nommes (EXG-22) ────────────────────────────────────────────────────────────────────────────────

def _preuve(monkeypatch, tmp_path, **kw) -> dict:
    monkeypatch.delenv("NOKIDO_PROOF_DIR", raising=False)
    monkeypatch.setattr(cl, "_PROOF_DIR", str(tmp_path / "preuve"))
    (tmp_path / "preuve").mkdir()
    cl._ecrire_ci_proof("NO_CAPTURE", failure_stage="GATE_FAILURE: 2 gate(s) bloquant(s) : a, b", **kw)
    return json.loads((tmp_path / "preuve" / "ci_proof.json").read_text(encoding="utf-8"))


def test_la_preuve_nomme_chaque_gate_fautif(monkeypatch, tmp_path):
    m = _preuve(monkeypatch, tmp_path, gates_fautifs=cl._gates_fautifs(["suite pure", "secrets"], "FAIL"))
    g = (m.get("extra") or {}).get("gates_fautifs")
    assert [x["nom"] for x in g] == ["suite pure", "secrets"] and {x["etat"] for x in g} == {"FAIL"}
    assert all(x["motif"].startswith("INCONNU") for x in g), "un motif non transporte est dit INCONNU, jamais devine"


def test_sans_gate_fautif_aucune_liste_inventee(monkeypatch, tmp_path):
    m = _preuve(monkeypatch, tmp_path)
    assert "gates_fautifs" not in (m.get("extra") or {})
