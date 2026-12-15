"""NR -- la suite pure tourne en BLOCS, chacun son pytest et son JUnit.

MESURE 2026-11-14 (pre-vols job_78cd46c44b2d et job_adbe5d3af6e2) : un seul test lent
(pytest-timeout, methode thread sous Windows = os._exit) tuait TOUTE la session de
~2 300 fichiers et le JUnit etait ABSENT. La suite pure etait UN seul processus pytest.

Le gate decoupe desormais la liste ordonnee en blocs de N fichiers
(NOKIDO_CI_TAILLE_BLOC, defaut 200) : chaque bloc a son propre pytest et son propre
JUnit, et le verdict du gate est l'agregat `verdict_suite` -- un bloc tue
(TIMEOUT/UNKNOWN) n'emporte plus la preuve des blocs sains.
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))

# Timeout 120 s : ce fichier lance deux vrais sous-processus pytest, dont un est tue a 2 s.
pytestmark = pytest.mark.timeout(120)

BORNE_S = 2

SAIN_A = (
    "def test_a1():\n"
    "    assert True\n"
    "\n"
    "\n"
    "def test_a2():\n"
    "    assert 1 + 1 == 2\n"
)
SAIN_B = "def test_b1():\n    assert 'x' == 'x'\n"
LENT = (
    "import time\n"
    "\n"
    "\n"
    "def test_qui_ne_rend_pas_la_main():\n"
    "    time.sleep(30)\n"
)

# Le filtre du depot reel, reduit a l'essentiel : on n'ecarte que les fichiers hors
# liste, et on rejoue l'ordre declare. Sans lui, chaque bloc lancerait TOUS les
# fichiers du faux depot -- l'isolation serait un decor.
CONFTEST = '''\
import json
import os
from pathlib import Path


def _base():
    return Path(os.getcwd())


def pytest_configure(config):
    diag = os.environ.get("NR_DIAG_CONFIG")
    if diag:
        Path(diag).write_text(json.dumps({"rootpath": str(config.rootpath), "inipath": str(config.inipath),
                                          "addopts": config.getini("addopts"),
                                          "norecursedirs": config.getini("norecursedirs")}), encoding="utf-8")
    chemin = os.environ.get("NOKIDO_CI_LISTE")
    lignes = []
    if chemin:
        lignes = [l.strip().replace("\\\\", "/")
                  for l in Path(chemin).read_text(encoding="utf-8").splitlines() if l.strip()]
    config._nokido_liste = set(lignes)
    config._nokido_ordre = {l: i for i, l in enumerate(lignes)}


def pytest_ignore_collect(collection_path, config):
    liste = getattr(config, "_nokido_liste", None)
    if liste is None:
        return None
    p = Path(collection_path)
    if p.is_dir() or p.name in ("conftest.py", "__init__.py"):
        return None
    try:
        rel = p.resolve().relative_to(_base()).as_posix()
    except (ValueError, OSError):
        return None
    if rel.endswith(".py"):
        return None if rel in liste else True
    return None


def pytest_collection_modifyitems(session, config, items):
    ordre = getattr(config, "_nokido_ordre", None)
    if not ordre:
        return

    def _cle(it):
        try:
            return ordre.get(Path(str(it.fspath)).resolve().relative_to(_base()).as_posix(), 10 ** 9)
        except (ValueError, OSError):
            return 10 ** 9

    items.sort(key=_cle)
'''


@pytest.fixture()
def ci():
    try:
        import ci_local
    except Exception as exc:  # noqa: BLE001
        pytest.fail("ci_local ne s'importe pas : %s: %s" % (type(exc).__name__, exc))
    return ci_local


@pytest.fixture()
def faux_depot(tmp_path):
    depot = tmp_path / "depot"
    tests = depot / "tests"
    tests.mkdir(parents=True)
    # Ini PROPRE au faux depot, designe par `_frontiere`. Vide a dessein : le test n'herite rien du depot reel
    # (`--timeout` passe par la commande, le conftest est ecrit ci-dessous).
    (depot / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tests / "test_a.py").write_text(SAIN_A, encoding="utf-8")
    (tests / "test_b.py").write_text(SAIN_B, encoding="utf-8")
    (tests / "test_lent.py").write_text(LENT, encoding="utf-8")
    (tests / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    return depot


def _plug():
    pytest.importorskip("pytest_timeout")
    return ["-p", "pytest_timeout"]


def _frontiere(depot):
    """En CI, tmp_path est SOUS le depot reel : sans frontiere explicite, le pytest interne remonte a son ini."""
    return ["-c", str(depot / "pytest.ini"), "--confcutdir", str(depot)]


def _assert_enracine(diag, depot):
    lu = json.loads(diag.read_text(encoding="utf-8"))
    assert lu["inipath"] != "None" and pathlib.Path(lu["inipath"]).resolve() == (depot / "pytest.ini").resolve(), lu
    assert pathlib.Path(lu["rootpath"]).resolve() == depot.resolve(), lu
    assert not lu["addopts"], lu
    assert "sandbox" not in lu["norecursedirs"], lu


# --------------------------------------------------------------------------
# La taille de bloc
# --------------------------------------------------------------------------

def test_la_taille_de_bloc_defaut_vaut_200(ci, monkeypatch):
    monkeypatch.delenv("NOKIDO_CI_TAILLE_BLOC", raising=False)
    assert ci._taille_bloc() == 200


def test_la_taille_de_bloc_se_lit_de_l_environnement(ci, monkeypatch):
    monkeypatch.setenv("NOKIDO_CI_TAILLE_BLOC", "7")
    assert ci._taille_bloc() == 7


@pytest.mark.parametrize("brut", ["0", "-3", "abc", "1.5", " "])
def test_une_taille_de_bloc_invalide_retombe_sur_200_et_le_dit(ci, monkeypatch, capsys, brut):
    monkeypatch.setenv("NOKIDO_CI_TAILLE_BLOC", brut)
    assert ci._taille_bloc() == 200
    assert "NOKIDO_CI_TAILLE_BLOC" in capsys.readouterr().out


def test_le_decoupage_conserve_l_ordre_et_ne_perd_aucun_fichier(ci):
    liste = ["tests/t%02d.py" % i for i in range(5)]
    blocs = ci._decouper_blocs(liste, 2)
    assert blocs == [["tests/t00.py", "tests/t01.py"],
                     ["tests/t02.py", "tests/t03.py"],
                     ["tests/t04.py"]]
    assert [f for b in blocs for f in b] == liste


def test_le_decoupage_d_une_liste_vide_rend_aucun_bloc(ci):
    assert ci._decouper_blocs([], 200) == []


# --------------------------------------------------------------------------
# La fusion du JUnit unique (ancien chemin, lecteurs existants)
# --------------------------------------------------------------------------

def test_la_fusion_reconstitue_le_rapport_unique(ci, tmp_path):
    un = tmp_path / "un.xml"
    deux = tmp_path / "deux.xml"
    un.write_text('<testsuites><testsuite name="pytest" tests="2" failures="0" '
                  'errors="0" skipped="0"><testcase classname="a" name="t1"/>'
                  '<testcase classname="a" name="t2"/></testsuite></testsuites>',
                  encoding="utf-8")
    deux.write_text('<testsuite name="pytest" tests="1" failures="1" errors="0" skipped="0">'
                    '<testcase classname="b" name="t3"><failure message="x">b</failure>'
                    '</testcase></testsuite>', encoding="utf-8")
    cible = tmp_path / "fusion.xml"
    assert ci._fusionner_junits([un, deux], cible) == 2
    b = ci._lire_junit(cible)
    assert b is not None
    assert b["tests"] == 3 and b["failures"] == 1 and b["problemes"] == 1


def test_la_fusion_ecarte_un_rapport_illisible_sans_se_taire(ci, tmp_path, capsys):
    mauvais = tmp_path / "mauvais.xml"
    mauvais.write_text("<pas du xml", encoding="utf-8")
    cible = tmp_path / "fusion.xml"
    assert ci._fusionner_junits([mauvais], cible) == 0
    assert cible.exists()
    assert ci._lire_junit(cible) is None
    assert "bloc illisible" in capsys.readouterr().out


# --------------------------------------------------------------------------
# LE test du mandat : un bloc tue n'emporte pas la preuve des autres
# --------------------------------------------------------------------------

def test_le_gate_decoupe_en_blocs_et_agrege(ci, faux_depot, tmp_path, monkeypatch):
    liste = ["tests/test_a.py", "tests/test_b.py", "tests/test_lent.py"]
    monkeypatch.setenv("NOKIDO_CI_TAILLE_BLOC", "2")
    blocs = ci._decouper_blocs(liste)
    assert blocs == [["tests/test_a.py", "tests/test_b.py"], ["tests/test_lent.py"]]

    artefacts = tmp_path / "artefacts"
    artefacts.mkdir()
    btmp = tmp_path / "bt"
    fusion = artefacts / "pytest_pur_junit.xml"
    env = {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONIOENCODING": "utf-8"}
    diag = tmp_path / "diag_config.json"
    env["NR_DIAG_CONFIG"] = str(diag)
    res = ci._lancer_blocs_suite_pure(
        faux_depot, blocs, artefacts, btmp, _plug(), env,
        nom="pytest (suite pure)", timeout=BORNE_S, fusion=fusion, args_extra=_frontiere(faux_depot))

    # 0. le pytest interne reste DANS le faux depot : sinon il collecte depuis un parent, parcourt un temporaire
    # partage et casse des qu'un voisin en retire une entree (FileNotFoundError, CI du 10/12).
    _assert_enracine(diag, faux_depot)

    # 1. un JUnit par bloc, et le bloc sain porte bien ses 3 tests
    xml1 = artefacts / "pytest_pur_junit_bloc_1.xml"
    xml2 = artefacts / "pytest_pur_junit_bloc_2.xml"
    assert xml1.exists(), res
    assert not xml2.exists(), "un bloc tue n'a pas de rapport exploitable"
    b1 = ci._lire_junit(xml1)
    assert b1 is not None and b1["tests"] == 3 and b1["problemes"] == 0

    # 2. l'agregat : incomplet, bloquant, le verdict du bloc sain SURVIT
    agg = ci.verdict_suite(res["blocs"])
    assert agg["blocs"]["bloc 1/2"] == "PASS"
    assert agg["blocs"]["bloc 2/2"] in ("TIMEOUT", "UNKNOWN")
    assert agg["blocs"]["bloc 2/2"] != "FAIL"
    assert agg["etat"] == "SUITE_INCOMPLETE"
    assert agg["bloquant"] is True

    # 3. l'ancien JUnit unique est reconstitue par fusion
    assert fusion.exists()
    bf = ci._lire_junit(fusion)
    assert bf is not None and bf["tests"] == 3 and bf["problemes"] == 0


@pytest.mark.parametrize("variable, valeur", [
    ("PYTEST_PLUGINS", "greffon_absent_nr_zz"),    # le bloc meurt en collecte, sans un test
    ("PYTEST_ADDOPTS", "-k aucun_test_ne_porte_ce_nom"),  # le bloc se vide : couverture reduite en silence
])
def test_un_bloc_n_herite_pas_des_variables_pytest_du_parent(ci, faux_depot, tmp_path, monkeypatch, variable, valeur):
    """B2 (10/12) : `_run` part de `os.environ` et `PYTEST_DISABLE_PLUGIN_AUTOLOAD` ne neutralise ni l'une ni
    l'autre. La suite certifiante collecte son plan, quoi que porte le parent."""
    monkeypatch.setenv(variable, valeur)
    artefacts = tmp_path / "artefacts"
    artefacts.mkdir()
    diag = tmp_path / "diag_config.json"
    env = {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONIOENCODING": "utf-8", "NR_DIAG_CONFIG": str(diag)}
    res = ci._lancer_blocs_suite_pure(
        faux_depot, [["tests/test_a.py", "tests/test_b.py"]], artefacts, tmp_path / "bt", _plug(), env,
        nom="pytest (suite pure)", timeout=BORNE_S, args_extra=_frontiere(faux_depot))

    _assert_enracine(diag, faux_depot)
    bilan = ci._lire_junit(artefacts / "pytest_pur_junit_bloc_1.xml")
    assert bilan is not None and bilan["tests"] == 3 and bilan["problemes"] == 0, bilan
    assert res["verdict"] is True, res


def _faux_run(cmds):
    """Lanceur factice : note la commande, n'ecrit AUCUN rapport, rend un rc de mort."""
    def run(nom, cmd, blocking=True, env=None, cwd=None, veilleur=None, **_k):
        cmds.append(list(cmd))
        run.dernier = {"rc": 3, "sortie": ""}
        return nom, False
    run.dernier = {}
    return run


def test_sans_plugin_timeout_l_option_n_est_pas_passee(tmp_path, monkeypatch):
    """Revue Claude 14/11 : l'ancien gate gardait `--timeout` derriere `_has("pytest_timeout")`.
    Sans le plugin, l'option inconnue fait sortir pytest en erreur d'usage SANS rapport."""
    import ci_local as ci
    monkeypatch.setattr(ci, "_has", lambda mod: False)
    (tmp_path / "art").mkdir()
    cmds = []
    ci._lancer_blocs_suite_pure(tmp_path, [["tests/nr/test_x_nr.py"]], tmp_path / "art", tmp_path / "bt",
                                [], {}, timeout=30, run=_faux_run(cmds))
    assert cmds and not any(str(a).startswith("--timeout") for a in cmds[0]), cmds


def test_un_bloc_sans_rapport_le_dit(tmp_path, capsys):
    """Revue Claude 14/11 : hors turbo, le message « aucun rapport JUnit lisible » n'etait plus
    produit ; un bloc sans preuve doit le DIRE, pas seulement porter un verdict muet."""
    import ci_local as ci
    (tmp_path / "art").mkdir()
    res = ci._lancer_blocs_suite_pure(tmp_path, [["tests/nr/test_x_nr.py"]], tmp_path / "art",
                                      tmp_path / "bt", [], {}, timeout=None, run=_faux_run([]))
    sortie = capsys.readouterr().out
    assert "aucun rapport JUnit lisible" in sortie, sortie
    assert res["blocs"]["bloc 1/1"] != "PASS"


_JUNIT_VERT = ('<testsuites><testsuite name="pytest" tests="1" failures="0" errors="0" skipped="0" time="0.1">'
               '<testcase classname="t" name="a" time="0.1"/></testsuite></testsuites>')


def _faux_run_shards(trace):
    """Lanceur factice PARALLELE : le bloc 2 meurt sans rapport, les autres ecrivent un JUnit vert. Range son depot
    par nom (comme `_run`) et ecrase le `dernier` global a chaque appel, comme le ferait un voisin."""
    import threading
    import time as _t
    from pathlib import Path

    verrou = threading.Lock()

    def run(nom, cmd, blocking=True, env=None, cwd=None, veilleur=None, **_k):
        with verrou:
            trace["actifs"] += 1
            trace["max"] = max(trace["max"], trace["actifs"])
            trace["basetemps"].append(next(a for a in cmd if str(a).startswith("--basetemp=")))
        _t.sleep(0.3)
        xml = next(a for a in cmd if str(a).startswith("--junitxml="))[len("--junitxml="):]
        depot = {"rc": 3, "sortie": ""} if "bloc 2/" in nom else {"rc": 0, "sortie": "1 passed"}
        if "bloc 2/" not in nom:
            Path(xml).write_text(_JUNIT_VERT, encoding="utf-8")
        with verrou:
            run.dernier = {"rc": 0, "sortie": "1 passed"}   # le global ment pour le bloc 2 : il ne doit pas etre lu
            run.par_nom[nom] = depot
            trace["actifs"] -= 1
        return nom, depot["rc"] == 0
    run.dernier, run.par_nom = {}, {}
    return run


def test_shards_paralleles_isoles_un_mort_ne_coute_que_son_bloc(tmp_path):
    """09/12 (decision owner, 3 CI aveugles en 24 h) : N processus pytest independants. Ils tournent EN MEME TEMPS,
    chacun avec SON basetemp ; la mort du bloc 2 ne lui coute que sa preuve, et son verdict est lu par NOM (le
    `dernier` global, ecrase par un voisin, le ferait passer pour vert)."""
    import ci_local as ci
    (tmp_path / "art").mkdir()
    trace = {"actifs": 0, "max": 0, "basetemps": []}
    blocs = [["tests/nr/test_a_nr.py"], ["tests/nr/test_b_nr.py"], ["tests/nr/test_c_nr.py"]]
    res = ci._lancer_blocs_suite_pure(tmp_path, blocs, tmp_path / "art", tmp_path / "bt", [], {},
                                      timeout=None, run=_faux_run_shards(trace), paralleles=3)
    assert trace["max"] >= 2, "les shards ne tournent pas en parallele : %r" % trace
    # CI-RAM-REPRISE-003 (CI-1) : le bloc mort est relance UNE fois, avec son PROPRE basetemp -> 3 ou 4 lancements,
    # tous isoles (jamais un basetemp partage).
    assert len(trace["basetemps"]) in (3, 4), trace["basetemps"]
    assert len(set(trace["basetemps"])) == len(trace["basetemps"]), trace["basetemps"]
    assert list(res["blocs"]) == ["bloc 1/3", "bloc 2/3", "bloc 3/3"]
    assert res["blocs"]["bloc 1/3"] == "PASS" and res["blocs"]["bloc 3/3"] == "PASS"
    assert res["blocs"]["bloc 2/3"] != "PASS" and res["verdict"] is False
    assert ci.verdict_suite(res["blocs"])["etat"] == "SUITE_INCOMPLETE"


def test_le_turbo_passe_par_les_shards_et_xdist_seulement_sur_drapeau():
    """09/12 : `--turbo` (CI selfhosted) execute les blocs en shards paralleles ; le controleur xdist unique, dont
    chaque mort de worker figeait toute la suite, n'est plus joint que par NOKIDO_CI_TURBO_XDIST=1.
    COMPORTEMENT des deux decisions pures (exigence owner 09/12 : plus de sous-chaines du source)."""
    import ci_local as ci
    xd = {"NOKIDO_CI_TURBO_XDIST": "1"}
    assert ci._controleur_xdist(True, {}) is False, "turbo seul = shards, jamais xdist"  # pylint: disable=protected-access
    assert ci._controleur_xdist(True, xd) is True  # pylint: disable=protected-access
    assert ci._controleur_xdist(False, xd) is False, "hors turbo, le drapeau xdist ne joue pas"  # pylint: disable=protected-access
    seuil_deux = 2 * ci._SHARD_BUDGET_GO + ci._SHARD_MARGE_GO  # pylint: disable=protected-access
    assert ci._shards_suite_pure(True, {}, libre_go=64.0) == 2  # pylint: disable=protected-access
    assert ci._shards_suite_pure(True, {}, libre_go=seuil_deux - 0.1) == 1  # pylint: disable=protected-access
    assert ci._shards_suite_pure(False, {}, libre_go=64.0) == 1, "hors turbo : un seul processus"  # pylint: disable=protected-access
    assert ci._shards_suite_pure(True, xd, libre_go=64.0) == 1, "sous xdist, pas de shards"  # pylint: disable=protected-access


def _appels_ast(nom_fonction_exclue: str, appele: str) -> list:
    """Appels a `appele` dans ci_local.py HORS de la fonction `nom_fonction_exclue` (cablage par l'AST)."""
    import ast
    from pathlib import Path
    arbre = ast.parse((Path(__file__).resolve().parents[2] / "tools" / "ci_local.py").read_text(encoding="utf-8"))
    dedans = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.FunctionDef) and n.name == nom_fonction_exclue:
            dedans |= {id(x) for x in ast.walk(n)}
    return [n for n in ast.walk(arbre) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id == appele and id(n) not in dedans]


