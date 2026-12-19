"""NR audit Cloudflare 18/12, F-9c2b757659 REFUTE sur alpha (controle Mammouth check-002) : le constat lisait le
passage JEA -> CLM sous risque eleve comme une retrogradation. C'est l'inverse : le endpoint JEA (LaForge_SysAdmin)
est un role d'administration ouvert par New-PSSession hors Job Object ; le CLM local tourne dans un Job Object avec
__PSLockdownPolicy=4. Ce NR empeche d'« appliquer » le constat : sous risque eleve, JEA configure part en CLM."""
try:
    from nokido_agent.app import forge_ps_sandbox as PS
except ImportError:  # pragma: no cover
    import forge_ps_sandbox as PS


class _Stop(Exception):
    pass


def _wrapper_choisi(monkeypatch, tmp_path, sb, code):
    monkeypatch.setattr(PS, "RUN_TMP", tmp_path)
    vus = []

    def _jea(self, p):
        vus.append("JEA")
        raise _Stop()

    def _clm(self, p):
        vus.append("CLM")
        raise _Stop()
    monkeypatch.setattr(PS.PowerShellSandbox, "_build_jea_wrapper", _jea)
    monkeypatch.setattr(PS.PowerShellSandbox, "_build_clm_wrapper", _clm)
    try:
        sb.run(code)
    except _Stop:
        pass
    return vus


CODE_RISQUE = "Get-ChildItem C:\\Windows\\System32 ; Write-Output admin"


def test_jea_sous_risque_eleve_part_en_clm(monkeypatch, tmp_path):
    sb = PS.PowerShellSandbox(mode="JEA", jea_config="LaForge_SysAdmin")
    assert sb._assess_risk(CODE_RISQUE) == "high"
    assert _wrapper_choisi(monkeypatch, tmp_path, sb, CODE_RISQUE) == ["CLM"]


def test_jea_sans_risque_reste_jea(monkeypatch, tmp_path):
    sb = PS.PowerShellSandbox(mode="JEA", jea_config="LaForge_SysAdmin")
    assert _wrapper_choisi(monkeypatch, tmp_path, sb, "Get-Date") == ["JEA"]
