"""NR lot C10 -- hygiene CI (plan docs/ci/PLAN_CONFORMITE_100_2026-12-17.md §1.3, §1.7, §2).

Une paire positive / negative par exigence, au point d'entree reel :
  L4R-HERM-001        build de release sans reseau (release.yml, etape Build)      -- atteint 17/12 (lock de build hashe)
  CI-RAM-SHARD-002    0 shard accorde -> suite NON lancee, inconclus BLOQUANT     -- ci_local._jouer_suite_pure_sous_ram
  CI-RAM-ADMISSION-004  rss_cap_mb transmis a admettre_lancement par les 2 voies  -- garde AST (pas de sous-chaine)
  CI-ENV-IDEM-002     runner et CI de reference : meme racine, meme cle d'env     -- ci_local._options_env_lock, cle_env
  CI-LOCK-HASH-001    locks commites entierement hashes ; substitution = autre cle -- forge_ci_lock.assurer_env
  CI-HERM-ETAT-001 / SOURCE-002 / DOUBLURE-003 : detecteurs des cliquets existants, mordants et muets a bon escient

Hermetique : aucun reseau, aucun pip, aucun service ; les envs sont construits par un lanceur FACTICE sous tmp_path.
Les fichiers du depot ne sont lus que par `ast.parse` ou `yaml.safe_load` (jamais une sous-chaine du source).
"""
from __future__ import annotations

import ast
import importlib
import json
import sys
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ci_local as ci  # noqa: E402

# Deux tests balaient tout tests/ (cliquet ETAT, doublures) : au-dela de 30 s, pytest-timeout (methode thread) tue la
# session sous Windows -- meme borne que tests/nr/test_hermetisme_tests_cliquet_nr.py.
pytestmark = pytest.mark.timeout(180)

fcl = importlib.import_module("forge_ci_lock")
cliquet = importlib.import_module("tests.nr.test_hermetisme_tests_cliquet_nr")
doublures = importlib.import_module("tests.nr.test_proxy_journalise_echec_fournisseur_nr")

WORKFLOWS = ROOT / ".github" / "workflows"
H = {c: c * 64 for c in "abcdef"}


def _arbre(chemin: Path) -> ast.Module:
    return ast.parse(chemin.read_text(encoding="utf-8-sig"))


def _etape(workflow: Path, nom: str) -> dict:
    doc = yaml.safe_load(workflow.read_text(encoding="utf-8"))
    for job in (doc.get("jobs") or {}).values():
        for etape in job.get("steps") or []:
            if etape.get("name") == nom:
                return etape
    raise LookupError("etape %r absente de %s" % (nom, workflow.name))


# ======================================================================= L4R-HERM-001 (SHOULD)

def build_hors_reseau(etape: dict) -> bool:
    """Un build est hors reseau si l'outil le DIT : `--offline`, ou `--no-index` + `--find-links` (entrees preparees
    avant), ou `UV_OFFLINE` dans l'env de l'etape. `uv build` nu resout `setuptools`/`wheel` sur l'index PENDANT le
    build (isolation de build) : c'est un telechargement pendant le build."""
    jetons = (etape.get("run") or "").split()
    env = {k: str(v) for k, v in (etape.get("env") or {}).items()}
    if env.get("UV_OFFLINE", "").lower() in ("1", "true"):
        return True
    return "--offline" in jetons or ("--no-index" in jetons and "--find-links" in jetons)


def test_l4r_herm_build_prepare_hors_reseau_accepte():
    assert build_hors_reseau({"run": "uv build --no-index --find-links .entrees_build"})
    assert build_hors_reseau({"run": "uv build", "env": {"UV_OFFLINE": "1"}})


def test_l4r_herm_build_qui_resout_sur_l_index_refuse():
    assert not build_hors_reseau({"run": "uv build"})
    assert not build_hors_reseau({"run": "uv build --find-links d"})   # index encore joignable


def test_l4r_herm_le_build_de_release_est_hors_reseau():
    """17/12 : le build lit ses entrees preparees, l'index est coupe (preuve locale job_66ce7b5deefd)."""
    assert build_hors_reseau(_etape(WORKFLOWS / "release.yml", "Build hors reseau"))


