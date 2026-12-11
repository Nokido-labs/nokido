# -*- coding: utf-8 -*-
"""NR lot cache proxy / troncature headless / releve cache (enquete 2026-12-09)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_prompt_cache as C  # noqa: E402
import forge_persona_engine as P  # noqa: E402
import forge_task_executor as T  # noqa: E402


def _nu(msgs):
    """Messages sans cache_control, texte a plat : ce que le modele voit."""
    out = []
    for m in msgs:
        c = m["content"]
        if isinstance(c, list):
            c = "".join(b["text"] for b in c)
        out.append((m["role"], c))
    return out


def test_prefixe_stable_sur_5_tours_et_point_d_arret_sur_assistant(monkeypatch):
    monkeypatch.setattr(C, "CACHE_ENABLED", True)
    fil, precedent = [], None
    for n in range(5):
        envoye = C.build_cached_messages(copy.deepcopy(fil), "q%d [RAG variable %d]" % (n, n))
        vu = _nu(envoye)
        if precedent is not None:  # le prefixe du tour N+1 commence par TOUT le tour N, octet pour octet
            assert vu[:len(precedent)] == precedent
        precedent = vu
        fil.append({"role": "user", "content": vu[-1][1]})
        fil.append({"role": "assistant", "content": "r%d" % n})
        if len(fil) >= 4:
            marques = [m for m in C.build_cached_messages(copy.deepcopy(fil), "x")
                       if isinstance(m["content"], list)]
            assert len(marques) == 1 and marques[0]["role"] == "assistant"
            # le dernier tour (variable) n'est jamais marque
            assert isinstance(C.build_cached_messages(copy.deepcopy(fil), "x")[-1]["content"], str)


def test_pas_de_point_d_arret_sous_4_messages(monkeypatch):
    monkeypatch.setattr(C, "CACHE_ENABLED", True)
    fil = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    assert all(isinstance(m["content"], str) for m in C.build_cached_messages(fil, "c"))


def test_systeme_fige_sans_contenu_variable(monkeypatch):
    moteur = P.PersonaEngine()
    monkeypatch.setattr(moteur, "_token_budget_directive", lambda: "BUDGET_VARIABLE")
    monkeypatch.setattr(moteur, "_mood_directive", lambda: "HUMEUR_VARIABLE")
    fige = moteur.build_system_prompt("laforge", dynamic=False)
    assert "BUDGET_VARIABLE" not in fige and "HUMEUR_VARIABLE" not in fige
    assert fige == moteur.build_system_prompt("laforge", dynamic=False)
    # negatif : le volet variable existe bel et bien, mais en queue
    assert "BUDGET_VARIABLE" in moteur.build_system_prompt("laforge")
    assert "BUDGET_VARIABLE" in moteur.dynamic_tail() and "HUMEUR_VARIABLE" in moteur.dynamic_tail()


def _res(**kw):
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, **kw})


def test_troncature_max_tokens_est_tronque_et_end_turn_est_succes():
    assert T._limite_de_tours(_res(stop_reason="max_tokens")) == "TRONQUE"
    assert T._limite_de_tours(_res(stop_reason="end_turn")) is None
    assert T._limite_de_tours(_res()) is None


def test_sortie_maximale_fixee_pour_l_enfant():
    cfg = json.loads((RACINE / "config" / "claude_headless_settings.json").read_text(encoding="utf-8"))
    assert cfg["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "64000"


def test_releve_cache_illisible_quand_le_champ_manque():
    assert T._releve_cache_claude(_res(usage={"input_tokens": 3})) == "ILLISIBLE"
    assert T._releve_cache_claude("pas du json") == "ILLISIBLE"
    r = T._releve_cache_claude(_res(usage={"cache_read_input_tokens": 90, "cache_creation_input_tokens": 10}))
    assert r["cache_read"] == 90 and abs(r["part_lue"] - 0.9) < 1e-9
