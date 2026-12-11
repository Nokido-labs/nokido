"""NR -- cliquet d'hermetisme des tests (matrice CICD §R13 : CI-HERM-ETAT-001 et CI-HERM-SOURCE-002).

09/12 : faux rouges dus a des tests couples a l'etat vivant de la machine et a des NR qui verifient une sous-chaine du
source. Les existants sont FIGES dans `_socle_hermetisme.json` (cle `fichier::fonction`) : la liste ne peut que
decroitre, aucun refus retroactif. CI-HERM-DOUBLURE-003 est porte par test_proxy_journalise_echec_fournisseur_nr.py.

Resserrer la liste apres avoir rendu un test hermetique :
    python -m pytest tests/nr/test_hermetisme_tests_cliquet_nr.py -o python_functions=figer_*
Detecteur STATIQUE : ses limites sont ecrites dans la matrice ; « non signale » n'est pas « hermetique ».
"""
from __future__ import annotations

import ast
import json
import warnings
from functools import lru_cache
from pathlib import Path

import pytest

# Parcours + analyse de tout tests/ : au-dela de 30 s, pytest-timeout (methode thread) tue la session sous Windows.
pytestmark = pytest.mark.timeout(180)

TESTS = Path(__file__).resolve().parents[1]
SOCLE = Path(__file__).resolve().parent / "_socle_hermetisme.json"
ETAT = "CI-HERM-ETAT-001"
SOURCE = "CI-HERM-SOURCE-002"

_ISOLANTS = {"monkeypatch", "tmp_path", "tmp_path_factory"}
_RACINES = {"ROOT", "RACINE", "REPO"}
_VARS_PROFIL = {"APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOMEPATH", "TEMP"}
_FONCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _noms(noeud) -> set:
    return {n.id for n in ast.walk(noeud) if isinstance(n, ast.Name)}


