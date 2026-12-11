"""21/11 (revue du lot I, commit 8231dd3ba) : `_ecrire_permission_mcp_agy` remplacait un settings.json ILLISIBLE (JSON
invalide) du profil du slot AGY par `{}` + la regle MCP : toutes les autres cles de l'owner etaient perdues, ce que la
consigne interdisait (« ne jamais ecraser ses autres cles »). Un fichier illisible n'est jamais reecrit : il est laisse
tel quel, l'anomalie est journalisee, et la regle n'est pas posee (AGY dira lui-meme que son fichier est invalide).
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402


def test_settings_invalide_laisse_intact(tmp_path):
    """Le contenu illisible de l'owner survit octet pour octet."""
    f = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    f.parent.mkdir(parents=True)
    brut = '{"theme": "dark", "permissions": {"allow": ["command(git)"]  # coupe'
    f.write_text(brut, encoding="utf-8")
    T._ecrire_permission_mcp_agy(tmp_path)
    assert f.read_text(encoding="utf-8") == brut


def test_settings_valide_recoit_la_regle(tmp_path):
    """Temoin : un fichier valide garde ses cles et recoit la regle nokido-oauth.

    24/11 (ordre owner « agy doit avoir un moyen d'appeler les tools en headless ») : le contrat « la SEULE regle
    nokido-oauth » du 21/11 laissait AGY sans lecture ni ecriture native (auto-refus headless). Le slot recoit en
    plus les regles GOUVERNEES de l'installeur, et rien d'autre (NR test_agy_slot_permissions_gouvernees_nr)."""
    import json

    import forge_connect_clients as C

    f = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    f.parent.mkdir(parents=True)
    f.write_text('{"theme": "dark"}', encoding="utf-8")
    T._ecrire_permission_mcp_agy(tmp_path)
    s = json.loads(f.read_text(encoding="utf-8"))
    attendu = set(json.loads(C.govern_config("agy", "{}")[0])["permissions"]["allow"]) - {"mcp(*)"}
    attendu.add("mcp(nokido-oauth/*)")
    assert s["theme"] == "dark"
    assert set(s["permissions"]["allow"]) == attendu
