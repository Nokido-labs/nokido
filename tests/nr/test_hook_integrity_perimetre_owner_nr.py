"""NR G4 (audit Option 4, decision owner 01/12) : hook_integrity ne conclut ABSENT que sur un perimetre COMPLET.

Mesure job_5f1d46b28265 : lance sous le compte bac a sable, il lisait `Path.home()` (profil du bac, pas celui de
l'owner), ne voyait que 2 settings et declarait 14 « CABLAGE ABSENT » -- dont claude_inbox_tick, qui tourne a chaque
prompt. Attendu : les settings utilisateur visent le profil OWNER (derive du chemin du depot) ; un settings illisible
rend le perimetre incomplet, et ABSENT devient ILLISIBLE (pas pu regarder != non cable).
"""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE.parent, RACINE):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
_spec = importlib.util.spec_from_file_location("hook_integrity_nr_perimetre", RACINE / "tools" / "hook_integrity_check.py")
hi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hi)

REF = {"cablage": [{"event": "UserPromptSubmit", "script": "claude_inbox_tick.py", "matcher": ""}]}


def test_settings_utilisateur_du_profil_owner(monkeypatch, tmp_path):
    """Chemins simules : le runner GitHub travaille dans C:/laforge-runner, hors de tout profil (run 48821622405)."""
    owner = tmp_path / "Users" / "proprio"
    monkeypatch.setattr(hi, "__file__", str(owner / "depot" / "tools" / "hook_integrity_check.py"))
    assert hi._home_owner() == owner.resolve()
    assert hi._settings_files([])[0] == owner.resolve() / ".claude" / "settings.json"


def test_perimetre_incomplet_si_un_settings_illisible():
    assert hi._perimetre_complet([("a", "lu"), ("b", "absent")]) is True
    assert hi._perimetre_complet([("a", "lu"), ("b", "illisible: PermissionError")]) is False


def test_absent_devient_illisible_hors_perimetre_complet(monkeypatch):
    monkeypatch.setattr(hi, "_PERIMETRE_COMPLET", False)
    assert hi._ecarts_au_reference([], REF)[0][0] == "ILLISIBLE"


def test_absent_reste_absent_sur_perimetre_complet(monkeypatch):
    monkeypatch.setattr(hi, "_PERIMETRE_COMPLET", True)
    assert hi._ecarts_au_reference([], REF)[0][0] == "ABSENT"
