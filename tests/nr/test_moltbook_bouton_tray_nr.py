"""NR 07/12 (owner « Moltbook desactivable, ajoute un bouton au tray pour le rendre actionnable ») : l'interrupteur
existait (e4f5f6966, CLI --desactiver/--reactiver) mais aucun geste owner au tray. `etat()` dit ACTIF / DESACTIVE /
ILLISIBLE (lu a chaque appel) ; `basculer()` coupe ou rouvre et rend l'etat CONSTATE apres le geste ; le tray l'expose."""
import ast
from pathlib import Path

from nokido_agent.app import forge_access_switches as S
from nokido_agent.tools import forge_moltbook as M


def test_basculer_coupe_puis_rouvre(tmp_path):
    db = str(tmp_path / "switches.db")
    S.init_db(db)  # base au schema (sans schema : ILLISIBLE, fail-closed -- voulu)
    assert M.etat(_db=db)["etat"] == "ACTIF"
    r = M.basculer(par="OWNER_TRAY", _db=db)
    assert r["avant"] == "ACTIF" and r["apres"] == "DESACTIVE", r
    assert M.etat(_db=db)["etat"] == "DESACTIVE"
    r2 = M.basculer(par="OWNER_TRAY", _db=db)
    assert r2["avant"] == "DESACTIVE" and r2["apres"] == "ACTIF", r2


def test_etat_illisible_ne_bascule_pas(monkeypatch):
    monkeypatch.setattr(M, "_interrupteur_defaut", lambda cible, _db=None: (False, "interrupteur ILLISIBLE (X)"))
    assert M.etat()["etat"] == "ILLISIBLE"
    r = M.basculer(par="OWNER_TRAY")
    assert r["ok"] is False and r["apres"] == "ILLISIBLE", r


def test_le_tray_expose_le_bouton():
    """Lu par AST : le tray importe pystray, absent de l'environnement de test."""
    chemin = Path(M.__file__).resolve().parent / "nokido_tray.py"
    texte = chemin.read_text(encoding="utf-8")
    fonctions = {n.name: ast.get_source_segment(texte, n) for n in ast.walk(ast.parse(texte))
                 if isinstance(n, ast.FunctionDef)}
    assert "_basculer_moltbook" in fonctions["_build_menu"] and "_etat_moltbook" in fonctions["_build_menu"]
    assert "basculer(" in fonctions["_basculer_moltbook"] and ".etat()" in fonctions["_etat_moltbook"]
