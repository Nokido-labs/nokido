# -*- coding: utf-8 -*-
"""NR canari 06/12 (wj_85270bf503, choix owner « jury juge aussi la pertinence ») : la fiche « dechargement memoire
des modeles » citait _module_github_app et _module_oauth_route -- le jury du code certifiait qu'ils EXISTENT, pas
qu'ils ont un rapport avec la veille. Le jury recoit le THEME ; HORS_SUJET (jury d'accord) = affirmation RETIREE de
la fiche, comptee et tracee ; jamais certifiee."""
import json
import re

from nokido_agent.app import forge_watch_agent as W

EXISTING = ("## 2. NOKIDO_EXISTING\n"
            "- [OBSERVED] Cadence regle le pouls (source: app/m.py:1)\n"
            "- [OBSERVED] le module github existe (source: app/g.py:1)\n"
            "## 3. EVIDENCE\n- [DECLARED] x (preuve: E1)\n")


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "m.py").write_text("class Cadence:\n    def tick(self):\n        return 1\n", encoding="utf-8")
    (tmp_path / "app" / "g.py").write_text("def _module_github_app():\n    return 1\n", encoding="utf-8")
    return tmp_path


def _juge(prompts):
    def j(prompt, meta=None):
        prompts.append(prompt)
        out = []
        for bloc in re.split(r"(?m)(?=^AFFIRMATION \d+ :)", prompt):
            m = re.match(r"AFFIRMATION (\d+) :", bloc)
            if m:
                v = "HORS_SUJET" if "github" in bloc.split("\n")[0] else "SUPPORTED"
                out.append({"n": int(m.group(1)), "verdict": v, "preuves": sorted(set(re.findall(r"\[(C\d+)\]", bloc))),
                            "raison": "faux juge"})
        return json.dumps(out)
    return j


def test_hors_sujet_retire_et_compte(tmp_path):
    prompts = []
    v = W.verifier_affirmations_code(EXISTING, racine=_racine(tmp_path), juge_fn=_juge(prompts), code_head="abc123",
                                     theme="dechargement memoire des modeles locaux")
    assert "dechargement memoire des modeles locaux" in prompts[0] and "HORS_SUJET" in prompts[0]
    assert v["hors_sujet"] == 1 and v["certifiees"] == 1, v
    assert "github" not in v["corps"] and "Cadence regle le pouls" in v["corps"]


def test_sans_theme_comportement_inchange(tmp_path):
    prompts = []
    v = W.verifier_affirmations_code(EXISTING, racine=_racine(tmp_path), juge_fn=_juge(prompts), code_head="abc123")
    assert "THEME DE LA VEILLE" not in prompts[0] and v.get("hors_sujet", 0) == 0
