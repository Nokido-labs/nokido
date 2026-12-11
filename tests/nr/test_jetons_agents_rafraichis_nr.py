"""NR 08/12 -- un jeton d'agent retire du coffre cesse d'etre accepte sans restart du hub (relecture 60 s, en place).

Audit secu 08/12, candidat `secrets/agent-tokens-no-reload` CONFIRME par lecture : `_AGENT_TOKENS` n'etait charge
qu'au boot. La classe est extraite de la source du hub dans un fichier temporaire (le hub n'est pas importe : son
import lirait le coffre) puis chargee par runpy, avec une horloge et un chargeur de test.
"""
from __future__ import annotations

import ast
import runpy
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def classe(tmp_path_factory):
    src = (ROOT / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.ClassDef) and n.name == "_JetonsAgentsRafraichis":
            f = tmp_path_factory.mktemp("jetons") / "jetons_extraits.py"
            f.write_text(textwrap.dedent(ast.get_source_segment(src, n)), encoding="utf-8")
            return runpy.run_path(str(f))["_JetonsAgentsRafraichis"]
    raise AssertionError("_JetonsAgentsRafraichis introuvable dans nokido_hub.py")


class _Horloge:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _monde(classe, coffre):
    h = _Horloge()
    appels = []

    def charger():
        appels.append(1)
        if isinstance(coffre.get("_panne"), Exception):
            raise coffre["_panne"]
        return {k: v for k, v in coffre.items() if not k.startswith("_")}

    return classe(charger, ttl_s=60, horloge=h, relecteur=lambda f: f()), h, appels


def test_la_relecture_ne_bloque_jamais_le_lecteur(classe):
    """Escalade coagulation 08/12 21:29 (logs/loop_lag.log, lag 1900 ms) : la relecture tournait SUR la boucle du hub
    (dispatch -> _resolve_ring -> values() -> _load_agent_tokens -> get_secret x N). Par defaut elle part en fond :
    le lecteur rend l'etat connu sans attendre, le nouvel etat arrive quand la relecture finit."""
    import threading
    import time

    coffre = {"CLAUDE": "ancien"}
    lent = threading.Event()

    def charger():
        if lent.is_set():
            time.sleep(1.5)
        return dict(coffre)

    h = _Horloge()
    j = classe(charger, ttl_s=60, horloge=h)
    coffre["CLAUDE"] = "nouveau"
    lent.set()
    h.t += 61
    t0 = time.perf_counter()
    assert j.get("CLAUDE") == "ancien"
    assert time.perf_counter() - t0 < 0.3, "le lecteur a attendu la relecture du coffre"
    fin = time.time() + 5
    while j.get("CLAUDE") != "nouveau" and time.time() < fin:
        time.sleep(0.05)
    assert j.get("CLAUDE") == "nouveau"


def test_une_seule_relecture_en_vol(classe):
    import threading

    porte = threading.Event()
    appels = []

    def charger():
        appels.append(1)
        if len(appels) > 1:
            porte.wait(3)
        return {"CLAUDE": "x"}

    h = _Horloge()
    j = classe(charger, ttl_s=60, horloge=h)
    h.t += 61
    for _ in range(20):
        j.get("CLAUDE")
        h.t += 61
    porte.set()
    assert len(appels) == 2, "plusieurs relectures concurrentes du coffre : %d" % len(appels)


def test_jeton_retire_du_coffre_refuse_apres_le_ttl(classe):
    coffre = {"CLAUDE": "jeton-a", "AGY": "jeton-b"}
    j, h, _ = _monde(classe, coffre)
    assert "jeton-a" in set(j.values())
    del coffre["CLAUDE"]
    h.t += 30
    assert "jeton-a" in set(j.values()), "relu avant le TTL"
    h.t += 31
    assert "jeton-a" not in set(j.values()), "un jeton retire du coffre reste accepte"
    assert j.get("AGY") == "jeton-b"


def test_rotation_prise_en_compte_par_tous_les_lecteurs(classe):
    coffre = {"CLAUDE": "ancien"}
    j, h, _ = _monde(classe, coffre)
    coffre["CLAUDE"] = "nouveau"
    h.t += 61
    assert j["CLAUDE"] == "nouveau"
    h.t += 61
    assert "CLAUDE" in j and dict(j.items()) == {"CLAUDE": "nouveau"} and list(j) == ["CLAUDE"]


def test_coffre_illisible_garde_l_etat_connu(classe):
    coffre = {"CLAUDE": "jeton-a"}
    j, h, _ = _monde(classe, coffre)
    coffre["_panne"] = OSError("DPAPI")
    h.t += 61
    assert j.get("CLAUDE") == "jeton-a", "une panne du coffre a vide les jetons (hub inutilisable)"


def test_pas_de_relecture_avant_le_ttl(classe):
    coffre = {"CLAUDE": "jeton-a"}
    j, h, appels = _monde(classe, coffre)
    for _ in range(50):
        j.get("CLAUDE")
    assert len(appels) == 1
