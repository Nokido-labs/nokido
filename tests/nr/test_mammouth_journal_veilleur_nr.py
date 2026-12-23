"""NR 20/12 : le veilleur de pannes fournisseur lisait le journal OpenCode de l'owner (forge_opencode_journal.JOURNAL_DEFAUT)
pendant une tache MAMMOUTH_HEADLESS, alors que Mammouth ecrit dans SON profil (XDG_DATA_HOME du slot :
sandbox/profils_headless/mammouth_1/data/mammouth/log/opencode.log). Vecu : 179 « AI_APICallError: You exceeded your
current quota » (Gemini) invisibles -> SilenceACP 300 s au lieu d'un repli immediat (job_60952d55)."""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as TE  # noqa: E402


def test_journal_du_slot(tmp_path):
    j = tmp_path / "mammouth" / "log" / "opencode.log"
    j.parent.mkdir(parents=True)
    j.write_text("x", encoding="utf-8")
    assert TE._journal_mammouth({"XDG_DATA_HOME": str(tmp_path)}) == j


def test_sans_profil_pas_de_journal_invente():
    assert TE._journal_mammouth({}) is None


def test_le_veilleur_recoit_le_chemin(monkeypatch, tmp_path):
    vu = {}
    import tools.forge_opencode_journal as OJ

    def _faux(client, sid, texte, timeout, chemin=None, quota_re=None, **k):
        vu["chemin"] = chemin
        return {"text": "ok"}
    monkeypatch.setattr(OJ, "prompt_avec_veilleur", _faux)
    try:
        import forge_opencode_journal as OJ2
        monkeypatch.setattr(OJ2, "prompt_avec_veilleur", _faux)
    except ImportError:
        pass
    TE._prompt_opencode_veille(object(), "sid", "t", 10, chemin=tmp_path / "j.log")
    assert vu["chemin"] == tmp_path / "j.log"


def test_la_voie_mammouth_passe_son_journal():
    arbre = ast.parse((ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "_delegate_to_mammouth")
    appels = [c for c in ast.walk(fn) if isinstance(c, ast.Call)]
    assert any(getattr(c.func, "id", "") == "_journal_mammouth" for c in appels)
    veilles = [c for c in appels if getattr(c.func, "id", "") == "_prompt_opencode_veille"]
    assert veilles and all(any(k.arg == "chemin" for k in c.keywords) for c in veilles)
