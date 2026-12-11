"""NR Lot 2 — instrument de soif `_instrument_wolfram` (`app/forge_soif_instruments_prives.py`).

Contrat (owner 30/11) :
  - local d'abord : arithmetique entiere/modulaire exacte, bitvecteurs, petites sommes finies = Python exact
    (source='local', 0 appel Wolfram) ;
  - Wolfram sur faux transport : CONFIRME (question close), CONTREDIT (question close + contradiction remontee),
    ILLISIBLE_API (timeout, reseau, quota, refus API), ILLISIBLE_PARSE (reponse non normalisable) ;
  - ILLISIBLE n'est JAMAIS range cote sain (`ok=False`, `gap is None`) ni compte comme NON ;
  - normalisation locale avant jugement : `2^32` = `4294967296`, fraction = decimal exact, formules symboliques ;
  - plafonds d'appels par cycle (defaut 3) et par jour ;
  - liste blanche grammaticale + `_declencheur_sujet_prive` avant egress : identifiant metier -> `ILLISIBLE_REFUS_LOCAL`,
    0 appel Wolfram ;
  - enregistre dans `INSTRUMENTS["wolfram"]` et branche dans `forge_epistemic_veille.remesurer_lacune`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT.parent, ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import nokido_agent.app.forge_epistemic_veille as EV  # noqa: E402
import nokido_agent.app.forge_soif_instruments_prives as S  # noqa: E402

pytestmark = pytest.mark.timeout(30)


def _lac(expression: str, attendu, **extra_critere) -> dict:
    crit = {"expression": expression, "attendu": attendu, **extra_critere}
    return {"instrument": "wolfram", "question": f"Verifier {expression} == {attendu}", "critere": crit}


@pytest.fixture(autouse=True)
def _reset_cycle_et_quota(tmp_path, monkeypatch):
    S.reinitialiser_cycle_wolfram(cycle_id=None)
    monkeypatch.setattr(S, "_WOLFRAM_QUOTA_ETAT", tmp_path / "wolfram_quota.json")


def test_instrument_enregistre_dans_soif_et_veille():
    assert S.INSTRUMENTS["wolfram"] is S._instrument_wolfram
    assert EV.INSTRUMENTS["wolfram"] is S._instrument_wolfram


@pytest.mark.parametrize(
    ("expr", "attendu"),
    [
        ("2^32", "4294967296"),
        ("1/4", "0.25"),
        ("3/8 + 1/8", "0.5"),
        ("7^100 mod 13", "9"),
        ("(0xdeadbeef ^ 0x12345678) & 0xffff", str((0xDEADBEEF ^ 0x12345678) & 0xFFFF)),
        ("sum k^2 from k=1 to 10", "385"),
        ("Sum[k, {k, 1, 100}]", "5050"),
        ("prod k from k=1 to 6", "720"),
    ],
)
def test_question_tranchable_en_local_n_appelle_pas_wolfram(expr, attendu):
    appels = []

    def faux_wolfram(q):
        appels.append(q)
        return {"ok": True, "texte": "Result: 0", "raison": ""}

    r = S._instrument_wolfram(_lac(expr, attendu), _interroger=faux_wolfram, _declencheur=lambda t: None)
    assert r["ok"] is True
    assert r["verdict"] == "CONFIRME"
    assert r["gap"] is False
    assert r["source"] == "local"
    assert r["contradiction"] is False
    assert not appels, f"Wolfram ne devait pas etre appele pour {expr!r}"


def test_contradiction_locale_ferme_la_question_et_remonte_contradiction():
    appels = []
    r = S._instrument_wolfram(
        _lac("2^10", "1000"),
        _interroger=lambda q: appels.append(q) or {"ok": True, "texte": "1024", "raison": ""},
        _declencheur=lambda t: None,
    )
    assert not appels
    assert r["ok"] is True
    assert r["verdict"] == "CONTREDIT"
    assert r["gap"] is False
    assert r["source"] == "local"
    assert r["contradiction"] is True
    assert "1024" in r["obtenu"]


def test_wolfram_confirme_et_ecritures_differentes_du_meme_nombre():
    reponses = {
        "integrate x^2 from 0 to 1": "Query: integrate x^2 from 0 to 1\n\nResult:\n1/3\n\nDecimal approximation:\n0.333333...",
        "integrate x from 0 to 1": "Definite integral:\nintegral_0^1 x dx = 1/2",
        "sum 1/k^2 from k=1 to infinity": "Sum:\nsum_(k=1)^∞ 1/k^2 = π^2/6 ≈ 1.64493",
        "sum k from k=1 to n": "Result:\nn*(n + 1)/2",
    }
    appels = []

    def faux_wolfram(q):
        appels.append(q)
        return {"ok": True, "texte": reponses[q], "raison": ""}

    r1 = S._instrument_wolfram(
        _lac("integrate x^2 from 0 to 1", "1/3"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        plafond_cycle=10,
    )
    assert r1["ok"] is True and r1["verdict"] == "CONFIRME" and r1["gap"] is False and r1["source"] == "wolfram"

    r2 = S._instrument_wolfram(
        _lac("integrate x from 0 to 1", "0.5"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        plafond_cycle=10,
    )
    assert r2["ok"] is True and r2["verdict"] == "CONFIRME" and r2["source"] == "wolfram"

    r3 = S._instrument_wolfram(
        _lac("sum 1/k^2 from k=1 to infinity", "(1/6)*pi^2"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        plafond_cycle=10,
    )
    assert r3["ok"] is True and r3["verdict"] == "CONFIRME" and r3["source"] == "wolfram"

    r4 = S._instrument_wolfram(
        _lac("sum k from k=1 to n", "(n^2 + n)/2"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        plafond_cycle=10,
    )
    assert r4["ok"] is True and r4["verdict"] == "CONFIRME" and r4["source"] == "wolfram"
    assert len(appels) == 4


def test_wolfram_contredit_ferme_la_question_et_remonte_contradiction():
    r = S._instrument_wolfram(
        _lac("integrate x^2 from 0 to 1", "1/2"),
        _interroger=lambda q: {"ok": True, "texte": "Result:\n1/3", "raison": ""},
        _declencheur=lambda t: None,
    )
    assert r["ok"] is True
    assert r["verdict"] == "CONTREDIT"
    assert r["gap"] is False
    assert r["source"] == "wolfram"
    assert r["contradiction"] is True
    assert "contradiction_detail" in r


def test_illisible_api_sur_timeout_et_erreur_reseau():
    def faux_timeout(q):
        raise TimeoutError("Wolfram API timed out after 30s")

    r1 = S._instrument_wolfram(
        _lac("limit sin(x)/x as x -> 0", "1"),
        _interroger=faux_timeout,
        _declencheur=lambda t: None,
    )
    assert r1["ok"] is False
    assert r1["verdict"] == "ILLISIBLE_API"
    assert r1["categorie"] == "ILLISIBLE"
    assert r1["gap"] is None

    r2 = S._instrument_wolfram(
        _lac("limit sin(x)/x as x -> 0", "1"),
        _interroger=lambda q: {"ok": False, "texte": "", "raison": "TimeoutError: timed out"},
        _declencheur=lambda t: None,
    )
    assert r2["ok"] is False
    assert r2["verdict"] == "ILLISIBLE_API"
    assert r2["gap"] is None


@pytest.mark.parametrize(
    "reponse_brute",
    [
        "",
        "Wolfram|Alpha did not understand your input.",
        "The answer depends on undocumented domain assumptions.",
        "Decimal approximation:\n0.333333...",
    ],
)
def test_illisible_parse_sur_reponse_non_normalisable(reponse_brute):
    r = S._instrument_wolfram(
        _lac("integrate x^2 from 0 to 1", "1/3"),
        _interroger=lambda q: {"ok": True, "texte": reponse_brute, "raison": ""},
        _declencheur=lambda t: None,
        plafond_cycle=10,
    )
    assert r["ok"] is False
    assert r["verdict"] == "ILLISIBLE_PARSE"
    assert r["categorie"] == "ILLISIBLE"
    assert r["gap"] is None


@pytest.mark.parametrize(
    "expr_interdite",
    [
        "forge_bench_takehome + 1",
        "hash_stage_cycles * 4",
        "vliw_slots + 861",
        "%USERPROFILE%/Nokido/app/forge_ssot.py",
        "paradigm_score + 1",
        "__import__('os').system('id')",
    ],
)
def test_identifiant_metier_refuse_avant_egress(expr_interdite):
    appels = []
    r = S._instrument_wolfram(
        _lac(expr_interdite, "42"),
        _interroger=lambda q: appels.append(q) or {"ok": True, "texte": "Result: 42", "raison": ""},
        _declencheur=lambda t: None,
    )
    assert r["ok"] is False
    assert r["verdict"] == "ILLISIBLE_REFUS_LOCAL"
    assert r["categorie"] == "ILLISIBLE"
    assert r["gap"] is None
    assert not appels, f"egress appele sur identifiant metier : {expr_interdite!r}"


def test_sujet_prive_refuse_avant_egress():
    appels = []
    r = S._instrument_wolfram(
        _lac("integrate x^2 from 0 to 1", "1/3"),
        _interroger=lambda q: appels.append(q) or {"ok": True, "texte": "Result: 1/3", "raison": ""},
        _declencheur=lambda t: "mot #2 de sujets_prives",
    )
    assert r["ok"] is False
    assert r["verdict"] == "ILLISIBLE_REFUS_LOCAL"
    assert r["gap"] is None
    assert not appels


def test_plafond_cycle_defaut_3_et_plafond_jour(tmp_path):
    appels = []
    qpath = tmp_path / "quota.json"

    def faux_wolfram(q):
        appels.append(q)
        return {"ok": True, "texte": "Result: 1/3", "raison": ""}

    # 3 appels autorises dans le cycle par defaut (WOLFRAM_PLAFOND_CYCLE == 3)
    assert S.WOLFRAM_PLAFOND_CYCLE == 3
    for _ in range(3):
        r = S._instrument_wolfram(
            _lac("integrate x^2 from 0 to 1", "1/3"),
            _interroger=faux_wolfram,
            _declencheur=lambda t: None,
            quota_path=qpath,
        )
        assert r["verdict"] == "CONFIRME"
    assert len(appels) == 3

    # 4e appel dans le meme cycle -> ILLISIBLE_API sans egress
    r4 = S._instrument_wolfram(
        _lac("integrate x^2 from 0 to 1", "1/3"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        quota_path=qpath,
    )
    assert r4["ok"] is False
    assert r4["verdict"] == "ILLISIBLE_API"
    assert r4["gap"] is None
    assert "quota cycle" in r4["error"]
    assert len(appels) == 3

    # Un appel tranchable EN LOCAL continue de passer meme quota cycle plein
    rloc = S._instrument_wolfram(
        _lac("2^32", "4294967296"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        quota_path=qpath,
    )
    assert rloc["verdict"] == "CONFIRME" and rloc["source"] == "local"
    assert len(appels) == 3

    # Reinitialisation de cycle mais plafond jour = 3 deja atteint -> ILLISIBLE_API sans egress
    S.reinitialiser_cycle_wolfram(cycle_id="cycle_suivant")
    r_jour = S._instrument_wolfram(
        _lac("integrate x^2 from 0 to 1", "1/3"),
        _interroger=faux_wolfram,
        _declencheur=lambda t: None,
        plafond_jour=3,
        quota_path=qpath,
    )
    assert r_jour["ok"] is False
    assert r_jour["verdict"] == "ILLISIBLE_API"
    assert r_jour["gap"] is None
    assert "quota jour" in r_jour["error"]
    assert len(appels) == 3


def test_integration_remesurer_lacune_illisible_ne_ferme_jamais(tmp_path, monkeypatch):
    monkeypatch.setattr(EV, "LACUNES", tmp_path / "lacunes.json")
    cov_ouv = {"ok": True, "instrument": "wolfram", "score": "gap", "gap": True, "verdict": "gap"}
    ouv = EV.ouvrir_lacune(
        "Integrale x^2 sur [0,1] vaut 1/3",
        cov_ouv,
        critere={"expression": "integrate x^2 from 0 to 1", "attendu": "1/3"},
        ressentir=False,
    )
    assert ouv["ok"] is True
    cle = ouv["cle"]

    # ILLISIBLE_API -> lacune reste active, remesures_sans_effet reste 0
    r_ill = EV.remesurer_lacune(
        cle,
        S._instrument_wolfram(
            EV.lire_lacunes()[cle],
            _interroger=lambda q: (_ for _ in ()).throw(TimeoutError("timeout")),
            _declencheur=lambda t: None,
        ),
    )
    assert r_ill["ok"] is False
    lac_apres_ill = EV.lire_lacunes()[cle]
    assert lac_apres_ill["etat"] == EV.OUVERTE
    assert lac_apres_ill["remesures_sans_effet"] == 0

    # CONFIRME -> lacune fermee
    r_ok = EV.remesurer_lacune(
        cle,
        S._instrument_wolfram(
            lac_apres_ill,
            _interroger=lambda q: {"ok": True, "texte": "Result: 1/3", "raison": ""},
            _declencheur=lambda t: None,
        ),
    )
    assert r_ok["ok"] is True
    assert r_ok["etat"] == EV.FERMEE_PAR_REMESURE
    assert EV.lire_lacunes()[cle]["etat"] == EV.FERMEE_PAR_REMESURE
