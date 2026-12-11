"""NR 07/12 -- Atlas vivant des communications, lot 1 : SITES d'appel dans forge_callgraph_jit.

L'index par fonction ne gardait que des ENSEMBLES de noms (`_call_name` rend `f.attr` sans receveur) : impossible de
dire OU un appel est fait, PAR QUI, ni SUR QUOI. Contrat : `sites_appel(fichier)` rend chaque appel avec sa fonction
englobante, sa ligne, sa colonne, l'expression appelee ENTIERE, son receveur et son type (direct | methode |
dynamique) ; un appel dont la cible se calcule a l'execution (getattr, import_module, appel d'un appel ou d'un
indice) est `dynamique`, jamais deduit ; un cache ancien sans sites est recalcule, jamais servi tel quel ; `_call_name`
et `callers` ne changent pas.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_callgraph_jit as cg  # noqa: E402

SRC = (
    "import importlib\n"
    "import requests\n"
    "def f(m):\n"
    "    requests.post('http://x')\n"
    "    g()\n"
    "    getattr(m, 'x')()\n"
    "    importlib.import_module('a')\n"
    "    self_client = m\n"
    "    self_client.session.get('/y')\n"
    "    m['k']()\n"
    "h()\n"
)


def _mod(monkeypatch, tmp_path):
    mod = importlib.reload(cg)
    monkeypatch.setattr(mod, "_CACHE_DISQUE", tmp_path / "cache" / "callgraph_index.json")
    return mod


def _ecrire(tmp_path):
    fp = tmp_path / "forge_sites.py"
    fp.write_text(SRC, encoding="utf-8")
    return str(fp)


def test_chaque_site_porte_ligne_colonne_englobante_expression_receveur(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    sites = mod.sites_appel(_ecrire(tmp_path))
    par_expr = {s["expr"]: s for s in sites}
    post = par_expr["requests.post"]
    assert (post["englobante"], post["ligne"], post["col"], post["type"], post["receveur"]) == \
        ("f", 4, 4, "methode", "requests")
    assert par_expr["g"]["type"] == "direct" and par_expr["g"]["receveur"] is None
    get = par_expr["self_client.session.get"]
    assert get["receveur"] == "self_client.session" and get["type"] == "methode"
    assert par_expr["h"]["englobante"] == "<module>" and par_expr["h"]["ligne"] == 11


def test_cible_calculee_a_l_execution_est_dynamique_jamais_deduite(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    types = {s["expr"]: s["type"] for s in mod.sites_appel(_ecrire(tmp_path))}
    assert types["getattr(m, 'x')"] == "dynamique"          # appel du resultat de getattr
    assert types["importlib.import_module"] == "dynamique"  # chargement par nom
    assert types["m['k']"] == "dynamique"                   # appel d'un indice
    assert types["getattr"] == "direct"                     # getattr lui-meme est un appel direct


def test_call_name_et_index_par_fonction_inchanges(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    idx = mod._index_fichier(_ecrire(tmp_path))
    nom, ligne, appels, _lus = next(x for x in idx["fonctions"] if x[0] == "f")
    assert ligne == 3 and {"post", "g", "getattr", "import_module", "get"} <= set(appels)


def test_aller_retour_json_garde_les_sites_a_l_identique(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    idx = mod._index_fichier(_ecrire(tmp_path))
    assert idx["sites"]
    assert mod._idx_depuis_json(mod._idx_vers_json(idx)) == idx


def test_cache_ancien_sans_sites_est_recalcule(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    fp = _ecrire(tmp_path)
    import os
    st = os.stat(fp)
    ancien = {"alias": {}, "fonctions": [], "defs": []}           # format d'avant le lot 1
    mod._CACHE_CHARGE = True
    mod._INDEX_CACHE[fp] = (st.st_mtime_ns, st.st_size, ancien)
    idx = mod._index_fichier(fp)
    assert idx is not ancien and idx["sites"]


SRC_ARGS = (
    "import subprocess, requests\n"
    "def f(client, port, opts):\n"
    "    requests.post('https://user:pw@api.example.com/v1/x?key=SECRET', json={})\n"
    "    subprocess.run(['git', 'status'], check=True)\n"
    "    requests.get(f'http://127.0.0.1:{port}/health')\n"
    "    client.messages.create(model='m', tools=[], messages=[])\n"
    "    client.messages.create(model='m', **opts)\n"
    "    client.messages.create(model='m', messages=[])\n"
)


def test_lot1b_argument_litteral_sans_secret_ni_requete(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    fp = tmp_path / "forge_args.py"
    fp.write_text(SRC_ARGS, encoding="utf-8")
    s = {x["ligne"]: x for x in mod.sites_appel(str(fp))}
    assert s[3]["arg0"] == "https://api.example.com/v1/x"          # identifiants et requete retires
    assert s[4]["arg0"] == "git"                                     # executable d'une liste
    assert s[5]["arg0"] == "http://127.0.0.1:{}/health"              # f-string : parties fixes, trous marques
    assert s[3]["kwargs"] == ["json"] and s[3]["kwargs_dynamiques"] is False


def test_lot1b_noms_d_arguments_nommes_et_double_etoile(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    fp = tmp_path / "forge_args.py"
    fp.write_text(SRC_ARGS, encoding="utf-8")
    s = {x["ligne"]: x for x in mod.sites_appel(str(fp))}
    assert "tools" in s[6]["kwargs"]
    assert s[7]["kwargs_dynamiques"] is True                         # **opts : contenu inconnu, jamais "absent"
    assert "tools" not in s[8]["kwargs"] and s[8]["kwargs_dynamiques"] is False


def test_lot1b_cache_des_sites_v1_est_recalcule(monkeypatch, tmp_path):
    mod = _mod(monkeypatch, tmp_path)
    fp = _ecrire(tmp_path)
    import os
    st = os.stat(fp)
    v1 = {"alias": {}, "fonctions": [], "defs": [], "sites": (("f", 4, 4, "requests.post", "methode", "requests"),)}
    mod._CACHE_CHARGE = True
    mod._INDEX_CACHE[fp] = (st.st_mtime_ns, st.st_size, v1)
    assert "arg0" in mod.sites_appel(fp)[0]


def test_fichier_illisible_rend_none_jamais_liste_vide(monkeypatch, tmp_path):
    """UNKNOWN != NO : un fichier illisible n'est pas un fichier SANS appel."""
    mod = _mod(monkeypatch, tmp_path)
    fp = tmp_path / "casse.py"
    fp.write_text("def (:\n", encoding="utf-8")
    assert mod.sites_appel(str(fp)) is None
    vide = tmp_path / "vide.py"
    vide.write_text("X = 1\n", encoding="utf-8")
    assert mod.sites_appel(str(vide)) == []