def test_l4r_herm_entrees_preparees_sous_empreinte_avant_le_build():
    prep = _etape(WORKFLOWS / "release.yml", "Entrees du build preparees et verifiees par empreinte")
    run = str(prep.get("run", ""))
    assert "--require-hashes" in run and "requirements-build.lock" in run and "download" in run
    doc = yaml.safe_load((WORKFLOWS / "release.yml").read_text(encoding="utf-8"))
    for job in (doc.get("jobs") or {}).values():
        noms = [s.get("name") for s in job.get("steps") or []]
        if "Build hors reseau" in noms:
            assert noms.index("Entrees du build preparees et verifiees par empreinte") < noms.index("Build hors reseau")
            break
    else:
        raise AssertionError("etape « Build hors reseau » absente")


def test_l4r_herm_lock_de_build_sans_paquet_sans_empreinte():
    lock = (ROOT / "requirements-build.lock").read_text(encoding="utf-8")
    blocs = [b for b in lock.split("\n") if b and not b.startswith((" ", "#"))]
    assert {b.split("==")[0] for b in blocs} >= {"setuptools", "wheel"}
    for b in blocs:
        assert b.rstrip().endswith("\\"), "paquet sans --hash : %s" % b


# ======================================================================= CI-RAM-SHARD-002

def _jouer(shards, resa, lancer=None):
    traces = {"lances": [], "rendus": [], "inconclus": [], "results": []}

    def _lancer(n):
        traces["lances"].append(n)
        return lancer(n) if lancer else {"verdict": True, "blocs": {}, "bilans": {}}
    sortie = ci._jouer_suite_pure_sous_ram(shards, resa, lancer=_lancer, rendre=traces["rendus"].append,
                                           inconclus=traces["inconclus"], results=traces["results"])
    return sortie, traces


def test_shard002_zero_shard_ne_lance_pas_et_bloque():
    resa = {"ok": False, "etat": "INTERRUPTED_LOW_RAM", "libre_go": 1.2}
    (verdict, nom, res_blocs), t = _jouer(0, resa)
    assert t["lances"] == []                                       # aucun pytest lance
    assert t["inconclus"] == [("pytest (suite pure)", True, None)]  # bloquant -> GATE_NON_MESURE au juge
    assert t["results"] == [("pytest (suite pure) [INTERRUPTED_LOW_RAM — RAM]", False)]
    assert res_blocs is None and (verdict, nom) == (True, "")
    assert t["rendus"] == []                                       # rien n'a ete pris : rien a rendre


def test_shard002_refus_sans_etat_lisible_reste_bloquant():
    (_v, _n, res_blocs), t = _jouer(0, None)
    assert res_blocs is None and t["lances"] == []
    assert t["inconclus"] == [("pytest (suite pure)", True, None)]
    assert t["results"][0][1] is False


@pytest.mark.parametrize("shards", [1, 2])
def test_shard002_shards_accordes_lancent_et_rendent_la_reservation(shards):
    resa = {"ok": True, "libre_go": 9.0}
    (_v, _n, res_blocs), t = _jouer(shards, resa)
    assert t["lances"] == [shards]
    assert t["rendus"] == [resa]
    assert res_blocs == {"verdict": True, "blocs": {}, "bilans": {}}
    assert t["inconclus"] == [] and t["results"] == []


def test_shard002_lanceur_en_echec_rend_quand_meme_la_reservation():
    resa = {"ok": True, "libre_go": 9.0}

    def explose(_n):
        raise RuntimeError("bloc tue")
    rendus = []
    with pytest.raises(RuntimeError):
        ci._jouer_suite_pure_sous_ram(1, resa, lancer=explose, rendre=rendus.append, inconclus=[], results=[])
    assert rendus == [resa]


