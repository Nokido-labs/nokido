# -*- coding: utf-8 -*-
"""NR -- les gels de boucle MESURES par forge_loop_sentinel ne reviennent pas (2026-10-01).

Journal de la sentinelle, 7 jours : 736 s de boucle du hub figee. Coupables traites :
porte d'admission (567 s), handle_query (45 s), list_providers (28 s), _all_tools (7 s),
chaine d'ancetres authz (7,6 s). Cliquet AST : ces appels synchrones ne reapparaissent pas
EN DIRECT dans une fonction `async` (ils y passent par asyncio.to_thread). Plus : le cache
d'ancetres evite la re-enumeration, et la sentinelle VOIT un pool to_thread sature.
"""
import ast
import asyncio
import importlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _appels_directs_en_async(fichier: str, cible: str) -> list:
    """Appels `cible(...)` / `x.cible(...)` poses DIRECTEMENT dans un `async def`
    (hors fonctions et lambdas imbriquees). Passer `cible` a to_thread n'est pas un appel."""
    arbre = ast.parse((ROOT / fichier).read_text(encoding="utf-8"))
    trouves = []

    def visiter(noeud, en_async):
        for enfant in ast.iter_child_nodes(noeud):
            if isinstance(enfant, (ast.FunctionDef, ast.Lambda)):
                visiter(enfant, False)
            elif isinstance(enfant, ast.AsyncFunctionDef):
                visiter(enfant, True)
            else:
                if en_async and isinstance(enfant, ast.Call):
                    f = enfant.func
                    nom = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                    if nom == cible:
                        trouves.append(enfant.lineno)
                visiter(enfant, en_async)
    visiter(arbre, False)
    return trouves


@pytest.mark.parametrize("fichier,cible", [
    ("app/forge_mcp_registry.py", "_check_res"),
    ("app/forge_mcp_registry.py", "_all_tools"),
    ("app/forge_mcp_registry.py", "_handle_query_sync"),
    ("app/forge_provider_admin.py", "list_providers"),
])
def test_aucun_appel_synchrone_mesure_en_direct_sur_la_boucle(fichier, cible):
    assert _appels_directs_en_async(fichier, cible) == [], (
        "%s appelle %s EN DIRECT dans une fonction async (lignes ci-dessus) : la boucle du "
        "hub se fige pendant l'appel -- passer par asyncio.to_thread" % (fichier, cible))


