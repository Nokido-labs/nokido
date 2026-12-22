"""NR 10/12 (P0-1) : la voie officielle `forge_ci_reference` passe le preflight, l'env lock et la racine des preuves.

Chemin reel `forge_ci_reference.main` avec un `ci_local` factice (aucun test, aucun rejeu). Le verdict est lu sur la
ligne machine `PREFLIGHT_VERDICT=`, jamais sur le rc seul ; refus fail-closed sinon.
"""
from __future__ import annotations

import re
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(120)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import ci_local as L  # noqa: E402
import forge_ci_reference as C  # noqa: E402

SHA = "abc123"


def _racine_workflow():
    t = (ROOT / ".github" / "workflows" / "ci-selfhosted.yml").read_text(encoding="utf-8")
    return set(re.findall(r"NOKIDO_PREUVES_PARTAGEES:\s*'([^']*)'", t))


@pytest.mark.parametrize("nr", [
    "test_ci_reference_preflight_nr.py",
    "test_env_lock_lock_runtime_nr.py",
    "test_ci_lock_hashes_nr.py",
    "test_claude_headless_advisor_trace_nr.py",
    "test_claude_headless_outil_agent_nr.py",
    "test_audit_paquet_saute_nr.py",
    "test_changelog_voie_officielle_nr.py",
    "test_ui_campaign_page_figee_bornee_nr.py",
    "test_suite_pure_par_blocs_nr.py",
    "test_reprise_preuve_suite_pure_nr.py",
    "test_banc_snn_monitor_prod_replay_nr.py",
])
def test_nr_du_10_12_dans_le_plan_certifiant(nr):
    """P0-3a : le plan hache dans la preuve (PURE_TESTS, BLOCS_ISOLES) collecte chaque NR du lot."""
    chemin = "tests/nr/" + nr
    assert (ROOT / chemin).is_file()
    assert chemin in L.PURE_TESTS or chemin in str(L.BLOCS_ISOLES)


REPRISE_OK = "[reprise] gates CERTIFIES par cette preuve\n  [preuve-reprise] sha=abc123 par=sha"


def _faux(verdict, rc_pre=0, ligne=True, sortie_reprise=REPRISE_OK):
    appels = []

    def executer(cmd, **k):
        appels.append((list(cmd), k.get("env") or {}))
        if "tools/ci_local.py" in cmd and "--preflight" in cmd:
            out = ("PREFLIGHT_VERDICT=%s\n" % verdict) if ligne else "bruit\n"
            return types.SimpleNamespace(returncode=rc_pre, stdout=out, stderr="")
        if "--reprendre-preuve" in cmd:
            return types.SimpleNamespace(returncode=0, stdout=sortie_reprise, stderr="")
        return types.SimpleNamespace(returncode=0, stdout="Tous les gates", stderr="")

    return appels, executer


def _lancer(tmp_path, verdict, **kw):
    appels, ex = _faux(verdict, **kw)
    rc = C.main(["--sha", SHA, "--dossier", str(tmp_path)], executer=ex, preflight_actif=True)
    return rc, appels


def _ci(appels):
    return [(c, e) for c, e in appels if "tools/ci_local.py" in c]


def _etages(appels):
    return [(c, e) for c, e in _ci(appels) if "--preflight" not in c]


def test_racine_du_workflow_unique():
    assert len(_racine_workflow()) == 1
    assert C.racine_preuves_workflow() in _racine_workflow()


@pytest.mark.parametrize("v", ["REJEU_CERTIFIABLE", "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME"])
def test_certifiable_lance_l_etage_complet_avec_env_lock_et_racine(tmp_path, v):
    rc, appels = _lancer(tmp_path, v)
    assert rc == 0
    pre = _ci(appels)[0][0]
    assert "--preflight" in pre and "--env-lock" in pre and pre[pre.index("--reference") + 1] == SHA
    ((cmd, env),) = _etages(appels)
    assert "--env-lock" in cmd and "--reprendre-preuve" not in cmd
    assert "--impacte" not in cmd and cmd[-3:] == ["--reference", SHA, "--turbo"]
    assert env["NOKIDO_PREUVES_PARTAGEES"] == C.racine_preuves_workflow()
    assert "NOKIDO_CI_TURBO_XDIST" not in env


@pytest.mark.parametrize("pre_vol", [[], ["--pre-vol"]])
def test_env_isole_non_pret_refuse_avant_tout_etage(tmp_path, capsys, pre_vol):
    """22/12 : lock neuf, env isole jamais construit, deux CI vertes non signables. Le refus vient AVANT la suite."""
    appels, ex = _faux("REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME")
    rc = C.main(["--sha", SHA, "--dossier", str(tmp_path), *pre_vol], executer=ex, preflight_actif=True,
                env_isole=lambda _s: (False, "env isole ABSENT"))
    assert rc == 11 and _etages(appels) == [] and "env isole ABSENT" in capsys.readouterr().out