def _appels_dans(arbre: ast.Module, fonction: str) -> set:
    for f in ast.walk(arbre):
        if isinstance(f, ast.FunctionDef) and f.name == fonction:
            return {n.func.id for n in ast.walk(f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    raise LookupError(fonction)


def test_shard002_main_impl_passe_par_la_decision():
    assert "_jouer_suite_pure_sous_ram" in _appels_dans(_arbre(ROOT / "tools" / "ci_local.py"), "_main_impl")


def test_shard002_la_garde_ast_mord_sur_un_main_qui_lance_en_direct():
    arbre = ast.parse("def _main_impl():\n    _lancer_blocs_suite_pure(1)\n")
    assert "_jouer_suite_pure_sous_ram" not in _appels_dans(arbre, "_main_impl")


# ======================================================================= CI-RAM-ADMISSION-004

_ADMISSIONS = {"admettre_lancement", "_admettre"}


def admission_avec_poids(arbre: ast.Module) -> list:
    """Appels `to_thread(<admission>, script, online, lane, <poids>)` : True si le 5e argument lit `rss_cap_mb`."""
    vus = []
    for n in ast.walk(arbre):
        if not (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Name)
                and n.args[0].id in _ADMISSIONS):
            continue
        poids = n.args[4] if len(n.args) >= 5 else None
        vus.append(poids is not None and "rss_cap_mb" in cliquet._textes(poids))
    return vus


@pytest.mark.parametrize("chemin", ["tools/nokido_hub.py", "app/forge_mcp_registry.py"])
def test_admission004_les_deux_voies_transmettent_le_poids(chemin):
    vus = admission_avec_poids(_arbre(ROOT / chemin))
    assert vus == [True], "%s : appels d'admission %s (attendu : un seul, avec rss_cap_mb)" % (chemin, vus)


def test_admission004_la_garde_mord_sur_une_voie_sans_poids():
    sans = ast.parse("async def h():\n    await asyncio.to_thread(admettre_lancement, s, o, lane)\n")
    assert admission_avec_poids(sans) == [False]
    autre = ast.parse("async def h():\n    await asyncio.to_thread(_admettre, s, o, lane, args.get('lane'))\n")
    assert admission_avec_poids(autre) == [False]


# ======================================================================= CI-ENV-IDEM-002

def _env_runner(sans=()) -> dict:
    env = dict(_etape(WORKFLOWS / "ci-selfhosted.yml", "Suite pure (pytest, aucun service externe)").get("env") or {})
    return {k: str(v) for k, v in env.items() if k not in sans}


def _arbre_principal(env: dict) -> PureWindowsPath:
    """Racine de l'arbre principal, lue sur la racine des preuves partagees (`...\\sandbox\\workspace\\...`)."""
    p = PureWindowsPath(env["NOKIDO_PREUVES_PARTAGEES"])
    parties = [x.lower() for x in p.parts]
    return PureWindowsPath(*p.parts[:parties.index("sandbox")])


def _norme(p) -> str:
    return str(PureWindowsPath(str(p))).lower()


def test_idem002_runner_et_reference_visent_la_meme_racine(monkeypatch):
    env_runner = _env_runner()
    principal = _arbre_principal(env_runner)
    monkeypatch.setattr(ci, "ROOT", Path(str(principal)))
    env_enfant = ci._env_lock_pour_enfant({})                   # voie de reference (--reference, parent -> enfant)
    a = SimpleNamespace(reference=None)
    r_runner = ci._options_env_lock(a, dict(env_runner))["racine"]
    r_ref = ci._options_env_lock(SimpleNamespace(reference="abc"), dict(env_enfant))["racine"]
    assert r_runner is not None and _norme(r_runner) == _norme(r_ref)


def _ajouts_conditionnels(run: str, jeton: str) -> list:
    """Pour chaque `$opts += '<jeton>'` du script (commentaires exclus), True s'il est imbrique dans un bloc
    `if (...) { ... }`. Lecture de la CONDITION, pas de la seule presence du jeton. Hypothese dite : le bloc `if` tient
    sur la ligne de son `if (`, ce qui est le cas du script de l'etape."""
    import re
    texte = "\n".join(l for l in run.splitlines() if not l.lstrip().startswith("#"))
    cibles = {m.start() for m in re.finditer(r"\$opts\s*\+=\s*'%s'" % re.escape(jeton), texte)}
    res, pile = [], []
    for i, c in enumerate(texte):
        if i in cibles:
            res.append(any(pile))
        if c == "{":
            ligne = texte[:i].rsplit("\n", 1)[-1]
            pile.append(bool(re.search(r"\bif\s*\(", ligne)))
        elif c == "}" and pile:
            pile.pop()
    return res


def test_idem002_runner_passe_env_lock_sur_la_reprise():
    run = _etape(WORKFLOWS / "ci-selfhosted.yml", "Suite pure (pytest, aucun service externe)")["run"]
    jetons = run.replace("'", " ").replace(";", " ").split()
    assert "--env-lock" in jetons and "--reprendre-preuve" in jetons


def test_idem002_env_lock_hors_condition_de_reprise_positif():
    """Sur le dispatch rejouer_suite_pure=true, le runner doit aussi juger l'env isole : --env-lock est donc passe
    SANS condition (ci_local.py:9713 le pose avant la reprise, et pytest tourne sur PY)."""
    run = _etape(WORKFLOWS / "ci-selfhosted.yml", "Suite pure (pytest, aucun service externe)")["run"]
    assert _ajouts_conditionnels(run, "--env-lock") == [False]
    # la reprise reste conditionnee : le dispatch force le rejeu
    assert _ajouts_conditionnels(run, "--reprendre-preuve") == [True]


def test_idem002_env_lock_sous_condition_de_reprise_negatif():
    """Mordant : la forme actuelle (--env-lock dans le `if` de reprise) doit etre detectee."""
    avant = ("$opts = @('--only', 'pytest')\n"
             "if ($env:INPUTS_REJOUER_SUITE_PURE -ne 'true') { $opts += '--reprendre-preuve'; $opts += '--env-lock' }\n")
    assert _ajouts_conditionnels(avant, "--env-lock") == [True]
    apres = "$opts = @('--only', 'pytest')\n# --env-lock dans un commentaire seulement\n$opts += '--env-lock'\n"
    assert _ajouts_conditionnels(apres, "--env-lock") == [False]


def test_idem002_racine_non_transmise_retombe_sur_le_checkout(monkeypatch):
    env_runner = _env_runner(sans=("NOKIDO_ENV_LOCK_RACINE",))
    assert ci._options_env_lock(SimpleNamespace(reference=None), env_runner)["racine"] is None
    # _poser_env_lock retombe alors sur ROOT/sandbox/env_lock : le checkout du runner, nettoye a chaque job


def _lanceur(appels, installe=None):
    def run(argv, **kw):
        appels.append(list(argv))
        return SimpleNamespace(returncode=0, stdout=json.dumps(installe or {}), stderr="")
    return run


def _lock(tmp_path, texte, nom="l.lock"):
    f = tmp_path / nom
    f.write_text(texte, encoding="utf-8")
    return fcl.lire_lock(f)[0], f


_LOCK_HASHE = "# role: certification-suite\nalpha==1.0 \\\n    --hash=sha256:%s\n" % H["a"]


def test_idem002_meme_lock_meme_python_meme_cle_et_meme_installation(tmp_path):
    lock, f = _lock(tmp_path, _LOCK_HASHE)
    a1, a2 = [], []
    r_runner = fcl.assurer_env(lock, f, tmp_path / "r1", python="x", lanceur=_lanceur(a1))          # runner
    r_ref = fcl.assurer_env(lock, f, tmp_path / "r2", python="x", lanceur=_lanceur(a2), certifiant=True)  # reference
    assert r_runner["cle"] == r_ref["cle"]
    pip1 = [x for x in a1 if "pip" in x][0]
    pip2 = [x for x in a2 if "pip" in x][0]
    assert pip1[pip1.index("install"):] == pip2[pip2.index("install"):]   # memes options, --require-hashes compris


def test_idem002_autre_python_ou_autre_lock_autre_cle(tmp_path):
    lock, _ = _lock(tmp_path, _LOCK_HASHE)
    autre, _ = _lock(tmp_path, _LOCK_HASHE.replace("1.0", "1.1"), "b.lock")
    assert fcl.cle_env(lock, "3.14.0") != fcl.cle_env(lock, "3.14.1")
    assert fcl.cle_env(lock, "3.14.0") != fcl.cle_env(autre, "3.14.0")


# ======================================================================= CI-LOCK-HASH-001

@pytest.mark.parametrize("nom", ["requirements.nokido_py314.lock", "requirements-ci.lock"])
def test_lockhash001_les_locks_commites_sont_entierement_hashes(nom):
    lock, motif = fcl.lire_lock(ROOT / nom)
    assert lock is not None, motif
    assert lock["paquets"] and fcl.paquets_sans_hash(lock) == []


def test_lockhash001_distribution_substituee_ne_reutilise_pas_l_env(tmp_path):
    """Meme version, autre empreinte : l'env construit pour l'ancienne distribution n'est jamais repris."""
    lock, f = _lock(tmp_path, _LOCK_HASHE)
    subst, fs = _lock(tmp_path, _LOCK_HASHE.replace(H["a"], H["b"]), "s.lock")
    assert fcl.cle_env(lock, "x") != fcl.cle_env(subst, "x")
    exe = tmp_path / "r" / fcl.cle_env(lock, "x") / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    deja = fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur([], {"alpha": "1.0"}))
    assert deja["etat"] == "REUTILISE"                       # positif : meme lock -> env repris
    appels = []
    r = fcl.assurer_env(subst, fs, tmp_path / "r", python="x", lanceur=_lanceur(appels, {"alpha": "1.0"}),
                        certifiant=True)
    assert r["etat"] == "CONSTRUIT" and r["cle"] != deja["cle"]   # negatif : substitution -> reconstruit
    pip = [x for x in appels if "pip" in x][0]
    assert "--require-hashes" in pip