def test_handle_query_delegue_a_un_fil():
    arbre = ast.parse((ROOT / "app/forge_mcp_registry.py").read_text(encoding="utf-8"))
    defs = {n.name: n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert isinstance(defs["handle_query"], ast.AsyncFunctionDef)
    assert isinstance(defs["_handle_query_sync"], ast.FunctionDef)
    assert "to_thread" in ast.unparse(defs["handle_query"])


def test_la_chaine_d_ancetres_n_est_pas_reenumeree(monkeypatch):
    az = importlib.import_module("nokido_agent.app.forge_authz_shadow")
    monkeypatch.setattr(az, "_CACHE_ANCETRES", {})
    appels = []

    class Proc:
        def __init__(self, pid):
            appels.append(pid)
            self.pid = pid

        def name(self):
            return "p.exe"

        def parent(self):
            return None

    faux = type("psutil", (), {"Process": Proc})
    assert az._chaine_ancetres(faux, 4242) == ["p.exe(4242)"]
    assert az._chaine_ancetres(faux, 4242) == ["p.exe(4242)"]
    assert appels == [4242], "le second appel a re-enumere au lieu de lire le cache"


def test_la_sentinelle_voit_un_pool_sature(monkeypatch):
    ls = importlib.import_module("nokido_agent.app.forge_loop_sentinel")
    monkeypatch.setattr(ls, "_POOL", {**ls._POOL, "ticks": 0, "satures": 0, "file_max": 0,
                                      "file_fenetre": 0, "journal_ts": 0.0})
    lache = threading.Event()

    async def scenario():
        boucle = asyncio.get_running_loop()
        boucle.set_default_executor(ThreadPoolExecutor(max_workers=1))
        occupe = asyncio.ensure_future(asyncio.to_thread(lache.wait, 5))
        en_attente = asyncio.ensure_future(asyncio.to_thread(lambda: None))
        await asyncio.sleep(0.2)
        ls._mesurer_pool(None)
        lache.set()
        await occupe
        await en_attente

    asyncio.run(scenario())
    pool = ls.stats()["pool"]
    assert pool["satures"] == 1 and pool["file_max"] >= 1 and pool["max_workers"] == 1


# ── 21/11 : deux coupables du lag (import oauth_clients 3521 ms, mark_seen 1261 ms) ─────────────────────────────
import time  # noqa: E402

_LENT_S = 0.5
# Un gel de la boucle vaut _LENT_S entier : la moitie separe « gelee » de « poste charge ». A 0,1 s, la CI du 11/12
# rougissait sur 128 ms de simple charge (suite complete, meme machine).
_BATTEMENT_MAX_S = _LENT_S / 2


async def _pire_battement(declencher, duree_s=0.8):
    """Plus grand ecart entre deux battements de 10 ms d'une tache concurrente pendant `declencher()`."""
    pires = []
    arret = asyncio.Event()

    async def battre():
        dernier = time.perf_counter()
        while not arret.is_set():
            await asyncio.sleep(0.01)
            maintenant = time.perf_counter()
            pires.append(maintenant - dernier)
            dernier = maintenant

    tache = asyncio.ensure_future(battre())
    await asyncio.sleep(0.05)
    await declencher()
    await asyncio.sleep(duree_s)
    arret.set()
    await tache
    return max(pires)


def test_import_oauth_clients_hors_boucle(monkeypatch):
    oc = importlib.import_module("app.forge_oauth_clients")
    monkeypatch.setattr(oc, "_precharger", lambda: time.sleep(_LENT_S))

    async def scenario():
        return await _pire_battement(oc.precharger_hors_boucle)

    assert asyncio.run(scenario()) < _BATTEMENT_MAX_S, "l'import couteux fige la boucle"


def test_mark_seen_ecrit_hors_boucle(monkeypatch, tmp_path):
    fp = importlib.import_module("tools.forge_presence")
    monkeypatch.setattr(fp, "_DIR", tmp_path)
    monkeypatch.setattr(fp, "_LAST", {})
    monkeypatch.setattr(fp, "_emit_arrival", lambda a: None)
    monkeypatch.setattr(fp, "last_seen", lambda a: time.sleep(_LENT_S))  # disque lent (bouchon)

    async def scenario():
        async def appel():
            fp.mark_seen("agent_x", {"k": 1})
        return await _pire_battement(appel, duree_s=1.0)

    assert asyncio.run(scenario()) < _BATTEMENT_MAX_S, "mark_seen fige la boucle"
    assert (tmp_path / "AGENT_X.seen").exists(), "derniere presence perdue"


def test_rss_watch_registre_hors_boucle(monkeypatch):
    rw = importlib.import_module("app.forge_service_rss_watch")
    monkeypatch.setattr(rw, "_CACHE_REGISTRE", {"ts": 0.0, "services": {}})
    monkeypatch.setattr(rw, "_REFRESH_EN_COURS", {"v": False})

    class Rep:
        def __enter__(self):
            time.sleep(_LENT_S)  # HTTP lent (bouchon)
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"services": {"svc": {"pid": 42}}}'

    monkeypatch.setattr(rw.urllib.request, "urlopen", lambda *a, **k: Rep())

    async def scenario():
        async def appel():
            rw._registre()
        pire = await _pire_battement(appel, duree_s=1.0)
        return pire, rw._registre()

    pire, services = asyncio.run(scenario())
    assert pire < _BATTEMENT_MAX_S, "_registre fige la boucle"
    assert services == {"svc": 42}, "registre non rafraichi hors boucle"


