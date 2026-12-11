"""NR 24/11 : tout process lance sous un compte du BAC recoit un jeton de JOB (RFC 8693), pas seulement run_job.

Mesure 24/11 : `run action=python` tournait sous LaForgeSbxOffline SANS NOKIDO_JOB_SUBJECT_TOKEN / NOKIDO_JOB_ID ; tout
client du hub y retombait sur le coffre statique (journal coffre_cloisonne_observations : OWNER_TUI lu en `-c`,
`__main__.py`). Seul forge_job_runner emettait le jeton. Choix owner « Progressif » + « conforme RFC » : le bac obtient
ses droits par echange (jeton de job -> jeton DPoP court), jamais par une identite statique.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
from app import forge_sandbox_exec as SX  # noqa: E402


def _emetteur(appels):
    def emettre(job_id, ttl=0, identite="JOB", now=None, script=None):
        appels.append({"job_id": job_id, "ttl": ttl, "script": script})
        return "jeton-temoin"
    return emettre


def test_compte_du_bac_recoit_un_jeton_de_job():
    appels, env = [], {}
    job = SX._jeton_de_job_pour_bac(SX.USER_OFFLINE, env, "python -c print(1)", 60, "abc123", emettre=_emetteur(appels))
    assert job == "sbx_abc123"
    assert env["NOKIDO_JOB_SUBJECT_TOKEN"] == "jeton-temoin" and env["NOKIDO_JOB_ID"] == "sbx_abc123"
    assert appels[0]["ttl"] <= 60 + 30 and appels[0]["script"] is None


def test_compte_online_aussi_et_identite_suit_le_script():
    appels, env = [], {}
    SX._jeton_de_job_pour_bac(SX.USER_ONLINE, env, r'python "C:\x\tools\forge_rss_watcher.py" --once', 30, "r1",
                              emettre=_emetteur(appels))
    assert appels[0]["script"] == "forge_rss_watcher.py" and env.get("NOKIDO_JOB_ID") == "sbx_r1"


def test_jeton_deja_fourni_par_run_job_n_est_pas_remplace():
    appels, env = [], {"NOKIDO_JOB_SUBJECT_TOKEN": "du-runner", "NOKIDO_JOB_ID": "job_x"}
    assert SX._jeton_de_job_pour_bac(SX.USER_OFFLINE, env, "python a.py", 60, "r2", emettre=_emetteur(appels)) is None
    assert env == {"NOKIDO_JOB_SUBJECT_TOKEN": "du-runner", "NOKIDO_JOB_ID": "job_x"} and not appels


def test_compte_trusted_hors_bac_ne_recoit_rien():
    appels, env = [], {}
    assert SX._jeton_de_job_pour_bac(SX.USER_TRUSTED, env, "python a.py", 60, "r3", emettre=_emetteur(appels)) is None
    assert env == {} and not appels


def test_emission_en_echec_ne_casse_pas_le_lancement():
    def boom(*a, **k):
        raise RuntimeError("route oauth absente")
    env = {}
    assert SX._jeton_de_job_pour_bac(SX.USER_OFFLINE, env, "python a.py", 60, "r4", emettre=boom) is None
    assert env == {}
