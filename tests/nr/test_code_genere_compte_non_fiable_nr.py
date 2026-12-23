"""NR audit Cloudflare 18/12, F-b17410f496 (second controle Mammouth ; rendu REEL par la lecture de
forge_code.CodeSandbox.generate_and_test : le prompt porte 3 documents RAG, pages de veille web comprises) :
le code genere par le LLM ne tourne plus sous le compte du hub mais sous le compte du code non fiable, hors ligne.
Compte indisponible = refus, jamais de repli sous le compte du hub. LAFORGE_CODE_SANDBOX_HUB=1 = ancien chemin."""
import asyncio

import pytest

try:
    from nokido_agent.app import forge_code as FC
    from nokido_agent.app import forge_sandbox_exec as SE
except ImportError:  # pragma: no cover
    import forge_code as FC
    import forge_sandbox_exec as SE


@pytest.fixture
def bac(monkeypatch, tmp_path):
    monkeypatch.delenv("LAFORGE_CODE_SANDBOX_HUB", raising=False)
    appels = []
    monkeypatch.setattr(SE, "dossier_scripts_bac", lambda: tmp_path)
    monkeypatch.setattr(SE, "compte_code_non_fiable", lambda online: "LaForgeSbxExec")

    def _spawn(cmd, online, timeout, user):
        appels.append({"online": online, "user": user})
        return {"stdout": "ok\n", "stderr": "", "exit_code": 0, "timed_out": False}
    monkeypatch.setattr(SE, "spawn_as_sandbox", _spawn)
    monkeypatch.setattr(FC.SafeRunner, "_run_sync",
                        lambda self, f: pytest.fail("code genere lance sous le compte du hub"))
    return appels


def test_code_genere_tourne_sous_le_compte_non_fiable_hors_ligne(bac):
    ok, out, _err = asyncio.run(FC.SafeRunner().run("print('ok')"))
    assert ok and out.strip() == "ok"
    assert bac == [{"online": False, "user": "LaForgeSbxExec"}]


def test_compte_indisponible_refuse_sans_repli(bac, monkeypatch):
    def _indispo(online):
        raise SE.CompteExecIndisponible("absent")
    monkeypatch.setattr(SE, "compte_code_non_fiable", _indispo)
    ok, _out, err = asyncio.run(FC.SafeRunner().run("print('ok')"))
    assert ok is False and "refusee" in err
    assert bac == []


def test_interrupteur_rend_l_ancien_chemin(monkeypatch):
    monkeypatch.setenv("LAFORGE_CODE_SANDBOX_HUB", "1")
    vus = []
    monkeypatch.setattr(FC.SafeRunner, "_run_sync", lambda self, f: vus.append(f) or (True, "", ""))
    monkeypatch.setattr(FC.SafeRunner, "_run_sync_bac", lambda self, c: pytest.fail("voie bac prise malgre l'interrupteur"))
    ok, _o, _e = asyncio.run(FC.SafeRunner().run("print(1)"))
    assert ok and len(vus) == 1
