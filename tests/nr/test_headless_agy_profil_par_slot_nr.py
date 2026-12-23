"""NR 21/11 (consigne P, provenance_headless_oauth_par_slot) : AGY headless signait au hub sous `OAUTH_nkc_09IVF...`
(client « Google Antigravity » INTERACTIF de l'owner) parce que l'executeur le lancait avec le PROFIL de l'owner
(%USERPROFILE%). Chaque slot porte desormais SON profil `sandbox/profils_headless/agy_<slot>/`.

Doc ingeree (rag) :
- `~/.gemini/config/mcp_config.json` = serveurs MCP (`serverUrl`)
  [chunk:wf_11e500cd_11, antigravity.google/docs/mcp] [chunk:9accd3d44d03708c, antigravity.google/docs/cli/mcp] ;
- `~/.gemini/antigravity-cli/mcp_oauth_tokens.json` = jetons d'acces MCP OAuth du CLI (21/11 : `antigravity/` = desktop)
  [chunk:350f6041278cba24, antigravity.google/docs/cli/mcp] ;
- `GEMINI_CLI_HOME` + `HOME`/`USERPROFILE`/`LOCALAPPDATA`/`APPDATA` deplacent le profil
  [chunk:4debfaa5d6bc7a80, gemini_cli/docs/cli/enterprise.md] [chunk:7de99d3a1093c4cf] [chunk:06a99f5e2d5a199b].

Par le chemin REEL de l'executeur (`_delegate_to_agy` -> `subprocess.run`).
"""
import builtins
import contextlib
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_task_executor as T  # noqa: E402

SENTINELLE = "SENTINELLE_PAS_UN_JETON_AGY_42"


def _profil_autorise(base: Path, slot: str) -> Path:
    """Profil d'un slot deja consenti par l'owner : le magasin existe (contenu factice, jamais un jeton)."""
    p = base / ("agy_%s" % slot)
    magasin = p / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json"
    magasin.parent.mkdir(parents=True, exist_ok=True)
    magasin.write_text(SENTINELLE, encoding="utf-8")
    return p


class _LMFactice:
    def __init__(self):
        self.tenus = set()

    def acquerir(self, cle, owner, timeout=0.2):
        self.tenus.add(cle)
        return "jeton:" + cle

    def liberer(self, jeton):
        self.tenus.discard(jeton.split(":", 1)[1])


