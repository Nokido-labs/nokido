"""21/11 (owner : « OAUTH_NKC_MAMMOUTH_HEADLESS_1 porte bien son nom, pourquoi pas les autres ? » ; choix : pre-inscrire
nommes). Les slots headless Codex et AGY s'inscrivaient par DCR (RFC 7591) : identifiant aleatoire illisible
(OAUTH_NKC_RZHE...), qui change a chaque re-inscription. Ils portent desormais un client PUBLIC PRE-INSCRIT a identifiant
stable et lisible, PROPRE AU SLOT (jamais partage : un slot = un client, owner 7/11), ring 1 au registre, et leur profil
impose ce client_id. Ce NR casse si un profil retombe en DCR ou si deux slots partagent un client.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app import forge_oauth_clients as C  # noqa: E402
from app import forge_oauth_route as R  # noqa: E402
import forge_task_executor as T  # noqa: E402

try:
    import tomllib
except ImportError:  # pragma: no cover - Python < 3.11
    tomllib = None

SLOTS = {"nkc_codex_headless_1": "codex", "nkc_agy_headless_1": "agy"}


def _cherche(noeud, cle):
    if isinstance(noeud, dict):
        if cle in noeud:
            return noeud[cle]
        for v in noeud.values():
            r = _cherche(v, cle)
            if r is not None:
                return r
    return None


def test_clients_headless_preinscrits_publics():
    c = C.clients_preinscrits(config_surfaces={})
    for cid in SLOTS:
        assert cid in c, "%s absent de CLIENTS_PREINSCRITS : le slot retombe en DCR" % cid
        assert c[cid]["preinscrit"] is True
        assert c[cid]["token_endpoint_auth_method"] == "none"
    assert R._bouclage(c["nkc_codex_headless_1"]["redirect_uris"][0]) is not None
    assert c["nkc_agy_headless_1"]["redirect_uris"] == ["https://antigravity.google/oauth-callback"]


def test_registre_ring1_surface_headless():
    reg = json.loads((ROOT / "config" / "agent_identities.json").read_text(encoding="utf-8"))
    for cid in SLOTS:
        ident = _cherche(reg, "OAUTH_" + cid.upper())
        assert ident is not None, "identite OAUTH_%s absente du registre" % cid.upper()
        assert ident["ring"] == 1 and ident["surface"] == "headless" and ident["kind"] == "oauth_client"


@pytest.mark.skipif(tomllib is None, reason="tomllib requis")
def test_profil_codex_impose_le_client_du_slot():
    d1 = tomllib.loads(T._config_profil_codex("1"))
    d2 = tomllib.loads(T._config_profil_codex("2"))
    o1 = d1["mcp_servers"]["nokido-oauth"]["oauth"]
    assert o1["client_id"] == "nkc_codex_headless_1"
    assert d2["mcp_servers"]["nokido-oauth"]["oauth"]["client_id"] == "nkc_codex_headless_2"
    assert d1["mcp_oauth_callback_port"] != d2["mcp_oauth_callback_port"]
    inscrites = C.clients_preinscrits(config_surfaces={})["nkc_codex_headless_1"]["redirect_uris"]
    assert R._redirection_inscrite(o1["callback_url"], inscrites)
    assert ":%d/" % d1["mcp_oauth_callback_port"] in o1["callback_url"]
    assert T._config_profil_codex() == T._config_profil_codex("1")


def test_env_des_slots_reecrit_le_client_du_meme_slot(tmp_path, monkeypatch):
    """_env_codex / _env_agy reecrivent le profil a chaque delegation : sans le slot, un slot 2 recevait le client
    du slot 1 (deux slots = une identite, interdit owner 7/11)."""
    monkeypatch.setattr(T, "_profil_codex", lambda slot=None: tmp_path / ("codex_%s" % (slot or "1")))
    monkeypatch.setattr(T, "_profil_agy", lambda slot=None: tmp_path / ("agy_%s" % (slot or "1")))
    for fn in (T._env_codex, T._env_agy):
        with pytest.raises(T.SlotHeadlessNonAutorise):
            fn("2")
    assert 'client_id = "nkc_codex_headless_2"' in (tmp_path / "codex_2" / "config.toml").read_text(encoding="utf-8")
    agy = json.loads((tmp_path / "agy_2" / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert agy["mcpServers"]["nokido-oauth"]["oauth"]["clientId"] == "nkc_agy_headless_2"


def test_profil_agy_impose_le_client_du_slot_sans_secret():
    s1 = json.loads(T._config_profil_agy("1"))["mcpServers"]["nokido-oauth"]
    s2 = json.loads(T._config_profil_agy("2"))["mcpServers"]["nokido-oauth"]
    assert s1["oauth"] == {"clientId": "nkc_agy_headless_1"}
    assert s2["oauth"]["clientId"] == "nkc_agy_headless_2"
    assert T._config_profil_agy() == T._config_profil_agy("1")