def test_lockhash001_lock_sans_hash_certifiant_refuse_sans_rien_lancer(tmp_path):
    lock, f = _lock(tmp_path, "# role: certification-suite\nalpha==1.0\n")
    appels = []
    r = fcl.assurer_env(lock, f, tmp_path / "r", python="x", lanceur=_lanceur(appels), certifiant=True)
    assert (r["etat"], r["match"]) == ("ECHEC", "ILLISIBLE") and appels == []


# ======================================================================= CI-HERM-ETAT-001 / SOURCE-002 / DOUBLURE-003

_VIVANT = "def test_profil():\n    assert (Path.home() / '.gemini').is_dir()\n"
_ISOLE = "def test_profil(monkeypatch):\n    monkeypatch.setattr(Path, 'home', lambda: Path('x'))\n"
_SOUS_CHAINE = "def test_s():\n    assert 'x' in inspect.getsource(m.f)\n"
_COMPORTEMENT = "def test_c():\n    assert decide(True) == 2\n"


def test_herm_etat001_lecture_du_profil_refusee():
    assert cliquet.analyser(_VIVANT)[cliquet.ETAT] == {"test_profil"}


def test_herm_etat001_test_isole_accepte_et_aucun_nouveau_fautif_au_depot():
    assert cliquet.analyser(_ISOLE)[cliquet.ETAT] == set()
    nouveaux, _soldes = cliquet.ecarts(cliquet._mesure()[cliquet.ETAT], set(cliquet._socle()[cliquet.ETAT]))
    assert nouveaux == []


def test_herm_source002_sous_chaine_du_source_refusee():
    assert cliquet.analyser(_SOUS_CHAINE)[cliquet.SOURCE] == {"test_s"}


def test_herm_source002_comportement_accepte():
    assert cliquet.analyser(_COMPORTEMENT)[cliquet.SOURCE] == set()


def test_herm_doublure003_aucune_doublure_fautive_dans_tests():
    assert doublures._doublures_fautives(ROOT / "tests") == []


def test_herm_doublure003_doublure_sans_model_refusee(tmp_path):
    (tmp_path / "test_d.py").write_text("class F:\n    api_key_env = 'K'\n    name = 'n'\n", encoding="utf-8")
    assert doublures._doublures_fautives(tmp_path) == ["test_d.py::F manque ['model']"]