def test_env_isole_pret_laisse_passer(tmp_path):
    appels, ex = _faux("REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME")
    rc = C.main(["--sha", SHA, "--dossier", str(tmp_path)], executer=ex, preflight_actif=True,
                env_isole=lambda _s: (True, "CONFORME"))
    assert rc == 0 and len(_etages(appels)) == 1


def test_env_isole_pret_trois_etats_sur_le_vrai_lock(tmp_path):
    """Absent, divergent, conforme : juge par le vrai lire_lock / cle_env / reconcilier."""
    import forge_ci_lock as K
    octets = (ROOT / C.LOCK_JUGE).read_bytes()
    lock, _m = K.lire_lock(ROOT / C.LOCK_JUGE)

    def juge(relever, lire=lambda _s: octets):
        return C._env_isole_pret(SHA, racine=tmp_path, lire_au_sha=lire, relever=relever)

    ok, motif = juge(None)
    assert not ok and "ABSENT" in motif
    exe = tmp_path / K.cle_env(lock, "%d.%d.%d" % sys.version_info[:3]) / (
        "Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert juge(lambda *_a: {})[0] is False
    assert juge(lambda *_a: 1 / 0)[1].startswith("env isole NON MESURE")
    assert juge(None, lire=lambda _s: None)[0] is False
    assert juge(lambda *_a: dict(lock["paquets"]))[0] is True


def test_preflight_apres_changelog_avant_etage(tmp_path):
    _rc, appels = _lancer(tmp_path, "REJEU_CERTIFIABLE")
    noms = ["changelog" if "forge_changelog.py" in " ".join(c) else "pre" if "--preflight" in c else "etage"
            for c, _e in appels]
    assert noms == ["changelog", "pre", "etage"]


def test_reprise_possible_passe_reprendre_preuve_et_s_arrete_si_certifie(tmp_path):
    rc, appels = _lancer(tmp_path, "REPRISE_POSSIBLE")
    assert rc == 0
    ((cmd, env),) = _etages(appels)
    assert "--reprendre-preuve" in cmd and "--no-tests" in cmd and "--env-lock" in cmd
    assert env["NOKIDO_PREUVES_PARTAGEES"] == C.racine_preuves_workflow()


def test_reprise_refusee_a_l_execution_rejoue_en_complet(tmp_path):
    rc, appels = _lancer(tmp_path, "REPRISE_POSSIBLE", sortie_reprise="rien repris")
    assert rc == 0
    etages = _etages(appels)
    assert len(etages) == 2 and "--reprendre-preuve" in etages[0][0]
    assert "--turbo" in etages[1][0] and "--reprendre-preuve" not in etages[1][0]


@pytest.mark.parametrize("sortie", [
    "[reprise] gates CERTIFIES par cette preuve\n  [preuve-reprise] sha=deadbeef0000 par=sha",  # autre sha
    "[reprise] gates CERTIFIES par cette preuve",  # sha non nomme
])
def test_reprise_d_un_autre_sha_ou_non_nommee_n_est_pas_une_certification(tmp_path, sortie):
    rc, appels = _lancer(tmp_path, "REPRISE_POSSIBLE", sortie_reprise=sortie)
    etages = _etages(appels)
    assert rc == 0 and len(etages) == 2 and "--turbo" in etages[1][0]


@pytest.mark.parametrize("v,rc_pre", [("REJEU_NON_CERTIFIABLE", 2), ("ILLISIBLE", 3), ("N_IMPORTE_QUOI", 0)])
def test_non_certifiable_illisible_refuses_sans_etage(tmp_path, capsys, v, rc_pre):
    rc, appels = _lancer(tmp_path, v, rc_pre=rc_pre)
    assert rc != 0 and _etages(appels) == []
    assert "REFUS" in capsys.readouterr().out


def test_ligne_machine_absente_refus(tmp_path):
    rc, appels = _lancer(tmp_path, "REJEU_CERTIFIABLE", ligne=False)
    assert rc != 0 and _etages(appels) == []


def test_rc_contredit_le_verdict_refus(tmp_path):
    rc, appels = _lancer(tmp_path, "REJEU_CERTIFIABLE", rc_pre=2)
    assert rc != 0 and _etages(appels) == []


def test_codes_de_sortie_du_preflight():
    assert [L._rc_preflight(v) for v in ("REPRISE_POSSIBLE", "REJEU_CERTIFIABLE",
                                         "REJEU_CERTIFIABLE_SI_ENV_LOCK_CONFORME")] == [0, 0, 0]
    assert L._rc_preflight("REJEU_NON_CERTIFIABLE") == 2
    assert L._rc_preflight("ILLISIBLE") == 3 and L._rc_preflight("autre") == 3
