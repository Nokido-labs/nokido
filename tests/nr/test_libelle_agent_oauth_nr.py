"""23/11 owner : « les oauth devraient porter leur nom sinon c'est pas lisible visuellement en mode graphique (ou a
defaut une correspondance au nom du LLM et son canal de provenance) ». /forge/network affichait
`OAUTH_nkc_nB_cVTqrBw29x1NEtsQlr_-o`. Le nom existe DEJA dans config/agent_identities.json (note de consentement :
« client 'Claude Code' », surface) : l'evenement porte `agent_label` lu de ce registre ; inconnu -> l'id tel quel."""
# pylint: disable=wrong-import-position,import-error
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_network_logger as N  # noqa: E402


def _registre(tmp_path, monkeypatch):
    f = tmp_path / "agent_identities.json"
    f.write_text(json.dumps({"agents": {
        "OAUTH_NKC_ABCD1234": {"surface": "interactive", "channel": "HTTP_DIRECT",
                               "_note": "consentement owner au tray 2026-11-03 : client 'Claude Code', redirect local"},
        "OAUTH_NKC_AGY_HEADLESS_1": {"surface": "headless", "channel": "HTTP_DIRECT", "_note": "pre-inscrire nommes"},
    }}), encoding="utf-8")
    monkeypatch.setattr(N, "_REGISTRE_IDENTITES", f)
    N._LIBELLES.clear()


def test_client_oauth_porte_son_nom_et_sa_surface(tmp_path, monkeypatch):
    _registre(tmp_path, monkeypatch)
    lib = N.libelle_agent("OAUTH_nkc_abcd1234")
    assert "Claude Code" in lib and "interactive" in lib, lib


def test_libelle_porte_la_famille_llm_et_le_canal_de_provenance(tmp_path, monkeypatch):
    # 23/11 owner : « une correspondance a son nom llm et provenance pour bien l'identifier »
    _registre(tmp_path, monkeypatch)
    lib = N.libelle_agent("OAUTH_nkc_abcd1234")
    assert "Claude" in lib.replace("Claude Code", ""), lib   # famille du modele, pas seulement le nom du client
    assert "HTTP_DIRECT" in lib, lib                          # canal de provenance du registre


def test_client_pre_inscrit_nomme_par_son_identifiant(tmp_path, monkeypatch):
    _registre(tmp_path, monkeypatch)
    lib = N.libelle_agent("OAUTH_nkc_agy_headless_1")
    assert "AGY" in lib.upper() and "headless" in lib, lib


def test_agent_inconnu_garde_son_id(tmp_path, monkeypatch):
    _registre(tmp_path, monkeypatch)
    assert N.libelle_agent("TRAY") == "TRAY"


def test_evenement_porte_le_libelle(tmp_path, monkeypatch):
    _registre(tmp_path, monkeypatch)
    monkeypatch.setattr(N, "_get_audit", lambda: None)
    ev = N.net_log(N.NetworkChannel.HTTP_DIRECT, N.Direction.IN, tool="nr", agent="OAUTH_nkc_abcd1234", ring=1)
    assert "Claude Code" in (ev.get("agent_label") or ""), ev.get("agent_label")
