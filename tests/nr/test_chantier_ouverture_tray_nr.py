"""NR chantier-ouvrir (owner 15/12, choix « Ordre au tray ») : un chantier de l'owner s'ouvre par une DECISION au tray,
jamais par l'agent seul. Oui -> worktree `nokido_worktrees/<nom>` sur la branche `chantier/<nom>`, reconnu par
`forge_worktree.racine_chantier_declare` (seule regle qui ouvre governed_edit hors de l'arbre principal). Non, nom
invalide, chantier deja ouvert -> rien n'est cree.

Cause payee le 14/12 : worktree cree a la main sous `nokido_worktrees/chantiers/<nom>` (un niveau trop bas), jamais
reconnu par la regle -> « edit hors projet refuse » -> exception owner sur alpha.
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_ordres_bureau as ob  # noqa: E402
import forge_worktree as fw  # noqa: E402


@pytest.fixture
def bureau(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, "JOURNAL", tmp_path / "ordres_bureau.jsonl")
    monkeypatch.setattr(ob, "_ORDRES", [])
    monkeypatch.setattr(ob, "_EMPREINTES_ORDRES", {})
    monkeypatch.setattr(ob, "_A_DECIDER", {})
    monkeypatch.setattr(ob, "_notifier_demandeur", lambda dest, msg: True)
    return ob


def _git(args, cwd):
    return subprocess.run(["git", "-c", "user.email=nr@nokido", "-c", "user.name=nr", *args], cwd=str(cwd),
                          capture_output=True, text=True, errors="replace", check=False)


@pytest.fixture
def depot(tmp_path):
    """Depot jetable NOMME Nokido : la regle exige un gitdir sous `/nokido/.git/worktrees/`."""
    d = tmp_path / "Nokido"
    d.mkdir()
    assert _git(["init", "-q", "-b", "alpha"], d).returncode == 0
    (d / "LISEZMOI.txt").write_text("nr\n", encoding="utf-8")
    assert _git(["add", "LISEZMOI.txt"], d).returncode == 0
    assert _git(["commit", "-q", "-m", "init"], d).returncode == 0
    return d


@pytest.mark.parametrize("nom", ["", "taches", "../evasion", "A B", "x" * 41, "chantiers/sous", "-tiret"])
def test_nom_invalide_refuse_sans_rien_deposer(bureau, nom):
    rendu = asyncio.run(bureau.demander_ordre("AGENT_NR", "chantier-ouvrir", cible=nom))
    assert rendu["etat"] == bureau.REFUSE, rendu
    assert bureau._ORDRES == []


def test_demande_depose_une_decision_a_valider(bureau):
    rendu = asyncio.run(bureau.demander_ordre("AGENT_NR", "chantier-ouvrir", cible="certif_incr"))
    assert rendu["etat"] == bureau.DEPOSE and rendu["a_valider"] is True, rendu
    assert [o["action"] for o in bureau._ORDRES] == ["chantier-ouverture"]
    assert bureau._ORDRES[0]["cible"] == "certif_incr"


def test_oui_cree_un_worktree_reconnu_par_la_regle(depot):
    wt_root = depot.parent / "nokido_worktrees"
    r = fw.ouvrir_chantier("essai_nr", depot=depot, wt_root=wt_root)
    assert r["ok"] is True, r
    wt = wt_root / "essai_nr"
    assert Path(r["racine"]) == wt
    assert _git(["rev-parse", "--abbrev-ref", "HEAD"], wt).stdout.strip() == "chantier/essai_nr"
    assert fw.racine_chantier_declare(str(wt / "tools" / "x.py")) == wt


def test_chantier_deja_ouvert_refuse_sans_exception(depot):
    wt_root = depot.parent / "nokido_worktrees"
    assert fw.ouvrir_chantier("essai_nr", depot=depot, wt_root=wt_root)["ok"] is True
    r = fw.ouvrir_chantier("essai_nr", depot=depot, wt_root=wt_root)
    assert r["ok"] is False and "deja" in r["raison"], r


def test_nom_invalide_refuse_par_l_outil_aussi(depot):
    r = fw.ouvrir_chantier("../evasion", depot=depot, wt_root=depot.parent / "nokido_worktrees")
    assert r["ok"] is False, r
    assert not (depot.parent / "evasion").exists()


def test_le_non_de_l_owner_ne_cree_rien(monkeypatch):
    appels = []
    monkeypatch.setattr(fw, "ouvrir_chantier", lambda nom, **k: appels.append(nom) or {"ok": True, "racine": "x"})
    rendu = fw.decideur_chantier_ouverture("essai_nr", False)
    assert appels == [] and "rien" in str(rendu).lower(), rendu
    fw.decideur_chantier_ouverture("essai_nr", True, ring=1)
    assert appels == ["essai_nr"]


def test_le_bureau_arme_le_decideur_et_le_tray_connait_la_decision(monkeypatch):
    import importlib.util
    import types
    assert "chantier-ouverture" in ob.DECISIONS
    assert "chantier-ouverture" in ob._DECIDEURS  # arme a l'import, sans dependre du hub
    # 15/12 CI-HERM-SOURCE-002 : on observe la valeur que le tray CHARGE (DECISIONS_TRAY), jamais son texte source.
    # pystray/PIL (GUI) absents de l'interpreteur de la CI : doublures le temps de l'import, rien n'est affiche.
    pil = types.ModuleType("PIL")
    pil.Image, pil.ImageDraw, pil.ImageFont = (types.ModuleType("PIL.%s" % n) for n in ("Image", "ImageDraw", "ImageFont"))
    monkeypatch.setitem(sys.modules, "pystray", types.ModuleType("pystray"))
    monkeypatch.setitem(sys.modules, "PIL", pil)
    spec = importlib.util.spec_from_file_location("nokido_tray_nr_chantier", ROOT / "tools" / "nokido_tray.py")
    tray = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tray)
    assert "chantier-ouverture" in tray.DECISIONS_TRAY
