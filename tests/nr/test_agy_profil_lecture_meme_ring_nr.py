"""NR 25/11 : les permissions du profil AGY sont ECRITES dans la forme que la doc d'AGY evalue.

Doc ingeree (antigravity_docs:antigravity.google/docs/permissions) : « On Windows, Antigravity automatically normalizes
paths prior to rule evaluation by stripping drive letters (for example, C:) and converting all backslashes (\\) to
forward slashes (/) » ; `read_file(/path)` sur un dossier « grants recursive read access » ; seul `*` SEUL est un joker ;
Deny > Ask > Allow. Mesure : nos regles `read_file(C:\\...\\Nokido\\**)` ne correspondaient jamais (B3 job_b2214578,
job_92ca0258, C1a job_f82a67e5, sonde job_d20f56d4 : « soft-denying tool confirmation ReadFile ») ; seule la regle
implicite « allowed in workspace » lisait le worktree. Choix owner 25/11 : AGY headless ring 1 = memes lectures que
Claude headless (C:\\tmp + depot principal, .env refuses) ; « edit_file » = action inconnue d'agy.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))

import forge_connect_clients as C  # noqa: E402
import forge_task_executor as T  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def _norm(p) -> str:
    s = str(p).replace("\\", "/")
    return s[2:] if len(s) >= 2 and s[1] == ":" else s


def _perms(tmp_path):
    T._ecrire_permission_mcp_agy(tmp_path)
    f = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    return json.loads(f.read_text(encoding="utf-8"))["permissions"]


def _cibles(regles, action):
    return [r[len(action) + 1:-1] for r in regles if r.startswith(action + "(")]


def test_forme_de_la_doc_sans_lecteur_ni_antislash_ni_double_joker():
    for r in C.AGY_ALLOW + C.AGY_DENY:
        if r.startswith(("read_file(", "write_file(")):
            cible = r[r.index("(") + 1:-1]
            assert "\\" not in cible, r
            assert "**" not in cible and (cible == "*" or "*" not in cible), r
            assert cible.startswith("/") or re.match(r"^[A-Za-z]:/", cible), r


def test_deux_formes_mesuree_et_doc():
    # 25/11 MESURE (transcript agy) : la cible evaluee est « C:/Users/... » ; la doc dit « /Users/... » : les deux
    lectures = _cibles(C.AGY_ALLOW, "read_file")
    mesuree = str(ROOT).replace("\\", "/")
    assert mesuree in lectures and _norm(ROOT) in lectures, lectures
    envs = _cibles(C.AGY_DENY, "read_file")
    assert any(re.match(r"^[A-Za-z]:/", e) for e in envs) and any(e.startswith("/") for e in envs), envs


def test_slot_lit_c_tmp_et_le_depot_principal(tmp_path):
    lectures = _cibles(_perms(tmp_path)["allow"], "read_file")
    assert "/tmp" in lectures, lectures
    assert _norm(ROOT) in lectures, lectures
    assert _norm(ROOT.parent / "nokido_worktrees") in lectures, lectures


def test_env_refuses_un_par_un(tmp_path):
    deny = _perms(tmp_path)["deny"]
    assert "command(*)" in deny
    envs = _cibles(deny, "read_file")
    assert envs and all(Path(e).name.startswith(".env") for e in envs), envs


def test_ecriture_bornee_aux_worktrees_de_tache():
    ecr = _cibles(C.AGY_ALLOW, "write_file")
    t = ROOT.parent / "nokido_worktrees" / "taches"
    assert sorted(ecr) == sorted([str(t).replace("\\", "/"), _norm(t)]), ecr


def test_aucune_action_inconnue_d_agy():
    actions = {r.split("(", 1)[0] for r in C.AGY_ALLOW + C.AGY_DENY}
    assert actions <= {"mcp", "read_file", "write_file", "command"}, actions


def test_cible_agy_normalise_comme_agy():
    assert C._cible_agy(r"C:\Users\x\Nokido\**") == "C:/Users/x/Nokido"
    assert C._cible_agy("C:/tmp") == "C:/tmp"
    assert C._cible_agy(r"H:\nokido_veille_dumps\\") == "H:/nokido_veille_dumps"
    assert C._avec_formes_agy(["read_file(C:/tmp)", "command(*)"]) == ["read_file(C:/tmp)", "read_file(/tmp)", "command(*)"]


def test_lit_les_dumps_de_veille_et_la_memoire_du_projet():
    lectures = _cibles(C.AGY_ALLOW, "read_file")
    assert _norm(C._MEMOIRE_PROJET) in lectures, lectures
    from forge_veille_registre import dossiers_dumps
    for d in (Path(x) for x in dossiers_dumps() if Path(x).name != "docs"):
        assert _norm(d) in lectures, (d, lectures)
    assert not any(c in ("/", "*") for c in lectures), lectures   # jamais tout le disque


def test_miroir_executeur_couvert_par_le_profil():
    # Depot PRINCIPAL en dur : le runner GitHub travaille sous ...\nokido-private\, que ce profil ne couvre pas.
    for p in ("c:\\tmp\\debat\\x.md", "c:\\depots\\nokido\\sandbox\\consignes\\x.md"):
        assert T._lecture_accordee_agy(p), p
    for p in ("c:\\depots\\nokido\\.env", "c:\\autre\\x.md"):
        assert not T._lecture_accordee_agy(p), p
    lectures = [c.lower() for c in _cibles(C.AGY_ALLOW, "read_file")]
    assert "/tmp" in lectures and _norm(ROOT).lower() in lectures
