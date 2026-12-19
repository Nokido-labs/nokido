"""NR lot 2b — repli observe avant activation de l'interrupteur bloquant.

Isolation totale de forge_secrets (aucune source reelle, aucun secret reel).
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_agent_credential as AC  # noqa: E402
from app import forge_hub_client as HC  # noqa: E402
from app import forge_oauth_route as OAR  # noqa: E402
from app import forge_secrets as FS  # noqa: E402

FAKE_HMAC_SECRET = b"hmac-factice-lot2b-repli-observe-0123456789"  # gitleaks:allow
FAKE_STATIC_TOKEN = "tok-statique-factice-lot2b"  # gitleaks:allow
FAKE_MASTER_TOKEN = "tok-maitre-factice-lot2b"  # gitleaks:allow


def _both_modules(mod_app, nom_complet: str) -> list:
    """Retourne [app.X] et [nokido_agent.app.X] si ce dernier est importable."""
    mods = [mod_app]
    try:
        mod_na = __import__(f"nokido_agent.app.{nom_complet}", fromlist=[nom_complet])
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.split(".", 1)[0] != "nokido_agent":
            raise
    else:
        if mod_na is not mod_app:
            mods.append(mod_na)
    return mods


@pytest.fixture(autouse=True)
def _isoler_coffre_et_env(monkeypatch, tmp_path):
    """Isolation complete de forge_secrets (toutes sources coupees) et patch app.X + nokido_agent.app.X."""
    secrets_mods = _both_modules(FS, "forge_secrets")
    oar_mods = _both_modules(OAR, "forge_oauth_route")
    ac_mods = _both_modules(AC, "forge_agent_credential")
    hc_mods = _both_modules(HC, "forge_hub_client")

    for mod in secrets_mods:
        monkeypatch.setattr(mod, "_machine_vault", lambda _k: None)
        monkeypatch.setattr(mod, "_wcm", lambda _k: None)
        monkeypatch.setattr(mod, "_dotenv", lambda _k: None)
        monkeypatch.setattr(mod, "_coffre_reserve", lambda _k: None)
        monkeypatch.setattr(mod, "_coffre_test", lambda _k: None)
        monkeypatch.setattr(mod, "_cache", {})
        monkeypatch.setattr(mod, "_cache_miss", set())
        monkeypatch.setattr(mod, "_CACHE_TS", {})
        monkeypatch.setattr(mod, "_MISS_TS", {})
        monkeypatch.setattr(mod, "_SOURCE_DU_CACHE", {})
        monkeypatch.setattr(mod, "_ETAT_COFFRE_RESERVE", {})
        monkeypatch.setattr(mod, "_DEJA_JOURNALISE", set())
        monkeypatch.setattr(mod, "_OBSERVE", {})
        monkeypatch.setattr(mod, "OBSERVES_CLOISONNEMENT", [])
        monkeypatch.setattr(mod, "_COFFRE_BLOQUANT", tmp_path / "coffre_bloquant.json", raising=False)

    for mod_name in ("app.forge_machine_vault", "nokido_agent.app.forge_machine_vault"):
        mod = sys.modules.get(mod_name)
        if mod is not None:
            monkeypatch.setattr(mod, "vault_get", lambda _k: None, raising=False)
            monkeypatch.setattr(mod, "reserve_lire", lambda _k: (None, "ABSENT"), raising=False)

    cles_fixes = {
        "FORGE_MCP_TOKEN",
        "LAFORGE_ADMIN_TOKEN",
        "LAFORGE_SUPERVISOR_TOKEN",
        "LAFORGE_HUB_TOKEN",
        "NOKIDO_JOB_SUBJECT_TOKEN",
        "NOKIDO_JOB_ID",
        "NOKIDO_IDENTITE",
        "NOKIDO_JETON_COURT",
        "LAFORGE_AGENT",
    }
    for k in list(os.environ):
        if k.startswith(("VAULT_", "COFFRE_", "FORGE_TOKEN_", "NOKIDO_COFFRE_TEST")) or k in cles_fixes:
            monkeypatch.delenv(k, raising=False)

    for oar_mod in oar_mods:
        monkeypatch.setattr(oar_mod, "_secret", lambda: FAKE_HMAC_SECRET, raising=False)

    for ac_mod in ac_mods:
        monkeypatch.setattr(ac_mod, "_CACHE", {}, raising=False)
        monkeypatch.setattr(ac_mod, "_ETAT", {}, raising=False)
        monkeypatch.setattr(ac_mod, "_INJECTES", {}, raising=False)
        monkeypatch.setattr(ac_mod, "_echanger", lambda _agent, _secret: ("", 0.0), raising=False)

    journal_obs = tmp_path / "sandbox" / "workspace" / "coffre_repli_observe.jsonl"
    journal_portee = tmp_path / "sandbox" / "logs" / "echange_replis_portee.jsonl"
    for hc_mod in hc_mods:
        monkeypatch.setattr(hc_mod, "_JOURNAL_REPLI_OBSERVE", journal_obs, raising=False)
        monkeypatch.setattr(hc_mod, "_JOURNAL_REPLIS_PORTEE", journal_portee, raising=False)
        monkeypatch.setattr(hc_mod, "_ENV_TOKENS", {}, raising=False)

    yield tmp_path


def _preparer_env_test(monkeypatch, organe: str, portees: list[str], ttl: float = 120) -> str:
    env_tmp: dict[str, str] = {}
    jid = OAR.preparer_env_jeton_sujet(organe, portees, ttl=ttl, env=env_tmp)
    for k, v in env_tmp.items():
        monkeypatch.setenv(k, v)
    return jid


def _patch_interrupteur(monkeypatch, valeur: tuple):
    for mod in _both_modules(FS, "forge_secrets"):
        monkeypatch.setattr(mod, "_lire_interrupteur_bloquant", lambda v=valeur: v)


def _patch_get_secret(monkeypatch, mapping: dict[str, str]):
    for mod in _both_modules(FS, "forge_secrets"):
        monkeypatch.setattr(mod, "get_secret", lambda k, m=mapping: m.get(k))


def _patch_urlopen_ok(monkeypatch, appels: list):
    class _FakeResp:
        def __init__(self, payload: dict):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _fake_urlopen(req, timeout=5.0):
        appels.append(dict(req.header_items()))
        return _FakeResp({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"text": "ok"}]}})

    monkeypatch.setattr(HC.urllib.request, "urlopen", _fake_urlopen)


def test_interrupteur_eteint_repli_autorise_et_compte_jsonl(monkeypatch, tmp_path, caplog):
    _patch_interrupteur(monkeypatch, (None, "absent"))
    _patch_get_secret(monkeypatch, {"FORGE_TOKEN_POST_COMMIT": FAKE_STATIC_TOKEN})

    _preparer_env_test(monkeypatch, "POST_COMMIT", ["rag:index"], ttl=120)
    for hc_mod in _both_modules(HC, "forge_hub_client"):
        monkeypatch.setattr(hc_mod, "_echange_arme", lambda: True)
        monkeypatch.setattr(hc_mod.HubClient, "_echanger_portee", lambda self, portee: None)

    appels = []
    _patch_urlopen_ok(monkeypatch, appels)

    client = HC.HubClient(agent="POST_COMMIT")
    with caplog.at_level(logging.WARNING):
        rep = client.tool("hub", {"action": "whoami"})

    assert rep == "ok"
    assert len(appels) == 1
    assert appels[0].get("Authorization") == f"Bearer {FAKE_STATIC_TOKEN}"

    journal_obs = tmp_path / "sandbox" / "workspace" / "coffre_repli_observe.jsonl"
    assert journal_obs.exists()
    lignes = [json.loads(l) for l in journal_obs.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lignes) == 1
    rec = lignes[0]
    assert isinstance(rec["ts"], (int, float))
    assert rec["agent"] == "POST_COMMIT"
    assert rec["portée"] == "hub:whoami"
    assert rec["jeton_id"] == "POST_COMMIT"
    assert rec["motif"] == "interrupteur_off"
    brut_journal = journal_obs.read_text(encoding="utf-8")
    assert FAKE_STATIC_TOKEN not in brut_journal
    assert os.environ["NOKIDO_JOB_SUBJECT_TOKEN"] not in brut_journal

    msgs = [r.getMessage() for r in caplog.records]
    assert any("repli statique autorisé (interrupteur éteint)" in m for m in msgs)
    assert not any("repli sur le chemin actuel (coffre)" in m for m in msgs)
    assert not any("aucun repli statique" in m for m in msgs)
    assert not any("appel perdu – repli bloqué" in m for m in msgs)


def test_interrupteur_actif_bloque_sans_repli_ni_jsonl(monkeypatch, tmp_path, caplog):
    _patch_interrupteur(monkeypatch, ({"identite"}, "actif"))
    lectures_interdites: list[str] = []

    def _interdit(cle: str, *a, **k):
        lectures_interdites.append(cle)
        raise AssertionError(f"lecture interdite de {cle}")

    for mod in _both_modules(FS, "forge_secrets"):
        monkeypatch.setattr(mod, "get_secret", _interdit)

    _preparer_env_test(monkeypatch, "POST_COMMIT", ["rag:index"], ttl=120)
    for hc_mod in _both_modules(HC, "forge_hub_client"):
        monkeypatch.setattr(hc_mod, "_echange_arme", lambda: True)
        monkeypatch.setattr(hc_mod.HubClient, "_echanger_portee", lambda self, portee: None)

    appels = []
    _patch_urlopen_ok(monkeypatch, appels)

    client = HC.HubClient(agent="POST_COMMIT")
    with caplog.at_level(logging.WARNING):
        rep = client.tool("hub", {"action": "whoami"})

    assert rep is None
    assert appels == []
    assert lectures_interdites == []
    assert "appel perdu – repli bloqué" in client.derniere_erreur

    journal_obs = tmp_path / "sandbox" / "workspace" / "coffre_repli_observe.jsonl"
    assert not journal_obs.exists()

    msgs = [r.getMessage() for r in caplog.records]
    assert any("appel perdu – repli bloqué" in m for m in msgs)
    assert not any("repli sur le chemin actuel (coffre)" in m for m in msgs)
    assert not any("repli statique autorisé (interrupteur éteint)" in m for m in msgs)

    with pytest.raises(RuntimeError):
        client._jeton_courant()


def test_lecture_dynamique_sans_cache_bascule_en_live(monkeypatch, tmp_path):
    etat_courant = {"val": (None, "absent")}
    for mod in _both_modules(FS, "forge_secrets"):
        monkeypatch.setattr(mod, "_lire_interrupteur_bloquant", lambda: etat_courant["val"])

    _patch_get_secret(
        monkeypatch,
        {"FORGE_TOKEN_POST_COMMIT": FAKE_STATIC_TOKEN, "FORGE_MCP_TOKEN": FAKE_MASTER_TOKEN},
    )
    _preparer_env_test(monkeypatch, "POST_COMMIT", ["rag:index"], ttl=120)
    for hc_mod in _both_modules(HC, "forge_hub_client"):
        monkeypatch.setattr(hc_mod, "_echange_arme", lambda: True)
        monkeypatch.setattr(hc_mod.HubClient, "_echanger_portee", lambda self, portee: None)

    appels = []
    _patch_urlopen_ok(monkeypatch, appels)

    client = HC.HubClient(agent="POST_COMMIT")
    # 1. Eteint -> repli autorise
    assert client.tool("hub", {"action": "whoami"}) == "ok"
    assert AC.jeton_pour("POST_COMMIT") == FAKE_STATIC_TOKEN
    assert AC._statique("POST_COMMIT") == FAKE_STATIC_TOKEN
    ent_off = HC.entetes_organe("POST_COMMIT", "POST", "http://127.0.0.1:8766/mcp", "hub:whoami")
    assert ent_off.get("Authorization") == f"Bearer {FAKE_STATIC_TOKEN}"

    # 2. Active en live sans recreer le client -> bloque immediatement (aucun cache)
    etat_courant["val"] = ({"identite"}, "actif")
    assert client.tool("hub", {"action": "whoami"}) is None
    assert AC.jeton_pour("POST_COMMIT") == ""
    assert AC.jeton_hub("POST_COMMIT") == ""
    assert AC._statique("POST_COMMIT") == ""
    ent_on = HC.entetes_organe("POST_COMMIT", "POST", "http://127.0.0.1:8766/mcp", "hub:whoami")
    assert "Authorization" not in ent_on


def test_import_forge_hub_client_hors_bac_sans_nameerror(monkeypatch):
    """NR : recharger forge_hub_client hors bac (avec ou sans NOKIDO_JOB_SUBJECT_TOKEN) ne doit lever aucun NameError."""
    monkeypatch.setenv("NOKIDO_COMPTES_BAC", "compte_hors_bac_inexistant")

    # 1. Sans NOKIDO_JOB_SUBJECT_TOKEN : _resolution_au_chargement() appelle _resoudre_jeton() -> _repli_bloque()
    monkeypatch.delenv("NOKIDO_JOB_SUBJECT_TOKEN", raising=False)
    mod = importlib.reload(HC)
    assert callable(mod._repli_bloque)

    # 2. Avec NOKIDO_JOB_SUBJECT_TOKEN present hors bac : aucune exception
    _preparer_env_test(monkeypatch, "POST_COMMIT", ["rag:index"], ttl=120)
    mod = importlib.reload(HC)
    assert mod._TOKEN_SRC == "jeton_sujet_present"
