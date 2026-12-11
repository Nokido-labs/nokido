"""NR lot 2b — jeton de sujet injecte par le lanceur hote, fin des replis statiques, fail-closed.

Isolation totale de forge_secrets (aucune source reelle, aucun secret reel).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_agent_credential as AC  # noqa: E402
from app import forge_hub_client as HC  # noqa: E402
from app import forge_job_runner as JR  # noqa: E402
from app import forge_oauth_route as OAR  # noqa: E402
from app import forge_sandbox_exec as SE  # noqa: E402
from app import forge_secrets as FS  # noqa: E402
from app import forge_token_exchange as TX  # noqa: E402


ORGANES_ATTENDUS = (
    "POST_COMMIT",
    "SUPERVISOR_CTL",
    "CI_REFERENCE",
    "RSS_WATCHER",
    "ROADMAP_KEEPER",
    "MCP_STDIO_BRIDGE",
    "TASK_EXECUTOR",
    "SELF_PATCHER",
)

FAKE_SECRET = b"hmac-factice-lot2b-nr-0123456789abcdef"


@pytest.fixture(autouse=True)
def _isoler_sources_et_secrets(monkeypatch):
    """Coupe toutes les sources de forge_secrets et les variables d'environnement sensibles."""
    secrets_mods = [FS]
    oar_mods = [OAR]
    ac_mods = [AC]
    try:
        import nokido_agent.app.forge_secrets as _na_fs
        import nokido_agent.app.forge_oauth_route as _na_oar
        import nokido_agent.app.forge_agent_credential as _na_ac
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.split(".", 1)[0] != "nokido_agent":
            raise
    else:
        secrets_mods.append(_na_fs)
        oar_mods.append(_na_oar)
        ac_mods.append(_na_ac)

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
        monkeypatch.setattr(oar_mod, "_secret", lambda: FAKE_SECRET, raising=False)

    for ac_mod in ac_mods:
        monkeypatch.setattr(ac_mod, "_CACHE", {}, raising=False)
        monkeypatch.setattr(ac_mod, "_ETAT", {}, raising=False)
        monkeypatch.setattr(ac_mod, "_INJECTES", {}, raising=False)


def _preparer_env_test(monkeypatch, organe: str, portees: list[str], ttl: float = 120) -> str:
    env_tmp: dict[str, str] = {}
    jid = OAR.preparer_env_jeton_sujet(organe, portees, ttl=ttl, env=env_tmp)
    for k, v in env_tmp.items():
        monkeypatch.setenv(k, v)
    return jid


def test_sujets_organes_declares_et_emission_minimale():
    now = 1_700_000_000.0
    for org in ORGANES_ATTENDUS:
        assert org in OAR.POLITIQUE_DEFAUT
        pol = OAR.POLITIQUE_DEFAUT[org]
        assert pol["ring"] == 3
        assert pol["scopes"]
        jeton = JR.emettre_jeton_sujet(org, [pol["scopes"][0]], 120, now=now)
        charge = TX.lire_jeton(jeton, OAR._secret(), now=now + 10)
        assert charge is not None
        assert charge["ident"] == org
        assert charge["scopes"] == [pol["scopes"][0]]
        assert charge["exp"] - charge["iat"] == pytest.approx(120.0)


def test_emission_fail_closed_sur_entrees_invalides(monkeypatch):
    with pytest.raises(RuntimeError):
        OAR.emettre_jeton_sujet("ORGANE_INCONNU", ["ask:appel"], 60)
    with pytest.raises(RuntimeError):
        OAR.emettre_jeton_sujet("POST_COMMIT", ["task:assign"], 60)
    with pytest.raises(RuntimeError):
        OAR.emettre_jeton_sujet("POST_COMMIT", [], 60)
    with pytest.raises(RuntimeError):
        OAR.emettre_jeton_sujet("POST_COMMIT", ["rag:index"], 0)

    monkeypatch.setattr(OAR, "_secret", lambda: b"")
    with pytest.raises(RuntimeError):
        OAR.emettre_jeton_sujet("POST_COMMIT", ["rag:index"], 60)


