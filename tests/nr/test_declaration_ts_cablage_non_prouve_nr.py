# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (P2) : hors Python, la preuve de code est une DECLARATION trouvee (regex jusqu'a
l'accolade), pas un cablage. La limite reste EXPLICITE : l'ancrage le dit, le bilan compte ces affirmations."""
import json
import re

from nokido_agent.app import forge_watch_agent as W

EXISTING = ("## 2. NOKIDO_EXISTING\n"
            "- [OBSERVED] le pont exporte relayer (source: tools/pont.ts:relayer)\n"
            "- [OBSERVED] Cadence regle le pouls (source: app/m.py:Cadence)\n"
            "## 3. EVIDENCE\n- [DECLARED] x (preuve: E1)\n")


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / "app" / "m.py").write_text("class Cadence:\n    def tick(self):\n        return 1\n", encoding="utf-8")
    (tmp_path / "tools" / "pont.ts").write_text("export function relayer(x: number) {\n  return x;\n}\n",
                                                encoding="utf-8")
    return tmp_path


def _juge(prompt, meta=None):
    out = []
    for bloc in re.split(r"(?m)(?=^AFFIRMATION \d+ :)", prompt):
        m = re.match(r"AFFIRMATION (\d+) :", bloc)
        if m:
            out.append({"n": int(m.group(1)), "verdict": "SUPPORTED",
                        "preuves": sorted(set(re.findall(r"\[(C\d+)\]", bloc))), "raison": "r"})
    return json.dumps(out)


def test_declaration_ts_dite_et_comptee(tmp_path):
    v = W.verifier_affirmations_code(EXISTING, racine=_racine(tmp_path), juge_fn=_juge, code_head="abc123")
    assert v["certifiees"] == 2, v
    l_ts = next(l for l in v["corps"].splitlines() if "relayer" in l)
    l_py = next(l for l in v["corps"].splitlines() if "Cadence" in l)
    assert "cablage non prouve" in l_ts and "cablage non prouve" not in l_py, v["corps"]
    assert v["declarations_seules"] == 1
