"""NR 26/11 (choix owner « Sonnet + conseiller Opus ») : l'executeur CLAUDE_HEADLESS passe `--advisor <modele>` a
`claude -p` quand config/claude_headless.json porte `conseiller`, relu A CHAQUE appel (interrupteur global).
Absent, vide, illisible ou malforme = AUCUN conseiller (cout borne, jamais un modele devine).
Doc : claude_code_docs code.claude.com/docs/en/advisor.md (option --advisor)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))
import forge_task_executor as TE  # noqa: E402

pytestmark = pytest.mark.timeout(30)


def _cfg(monkeypatch, tmp_path, contenu):
    p = tmp_path / "claude_headless.json"
    p.write_text(contenu if isinstance(contenu, str) else json.dumps(contenu), encoding="utf-8")
    monkeypatch.setattr(TE, "_CLAUDE_HEADLESS_CONFIG", p)
    return p


def _conseiller(args):
    return args[args.index("--advisor") + 1] if "--advisor" in args else None


def test_conseiller_opus_passe_a_claude(monkeypatch, tmp_path):
    _cfg(monkeypatch, tmp_path, {"conseiller": "opus"})
    assert _conseiller(TE._args_claude(tmp_path, "M")) == "opus"


def test_conseiller_vide_aucune_option(monkeypatch, tmp_path):
    _cfg(monkeypatch, tmp_path, {"conseiller": ""})
    assert "--advisor" not in TE._args_claude(tmp_path, "M")


def test_config_absente_ou_illisible_aucun_conseiller(monkeypatch, tmp_path):
    monkeypatch.setattr(TE, "_CLAUDE_HEADLESS_CONFIG", tmp_path / "absent.json")
    assert "--advisor" not in TE._args_claude(tmp_path, "M")
    _cfg(monkeypatch, tmp_path, "{pas du json")
    assert "--advisor" not in TE._args_claude(tmp_path, "M")


def test_valeur_malformee_refusee(monkeypatch, tmp_path):
    _cfg(monkeypatch, tmp_path, {"conseiller": "opus --dangerously-skip-permissions"})
    assert "--advisor" not in TE._args_claude(tmp_path, "M")


def test_relu_a_chaque_appel(monkeypatch, tmp_path):
    p = _cfg(monkeypatch, tmp_path, {"conseiller": "opus"})
    assert _conseiller(TE._args_claude(tmp_path, "S")) == "opus"
    p.write_text(json.dumps({"conseiller": ""}), encoding="utf-8")
    assert "--advisor" not in TE._args_claude(tmp_path, "S")
