"""NR T1c : compaction sure (sauvegarde avant perte, reset au retry) + admission par profil."""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pytest  # noqa: E402

from app import forge_handoff as fh  # noqa: E402
from app import forge_lane_admission as la  # noqa: E402


@pytest.fixture(autouse=True)
def _isole(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_HANDOFF_SAVE_DIR", str(tmp_path / "handoff"))
    monkeypatch.delenv("LAFORGE_HANDOFF_COMPACT_LLM", raising=False)
    monkeypatch.delenv("LAFORGE_COMPACT_SUBGOAL_CLOSED", raising=False)
    monkeypatch.setattr(la, "_journaliser_refus", lambda *a, **k: None)


def _historique():
    return [{"role": "user", "content": "ancien A " * 400},
            {"role": "assistant", "content": "ancien B " * 400},
            {"role": "user", "content": "avant-dernier"},
            {"role": "assistant", "content": "dernier"}]


def _compacter(monkeypatch, messages):
    monkeypatch.setenv("LAFORGE_HANDOFF_COMPACT_CHARS", "100")
    return fh._compacter_pour_transfert(messages, fh.Agent(name="X", instructions=""))


# ── compaction sure ──────────────────────────────────────────────────────────

def test_compaction_sauvegarde_l_historique_complet_et_le_designe(monkeypatch):
    messages = _historique()
    res = _compacter(monkeypatch, messages)
    assert len(res) < len(messages)
    ref = res[0]["content"].split("handoff_ref=")[1].split()[0]
    assert fh.relire_avant_compaction(ref) == messages


def test_sauvegarde_impossible_interdit_la_compaction(monkeypatch, tmp_path):
    bloque = tmp_path / "fichier"
    bloque.write_text("x", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_HANDOFF_SAVE_DIR", str(bloque))
    messages = _historique()
    assert _compacter(monkeypatch, messages) == messages


def test_compaction_par_sous_but_sous_le_seuil_est_aussi_sauvegardee(monkeypatch):
    monkeypatch.setenv("LAFORGE_COMPACT_SUBGOAL_CLOSED", "1")
    messages = [{"role": "assistant", "content": "etape " * 20, "subgoal": "s", "subgoal_closed": True}]
    res = fh._compacter_pour_transfert(messages, fh.Agent(name="X", instructions=""))
    assert fh.relire_avant_compaction(res[0]["handoff_ref"]) == messages


def test_reference_inconnue_ou_hostile_rend_none():
    assert fh.relire_avant_compaction("0" * 16) is None
    assert fh.relire_avant_compaction("../../etc/passwd") is None


# ── reset de contexte au retry ───────────────────────────────────────────────

def _lancer(monkeypatch, reponses):
    vus: list = []

    def _tour(agent, messages, with_tools):
        vus.append([dict(m) for m in messages])
        return {"message": {"role": "assistant", "content": reponses[len(vus) - 1]}, "tool_calls": []}

    monkeypatch.setattr(fh, "_llm_round", _tour)
    monkeypatch.setattr(fh, "_augment_with_dynamic_tools", lambda a: a)
    ag = fh.Agent(name="a", instructions="i")
    fh.run_swarm(ag, "go", {"a": ag}, throttle_check=False,
                 garde=lambda s: (s == "OK", "motif-" + s[:4]))
    return vus


def test_chaque_retry_repart_d_un_contexte_sans_les_essais_rejetes(monkeypatch):
    un, deux = "UN__" + "x" * 3000, "DEUX" + "y" * 3000
    vus = _lancer(monkeypatch, [un, deux, "OK"])
    assert [len(v) for v in vus] == [1, 2, 2]
    assert vus[2][0] == {"role": "user", "content": "go"}
    assert "motif-DEUX" in vus[2][1]["content"] and "motif-UN__" not in vus[2][1]["content"]
    assert len(vus[2][1]["content"]) < 1000


def test_la_reponse_retiree_au_retry_reste_relisible_en_entier(monkeypatch):
    rejetee = "NON_" + "z" * 3000
    vus = _lancer(monkeypatch, [rejetee, "OK"])
    ref = vus[1][-1]["content"].split("handoff_ref=")[1].split("]")[0]
    assert fh.relire_avant_compaction(ref)[-1]["content"] == rejetee


def test_retry_sans_sauvegarde_possible_ne_perd_rien(monkeypatch, tmp_path):
    bloque = tmp_path / "fichier"
    bloque.write_text("x", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_HANDOFF_SAVE_DIR", str(bloque))
    vus = _lancer(monkeypatch, ["non", "OK"])
    assert [m["content"] for m in vus[1]][:2] == ["go", "non"]


# ── admission par profil ─────────────────────────────────────────────────────

SAINE = {"ram_pct": 40.0, "cpu_pct": 10.0, "ram_dispo_gb": 12.0}
CHARGEE = {"ram_pct": 88.0, "cpu_pct": 99.0, "ram_dispo_gb": 2.0}


def test_remote_wait_passe_la_ou_le_local_lourd_est_refuse():
    assert la.admettre_tache_lourde(True, 99, plafond=1, health=CHARGEE)["admit"] is False
    res = la.admettre_tache_lourde(True, 99, plafond=1, health=CHARGEE, profil="remote-wait")
    assert res["admit"] is True and res["lourde"] is False


@pytest.mark.parametrize("health", [
    {"degraded": True}, {}, {"cpu_pct": 1.0}, {"ram_pct": 99.0, "ram_dispo_gb": 0.2},
])
def test_remote_wait_reste_fail_closed_sur_la_ram(health):
    res = la.admettre_tache_lourde(True, 0, health=health, profil="remote-wait")
    assert res["admit"] is False and res["retry_after_s"] > 0


def test_control_n_est_jamais_refusee():
    res = la.admettre_tache_lourde(True, 99, plafond=1, health={"degraded": True}, classe="Control")
    assert res["admit"] is True


@pytest.mark.parametrize("en_vol, health", [
    (4, SAINE), (0, {"degraded": True}), (0, {"cpu_pct": 1.0}), (0, {"ram_pct": 40.0}),
    (0, CHARGEE), (0, {"ram_pct": 40.0, "cpu_pct": 99.0}), (0, "invalide"),
    (0, {"ram_pct": 40.0, "cpu_pct": 1.0, "ram_dispo_gb": float("nan")}),
])
def test_tout_refus_porte_un_retry_after_s_fini(en_vol, health):
    res = la.admettre_tache_lourde(True, en_vol, plafond=4, health=health)
    assert res["admit"] is False
    assert math.isfinite(res["retry_after_s"]) and res["retry_after_s"] > 0


def test_retry_after_s_croit_avec_le_depassement():
    def _delai(en_vol):
        return la.admettre_tache_lourde(True, en_vol, plafond=2, health=SAINE)["retry_after_s"]

    assert _delai(5) > _delai(2)