def test_access_switches_version_hors_boucle_et_changement_vu(monkeypatch, tmp_path):
    sw = importlib.import_module("app.forge_access_switches")
    etat = {"v": 1, "lent": False}

    def version(conn):
        if etat["lent"]:
            time.sleep(_LENT_S)
        return etat["v"]

    monkeypatch.setattr(sw, "_get_db_version", version)
    monkeypatch.setattr(sw, "_load_rules_snapshot",
                        lambda db: ([{"id": "r%d" % etat["v"], "allowed": 1}], etat["v"]))
    monkeypatch.setattr(sw, "_rules_cache", [])
    monkeypatch.setattr(sw, "_cache_version", -1)
    monkeypatch.setattr(sw, "_cache_db", None)
    monkeypatch.setattr(sw, "_last_check", 0.0)
    monkeypatch.setattr(sw, "_refresh_en_cours", False)
    db = str(tmp_path / "sw.db")
    assert sw._get_rules(db)[0]["id"] == "r1"  # chauffe (hors boucle, synchrone)

    async def scenario():
        etat["lent"] = True
        etat["v"] = 2
        await asyncio.sleep(sw._VERSION_TTL_S + 0.05)

        async def appel():
            sw._get_rules(db)
        pire = await _pire_battement(appel, duree_s=1.0)
        return pire, sw._get_rules(db)

    pire, regles = asyncio.run(scenario())
    assert pire < _BATTEMENT_MAX_S, "_get_db_version fige la boucle"
    assert regles[0]["id"] == "r2", "version changee non vue au delai"


def test_mark_seen_hors_boucle_reste_synchrone(monkeypatch, tmp_path):
    fp = importlib.import_module("tools.forge_presence")
    monkeypatch.setattr(fp, "_DIR", tmp_path)
    monkeypatch.setattr(fp, "_LAST", {})
    monkeypatch.setattr(fp, "_emit_arrival", lambda a: None)
    fp.mark_seen("agent_y")
    assert (tmp_path / "AGENT_Y.seen").exists()


# ── 21/11 : governed_edit (5 pics de lag : noms_non_definis + _verdict_troncature sur la boucle) ───────────────────
class _EtatGe:
    def add_notification(self, *a, **k):
        return None


class _RegistreGe:
    def __init__(self, root):
        self.root = root
        self.state_mgr = _EtatGe()


def _ge_prepare(monkeypatch):
    """Le handler REEL, sans dependances lentes etrangeres a la mesure (gate cognitif, invariants)."""
    reg = importlib.import_module("nokido_agent.app.forge_mcp_registry")
    fge = importlib.import_module("nokido_agent.tools.forge_governed_edit")
    intro = importlib.import_module("nokido_agent.app.forge_introspect")
    monkeypatch.setattr(intro, "verdict_cognitif", lambda *a, **k: None)
    return reg, fge


def _ge_appel(reg, root, args, agent="CLAUDE"):
    return reg.ToolRegistry.handle_governed_edit(_RegistreGe(root), args, agent, 0)


def test_governed_edit_noms_non_definis_hors_boucle(monkeypatch, tmp_path):
    reg, fge = _ge_prepare(monkeypatch)
    fils = []

    def lent(code):
        fils.append(threading.get_ident())
        time.sleep(_LENT_S)
        return []

    monkeypatch.setattr(fge, "noms_non_definis", lent)
    res = {}

    async def scenario():
        boucle = threading.get_ident()

        async def appel():
            res["r"] = await _ge_appel(reg, tmp_path, {"path": "pkg/mod_ge.py", "content": "x = 1\n"})
        pire = await _pire_battement(appel, duree_s=0.2)
        return boucle, pire

    boucle, pire = asyncio.run(scenario())
    assert fils, "noms_non_definis jamais atteint : le NR ne mesure rien (%s)" % res.get("r")
    assert '"ok": true' in res["r"], res["r"]
    assert fils[0] != boucle, "noms_non_definis tourne dans le fil de la boucle du hub"
    assert pire < _BATTEMENT_MAX_S, "governed_edit fige la boucle (%.0f ms)" % (pire * 1000)
    assert (tmp_path / "pkg" / "mod_ge.py").read_text(encoding="utf-8") == "x = 1\n"


