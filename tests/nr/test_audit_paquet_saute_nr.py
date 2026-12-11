# -*- coding: utf-8 -*-
"""NR — un paquet SAUTÉ par pip-audit n'est pas un paquet audité (UNKNOWN != NO).

__FORGE_COLOR__ = "immunitaire/guard : non-regression de l'audit des dependances (paquet saute)"

Mesure : le rapport porte {"name": "torch", "skip_reason": "... torch (2.13.0+cpu)"} (sans cle version) et le
verdict restait vert. Contrat : saute = illisible (bloquant), sauf audit reel sous la version publique PEP 440,
persiste dans le rapport avec audite_comme.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RAISON = "Dependency not found on PyPI and could not be audited: torch (2.13.0+cpu)"


def _dp(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    spec = importlib.util.spec_from_file_location("dist_promotion_saute_nr", ROOT / "tools" / "dist_promotion.py")
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "dist_promotion_saute_nr", mod)
    spec.loader.exec_module(mod)
    return mod


def _auditer(dp, tmp_path, saute, repli):
    """Audite 4 manifestes ; le 1er rapport porte `saute`. `repli` : dependances, None (rien ecrit) ou exception."""
    for f in dp.MANIFESTES_LIVRES:
        (tmp_path / f).write_text("x==1\n", encoding="utf-8")
    appels_repli = []

    def faux_executer(cmd, **k):
        entree = Path(cmd[cmd.index("-r") + 1])
        sortie = Path(cmd[cmd.index("-o") + 1])

        class R:
            returncode = 0
            stderr = ""

        if entree.parent == tmp_path:
            deps = [dict(saute)] if entree.name == dp.MANIFESTES_LIVRES[0] else []
        else:
            assert "--no-deps" in cmd and "--disable-pip" in cmd, cmd
            appels_repli.append(entree.read_text(encoding="utf-8").strip())
            if isinstance(repli, Exception):
                raise repli
            if repli is None:
                return R()
            deps = repli
        sortie.write_text(json.dumps({"dependencies": deps}), encoding="utf-8")
        return R()

    rapports = {}
    v = dp.auditer_snapshot(tmp_path, executer=faux_executer, rapports_sortie=rapports)
    return v, rapports, appels_repli


def test_un_saute_est_illisible(monkeypatch):
    dp = _dp(monkeypatch)
    rapports = {f: {"dependencies": []} for f in dp.MANIFESTES_LIVRES}
    rapports["requirements.txt"] = {"dependencies": [{"name": "torch", "skip_reason": RAISON}]}
    v = dp.verdict_audit(rapports)
    assert v["ok"] is False, v
    assert len(v["illisibles"]) == 1 and "torch" in v["illisibles"][0] and "requirements.txt" in v["illisibles"][0], v


@pytest.mark.parametrize("saute", [
    {"name": "torch", "skip_reason": RAISON},
    {"name": "torch", "version": "2.13.0+cpu", "skip_reason": "not found on PyPI"},
])
def test_etiquette_locale_auditee_sous_la_version_publique(monkeypatch, tmp_path, capsys, saute):
    dp = _dp(monkeypatch)
    v, rapports, appels = _auditer(dp, tmp_path, saute, [{"name": "torch", "version": "2.13.0", "vulns": []}])
    assert appels == ["torch==2.13.0"], appels
    assert v["ok"] is True and v["illisibles"] == [], v
    dep = rapports[dp.MANIFESTES_LIVRES[0]]["dependencies"][0]
    assert dep["audite_comme"] == "torch==2.13.0" and "skip_reason" not in dep, dep
    assert dp.verdict_audit(json.loads(json.dumps(rapports)))["ok"] is True
    assert "audite_comme torch==2.13.0" in capsys.readouterr().out


def test_faille_corrigeable_sur_la_version_publique_bloque(monkeypatch, tmp_path):
    dp = _dp(monkeypatch)
    repli = [{"name": "torch", "version": "2.13.0", "vulns": [{"id": "GHSA-t", "fix_versions": ["2.14.0"]}]}]
    v, _, _ = _auditer(dp, tmp_path, {"name": "torch", "skip_reason": RAISON}, repli)
    assert v["ok"] is False and v["illisibles"] == [], v
    assert len(v["bloquants"]) == 1 and "GHSA-t" in v["bloquants"][0] and "torch==2.13.0" in v["bloquants"][0], v


def test_saute_sans_etiquette_locale_reste_illisible(monkeypatch, tmp_path):
    dp = _dp(monkeypatch)
    saute = {"name": "prive", "skip_reason": "Dependency not found on PyPI and could not be audited: prive (0.1.0)"}
    v, _, appels = _auditer(dp, tmp_path, saute, [{"name": "prive", "version": "0.1.0", "vulns": []}])
    assert appels == [], appels
    assert v["ok"] is False and "prive" in v["illisibles"][0], v


@pytest.mark.parametrize("repli", [
    None,
    OSError("hors ligne"),
    [],
    [{"name": "torch", "skip_reason": "not found on PyPI"}],
    [{"name": "autre", "version": "2.13.0", "vulns": []}],
    [{"name": "torch", "version": "2.12.0", "vulns": []}],
    [{"name": "torch", "version": "2.13.0"}],
], ids=["pas_de_json", "non_lance", "vide", "encore_saute", "autre_nom", "autre_version", "sans_vulns"])
def test_repli_echoue_reste_illisible(monkeypatch, tmp_path, repli):
    dp = _dp(monkeypatch)
    v, rapports, appels = _auditer(dp, tmp_path, {"name": "torch", "skip_reason": RAISON}, repli)
    assert appels == ["torch==2.13.0"], appels
    assert v["ok"] is False and len(v["illisibles"]) == 1 and "torch" in v["illisibles"][0], v
    dep = rapports[dp.MANIFESTES_LIVRES[0]]["dependencies"][0]
    assert dep["skip_reason"] == RAISON and "audite_comme" not in dep, dep
