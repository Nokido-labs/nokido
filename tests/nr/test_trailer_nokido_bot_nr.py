"""NR 01/12 — trailer Co-authored-by: nokido[bot] dans .githooks/prepare-commit-msg.

Decision owner 01/12 : exception a la regle « jamais Co-Authored-By » pour nokido[bot] SEULEMENT,
conditionnee a une provenance agentique ET un user_id entier dans config/nokido_bot.json.
4 cas contractuels :
  1. user_id null (ou illisible / non entier) + provenance agentique -> aucun trailer, ligne sur stderr ;
  2. user_id entier + provenance agentique -> trailer ajoute UNE fois ;
  3. doublon -> jamais ajoute deux fois (idempotent, insensible a la casse) ;
  4. commit owner sans provenance agentique -> rien ne change (ni trailer, ni stderr).
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / ".githooks" / "prepare-commit-msg"
CONFIG = ROOT / "config" / "nokido_bot.json"

_AGENT_VARS = {
    "LAFORGE_AGENT",
    "FORGE_AGENT_NAME",
    "LAFORGE_AGENT_NAME",
    "LAFORGE_AGENT_CHANNEL",
    "ANTIGRAVITY_AGENT",
    "GEMINI_CLI",
}


def _env_propre(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in _AGENT_VARS}
    env.update(extra)
    return env


def _init_depot(tmp_path: Path, cfg_contenu: "str | dict | None") -> Path:
    depot = tmp_path / "depot"
    depot.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "-c", "safe.directory=*", "init", "-b", "alpha"],
        cwd=str(depot),
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    )
    (depot / ".githooks").mkdir()
    shutil.copy(HOOK, depot / ".githooks" / "prepare-commit-msg")
    if cfg_contenu is not None:
        (depot / "config").mkdir()
        raw = json.dumps(cfg_contenu) if isinstance(cfg_contenu, dict) else cfg_contenu
        (depot / "config" / "nokido_bot.json").write_text(raw, encoding="utf-8")
    return depot


def _exec_hook(
    depot: Path,
    msg_initial: str,
    env: dict[str, str],
) -> tuple[subprocess.CompletedProcess, str]:
    msg = depot / "COMMIT_EDITMSG"
    msg.write_text(msg_initial, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(depot / ".githooks" / "prepare-commit-msg"), str(msg)],
        cwd=str(depot),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    return proc, msg.read_text(encoding="utf-8")


def test_config_depot_valide():
    assert CONFIG.is_file(), "config/nokido_bot.json absent du depot"
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    # 01/12 : App GitHub creee par l'owner sous Nokido-labs, slug `nokido-agent` (app_id 6014381) ;
    # id du bot lu par `gh api users/nokido-agent%5Bbot%5D` = 363697338.
    assert data.get("login") == "nokido-agent[bot]"
    assert data.get("user_id") == 363697338


def test_cas1_id_null_aucun_trailer_et_stderr(tmp_path):
    depot = _init_depot(tmp_path, {"login": "nokido[bot]", "user_id": None})
    initial = "feat(hook): test sans user_id\n"
    proc, apres = _exec_hook(depot, initial, _env_propre(LAFORGE_AGENT="CLAUDE"))
    assert proc.returncode == 0
    assert apres == initial
    assert "co-authored-by" not in apres.lower()
    assert proc.stderr.strip(), "user_id null doit etre signale sur stderr"
    assert "user_id" in proc.stderr.lower()


@pytest.mark.parametrize(
    "cfg",
    [
        None,
        "{json invalide",
        "[]",
        {"login": "nokido[bot]"},
        {"login": "nokido[bot]", "user_id": "12345"},
        {"login": "nokido[bot]", "user_id": True},
        {"login": "nokido[bot]", "user_id": 0},
        {"login": "nokido[bot]", "user_id": -7},
    ],
    ids=["absent", "json_casse", "non_dict", "cle_user_id_absente", "str", "bool", "zero", "negatif"],
)
def test_cas1b_config_illisible_ou_invalide_aucun_trailer_et_stderr(tmp_path, cfg):
    depot = _init_depot(tmp_path, cfg)
    initial = "feat(hook): config invalide\n"
    proc, apres = _exec_hook(depot, initial, _env_propre(LAFORGE_AGENT="ANTIGRAVITY"))
    assert proc.returncode == 0
    assert apres == initial
    assert "co-authored-by" not in apres.lower()
    assert proc.stderr.strip(), "config illisible ou user_id invalide doit etre signale sur stderr"


def test_cas2c_config_utf8_bom_lisible(tmp_path):
    depot = _init_depot(tmp_path, "\ufeff" + json.dumps({"login": "nokido[bot]", "user_id": 424242}))
    attendu = "Co-authored-by: nokido[bot] <424242+nokido[bot]@users.noreply.github.com>"
    proc, apres = _exec_hook(depot, "feat(hook): bom\n", _env_propre(LAFORGE_AGENT="CLAUDE"))
    assert proc.returncode == 0
    assert proc.stderr.strip() == ""
    assert apres == f"feat(hook): bom\n\n{attendu}\n"


def test_cas2_id_entier_et_provenance_ajoute_trailer(tmp_path):
    depot = _init_depot(tmp_path, {"login": "nokido[bot]", "user_id": 12345678})
    initial = "feat(hook): provenance agentique\n"
    attendu = "Co-authored-by: nokido[bot] <12345678+nokido[bot]@users.noreply.github.com>"
    proc, apres = _exec_hook(depot, initial, _env_propre(LAFORGE_AGENT="CLAUDE"))
    assert proc.returncode == 0
    assert proc.stderr.strip() == ""
    assert apres == f"feat(hook): provenance agentique\n\n{attendu}\n"


def test_cas2b_provenance_marqueur_et_trailer_x_agent(tmp_path):
    attendu = "Co-authored-by: nokido[bot] <987654+nokido[bot]@users.noreply.github.com>"

    depot_m = _init_depot(tmp_path / "marqueur", {"login": "nokido[bot]", "user_id": 987654})
    (depot_m / ".nokido.agent").write_text("agent=ANTIGRAVITY\n", encoding="utf-8")
    proc_m, apres_m = _exec_hook(depot_m, "fix(wt): via marqueur\n", _env_propre())
    assert proc_m.returncode == 0
    assert apres_m == f"fix(wt): via marqueur\n\n{attendu}\n"

    depot_x = _init_depot(tmp_path / "xagent", {"login": "nokido[bot]", "user_id": 987654})
    initial_x = "fix(msg): via x-agent\n\nX-Agent: CLAUDE\n"
    proc_x, apres_x = _exec_hook(depot_x, initial_x, _env_propre())
    assert proc_x.returncode == 0
    assert apres_x == f"fix(msg): via x-agent\n\nX-Agent: CLAUDE\n{attendu}\n"


def test_cas3_doublon_jamais_ajoute_deux_fois(tmp_path):
    depot = _init_depot(tmp_path, {"login": "nokido[bot]", "user_id": 12345678})
    env = _env_propre(LAFORGE_AGENT="CLAUDE")
    attendu = "Co-authored-by: nokido[bot] <12345678+nokido[bot]@users.noreply.github.com>"

    # Deja present dans le message (casse standard)
    msg_existant = f"feat(hook): deja la\n\n{attendu}\n"
    proc1, apres1 = _exec_hook(depot, msg_existant, env)
    assert proc1.returncode == 0
    assert apres1 == msg_existant
    assert apres1.lower().count("co-authored-by:") == 1

    # Deja present avec casse differente
    msg_casse = "feat(hook): casse\n\nCo-Authored-By: nokido[bot] <12345678+nokido[bot]@users.noreply.github.com>\n"
    proc2, apres2 = _exec_hook(depot, msg_casse, env)
    assert proc2.returncode == 0
    assert apres2 == msg_casse
    assert apres2.lower().count("co-authored-by:") == 1

    # Deux passages consecutifs du hook sur le meme fichier
    msg = depot / "COMMIT_EDITMSG"
    msg.write_text("feat(hook): double passage\n", encoding="utf-8")
    for _ in range(2):
        r = subprocess.run(
            [sys.executable, str(depot / ".githooks" / "prepare-commit-msg"), str(msg)],
            cwd=str(depot),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        assert r.returncode == 0
    final = msg.read_text(encoding="utf-8")
    assert final.lower().count("co-authored-by:") == 1
    assert attendu in final


@pytest.mark.parametrize("uid", [12345678, None], ids=["id_present", "id_null"])
def test_cas4_owner_seul_rien_ne_change(tmp_path, uid):
    depot = _init_depot(tmp_path, {"login": "nokido[bot]", "user_id": uid})
    subprocess.run(
        ["git", "-c", "safe.directory=*", "config", "user.name", "user"],
        cwd=str(depot),
        capture_output=True,
        check=True,
    )
    initial = "chore(owner): commit manuel\n"
    proc, apres = _exec_hook(depot, initial, _env_propre())
    assert proc.returncode == 0
    assert apres == initial
    assert "co-authored-by" not in apres.lower()
    assert proc.stderr.strip() == ""


def test_forge_git_gate_conserve_nokido_bot_et_retire_claude():
    gate_path = ROOT / "tools" / "forge_git_gate.py"
    spec = importlib.util.spec_from_file_location("forge_git_gate_nr_bot", gate_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    bot_line = "Co-authored-by: nokido[bot] <12345678+nokido[bot]@users.noreply.github.com>"
    msg = (
        "feat(test): verification strip\n\n"
        f"{bot_line}\n"
        "Co-Authored-By: Claude <noreply@anthropic.com>\n"
    )
    nettoye = mod._strip_agent_signatures(msg)
    assert bot_line in nettoye
    assert "claude" not in nettoye.lower()
    assert "anthropic" not in nettoye.lower()