def test_governed_edit_refus_secret_rendu_a_l_identique(monkeypatch, tmp_path):
    reg, fge = _ge_prepare(monkeypatch)
    contenu = "CLE = '%s'\n" % ("AK" + "IA" + "Q" * 16)  # assemble : pas de secret litteral dans le depot
    cible = tmp_path / "pkg" / "sec_ge.py"
    attendu = fge.governed_write(str(cible), contenu, agent="CLAUDE")
    assert attendu["blocked"] == "secret"
    r = asyncio.run(_ge_appel(reg, tmp_path, {"path": "pkg/sec_ge.py", "content": contenu}))
    assert r == "GOVERNED EDIT BLOCKED (secret): %s" % attendu["reason"], r
    assert r.startswith("GOVERNED EDIT BLOCKED (secret): secret détecté ("), r
    assert not cible.exists()


def test_governed_edit_refus_troncature_rendu_a_l_identique(monkeypatch, tmp_path):
    reg, fge = _ge_prepare(monkeypatch)
    cible = tmp_path / "pkg" / "long_ge.py"
    cible.parent.mkdir(parents=True)
    ancien = "".join("v%d = %d\n" % (i, i) for i in range(60))
    cible.write_text(ancien, encoding="utf-8")
    lent_vu = []
    vrai = fge._verdict_troncature

    def tronc_lent(p, content):
        lent_vu.append(threading.get_ident())
        time.sleep(_LENT_S)
        return vrai(p, content)

    monkeypatch.setattr(fge, "_verdict_troncature", tronc_lent)
    res = {}

    async def scenario():
        async def appel():
            res["r"] = await _ge_appel(reg, tmp_path, {"path": "pkg/long_ge.py", "content": "x = 1\n"})
        return await _pire_battement(appel, duree_s=0.2)

    pire = asyncio.run(scenario())
    assert res["r"] == ("GOVERNED EDIT BLOCKED (troncature): reecriture de 60 lignes en 1 (< 25 %) : refus "
                        "(troncature probable) -- editer par blocs SEARCH/REPLACE, decouper, ou supprimer "
                        "explicitement"), res["r"]
    assert lent_vu, "_verdict_troncature jamais atteint"
    assert pire < _BATTEMENT_MAX_S, "_verdict_troncature fige la boucle (%.0f ms)" % (pire * 1000)
    assert cible.read_text(encoding="utf-8") == ancien, "refus mais fichier modifie"


def test_governed_edit_meme_chemin_jamais_ecrit_en_concurrence(monkeypatch, tmp_path):
    """Hors boucle, deux editions par blocs du MEME fichier ne se perdent pas (lecture-modification-ecriture
    serialisee par chemin) : avant, la boucle elle-meme serialisait governed_write."""
    reg, fge = _ge_prepare(monkeypatch)
    cible = tmp_path / "pkg" / "conc_ge.py"
    cible.parent.mkdir(parents=True)
    cible.write_text("a = 1\nb = 2\n", encoding="utf-8")
    monkeypatch.setattr(fge, "noms_non_definis", lambda code: (time.sleep(0.2), [])[1])

    async def scenario():
        b1 = "<<<<<<< SEARCH\na = 1\n=======\na = 10\n>>>>>>> REPLACE\n"
        b2 = "<<<<<<< SEARCH\nb = 2\n=======\nb = 20\n>>>>>>> REPLACE\n"
        return await asyncio.gather(
            _ge_appel(reg, tmp_path, {"path": "pkg/conc_ge.py", "blocks": b1}),
            _ge_appel(reg, tmp_path, {"path": "pkg/conc_ge.py", "blocks": b2}))

    r1, r2 = asyncio.run(scenario())
    assert '"ok": true' in r1 and '"ok": true' in r2, (r1, r2)
    assert cible.read_text(encoding="utf-8") == "a = 10\nb = 20\n", "une edition concurrente a ete perdue"