def test_shards_plafonnes_a_deux_et_repli_sur_un_selon_la_ram():
    """09/12 (mesure job_f1105c85553a : 4 shards -> RAM 98,1 %, ~2,5 Go/shard) : 2 au plus par defaut, et 1 si la
    RAM libre au lancement ne couvre pas deux budgets + marge."""
    import ci_local as ci
    seuil_deux = 2 * ci._SHARD_BUDGET_GO + ci._SHARD_MARGE_GO  # pylint: disable=protected-access
    assert ci._nb_shards(libre_go=64.0, env={}) == 2  # pylint: disable=protected-access
    assert ci._nb_shards(libre_go=seuil_deux, env={}) == 2  # pylint: disable=protected-access
    assert ci._nb_shards(libre_go=seuil_deux - 0.1, env={}) == 1  # pylint: disable=protected-access
    assert ci._nb_shards(libre_go=10.8, env={}) == 2, "le palier qui a sature (4) n'est plus permis"  # pylint: disable=protected-access


def test_plafond_de_shards_releve_seulement_explicitement():
    import ci_local as ci
    # EXG-13 (test_ci_lot1_ressources_nr) : toute surcharge > 2 sans decision owner est ramenee a 2.
    assert ci._nb_shards(libre_go=64.0, env={"NOKIDO_CI_SHARDS_MAX": "4"}) == 2  # pylint: disable=protected-access
    assert ci._nb_shards(libre_go=64.0, env={"NOKIDO_CI_SHARDS_MAX": "abc"}) == 2  # pylint: disable=protected-access
    assert ci._nb_shards(libre_go=64.0, env={"NOKIDO_CI_SHARDS_MAX": "0"}) == 1  # pylint: disable=protected-access