def test_echange_respecte_portees_du_jeton_sujet():
    now = 1_700_000_000.0
    jeton = OAR.emettre_jeton_sujet("ROADMAP_KEEPER", ["task:assign"], 120, job_id="job_rk_1", now=now)
    jwk = {"kty": "EC", "crv": "P-256", "x": "abc", "y": "def"}

    ok = TX.echanger(
        TX.GRANT_TYPE,
        jeton,
        TX.TYPE_JOB,
        "job_rk_1",
        "hub",
        "task:assign",
        jwk,
        OAR.POLITIQUE_DEFAUT,
        OAR._secret(),
        mode="bloquant",
        now=now + 5,
    )
    assert ok["ok"] is True

    refus = TX.echanger(
        TX.GRANT_TYPE,
        jeton,
        TX.TYPE_JOB,
        "job_rk_1",
        "hub",
        "task:status",
        jwk,
        OAR.POLITIQUE_DEFAUT,
        OAR._secret(),
        mode="bloquant",
        now=now + 5,
    )
    assert refus["ok"] is False
    assert refus["corps"]["error"] == "invalid_scope"


def test_lanceurs_injectent_jeton_sujet(monkeypatch):
    env: dict[str, str] = {}
    jid = SE._jeton_de_job_pour_bac(
        SE.USER_OFFLINE,
        env,
        'python "tools/forge_roadmap_keeper.py"',
        60,
        "rid123",
        emettre=OAR.emettre_pour_job,
    )
    assert jid == "sbx_rid123"
    assert env["NOKIDO_JOB_ID"] == "sbx_rid123"
    charge = TX.lire_jeton(env["NOKIDO_JOB_SUBJECT_TOKEN"], OAR._secret())
    assert charge is not None and charge["ident"] == "ROADMAP_KEEPER"

    from tools import ci_local as CI
    from tools import forge_post_commit as PC

    env_ci: dict[str, str] = {}
    CI._injecter_jeton_sujet_ci(env=env_ci, ttl=90.0)
    assert env_ci.get("NOKIDO_JOB_SUBJECT_TOKEN")
    assert env_ci.get("NOKIDO_JOB_ID")
    assert TX.lire_jeton(env_ci["NOKIDO_JOB_SUBJECT_TOKEN"], OAR._secret())["ident"] == "CI_REFERENCE"

    monkeypatch.setenv("NOKIDO_JOB_SUBJECT_TOKEN", "")
    monkeypatch.delenv("NOKIDO_JOB_SUBJECT_TOKEN", raising=False)
    monkeypatch.setenv("NOKIDO_JOB_ID", "")
    monkeypatch.delenv("NOKIDO_JOB_ID", raising=False)
    PC._injecter_jeton_sujet()
    assert os.environ.get("NOKIDO_JOB_SUBJECT_TOKEN")
    assert TX.lire_jeton(os.environ["NOKIDO_JOB_SUBJECT_TOKEN"], OAR._secret())["ident"] == "POST_COMMIT"


def test_hub_client_et_credential_aucun_repli_statique_si_jeton_present(monkeypatch):
    import importlib

    for mod_name in ("app.forge_secrets", "nokido_agent.app.forge_secrets"):
        try:
            mod = importlib.import_module(mod_name)
        except ModuleNotFoundError as exc:
            if exc.name and exc.name.split(".", 1)[0] != "nokido_agent":
                raise
        else:
            monkeypatch.setattr(mod, "_lire_interrupteur_bloquant", lambda: ({"identite"}, "actif"))

    lectures_interdites: list[str] = []

    def _interdit(key: str, *a, **k):
        lectures_interdites.append(key)
        raise AssertionError(f"lecture interdite de {key}")

    monkeypatch.setattr(FS, "get_secret", _interdit)
    monkeypatch.setattr(HC, "_resoudre_jeton", lambda agent: _interdit(f"FORGE_TOKEN_{agent}"))

    _preparer_env_test(monkeypatch, "POST_COMMIT", ["rag:index"], ttl=120)
    monkeypatch.setattr(HC, "_echange_arme", lambda: True)
    monkeypatch.setattr(HC.HubClient, "_echanger_portee", lambda self, portee: None)

    import getpass
    assert HC._resolution_au_chargement() == ("", "jeton_sujet_present")
    assert HC._resolution_au_chargement({"NOKIDO_COMPTES_BAC": getpass.getuser()}) == ("", "bac_sans_lecture_import")

    client = HC.HubClient(agent="POST_COMMIT")
    rep = client.tool("rag", {"action": "index"})
    assert rep is None
    assert "echange" in client.derniere_erreur
    assert lectures_interdites == []

    with pytest.raises(RuntimeError):
        client._jeton_courant()

    ent = HC.entetes_organe("POST_COMMIT", "POST", "http://127.0.0.1:8766/mcp", "rag:index")
    assert "Authorization" not in ent
    assert AC.jeton_pour("POST_COMMIT") == ""
    assert AC.jeton_hub("POST_COMMIT") == ""
    assert AC._statique("POST_COMMIT") == ""
    assert lectures_interdites == []


