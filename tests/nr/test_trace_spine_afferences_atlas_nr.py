"""NR 07/12 -- Atlas vivant des communications, lot 2 : les appels d'outils PAR AGENT entrent au relais sous contrat.

La colonne (`forge_trace_spine`) relayait event_bus_replay et promcp_tool_metrics, mais ni `logs/actes_agents.jsonl`
(qui appelle quel outil, statut, latence) ni `sandbox/logs/mcp_clients.jsonl` (methodes MCP par client) : l'Atlas
aurait du les lire EN DIRECT, hors contrat de provenance. Horloges MESUREES le 07/12 (job_5daef1e5c617) :
actes_agents = ISO naif en heure LOCALE (ecart -1 s ; en utc +3599 s), mcp_clients = epoch_s.
OPSEC : actes_agents porte `extrait` / `reponse` (contenu des appels) -> exclus du relais par CONTRAT, jamais recopies.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_trace_spine as T  # noqa: E402


def test_les_deux_nerfs_sont_raccordes_et_sous_contrat():
    assert T.AFFERENCES["actes_agents"] == ("jsonl", "logs/actes_agents.jsonl")
    assert T.AFFERENCES["mcp_clients"] == ("jsonl", "sandbox/logs/mcp_clients.jsonl")
    assert T.REGISTRE["actes_agents"].horloge == "iso_naif" and T.REGISTRE["actes_agents"].repere == "local"
    assert T.REGISTRE["mcp_clients"].horloge == "epoch_s"


def test_le_contenu_des_appels_n_entre_jamais_au_relais():
    brut = {"ts": "2026-12-07T21:05:47", "agent": "OAUTH_x", "outil": "run", "action": "job_status", "sens": "REPONSE",
            "statut": "OK", "latence_ms": 12, "extrait": "contenu prive", "reponse": "contenu prive", "longueur_recue": 9}
    evt, raison = T.ingerer("actes_agents", brut)
    assert raison == "" and evt is not None
    assert "extrait" not in evt["data"] and "reponse" not in evt["data"]
    assert evt["data"]["outil"] == "run" and evt["data"]["latence_ms"] == 12


def test_horloge_locale_normalisee_en_utc():
    from datetime import datetime
    evt, _ = T.ingerer("actes_agents", {"ts": "2026-12-07T21:05:47", "outil": "run"})
    assert abs(evt["ts"] - datetime(2026, 12, 7, 21, 5, 47).timestamp()) < 1e-6


def test_mcp_clients_epoch_et_session_causale():
    evt, raison = T.ingerer("mcp_clients", {"ts": 1796668668.06, "agent": "NOD", "methode": "tools/call",
                                            "session_id": "s1"})
    assert raison == "" and evt["ts"] == 1796668668.06 and evt.get("session_id") == "s1"


def test_producteurs_existants_inchanges_sans_exclusion():
    assert T.REGISTRE["event_bus_replay"].champs_exclus == ()
    evt, _ = T.ingerer("event_bus_replay", {"ts": "2026-12-07T20:00:00", "topic": "tool.run.end", "extrait": "x"})
    assert evt["data"]["extrait"] == "x"
