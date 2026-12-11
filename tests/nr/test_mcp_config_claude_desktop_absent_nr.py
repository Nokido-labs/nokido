"""NR 23/11 (audit GUI owner) : /forge/network « Refresh » -> GET /api/mcp/servers en 500 parce que le hub lisait
claude_desktop_config.json sous un identifiant MSIX ecrit EN DUR (Claude_pzs8sxrjxfjjc), fichier absent. Le chemin se
DECOUVRE (MSIX Claude_*, puis Roaming classique) ; absent = etat ABSENT en 200, jamais une panne."""
import ast
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_claude_desktop_sync as D  # noqa: E402

MSIX = Path("AppData/Local/Packages/Claude_autreid/LocalCache/Roaming/Claude/claude_desktop_config.json")
ROAMING = Path("AppData/Roaming/Claude/claude_desktop_config.json")


def _poser(home, rel):
    f = home / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("{}", encoding="utf-8")
    return f


def test_aucun_fichier_rend_none(tmp_path):
    assert D.chemin_config_claude_desktop([tmp_path]) is None


def test_msix_d_un_autre_identifiant_est_trouve(tmp_path):
    f = _poser(tmp_path, MSIX)
    assert D.chemin_config_claude_desktop([tmp_path]) == f


def test_msix_prime_sur_roaming_virtualise(tmp_path):
    f = _poser(tmp_path, MSIX)
    _poser(tmp_path, ROAMING)
    assert D.chemin_config_claude_desktop([tmp_path]) == f


def test_roaming_classique_en_repli(tmp_path):
    f = _poser(tmp_path, ROAMING)
    assert D.chemin_config_claude_desktop([str(tmp_path), "", None]) == f


def test_le_hub_rend_absent_avant_de_lire():
    """Chemin reel : dans mcp_config_get, un `return` portant "ABSENT" precede le `try` de lecture."""
    arbre = ast.parse((RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8", errors="replace"))
    f = next(n for n in ast.walk(arbre) if isinstance(n, ast.AsyncFunctionDef) and n.name == "mcp_config_get")
    i_try = next(i for i, s in enumerate(f.body) if isinstance(s, ast.Try))
    avant = [s for s in f.body[:i_try] if isinstance(s, ast.If)]
    assert any(isinstance(r, ast.Return) and "ABSENT" in ast.unparse(r) for s in avant for r in ast.walk(s))