@pytest.fixture
def banc(tmp_path, monkeypatch):
    """Isole _delegate_to_agy : worktree, binaire factice, verrou factice et profils dans tmp."""
    # 21/11 : pouls ISOLE (le NR Codex ecrivait le pouls vivant de son executeur ; meme chemin ici)
    monkeypatch.setattr(T, "_hb_file", lambda *a, **k: tmp_path / "task_executor_antigravity.heartbeat")
    wt = tmp_path / "wt"
    wt.mkdir()
    agy_bin = tmp_path / "agy.exe"
    agy_bin.write_text("fake", encoding="utf-8")
    profils = tmp_path / "profils_headless"

    lm = _LMFactice()
    mod = types.ModuleType("nokido_agent.app.forge_lock_manager")
    mod.cle_workdir_agy = lambda wd: "agy:workdir"
    mod.get_lock_manager = lambda: lm
    monkeypatch.setitem(sys.modules, "nokido_agent", types.ModuleType("nokido_agent"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app", types.ModuleType("nokido_agent.app"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_lock_manager", mod)

    monkeypatch.setattr(T, "_PROFILS_HEADLESS", profils, raising=False)
    monkeypatch.setenv("LAFORGE_CONSEILLER", "0")
    monkeypatch.setattr(T, "_bin_agy", lambda: str(agy_bin))
    monkeypatch.setattr(T, "_workdir_agy", lambda: str(wt))
    for nom in ("_avec_carte_attention", "_resoudre_pointeurs_consigne", "_absolutiser_chemins"):
        monkeypatch.setattr(T, nom, lambda d, *a, **k: d)
    monkeypatch.setattr(T, "precharger_corps_consigne", lambda d, workdir=None: d)
    monkeypatch.setattr(T, "servir_documents_cites", lambda d, **k: (d, {}))
    monkeypatch.setattr(T, "_consigner_manifeste_contexte", lambda *a, **k: None)
    monkeypatch.setattr(T, "_chemins_hors_bac", lambda *a, **k: [])
    monkeypatch.setattr(T, "_etat_git", lambda wd: ("abc", 0, frozenset()))
    monkeypatch.setattr(T, "_chemins_status", lambda wd: frozenset())
    monkeypatch.setattr(T, "_modele_agy", lambda d: "gemini-3-flash")
    monkeypatch.setattr(T, "_effort_agy", lambda d: "low")
    monkeypatch.setattr(T, "_battement_delegation", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(T, "_rapatrier_ecrits_hors_tache", lambda *a, **k: [])
    monkeypatch.setattr(T, "_conserver_sortie_agy", lambda *a, **k: None)
    monkeypatch.setattr(T, "lire_sortie_agy", lambda raw: (False, "sortie factice"))
    monkeypatch.setattr(T, "_preserver_livraison", lambda *a, **k: None)
    monkeypatch.setattr(T, "_juger_livraison", lambda ok, detail, *a, **k: (ok, "effet", None))
    monkeypatch.setattr(T, "_finaliser_effet", lambda tid, ok, effet: ok)
    monkeypatch.setattr(T, "_motif_reaffectation_apres", lambda *a, **k: None)
    monkeypatch.setattr(T, "_reaffecter", lambda *a, **k: False)

    runs = []

    def _faux_run(cmd, **kw):
        runs.append({"cmd": list(cmd), "env": dict(kw.get("env") or {}), "cwd": kw.get("cwd")})
        return types.SimpleNamespace(returncode=1, stdout="", stderr="factice")

    monkeypatch.setattr(subprocess, "run", _faux_run)
    # 15/12 statebus : chemin par defaut = stream-json lu par _executer_agy_flux ; le faux agy y est branche.
    monkeypatch.setattr(T, "_executer_agy_flux",
                        lambda cmd, timeout_s, env, cwd, task_id, modele: _faux_run(cmd, timeout=timeout_s, env=env,
                                                                                   cwd=cwd))
    clos = []
    monkeypatch.setattr(
        T, "_clore_delegation",
        lambda tid, tok, ok, detail, intent=None, verdict=None: clos.append((ok, detail, verdict)),
    )
    return {"profils": profils, "runs": runs, "clos": clos, "lm": lm, "owner_leurre": tmp_path / "owner_leurre"}


def _tache(i="job_agy_slot_nr_1"):
    return {"id": i, "description": "taille S : fais X", "agent": "ANTIGRAVITY"}


def test_le_lancement_d_un_slot_pointe_son_profil_dedie_jamais_celui_de_l_owner(banc, monkeypatch):
    monkeypatch.setenv("LAFORGE_AGY_SLOT", "1")
    monkeypatch.setenv("LAFORGE_AGY_HOME", str(banc["owner_leurre"]))
    monkeypatch.setenv("GEMINI_API_KEY", "ne_doit_pas_passer")
    p = _profil_autorise(banc["profils"], "1")
    T._delegate_to_agy(_tache(), "tok")
    assert len(banc["runs"]) == 1, banc["clos"]
    env = banc["runs"][0]["env"]
    assert Path(env.get("USERPROFILE", "")) == p, env
    assert Path(env.get("HOME", "")) == p, env
    assert Path(env.get("GEMINI_CLI_HOME", "")) == p, env
    assert Path(env.get("LOCALAPPDATA", "")) == p / "AppData" / "Local", env
    assert Path(env.get("APPDATA", "")) == p / "AppData" / "Roaming", env
    assert Path(env["USERPROFILE"]).resolve() != Path.home().resolve()
    assert Path(env["USERPROFILE"]).resolve() != banc["owner_leurre"].resolve()
    assert p.name == "agy_1" and p.parent == banc["profils"]
    assert "GEMINI_API_KEY" not in env


def test_le_profil_du_slot_configure_nokido_oauth_sans_jeton(banc):
    p = _profil_autorise(banc["profils"], "1")
    T._env_agy("1")
    cfg_path = p / ".gemini" / "config" / "mcp_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    srv = cfg["mcpServers"]["nokido-oauth"]
    assert srv == {
        "serverUrl": "http://127.0.0.1:8766/mcp",
        "oauth": {"clientId": "nkc_agy_headless_1"},
    }
    assert "headers" not in srv and "Authorization" not in cfg_path.read_text(encoding="utf-8")


def test_deux_slots_deux_profils(banc):
    p1, p2 = _profil_autorise(banc["profils"], "1"), _profil_autorise(banc["profils"], "2")
    e1, e2 = T._env_agy("1"), T._env_agy("2")
    assert Path(e1["USERPROFILE"]) == p1 and Path(e2["USERPROFILE"]) == p2 and p1 != p2
    assert Path(e1["GEMINI_CLI_HOME"]) == p1 and Path(e2["GEMINI_CLI_HOME"]) == p2


def test_slot_invalide_refuse(banc):
    with pytest.raises(ValueError):
        T._profil_agy("../owner")


def test_profil_sans_jeton_echec_explicite_sans_repli(banc, monkeypatch):
    monkeypatch.setenv("LAFORGE_AGY_SLOT", "3")
    monkeypatch.setenv("LAFORGE_AGY_HOME", str(banc["owner_leurre"]))
    T._delegate_to_agy(_tache("job_agy_slot_nr_3"), "tok")
    assert banc["runs"] == [], "aucun lancement agy : pas de repli sur le profil de l'owner"
    assert not banc["lm"].tenus
    assert banc["clos"] and banc["clos"][0][0] is False
    assert "slot non autoris" in banc["clos"][0][1] and "consentement owner requis" in banc["clos"][0][1]
    assert "agy_3" in banc["clos"][0][1]
    assert banc["clos"][0][2] == "SLOT_NON_AUTORISE"
    with pytest.raises(T.SlotHeadlessNonAutorise):
        T._env_agy("3")
    # Le profil est prepare (config MCP propre) mais AUCUN magasin de jetons n'est fabrique par l'executeur
    p = banc["profils"] / "agy_3"
    assert (p / ".gemini" / "config" / "mcp_config.json").is_file()
    assert not (p / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json").exists()


@pytest.mark.parametrize("contenu", ["{}", "[]", "null", "{ }\n"])
def test_magasin_vide_json_non_autorise(banc, contenu):
    """29/11 : magasin du slot agy_1 = `{}` (2 octets) ; `st_size == 0` le laissait passer -> agy sans jeton ->
    appels au hub sans Bearer (`no_auth`, 10 % du trafic). Un magasin qui ne peut porter aucun jeton = non autorise."""
    p = banc["profils"] / "agy_7"
    magasin = p / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json"
    magasin.parent.mkdir(parents=True, exist_ok=True)
    magasin.write_text(contenu, encoding="utf-8")
    with pytest.raises(T.SlotHeadlessNonAutorise):
        T._env_agy("7")


def test_aucun_jeton_lu_ni_ecrit_par_l_executeur(banc, monkeypatch):
    monkeypatch.setenv("LAFORGE_AGY_SLOT", "1")
    p = _profil_autorise(banc["profils"], "1")
    magasin = (p / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json").resolve()
    avant = (magasin.read_bytes(), magasin.stat().st_mtime_ns)
    touches = []
    vrai_open = builtins.open
    vrai_rt, vrai_rb = Path.read_text, Path.read_bytes

    def _open(f, *a, **k):
        try:
            if Path(f).resolve() == magasin:
                touches.append(str(f))
        except (TypeError, OSError):
            pass
        return vrai_open(f, *a, **k)

    def _rt(self, *a, **k):
        if self.resolve() == magasin:
            touches.append(str(self))
        return vrai_rt(self, *a, **k)

    def _rb(self, *a, **k):
        if self.resolve() == magasin:
            touches.append(str(self))
        return vrai_rb(self, *a, **k)

    monkeypatch.setattr(builtins, "open", _open)
    monkeypatch.setattr(Path, "read_text", _rt)
    monkeypatch.setattr(Path, "read_bytes", _rb)
    T._delegate_to_agy(_tache(), "tok")
    monkeypatch.undo()
    assert touches == [], touches
    assert (magasin.read_bytes(), magasin.stat().st_mtime_ns) == avant
    assert SENTINELLE not in json.dumps(banc["runs"])
    assert SENTINELLE not in json.dumps(banc["clos"])