def _textes(noeud) -> list:
    return [n.value for n in ast.walk(noeud) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _attr(noeud) -> str:
    return noeud.attr if isinstance(noeud, ast.Attribute) else getattr(noeud, "id", "")


# --------------------------------------------------------------------------- CI-HERM-ETAT-001

def _chemin_vivant(noeud) -> bool:
    """`ROOT / "sandbox" / ...` : la chaine de `/` part d'une racine du depot et traverse sandbox."""
    if not (isinstance(noeud, ast.BinOp) and isinstance(noeud.op, ast.Div)):
        return False
    return bool(_noms(noeud) & _RACINES) and any(
        t == "sandbox" or t.startswith(("sandbox/", "sandbox\\")) for t in _textes(noeud))


def _lit_l_etat(noeud, vivants: set) -> bool:
    if _chemin_vivant(noeud):
        return True
    if isinstance(noeud, ast.Name):
        return noeud.id in vivants or noeud.id == "winreg"
    if isinstance(noeud, ast.Subscript) and _attr(noeud.value) == "environ":
        return bool(set(_textes(noeud.slice)) & _VARS_PROFIL)
    if not isinstance(noeud, ast.Call):
        return False
    nom = _attr(noeud.func)
    porteur = noeud.func.value if isinstance(noeud.func, ast.Attribute) else None
    if nom == "expanduser" or (nom == "home" and _attr(porteur) == "Path"):
        return True
    if nom == "getenv" or (nom == "get" and _attr(porteur) == "environ"):
        return bool(noeud.args) and bool(set(_textes(noeud.args[0])) & _VARS_PROFIL)
    if nom == "create_connection" and _attr(porteur) == "socket":
        return True
    return nom in ("connect", "connect_ex") and any(s in _attr(porteur).lower() for s in ("sock", "socket"))


def _fautes_etat(arbre) -> set:
    vivants = {c.id for s in arbre.body if isinstance(s, ast.Assign)
               and any(_chemin_vivant(n) for n in ast.walk(s.value))
               for c in s.targets if isinstance(c, ast.Name)}
    fautes = set()
    for f in ast.walk(arbre):
        if not (isinstance(f, _FONCTIONS) and f.name.startswith("test_")):
            continue
        if {a.arg for a in f.args.args + f.args.kwonlyargs} & _ISOLANTS:
            continue
        if any(_lit_l_etat(n, vivants) for s in f.body for n in ast.walk(s)):
            fautes.add(f.name)
    return fautes


# --------------------------------------------------------------------------- CI-HERM-SOURCE-002

def _chemin_de_source(porteur, chemins_py: set) -> bool:
    """Le chemin lu designe-t-il le code du depot ? Un fichier fabrique sous tmp_path ou une donnee voisine, non."""
    if _noms(porteur) & {"tmp_path", "tmp_path_factory"}:
        return False
    if any(t.endswith(".py") for t in _textes(porteur)) or _noms(porteur) & chemins_py:
        return True
    suffixe_autre = any("." in t.strip(".")[-6:] for t in _textes(porteur))
    return not suffixe_autre and any(_attr(n) == "__file__" for n in ast.walk(porteur))


def _est_source(expr, souilles: set, chemins_py: set, helpers: set) -> bool:
    """`expr` porte-t-elle du TEXTE de code source ? Un `ast.parse` rend un arbre, plus un texte."""
    if isinstance(expr, ast.Call):
        nom = _attr(expr.func)
        if nom == "parse":
            return False
        if nom == "getsource":
            return True
        if nom in ("read_text", "read"):
            porteur = expr.func.value if isinstance(expr.func, ast.Attribute) else expr
            if _chemin_de_source(porteur, chemins_py):
                return True
        if isinstance(expr.func, ast.Name) and expr.func.id in helpers:
            return True
        # Methode d'un texte source (split, lower, replace...) : le resultat reste du source.
        return isinstance(expr.func, ast.Attribute) and _est_source(expr.func.value, souilles, chemins_py, helpers)
    if isinstance(expr, ast.Name):
        return expr.id in souilles
    if isinstance(expr, (ast.Subscript, ast.Attribute, ast.Starred)):
        return _est_source(expr.value, souilles, chemins_py, helpers)
    if isinstance(expr, ast.BinOp):
        return (_est_source(expr.left, souilles, chemins_py, helpers)
                or _est_source(expr.right, souilles, chemins_py, helpers))
    return False


def _affectations(noeud):
    for n in ast.walk(noeud):
        if isinstance(n, ast.Assign):
            yield n.targets, n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            yield [n.target], n.value


def _propager(noeud, souilles: set, chemins_py: set, helpers: set) -> set:
    souilles = set(souilles)
    for _passe in range(3):   # une derivation de derivation suffit ; ast.walk ne suit pas l'ordre du texte
        for cibles, valeur in _affectations(noeud):
            if _est_source(valeur, souilles, chemins_py, helpers):
                for c in cibles:
                    souilles |= _noms(c)
    return souilles


def _fautes_source(arbre) -> set:
    module = ast.Module(body=[s for s in arbre.body if isinstance(s, ast.Assign)], type_ignores=[])
    chemins_py = {c.id for cibles, v in _affectations(module) if any(t.endswith(".py") for t in _textes(v))
                  for c in cibles if isinstance(c, ast.Name)}
    souilles_module = _propager(module, set(), chemins_py, set())
    fonctions = [f for f in ast.walk(arbre) if isinstance(f, _FONCTIONS)]
    helpers: set = set()
    for _passe in range(2):
        for f in fonctions:
            if f.name.startswith("test_"):
                continue
            locales = _propager(f, souilles_module, chemins_py, helpers)
            if any(isinstance(r, ast.Return) and r.value is not None
                   and _est_source(r.value, locales, chemins_py, helpers) for r in ast.walk(f)):
                helpers.add(f.name)
    fautes = set()
    for f in fonctions:
        if not f.name.startswith("test_"):
            continue
        locales = _propager(f, souilles_module, chemins_py, helpers)
        for c in (n for n in ast.walk(f) if isinstance(n, ast.Compare)):
            gauche = c.left
            for op, droite in zip(c.ops, c.comparators):
                if (isinstance(op, (ast.In, ast.NotIn)) and _textes(gauche)
                        and _est_source(droite, locales, chemins_py, helpers)):
                    fautes.add(f.name)
                gauche = droite
        # `for motif in (...): assert motif in src` -- la chaine est portee par la variable de boucle
        for boucle in (n for n in ast.walk(f) if isinstance(n, (ast.For, ast.comprehension))):
            if not _textes(boucle.iter):
                continue
            variables = _noms(boucle.target)
            portee = boucle if isinstance(boucle, ast.For) else f
            for c in (n for n in ast.walk(portee) if isinstance(n, ast.Compare)):
                if (isinstance(c.ops[0], (ast.In, ast.NotIn)) and _noms(c.left) & variables
                        and _est_source(c.comparators[0], locales, chemins_py, helpers)):
                    fautes.add(f.name)
    return fautes


# --------------------------------------------------------------------------- le cliquet

def analyser(source: str) -> dict:
    with warnings.catch_warnings():   # les echappements invalides des fichiers analyses ne sont pas notre sujet
        warnings.simplefilter("ignore", SyntaxWarning)
        arbre = ast.parse(source)
    return {ETAT: _fautes_etat(arbre), SOURCE: _fautes_source(arbre)}


@lru_cache(maxsize=1)
def _mesure() -> dict:
    trouves = {ETAT: set(), SOURCE: set()}
    for f in sorted(TESTS.rglob("test_*.py")):
        try:
            par_regle = analyser(f.read_text(encoding="utf-8-sig"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        rel = f.relative_to(TESTS.parent).as_posix()
        for regle, noms in par_regle.items():
            trouves[regle] |= {"%s::%s" % (rel, n) for n in noms}
    return trouves


def ecarts(trouves: set, figes: set) -> tuple:
    """(nouveaux fautifs, entrees soldees encore listees)."""
    return sorted(trouves - figes), sorted(figes - trouves)


def _socle() -> dict:
    assert SOCLE.exists(), "liste figee absente : %s (voir l'en-tete de ce fichier)" % SOCLE.name
    return json.loads(SOCLE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("regle", [ETAT, SOURCE])
def test_aucun_nouveau_test_non_hermetique(regle):
    nouveaux, _soldes = ecarts(_mesure()[regle], set(_socle()[regle]))
    assert not nouveaux, (
        "%s : %d nouveau(x) test(s) non hermetique(s) :\n  %s\nObserver un comportement et isoler l'etat "
        "(monkeypatch, tmp_path) ; la liste figee ne grandit pas." % (regle, len(nouveaux), "\n  ".join(nouveaux)))


@pytest.mark.parametrize("regle", [ETAT, SOURCE])
def test_la_liste_figee_ne_garde_aucune_entree_soldee(regle):
    _nouveaux, soldes = ecarts(_mesure()[regle], set(_socle()[regle]))
    assert not soldes, ("%s : entree(s) soldee(s) a retirer (-o python_functions=figer_*) :\n  %s"
                        % (regle, "\n  ".join(soldes)))


# --------------------------------------------------------------------------- preuves positives et negatives

LIT_VIVANT = '''
ROOT = Path(__file__).parent
FLAG = ROOT / "sandbox" / "docker.claims.json"
def test_direct():
    assert (ROOT / "sandbox" / "x.json").read_text()
def test_par_constante():
    assert FLAG.exists()
def test_profil():
    assert (Path.home() / ".gemini").is_dir()
def test_variable():
    assert os.environ["USERPROFILE"]
def test_port():
    sock.connect(("127.0.0.1", 8766))
'''

HERMETIQUE = '''
def test_isole(tmp_path):
    (tmp_path / "sandbox").mkdir()
    assert (tmp_path / "sandbox").is_dir()
def test_profil_double(monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: Path("x"))
    assert Path.home() == Path("x")
def test_comportement():
    assert decide(True) == 2
'''

SOUS_CHAINE = '''
OUTIL = ROOT / "tools" / "ci_local.py"
def _src():
    return OUTIL.read_text(encoding="utf-8")
def test_direct():
    assert "x" in (ROOT / "tools" / "a.py").read_text()
def test_helper_et_tranche():
    bloc = _src().split("def main")[1]
    assert "xdist" not in bloc
def test_getsource():
    assert "rachat" in inspect.getsource(mod.f)
def test_boucle():
    src = OUTIL.read_text()
    for motif in ("a", "b"):
        assert motif in src
'''

STRUCTURE = '''
OUTIL = ROOT / "tools" / "ci_local.py"
def test_ast():
    arbre = ast.parse(OUTIL.read_text())
    noms = {n.name for n in ast.walk(arbre)}
    assert "main" in noms
def test_sortie(capsys):
    assert "ok" in capsys.readouterr().out
def test_donnee(tmp_path):
    assert "a" in (tmp_path / "j.log").read_text()
def test_donnee_voisine():
    assert "a" in (Path(__file__).parent / "golden.json").read_text()
def test_code_genere(tmp_path):
    codemod(tmp_path)
    assert "x = 1" in (tmp_path / "m.py").read_text()
'''


def test_un_test_qui_lit_un_fichier_vivant_est_refuse():
    attendus = {"test_direct", "test_par_constante", "test_profil", "test_variable", "test_port"}
    assert analyser(LIT_VIVANT)[ETAT] == attendus
    assert ecarts({"t.py::test_direct"}, set())[0] == ["t.py::test_direct"]


def test_un_test_hermetique_est_accepte():
    assert analyser(HERMETIQUE) == {ETAT: set(), SOURCE: set()}


def test_une_sous_chaine_du_source_est_refusee():
    attendus = {"test_direct", "test_helper_et_tranche", "test_getsource", "test_boucle"}
    assert analyser(SOUS_CHAINE)[SOURCE] == attendus


def test_un_garde_de_structure_ou_de_sortie_n_est_pas_refuse():
    assert analyser(STRUCTURE)[SOURCE] == set()


def test_le_cliquet_refuse_aussi_une_entree_soldee():
    assert ecarts({"a"}, {"a", "b"}) == ([], ["b"])


# --------------------------------------------------------------------------- outil (jamais collecte par defaut)

def figer_le_socle():
    """Cree la liste si elle n'existe pas ; sinon RETIRE les soldes, n'ajoute jamais."""
    trouves = _mesure()
    if SOCLE.exists():
        ancien = json.loads(SOCLE.read_text(encoding="utf-8"))
        trouves = {r: trouves[r] & set(ancien[r]) for r in trouves}
    SOCLE.write_text(json.dumps({r: sorted(v) for r, v in trouves.items()}, indent=1) + "\n", encoding="utf-8")
    print({r: len(v) for r, v in trouves.items()})
