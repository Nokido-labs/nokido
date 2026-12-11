"""NR 27/11 — cause PROUVEE (opencode.log l.127336) : « Invalid result for tools/call: missing required resultType —
servers implementing protocol revision 2026-07-28 MUST include it ». Le hub rendait {"content": [...]} nu : OpenCode
rejetait CHAQUE appel d'outil, les delegues ne pouvaient ni executer ni mesurer (livrable DeepSeek job_0d4e96c9 =
copie de la base). tools/list etait deja habille (habiller_tools_list) ; tools/call ne l'etait pas."""
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE / "app") not in sys.path:
    sys.path.insert(0, str(RACINE / "app"))

import forge_mcp_protocole as proto  # noqa: E402


def test_tools_call_2026_porte_resulttype_complete():
    r = proto.habiller_tools_call("ok", True)
    assert r["resultType"] == "complete"
    assert r["content"] == [{"type": "text", "text": "ok"}]


def test_tools_call_2025_inchange():
    assert proto.habiller_tools_call("ok", False) == {"content": [{"type": "text", "text": "ok"}]}


def test_le_hub_n_emet_plus_de_resultat_tools_call_nu():
    src = (RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    assert not re.search(r'"result":\s*\{"content":\s*\[\{"type":\s*"text",\s*"text":\s*(res|r2)\}\]\}', src)
    assert "habiller_tools_call as _habiller_tc" in src
    assert src.count("_habiller_tc(") >= 2
