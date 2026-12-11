"""NR -- la coagulation trie un arriere d'embeddings remis par le pouls en remediation, JAMAIS en escalade.

17/11 : le pouls n'escalade plus `embed_backlog` seul (alerte owner #718, e82f68c1b) et le remet a la
coagulation. Son tri par mots du blob dependait des `warns` : « phantom_services » contient « service »
-> escalade -> la meme alerte revenait a l'owner par un autre chemin. Chemin reel : `_triage`.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _coag():
    spec = importlib.util.spec_from_file_location("nr_coag_digestion", ROOT / "tools/forge_coagulation.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _ev(embolies, warns):
    msg = "[ANTI-EMBOLIE] EMBOLIE — embolies=%s warns=%s" % (embolies, warns)
    return {"kind": "organ_pulse:heartbeat", "severity": "high", "payload": {"embolies": embolies, "msg": msg}}


def test_arriere_seul_est_remedie_meme_avec_un_warn_service():
    voie, _raison = _coag()._triage(_ev(["embed_backlog"], ["phantom_services", "ram"]))
    assert voie == "heal"


def test_absence_et_digestion_sont_soignees_par_le_corps():
    voie, _raison = _coag()._triage(_ev(["embed_backlog", "mute_ports"], []))
    assert voie == "soin"


def test_un_blocage_reel_n_est_pas_absorbe():
    voie, _raison = _coag()._triage(_ev(["event_loop"], ["phantom_services"]))
    assert voie == "escalate"
