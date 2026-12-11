"""NR 21/11 (consigne P, provenance_headless_oauth_par_slot) : Codex headless signait au hub sous `OAUTH_nkc_QcRy...`
(client « Codex » INTERACTIF de l'owner) parce que l'executeur le lancait avec le PROFIL de l'owner (~/.codex, meme
magasin de jetons). Chaque slot porte desormais SON profil `sandbox/profils_headless/codex_<slot>/` via CODEX_HOME.

Doc ingeree (rag) :
- CODEX_HOME deplace le profil (defaut ~/.codex) ; `.credentials.json` = jetons MCP OAuth (backend fichier)
  [chunk:rp_a61325f9c2aa, agent-safehouse/docs/agent-investigations/codex.md] ;
- `mcp_oauth_credentials_store = "file"` [chunk:73323f6477ccabb1, codex-rs/core/src/config/config_tests.rs] ;
- `cli_auth_credentials_store` [chunk:3a6e595d5473acfa, codex_docs codex-manual.md].
Le magasin est FORCE en fichier : en `auto`/`keyring`, deux profils partageraient le trousseau Windows.

Par le chemin REEL de l'executeur (`_delegate_to_codex` -> job harness -> `process_job` -> `harness_for`).
"""
import builtins
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as T  # noqa: E402

SENTINELLE = "SENTINELLE_PAS_UN_JETON_42"


def _profil_autorise(base: Path, slot: str) -> Path:
    """Profil d'un slot deja consenti par l'owner : le magasin existe (contenu factice, jamais un jeton)."""
    p = base / ("codex_%s" % slot)
    p.mkdir(parents=True, exist_ok=True)
    (p / ".credentials.json").write_text(SENTINELLE, encoding="utf-8")
    (p / "auth.json").write_text(SENTINELLE, encoding="utf-8")
    return p


@pytest.fixture
def banc(tmp_path, monkeypatch):
    """Isole _delegate_to_codex : worktree, dossier de jobs et profils dans tmp ; harness et base factices."""
    wt = tmp_path / "wt"
    wt.mkdir()
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    profils = tmp_path / "profils_headless"
    monkeypatch.setattr(T, "_PROFILS_HEADLESS", profils, raising=False)
    monkeypatch.setattr(T, "_workdir_codex", lambda: wt)
    monkeypatch.setattr(T, "_HARNESS_JOBS", jobs)
    # 21/11 : pouls ISOLE -- sans cela la delegation factice ecrivait le pouls vivant de NokidoTaskExecutorCodex
    monkeypatch.setattr(T, "_hb_file", lambda *a, **k: tmp_path / "task_executor_codex.heartbeat")
    for nom in ("_avec_carte_attention", "_resoudre_pointeurs_consigne"):
        monkeypatch.setattr(T, nom, lambda d: d)
    monkeypatch.setattr(T, "precharger_corps_consigne", lambda d, workdir=None: d)
    monkeypatch.setattr(T, "servir_documents_cites", lambda d, **k: (d, {}))
    monkeypatch.setattr(T, "_consigner_manifeste_contexte", lambda *a, **k: None)
    monkeypatch.setattr(T, "_etat_git", lambda wt: {})
    monkeypatch.setattr(T, "_sales_avant_de", lambda wt: set())
    quota = []
    monkeypatch.setattr(T, "_consommer_quota_codex", lambda: quota.append(1) or len(quota))
    vus = {"jobs": []}

    def _attendre(job, delai, task_id=None, **k):
        vus["jobs"].append(json.loads(Path(job).read_text(encoding="utf-8")))
        return {"ok": False, "error": "harness factice"}

    monkeypatch.setattr(T, "_attendre_harness", _attendre)
    monkeypatch.setattr(T, "_juger_livraison", lambda ok, detail, *a, **k: (ok, "effet", None))
    monkeypatch.setattr(T, "_finaliser_effet", lambda tid, ok, effet: ok)
    monkeypatch.setattr(T, "_consigner_verdict_auto", lambda *a, **k: None)
    monkeypatch.setattr(T, "_motif_reaffectation_apres", lambda *a, **k: None)
    monkeypatch.setattr(T, "_reaffecter", lambda *a, **k: False)
    clos = []
    monkeypatch.setattr(T, "_clore_delegation", lambda tid, tok, ok, detail, **k: clos.append((ok, detail)))
    vus.update(profils=profils, quota=quota, clos=clos, jobs_dir=jobs)
    return vus


def _tache(i="job_codex_slot_nr_1"):
    return {"id": i, "description": "taille S : fais X", "agent": "CODEX"}


def test_le_lancement_d_un_slot_pointe_son_profil_dedie_jamais_celui_de_l_owner(banc, monkeypatch):
    monkeypatch.setenv("LAFORGE_CODEX_SLOT", "1")
    p = _profil_autorise(banc["profils"], "1")
    T._delegate_to_codex(_tache(), "tok")
    assert len(banc["jobs"]) == 1, banc["clos"]
    env = banc["jobs"][0].get("env") or {}
    assert Path(env.get("CODEX_HOME", "")) == p, env
    assert Path(env["CODEX_HOME"]).resolve() != (Path.home() / ".codex").resolve()
    assert p.name == "codex_1" and p.parent == banc["profils"]