def test_ram_illisible_donne_un_seul_shard(monkeypatch, capsys):
    import builtins

    import ci_local as ci
    vrai_import = builtins.__import__

    def _sans_psutil(nom, *a, **k):
        if nom == "psutil":
            raise ImportError("psutil absent")
        return vrai_import(nom, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _sans_psutil)
    assert ci._nb_shards(env={}) == 1  # pylint: disable=protected-access
    assert "ILLISIBLE" in capsys.readouterr().out


def test_la_ci_selfhosted_n_annule_plus_une_mesure_en_cours():
    """09/12 (decision owner) : `cancel-in-progress: true` sacrifiait la suite pure en cours a chaque push."""
    from pathlib import Path

    wf = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci-selfhosted.yml").read_text(
        encoding="utf-8")
    assert "cancel-in-progress: false" in wf and "cancel-in-progress: true" not in wf


def _b(tests, failures=0, errors=0, skipped=0):
    return {"tests": tests, "failures": failures, "errors": errors, "skipped": skipped,
            "problemes": failures + errors}


def test_chaque_resultat_n_est_compte_qu_une_fois():
    """09/12 (job_f1105c85553a) : le bilan annoncait 51 681 executes et 140 echecs pour 25 733 et 70 reels -- le JUnit
    FUSIONNE (« suite pure ») etait additionne aux blocs dont il est la somme."""
    import ci_local as ci
    blocs = {"bloc 1/2": "FAIL", "bloc 2/2": "PASS"}
    bilans = {"bloc 1/2": _b(100, failures=3), "bloc 2/2": _b(50, skipped=2)}
    bp = ci.bilan_preuve(blocs, bilans, [], "abc")
    assert (bp["executes"], bp["echecs"], bp["skipped"]) == (150, 3, 2)
    assert bp["incoherence"] is None
    assert bp["blocs"]["bloc 1/2"] == "FAIL" and bp["blocs"]["bloc 2/2"] == "PASS"   # attribues a LEUR bloc

    fusion = dict(bilans, **{"suite pure": _b(150, failures=3, skipped=2)})
    bp2 = ci.bilan_preuve(dict(blocs, **{"suite pure": "FAIL"}), fusion, [], "abc")
    assert (bp2["executes"], bp2["echecs"], bp2["skipped"]) == (150, 3, 2), "fusionne + blocs ne s'additionnent jamais"
    assert bp2["incoherence"] and bp2["bloquant"] is True


