"""NR 21/11 (consigne P, owner « OAuth par slot », « respecte les RFC ») : chaque slot MAMMOUTH_HEADLESS porte SA
propre identite OAuth -- un PROFIL DEDIE `sandbox/profils_headless/mammouth_<slot>/` et un client par slot.

Mesure 21/11 (job_f46790be4fef) : Mammouth headless se presentait au hub sous `OAUTH_nkc_mammouth_code`, le client
INTERACTIF de l'owner, parce que l'executeur lancait le binaire avec le profil de l'owner (meme magasin de jetons :
doc ingeree mammouth_ai_code mcp-servers.mdx, chunk 6a434bfc0d52f917 -- jetons dans `~/.local/share/opencode/
mcp-auth.json`, donc sous XDG_DATA_HOME).

Contrat, par le chemin REEL de l'executeur (`_env_mammouth`, `_delegate_to_mammouth`) :
  - l'env d'un slot pointe vers son profil (XDG_*, config) et JAMAIS vers le profil de l'owner ni la config interactive ;
  - deux slots -> deux profils, deux clients ;
  - profil sans jeton -> echec EXPLICITE « slot non autorise : consentement owner requis », aucun repli ;
  - aucun jeton lu ni ecrit par l'executeur (presence du magasin constatee par stat, jamais par lecture).
Aucun appel reel : ni hub, ni OAuth, ni binaire.
"""
import builtins
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as T  # noqa: E402

GOUVERNEE = ROOT / "config" / "clients" / "mammouth"
SENTINELLE = "SENTINELLE-NON-UN-JETON-0000"


@pytest.fixture
def profils(monkeypatch, tmp_path):
    racine = tmp_path / "profils_headless"
    monkeypatch.setattr(T, "PROFILS_HEADLESS", racine)
    # 21/11 : pouls ISOLE (le NR Codex ecrivait le pouls vivant de son executeur ; meme chemin ici)
    monkeypatch.setattr(T, "_hb_file", lambda *a, **k: tmp_path / "task_executor_mammouth_headless.heartbeat")
    # profil INTERACTIF de l'owner simule : il porte un magasin, il ne doit JAMAIS servir
    owner = tmp_path / "owner_home"
    (owner / "share" / "opencode").mkdir(parents=True)
    (owner / "share" / "opencode" / "mcp-auth.json").write_text(SENTINELLE, encoding="utf-8")
    monkeypatch.setenv("XDG_DATA_HOME", str(owner / "share"))
    monkeypatch.setattr(T, "_lire_cle_fournisseur", lambda nom: f"cle-factice-{nom}")
    return racine


def _autoriser(racine: Path, slot: str) -> Path:
    """Simule le consentement owner deja donne : un magasin existe dans le profil du slot (contenu factice)."""
    magasin = racine / f"mammouth_{slot}" / "data" / "opencode" / "mcp-auth.json"
    magasin.parent.mkdir(parents=True, exist_ok=True)
    magasin.write_text(SENTINELLE, encoding="utf-8")
    return magasin


def _sous(chemin, parent) -> bool:
    try:
        Path(chemin).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def test_env_du_slot_pointe_son_profil_jamais_celui_de_l_owner(profils):
    _autoriser(profils, "1")
    env = T._env_mammouth("google/gemini-3.5-flash-lite", slot="1")
    profil = profils / "mammouth_1"
    for cle in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                "OPENCODE_CONFIG_DIR", "MAMMOUTH_CONFIG_DIR"):
        assert cle in env, cle
        assert _sous(env[cle], profil), (cle, env[cle])
    assert Path(env["XDG_DATA_HOME"]) == profil / "data"
    assert Path(env["OPENCODE_CONFIG_DIR"]) != GOUVERNEE
    assert Path(env["MAMMOUTH_CONFIG_DIR"]) != GOUVERNEE
    assert not any(SENTINELLE in str(v) for v in env.values())


def test_slot_par_defaut_de_l_instance(profils):
    assert T._slot_mammouth("MAMMOUTH_HEADLESS") == "1"
    assert T._slot_mammouth("MAMMOUTH_HEADLESS2") == "2"
    assert T._profil_mammouth("1") == profils / "mammouth_1"
    with pytest.raises(ValueError):
        T._profil_mammouth("../owner")


def test_deux_slots_deux_profils_deux_clients(profils):
    _autoriser(profils, "1")
    _autoriser(profils, "2")
    e1 = T._env_mammouth(None, slot="1")
    e2 = T._env_mammouth(None, slot="2")
    assert e1["XDG_DATA_HOME"] != e2["XDG_DATA_HOME"]
    assert e1["OPENCODE_CONFIG_DIR"] != e2["OPENCODE_CONFIG_DIR"]
    c1 = json.loads((Path(e1["OPENCODE_CONFIG_DIR"]) / "mammouth.jsonc").read_text(encoding="utf-8"))
    c2 = json.loads((Path(e2["OPENCODE_CONFIG_DIR"]) / "mammouth.jsonc").read_text(encoding="utf-8"))
    id1 = c1["mcp"]["nokido-oauth"]["oauth"]["clientId"]
    id2 = c2["mcp"]["nokido-oauth"]["oauth"]["clientId"]
    assert id1 == "nkc_mammouth_headless_1" and id2 == "nkc_mammouth_headless_2"
    assert "nkc_mammouth_code" not in (id1, id2)


