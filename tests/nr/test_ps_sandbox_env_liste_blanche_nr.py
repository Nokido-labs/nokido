"""NR audit Cloudflare 18/12, F-9590f700fe (second controle Mammouth, confirme sur alpha) : le bac PowerShell
ne transmet plus l'environnement du hub (jetons, cles) au code qu'il execute. Liste blanche + variables PowerShell
sans secret ; heritage complet seulement sur LAFORGE_PS_ENV_HERITE=1."""
try:
    from nokido_agent.app.forge_ps_sandbox import PowerShellSandbox
except ImportError:  # pragma: no cover
    from forge_ps_sandbox import PowerShellSandbox


def _env(mode="CLM"):
    return PowerShellSandbox._build_env(None, mode)


def test_secret_du_hub_ne_passe_pas(monkeypatch):
    monkeypatch.delenv("LAFORGE_PS_ENV_HERITE", raising=False)
    monkeypatch.setenv("NOKIDO_JETON_FACTICE_NR", "valeur-factice")
    env = _env()
    assert "NOKIDO_JETON_FACTICE_NR" not in {k.upper() for k in env}


def test_variables_systeme_et_powershell_passent(monkeypatch):
    monkeypatch.delenv("LAFORGE_PS_ENV_HERITE", raising=False)
    monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
    monkeypatch.setenv("PSModulePath", r"C:\modules")
    env = {k.upper(): v for k, v in _env().items()}
    assert env.get("SYSTEMROOT") == r"C:\Windows"
    assert env.get("PSMODULEPATH") == r"C:\modules"
    assert env.get("__PSLOCKDOWNPOLICY") == "4"


def test_mode_plein_sans_verrou(monkeypatch):
    monkeypatch.delenv("LAFORGE_PS_ENV_HERITE", raising=False)
    assert "__PSLOCKDOWNPOLICY" not in {k.upper() for k in _env("FULL")}


def test_interrupteur_rend_l_heritage(monkeypatch):
    monkeypatch.setenv("LAFORGE_PS_ENV_HERITE", "1")
    monkeypatch.setenv("NOKIDO_JETON_FACTICE_NR", "valeur-factice")
    assert "NOKIDO_JETON_FACTICE_NR" in {k.upper() for k in _env()}
