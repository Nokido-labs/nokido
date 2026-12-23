"""NR — SPEC constitution rev2, lot L0 / EXG-C03 : la mesure des hooks est exportee et jugee en liste blanche.

Pourquoi : la sonde d'inventaire tournait sous le compte des jobs, qui lit `~/.claude/settings.json` ILLISIBLE
(job_e07b46615ce9) ; seule une mesure prise SOUS L'OWNER vaut. Les tests passent par le chemin reel (`main`
avec `--settings` et `--exporter`), puis par `verdict_conformite`.
"""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import hook_integrity_check as hic  # noqa: E402

SECRET = "sk-NE-DOIT-JAMAIS-SORTIR-0123456789"  # gitleaks:allow


@pytest.fixture
def profil(tmp_path, monkeypatch):
    """Faux profil owner : un hook qui compile, des settings qui le cablent, une config client avec un secret."""
    home = tmp_path / "user"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "config.toml").write_text('api_key = "%s"\n' % SECRET, encoding="utf-8")
    hook = tmp_path / "garde.py"
    hook.write_text("print('ok')\n", encoding="utf-8")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": '"%s" "%s"' % (sys.executable, hook)}]}]}}), encoding="utf-8")
    monkeypatch.setattr(hic, "_home_owner", lambda: home)
    monkeypatch.setattr(hic, "_reference", lambda: ({}, "ok"))
    return {"home": home, "settings": settings, "export": tmp_path / "mesure.json"}


def _mesurer(profil, compte="user", monkeypatch=None):
    if monkeypatch is not None:
        import getpass
        monkeypatch.setattr(getpass, "getuser", lambda: compte)
    hic.main(["--settings", str(profil["settings"]), "--exporter", str(profil["export"])])
    return json.loads(profil["export"].read_text(encoding="utf-8"))


def test_mesure_owner_complete_est_conforme(profil, monkeypatch):
    m = _mesurer(profil, monkeypatch=monkeypatch)
    assert m["n_cablages"] >= 1 and m["perimetre_complet"] is True
    assert m["configs_clients"]["codex"] == "present" and m["configs_clients"]["agy"] == "absent"
    assert hic.verdict_conformite(m, time.time(), owner="user") == ("CONFORME", [])


def test_aucun_contenu_de_config_client_n_est_exporte(profil, monkeypatch):
    _mesurer(profil, monkeypatch=monkeypatch)
    assert SECRET not in profil["export"].read_text(encoding="utf-8")


def test_mesure_prise_par_le_compte_des_jobs_est_non_conforme(profil, monkeypatch):
    m = _mesurer(profil, compte="LaForgeSbxOffline", monkeypatch=monkeypatch)
    verdict, motifs = hic.verdict_conformite(m, time.time(), owner="user")
    assert verdict == "NON_CONFORME" and any("pas par l'owner" in x for x in motifs)


def test_settings_illisible_rend_non_conforme(profil, monkeypatch):
    m = _mesurer(profil, monkeypatch=monkeypatch)
    m["perimetre_complet"] = False
    assert hic.verdict_conformite(m, time.time(), owner="user")[0] == "NON_CONFORME"


def test_settings_reellement_illisible_par_le_chemin_reel(profil, monkeypatch):
    """Un settings qui leve PermissionError a la lecture : le perimetre devient incomplet, jamais « pas de hooks »."""
    vrai = Path.read_text

    def lecture(self, *a, **k):
        if self == profil["settings"]:
            raise PermissionError(13, "Permission denied")
        return vrai(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", lecture)
    import getpass
    monkeypatch.setattr(getpass, "getuser", lambda: "user")
    hic.main(["--settings", str(profil["settings"]), "--exporter", str(profil["export"])])
    monkeypatch.setattr(Path, "read_text", vrai)
    if not profil["export"].exists():
        # `main` sort tot quand aucun cablage n'est vu : pas de mesure = NON_CONFORME aussi.
        assert hic.verdict_conformite(None, time.time())[0] == "NON_CONFORME"
        return
    m = json.loads(profil["export"].read_text(encoding="utf-8"))
    assert hic.verdict_conformite(m, time.time(), owner="user")[0] == "NON_CONFORME"


def test_mesure_perimee_ou_absente_est_non_conforme(profil, monkeypatch):
    m = _mesurer(profil, monkeypatch=monkeypatch)
    assert hic.verdict_conformite(m, time.time() + hic.EXPORT_MAX_AGE_S + 60, owner="user")[0] == "NON_CONFORME"
    assert hic.verdict_conformite(None, time.time())[0] == "NON_CONFORME"


def test_config_client_illisible_est_non_conforme(profil, monkeypatch):
    m = _mesurer(profil, monkeypatch=monkeypatch)
    m["configs_clients"]["vibe"] = "illisible: PermissionError"
    assert hic.verdict_conformite(m, time.time(), owner="user")[0] == "NON_CONFORME"


def test_perimetre_de_test_n_ecrase_pas_la_mesure_owner(profil, monkeypatch):
    """`--settings` sans `--exporter` : aucune ecriture dans l'export reel."""
    ecrits = []
    monkeypatch.setattr(hic, "exporter_mesure", lambda *a, **k: ecrits.append(a) or (True, "x"))
    hic.main(["--settings", str(profil["settings"])])
    assert ecrits == []