def test_config_du_slot_client_public_redirection_exacte_et_nom_declare(profils):
    _autoriser(profils, "1")
    env = T._env_mammouth(None, slot="1")
    cfg = json.loads((Path(env["OPENCODE_CONFIG_DIR"]) / "mammouth.jsonc").read_text(encoding="utf-8"))
    srv = cfg["mcp"]["nokido-oauth"]
    assert srv["url"] == "http://127.0.0.1:8766/mcp" and srv["type"] == "remote"
    assert srv["oauth"]["redirectUri"] == "http://127.0.0.1:19876/mcp/oauth/callback"   # RFC 9700 §4.1
    assert "clientSecret" not in srv["oauth"]                                            # RFC 8252 §8.4
    gouv = T._config_mammouth()
    assert cfg["permission"] == gouv["permission"] and cfg["model"] == gouv["model"]
    decl = json.loads((profils / "mammouth_1" / "client_oauth.json").read_text(encoding="utf-8"))
    assert decl["client_name"] == "Mammouth headless 1"
    assert decl["client_id"] == "nkc_mammouth_headless_1"
    assert decl["redirect_uris"] == ["http://127.0.0.1:19876/mcp/oauth/callback"]


def test_profil_sans_jeton_echec_explicite_sans_repli(profils):
    with pytest.raises(T.SlotNonAutorise) as exc:
        T._env_mammouth("google/gemini-3.5-flash-lite", slot="1")
    assert "slot non autorisé : consentement owner requis" in str(exc.value)
    # jamais de copie depuis le profil interactif
    assert not list((profils / "mammouth_1").rglob("mcp-auth.json"))


def test_aucun_jeton_lu_ni_ecrit_par_l_executeur(profils, monkeypatch):
    magasin = _autoriser(profils, "1")
    avant = magasin.stat().st_mtime_ns

    def _garde(chemin):
        if Path(str(chemin)).name == "mcp-auth.json":
            raise AssertionError(f"magasin de jetons ouvert par l'executeur : {chemin}")

    vrai_open, vrai_rt, vrai_rb, vrai_wt = builtins.open, Path.read_text, Path.read_bytes, Path.write_text
    monkeypatch.setattr(builtins, "open", lambda f, *a, **k: (_garde(f), vrai_open(f, *a, **k))[1])
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (_garde(self), vrai_rt(self, *a, **k))[1])
    monkeypatch.setattr(Path, "read_bytes", lambda self, *a, **k: (_garde(self), vrai_rb(self, *a, **k))[1])
    monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: (_garde(self), vrai_wt(self, *a, **k))[1])
    env = T._env_mammouth("google/gemini-3.5-flash-lite", slot="1")
    assert env and magasin.stat().st_mtime_ns == avant


def test_delegation_reelle_slot_non_autorise_echoue_sans_lancer_le_cli(profils, monkeypatch, tmp_path):
    """Chemin REEL de `_delegate_to_mammouth` : profil vide -> cloture en echec, message explicite, ACP jamais lance,
    aucune reaffectation silencieuse."""
    monkeypatch.setattr(T, "_workdir_opencode", lambda inst: tmp_path)
    monkeypatch.setattr(T, "_avec_carte_attention", lambda s: s)
    monkeypatch.setattr(T, "_resoudre_pointeurs_consigne", lambda s: s)
    monkeypatch.setattr(T, "_extract_message", lambda s: s)
    monkeypatch.setattr(T, "precharger_corps_consigne", lambda s, **kw: s)
    monkeypatch.setattr(T, "servir_documents_cites", lambda s, **kw: (s, []))
    monkeypatch.setattr(T, "choisir_couple_mammouth", lambda t, d: ("google/gemini-3.5-flash-lite", None))
    lances, closes, reaff = [], [], []

    class _ACPInterdit:
        def __init__(self, **kw):
            lances.append(kw)

    monkeypatch.setattr(T, "ACPClient", _ACPInterdit)
    monkeypatch.setattr(T, "_reaffecter", lambda *a, **k: reaff.append(a) or False)
    monkeypatch.setattr(T, "_clore_delegation", lambda tid, tok, ok, detail, **k: closes.append((ok, detail)))
    T._delegate_to_mammouth({"id": "t-slot", "description": "x"}, "tok-factice")
    assert lances == []
    assert reaff == []
    assert closes and closes[0][0] is False
    assert "slot non autorisé : consentement owner requis" in closes[0][1]


def test_commande_d_autorisation_initiale_du_slot(profils):
    cmd = T.commande_autorisation_mammouth("1")
    profil = str(profils / "mammouth_1")
    assert "mammouth mcp auth nokido-oauth" in cmd
    assert profil in cmd and "XDG_DATA_HOME" in cmd and "OPENCODE_CONFIG_DIR" in cmd
    assert SENTINELLE not in cmd and "Bearer" not in cmd


def test_profils_headless_hors_git():
    texte = (ROOT / "sandbox" / ".gitignore").read_text(encoding="utf-8")
    assert "profils_headless/" in texte.splitlines()
