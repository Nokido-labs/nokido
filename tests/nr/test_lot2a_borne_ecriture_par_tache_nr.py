# -*- coding: utf-8 -*-
"""NR securite lot 2a (decision owner 20/11, « bornes par tache ») : un DELEGUE n'ecrit que dans SON worktree ET dans
les chemins de son contrat de livrable ([LIVRABLE_CONTRAT] / contrat.chemins), plus les tests sous `tests/`.
Refus par defaut (contrat absent ou vide), canonicalisation AVANT tout test d'inclusion (resolve + normcase),
refus de `..`, UNC, flux ADS, jonctions sortantes. L'owner n'est pas affecte.
Fonction : `forge_worktree.borne_ecriture` ; branchement : `ToolRegistry.handle_governed_edit`."""
from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _d in ("app", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
if str(ROOT.parent) not in sys.path:
    sys.path.append(str(ROOT.parent))

import forge_worktree as W  # noqa: E402

pytestmark = pytest.mark.timeout(30)

LIV = "docs/rapports/lot2a.md"


def _desc(*chemins):
    return "Fais.\n[LIVRABLE_CONTRAT] " + json.dumps({"livrable": {"type": "fichier", "chemins": list(chemins)}})


@pytest.fixture()
def wt(tmp_path):
    d = tmp_path / "nokido_worktrees" / "taches" / "claude_headless_aaaa"
    d.mkdir(parents=True)
    (d / ".git").write_text("gitdir: x\n", encoding="utf-8")
    return d


def _delegue(wt):
    return {"owner": False, "worktree": wt}


# --- fonction pure -------------------------------------------------------------------------------------------------

def test_chemin_du_contrat_dans_le_worktree_accepte(wt):
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV), LIV)
    assert ok, motif


def test_contrat_en_dict_accepte(wt):
    assert W.borne_ecriture(_delegue(wt), {"chemins": [LIV]}, LIV)[0]
    assert W.borne_ecriture(_delegue(wt), {"contrat": {"chemins": [LIV]}}, LIV)[0]


def test_hors_contrat_refuse_et_nomme_regle_et_chemin_canonique(wt):
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV), "app/forge_hub.py")
    assert not ok
    assert "hors_contrat" in motif
    assert os.path.normcase(str((wt / "app" / "forge_hub.py").resolve())) in motif


def test_tests_de_la_tache_sous_tests_acceptes(wt):
    assert W.borne_ecriture(_delegue(wt), _desc(LIV), "tests/nr/test_x_nr.py")[0]


@pytest.mark.parametrize("tache", [None, "", "consigne sans contrat", _desc(), {"chemins": []}, {"contrat": {}},
                                   "x\n[LIVRABLE_CONTRAT] {pas du json"])
def test_contrat_absent_ou_vide_refuse(wt, tache):
    ok, motif = W.borne_ecriture(_delegue(wt), tache, LIV)
    assert not ok and "contrat_absent" in motif


def test_contrat_vide_refuse_meme_sous_tests(wt):
    assert not W.borne_ecriture(_delegue(wt), _desc(), "tests/nr/test_x_nr.py")[0]


@pytest.mark.parametrize("chemin", ["docs/../" + LIV, "../claude_headless_aaaa/" + LIV, "docs/rapports/../../x.md",
                                    "..\\..\\x.md"])
def test_point_point_refuse(wt, chemin):
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV), chemin)
    assert not ok and "point_point" in motif


def test_casse_differente_ne_sort_pas_du_worktree(wt):
    # Prefixe textuel en casse differente : `<wt>_EVIL` commence par `<wt>` une fois mis en minuscules, mais n'est
    # PAS sous le worktree. Le test d'inclusion porte sur les formes canoniques (parties), jamais sur le texte.
    voisin = wt.parent / (wt.name.upper() + "_EVIL")
    voisin.mkdir()
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV, str(voisin / "x.md")), str(voisin / "x.md"))
    assert not ok and "hors_worktree" in motif


def test_casse_differente_hors_contrat_refusee(wt):
    assert not W.borne_ecriture(_delegue(wt), _desc(LIV), "DOCS/rapports/autre.MD")[0]


@pytest.mark.skipif(os.name != "nt", reason="casse NTFS")
def test_casse_differente_du_meme_fichier_ntfs_acceptee(wt):
    assert W.borne_ecriture(_delegue(wt), _desc(LIV), "DOCS/Rapports/LOT2A.md")[0]


def _jonction(lien: Path, cible: Path) -> bool:
    try:
        import _winapi
        _winapi.CreateJunction(str(cible), str(lien))
        return True
    except Exception:  # noqa: BLE001 - pas de jonction : essai symlink
        try:
            os.symlink(str(cible), str(lien), target_is_directory=True)
            return True
        except Exception:  # noqa: BLE001
            return False


def test_jonction_sortante_refusee(wt, tmp_path):
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    if not _jonction(wt / "docs", dehors):
        pytest.skip("ni jonction ni symlink possible ici")
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV), LIV)
    assert not ok and "hors_worktree" in motif, motif
    assert os.path.normcase(str(dehors.resolve())) in motif


@pytest.mark.parametrize("chemin", ["\\\\serveur\\partage\\x.md", "//serveur/partage/x.md", "\\\\?\\C:\\x.md"])
def test_unc_refuse(wt, chemin):
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV, chemin), chemin)
    assert not ok and "unc" in motif