def test_le_chemin_xdist_seul_compte_son_junit_unique():
    import ci_local as ci
    bp = ci.bilan_preuve({"suite pure": "PASS"}, {"suite pure": _b(9000)}, [], "abc")
    assert bp["executes"] == 9000 and bp["incoherence"] is None


def _issue_fusionnee(ci, tmp_path, env, *, rates=0):
    """Run juge en echec (rc=1), JUnit FUSIONNE ecrit avec `rates` echec(s) sur 1 test."""
    xml = tmp_path / "fusion.xml"
    corps = '<testcase classname="t" name="a">%s</testcase>' % ('<failure message="m"/>' if rates else "")
    xml.write_text('<testsuites><testsuite name="p" tests="1" failures="%d" errors="0" skipped="0">%s'
                   '</testsuite></testsuites>' % (rates, corps), encoding="utf-8")
    return ci._issue_suite_fusionnee(True, False, xml, {"rc": 1, "sortie": ""}, env=env)  # pylint: disable=protected-access


def test_fusionne_et_rachat_reserves_au_turbo_xdist(ci, tmp_path, monkeypatch):
    """En shards, le JUnit fusionne ignore un shard mort sans rapport : un rachat fonde sur lui rendrait vert un run
    incomplet. COMPORTEMENT : en shards, ni rachat ni bloc « suite pure » ; sous controleur xdist, les deux."""
    monkeypatch.setattr(ci, "_emettre_rel", lambda *a, **k: 0)
    assert _issue_fusionnee(ci, tmp_path, {}) == (False, {}, {}), "shards : ni rachat ni fusionne"
    xd = {"NOKIDO_CI_TURBO_XDIST": "1"}
    verdict, blocs, bilans = _issue_fusionnee(ci, tmp_path, xd)
    assert verdict is True and list(blocs) == ["suite pure"] and bilans["suite pure"]["tests"] == 1
    verdict, blocs, _bilans = _issue_fusionnee(ci, tmp_path, xd, rates=1)
    assert verdict is False and list(blocs) == ["suite pure"], "un echec ecrit ne se rachete pas"