def test_le_profil_du_slot_force_les_magasins_en_fichier_et_le_serveur_nokido_oauth(banc):
    p = _profil_autorise(banc["profils"], "1")
    T._env_codex("1")
    cfg = (p / "config.toml").read_text(encoding="utf-8")
    assert 'mcp_oauth_credentials_store = "file"' in cfg
    assert 'cli_auth_credentials_store = "file"' in cfg
    assert "[mcp_servers.nokido-oauth]" in cfg and 'url = "http://127.0.0.1:8766/mcp"' in cfg


def test_la_delegation_de_test_n_ecrit_aucun_pouls_vivant(banc, monkeypatch, tmp_path):
    """21/11 : le pouls VIVANT de NokidoTaskExecutorCodex portait « tache: job_codex_slot_nr_1 » (fixture de ce NR) --
    le banc n'isolait pas `_hb_file`, la delegation factice ecrivait dans sandbox/ du depot."""
    ecrits = []
    vrai = T._ecrire_pouls
    monkeypatch.setattr(T, "_ecrire_pouls", lambda hb, agent: ecrits.append(Path(hb)) or vrai(hb, agent))
    monkeypatch.setenv("LAFORGE_CODEX_SLOT", "1")
    _profil_autorise(banc["profils"], "1")
    T._delegate_to_codex(_tache("job_codex_slot_nr_pouls"), "tok")
    assert all(tmp_path in p.resolve().parents for p in ecrits), ecrits


def test_deux_slots_deux_profils(banc):
    p1, p2 = _profil_autorise(banc["profils"], "1"), _profil_autorise(banc["profils"], "2")
    e1, e2 = T._env_codex("1"), T._env_codex("2")
    assert Path(e1["CODEX_HOME"]) == p1 and Path(e2["CODEX_HOME"]) == p2 and p1 != p2


def test_slot_invalide_refuse(banc):
    with pytest.raises(ValueError):
        T._profil_codex("../owner")


def test_profil_sans_jeton_echec_explicite_sans_repli(banc, monkeypatch):
    monkeypatch.setenv("LAFORGE_CODEX_SLOT", "3")
    T._delegate_to_codex(_tache("job_codex_slot_nr_3"), "tok")
    assert banc["jobs"] == [], "aucun job ne part : pas de repli sur le profil de l'owner"
    assert list(banc["jobs_dir"].glob("*.json")) == []
    assert banc["quota"] == [], "un slot non autorise ne brule pas le quota"
    assert banc["clos"] and banc["clos"][0][0] is False
    assert "slot non autoris" in banc["clos"][0][1] and "consentement owner requis" in banc["clos"][0][1]
    assert "codex_3" in banc["clos"][0][1]
    with pytest.raises(T.SlotHeadlessNonAutorise):
        T._env_codex("3")
    # le profil est prepare (config propre) mais AUCUN magasin n'est fabrique par l'executeur
    p = banc["profils"] / "codex_3"
    assert not (p / ".credentials.json").exists() and not (p / "auth.json").exists()


def test_aucun_jeton_lu_ni_ecrit_par_l_executeur(banc, monkeypatch):
    monkeypatch.setenv("LAFORGE_CODEX_SLOT", "1")
    p = _profil_autorise(banc["profils"], "1")
    magasins = {(p / ".credentials.json").resolve(), (p / "auth.json").resolve()}
    avant = {m: (m.read_bytes(), m.stat().st_mtime_ns) for m in magasins}
    touches = []
    vrai_open = builtins.open
    vrai_read_text, vrai_read_bytes = Path.read_text, Path.read_bytes

    def _open(f, *a, **k):
        try:
            if Path(f).resolve() in magasins:
                touches.append(str(f))
        except (TypeError, OSError):
            pass
        return vrai_open(f, *a, **k)

    def _rt(self, *a, **k):
        if self.resolve() in magasins:
            touches.append(str(self))
        return vrai_read_text(self, *a, **k)

    def _rb(self, *a, **k):
        if self.resolve() in magasins:
            touches.append(str(self))
        return vrai_read_bytes(self, *a, **k)

    monkeypatch.setattr(builtins, "open", _open)
    monkeypatch.setattr(Path, "read_text", _rt)
    monkeypatch.setattr(Path, "read_bytes", _rb)
    T._delegate_to_codex(_tache(), "tok")
    monkeypatch.undo()
    assert touches == [], touches
    assert {m: (m.read_bytes(), m.stat().st_mtime_ns) for m in magasins} == avant
    assert SENTINELLE not in json.dumps(banc["jobs"]), "le contenu du magasin a fuite dans le job"


def test_le_worker_harness_transmet_l_env_du_job_au_seul_enfant(monkeypatch):
    import tools.forge_harness_worker as W
    import nokido_agent.app.forge_cli_harness as H
    vus = {}

    class _Faux:
        backend = "faux"

        def start(self):
            pass

        def stop(self):
            pass

        def read(self, t):
            return ""

        def alive(self):
            return False

    def _hf(agent, **kw):
        vus.update(kw)
        return _Faux()

    monkeypatch.setattr(H, "harness_for", _hf)
    # 21/11 : la liste blanche du worker (_env_job_filtre) n'admet qu'un chemin SOUS sandbox/profils_headless/ (garde
    # voulu) ; un chemin hors bac (X:/...) y est ecarte -- le NR passe donc un vrai chemin de slot, sans affaiblir le garde.
    slot = str(W._PROFILS_HEADLESS / "codex_1")
    W.process_job({"agent": "codex", "args": ["-"], "timeout": 1, "env": {"CODEX_HOME": slot}})
    assert vus.get("env_extra") == {"CODEX_HOME": slot}, vus