@pytest.mark.parametrize("chemin", [LIV + ":flux", LIV + "::$DATA", "docs:cache/x.md"])
def test_flux_ads_refuse(wt, chemin):
    ok, motif = W.borne_ecriture(_delegue(wt), _desc(LIV, chemin), chemin)
    assert not ok and "ads" in motif


def test_chemin_absolu_dans_le_worktree_et_au_contrat_accepte(wt):
    assert W.borne_ecriture(_delegue(wt), _desc(LIV), str(wt / LIV))[0]


def test_contrat_qui_sort_du_worktree_ne_donne_rien(wt, tmp_path):
    assert not W.borne_ecriture(_delegue(wt), _desc("../../x.md"), str(tmp_path / "x.md"))[0]


def test_delegue_sans_worktree_refuse(wt):
    ok, motif = W.borne_ecriture({"owner": False, "worktree": None}, _desc(LIV), LIV)
    assert not ok and "worktree_absent" in motif


@pytest.mark.parametrize("identite", [None, "CLAUDE", {"owner": "oui"}, {"owner": 1}])
def test_identite_non_prouvee_est_un_delegue(identite):
    assert not W.borne_ecriture(identite, _desc(LIV), LIV)[0]


def test_owner_accepte():
    assert W.borne_ecriture({"owner": True}, None, "app/forge_hub.py") == (True, "owner")


def test_contrat_de_tache_lit_la_consigne(tmp_path):
    import sqlite3
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT, description TEXT)")
    c.execute("INSERT INTO tasks VALUES ('job_a','CLAUDE_HEADLESS','running',?)", (_desc(LIV),))
    c.commit()
    c.close()
    assert W.contrat_de_tache("job_a", db) == _desc(LIV)
    assert W.contrat_de_tache("job_b", db) is None
    assert W.contrat_de_tache(None, db) is None
    assert W.contrat_de_tache("job_a", tmp_path / "absente.db") is None


def test_cible_ecriture_rend_la_tache_du_worktree(tmp_path):
    import sqlite3
    r = tmp_path / "nokido_worktrees"
    t = "job_aaaaaaaa_1_x"
    d = r / "taches" / ("claude_headless_%s" % W.court_tache(t))
    d.mkdir(parents=True)
    (d / ".git").write_text("x", encoding="utf-8")
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT)")
    c.execute("INSERT INTO tasks VALUES (?,?,?)", (t, "CLAUDE_HEADLESS", "running"))
    c.commit()
    c.close()
    res = W.cible_ecriture("CLAUDE_HEADLESS", "", r, tasks_db=db)
    assert res["cible"] == "WORKTREE" and res["tache"] == t


# --- branchement governed_edit -------------------------------------------------------------------------------------

class _Etat:
    def add_notification(self, *a, **k):
        return None


class _Registre:
    def __init__(self, root):
        self.root = root
        self.state_mgr = _Etat()


@pytest.fixture()
def monde(tmp_path, monkeypatch):
    depot = tmp_path / "depot"
    depot.mkdir()
    wtd = tmp_path / "nokido_worktrees" / "claude_headless"
    wtd.mkdir(parents=True)
    (wtd / ".git").write_text("gitdir: x\n", encoding="utf-8")
    mod = importlib.import_module("nokido_agent.tools.forge_worktree")
    etat = {"desc": _desc(LIV)}
    monkeypatch.setattr(mod, "contrat_de_tache", lambda *a, **k: etat["desc"])
    return depot, wtd, etat


def _appel(depot, args, agent):
    from forge_mcp_registry import ToolRegistry
    return asyncio.run(ToolRegistry.handle_governed_edit(_Registre(depot), args, agent, 2))


def test_governed_edit_hors_contrat_bloque_et_nomme_la_regle(monde):
    depot, wtd, _ = monde
    res = _appel(depot, {"path": "app/x.py", "content": "x = 1\n"}, "CLAUDE_HEADLESS")
    assert res.startswith("GOVERNED EDIT BLOCKED (borne_ecriture)"), res
    assert "hors_contrat" in res and os.path.normcase(str((wtd / "app" / "x.py").resolve())) in res
    assert not (wtd / "app" / "x.py").exists() and not (depot / "app" / "x.py").exists()


def test_governed_edit_contrat_absent_bloque(monde):
    depot, wtd, etat = monde
    etat["desc"] = None
    res = _appel(depot, {"path": LIV, "content": "x\n"}, "CLAUDE_HEADLESS")
    assert res.startswith("GOVERNED EDIT BLOCKED (borne_ecriture)") and "contrat_absent" in res, res
    assert not (wtd / LIV).exists()


def test_governed_edit_chemin_du_contrat_ecrit_dans_le_worktree(monde):
    depot, wtd, _ = monde
    res = _appel(depot, {"path": LIV, "content": "rapport\n"}, "CLAUDE_HEADLESS")
    assert '"ok": true' in res, res
    assert (wtd / LIV).read_text(encoding="utf-8") == "rapport\n"


def test_governed_edit_owner_non_affecte(monde):
    depot, _, etat = monde
    etat["desc"] = None
    res = _appel(depot, {"path": "notes/owner.txt", "content": "x\n"}, "CLAUDE")
    assert '"ok": true' in res, res
    assert (depot / "notes" / "owner.txt").exists()