def test_le_nr_du_rachat_sait_mordre(ci, tmp_path, monkeypatch):
    """Preuve negative : si les shards etaient pris pour du xdist, le run incomplet redeviendrait vert."""
    monkeypatch.setattr(ci, "_turbo_xdist", lambda env=None: True)
    verdict, blocs, _bilans = _issue_fusionnee(ci, tmp_path, {})
    assert verdict is True and blocs, "le NR du rachat ne verrait pas la regression"


def test_le_nr_du_turbo_sait_mordre(ci, monkeypatch):
    """Preuve negative du NR turbo : une decision xdist cassee change les deux reponses qu'il verifie."""
    monkeypatch.setattr(ci, "_turbo_xdist", lambda env=None: True)
    assert ci._controleur_xdist(True, {}) is True  # pylint: disable=protected-access
    assert ci._shards_suite_pure(True, {}, libre_go=64.0) == 1  # pylint: disable=protected-access


def test_la_suite_pure_passe_par_les_decisions_uniques():
    """Cablage par l'AST (les comportements sont eprouves au-dessus) : aucune decision prise en double."""
    assert not _appels_ast("_controleur_xdist", "_turbo_xdist"), "decision xdist prise hors de _controleur_xdist"
    assert not _appels_ast("_shards_suite_pure", "_nb_shards"), "nombre de shards calcule hors de _shards_suite_pure"
    assert _appels_ast("", "_issue_suite_fusionnee"), "main() ne passe pas par la decision de rachat"
    assert _appels_ast("", "_shards_suite_pure")


def test_un_seul_shard_garde_le_basetemp_d_origine(tmp_path):
    import ci_local as ci
    (tmp_path / "art").mkdir()
    cmds = []
    ci._lancer_blocs_suite_pure(tmp_path, [["tests/nr/test_x_nr.py"]], tmp_path / "art", tmp_path / "bt",
                                [], {}, timeout=None, run=_faux_run(cmds))
    assert "--basetemp=%s" % (tmp_path / "bt") in cmds[0]