def test_observer_lecture_cloisonnee_fail_closed_si_interrupteur_actif(monkeypatch, tmp_path):
    bloquant = tmp_path / "coffre_bloquant.json"
    bloquant.write_text(json.dumps({"genres": ["identite"]}), encoding="utf-8")
    monkeypatch.setattr(FS, "_COFFRE_BLOQUANT", bloquant)
    monkeypatch.setattr(FS, "_JOURNAL_OBSERVATIONS", tmp_path / "obs.jsonl")
    monkeypatch.setattr(FS, "_compte_du_jeton", lambda: (_ for _ in ()).throw(RuntimeError("sonda cassee")))

    with pytest.raises(PermissionError, match="BLOQUE"):
        FS.observer_lecture_cloisonnee("FORGE_TOKEN_CLAUDE")

    # Genre non bloque : ne leve pas
    assert FS.observer_lecture_cloisonnee("GROQ_API_KEY") == (True, "observation_indisponible")

    # Interrupteur absent : comportement inchange
    bloquant.unlink()
    assert FS.observer_lecture_cloisonnee("FORGE_TOKEN_CLAUDE") == (True, "observation_indisponible")


def test_etat_migration_lecteurs():
    now = time.time()
    valide = OAR.emettre_jeton_sujet("POST_COMMIT", ["rag:index"], 120, now=now)
    expire = OAR.emettre_jeton_sujet("CI_REFERENCE", ["resource:request"], 5, now=now - 60)

    bilan = FS.etat_migration_lecteurs(
        jetons_par_organe={
            "POST_COMMIT": valide,
            "CI_REFERENCE": expire,
            "SUPERVISOR_CTL": "jeton-corrompu",
        }
    )
    assert set(bilan.keys()) == set(ORGANES_ATTENDUS)
    assert bilan["POST_COMMIT"] == "VRAI"
    assert bilan["CI_REFERENCE"] == "FAUX"
    assert bilan["SUPERVISOR_CTL"] == "ILLISIBLE"
    assert bilan["RSS_WATCHER"] == "FAUX"


def test_etat_migration_organe_non_observe_est_illisible_jamais_faux(monkeypatch):
    _preparer_env_test(monkeypatch, "POST_COMMIT", ["rag:index"], ttl=120)
    bilan = FS.etat_migration_lecteurs()
    assert set(bilan.keys()) == set(ORGANES_ATTENDUS)
    assert bilan["POST_COMMIT"] == FS.EtatMigration.VRAI
    for org in ORGANES_ATTENDUS:
        if org != "POST_COMMIT":
            assert bilan[org] == FS.EtatMigration.ILLISIBLE

    # Echec d'injection / repli en erreur : les organes non observes restent ILLISIBLE, jamais FAUX.
    monkeypatch.setenv("NOKIDO_JOB_SUBJECT_TOKEN", "jeton-malforme")
    monkeypatch.setattr(AC, "etat", lambda: (_ for _ in ()).throw(RuntimeError("echec injection")))
    bilan_echec = FS.etat_migration_lecteurs()
    for org in ORGANES_ATTENDUS:
        assert bilan_echec[org] == FS.EtatMigration.ILLISIBLE
