"""NR CodeQL 208 (20/12) : le sequestre de la cle de sauvegarde (cmd_export_key) s'ecrit par
ecrire_fichier_prive (ACL restreinte avant les octets), jamais par write_text qui herite l'ACL du Bureau ;
et un echec d'ACL ne laisse aucune cle sur le disque (rc 1)."""
import ast
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

SRC = ROOT / "tools" / "forge_backup_hotswap.py"


def _fn():
    arbre = ast.parse(SRC.read_text(encoding="utf-8"))
    return next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "cmd_export_key")


def test_sequestre_passe_par_ecrire_fichier_prive():
    fn = _fn()
    appels = {getattr(c.func, "id", "") or getattr(c.func, "attr", "") for c in ast.walk(fn) if isinstance(c, ast.Call)}
    assert "ecrire_fichier_prive" in appels
    assert "write_text" not in appels and "write_bytes" not in appels


def test_echec_acl_rend_1_sans_fichier(monkeypatch, tmp_path):
    import forge_backup_hotswap as M
    faux_secrets = types.ModuleType("nokido_agent.app.forge_secrets")
    faux_secrets.get_secret = lambda nom, required=False: "cle-factice-de-test"
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secrets", faux_secrets)
    import tools.forge_sandbox_setup as S
    monkeypatch.setattr(S, "ecrire_fichier_prive", lambda chemin, contenu, lecteurs=None: (False, "icacls_failed"))
    dest = tmp_path / "sequestre.txt"
    assert M.cmd_export_key(str(dest)) == 1
    assert not dest.exists()
