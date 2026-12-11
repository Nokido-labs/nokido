"""NR 29/11 : waves() ne force plus une tâche dont les dépendances ne sont pas satisfaites.

Avant : sans tâche prête, `ready = pool[:]` (« on débloque tout ») lançait en vague une tâche à dépendance INCONNUE,
en CYCLE ou dépendant d'une tâche GATED (reboot/auth/offline) — BLOQUE_PAR_DEPENDANCE lu comme exécutable.
Constitution : BLOQUE_PAR_DEPENDANCE ≠ prêt. Le pilote de mission (take-home) s'appuiera sur cet ordonnanceur.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_task_duo as D  # noqa: E402


def _t(i, deps=(), gate=None):
    t = {"id": i, "deps": list(deps), "warm": True, "effort": "S"}
    if gate:
        t["gate"] = gate
    return t


def _lancees(r):
    return {i for w in r["code_waves"] for i in w["parallel"]}


def test_dependance_inconnue_bloquee_pas_lancee():
    r = D.waves([_t("a"), _t("b", ["fantome"])])
    assert _lancees(r) == {"a"}
    (b,) = r["bloquees"]
    assert b["id"] == "b" and b["etat"] == "BLOQUE_PAR_DEPENDANCE" and b["cause"] == "DEP_INCONNUE"
    assert b["deps_manquantes"] == ["fantome"]


def test_cycle_bloque_pas_lance():
    r = D.waves([_t("x", ["y"]), _t("y", ["x"]), _t("z")])
    assert _lancees(r) == {"z"}
    assert {b["id"] for b in r["bloquees"]} == {"x", "y"}
    assert all(b["cause"] == "CYCLE_OU_DEP_BLOQUEE" for b in r["bloquees"])


def test_dependance_sur_gated_attend_la_gate():
    r = D.waves([_t("g", gate="reboot"), _t("c", ["g"])])
    assert "c" not in _lancees(r) and r["gated"] == {"reboot": ["g"]}
    (c,) = r["bloquees"]
    assert c["cause"] == "DEP_GATED"


def test_chaine_saine_inchangee():
    r = D.waves([_t("a"), _t("b", ["a"]), _t("c", ["b"])])
    assert [w["parallel"] for w in r["code_waves"]] == [["a"], ["b"], ["c"]]
    assert r["bloquees"] == [] and r["summary"]["bloquees"] == 0
