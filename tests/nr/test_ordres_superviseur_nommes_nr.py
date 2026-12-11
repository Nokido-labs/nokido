"""NR 02/12 (owner « corrige ca ») : 4 797 des 20 000 derniers ordres du superviseur journalises agent « ? »
(dont le sommeil de NokidoGraphExplorer a 22:01). Sources : le hub (_sup_call_sync n'envoyait que traceparent) et
forge_supervisor_ctl lance sans NOKIDO_CTL_AGENT par une quinzaine d'appelants. Tout ordre porte desormais un nom."""
import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("forge_supervisor_ctl_nr", RACINE / "tools" / "forge_supervisor_ctl.py")
CTL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CTL)


def test_ctl_sans_variable_d_environnement_se_nomme_quand_meme():
    """Le nom par defaut est non vide et accepte par le validateur du ctl."""
    nom = CTL._agent_par_defaut()
    assert nom and CTL._valider_ctl_agent(nom) == nom


def test_ctl_utilise_le_nom_par_defaut_dans_ses_appels():
    """_call retombe sur le nom par defaut quand NOKIDO_CTL_AGENT est absent."""
    src = (RACINE / "tools" / "forge_supervisor_ctl.py").read_text(encoding="utf-8")
    debut = src.index("def _call(")
    assert "_agent_par_defaut()" in src[debut:debut + 1500]


def test_valeur_refusee_reste_sans_nom_absente_prend_le_defaut(monkeypatch):
    """ABSENT != REFUSE : variable absente -> nom par defaut ; valeur hostile -> aucun en-tete."""
    vues = []

    class _R:
        status = 200

        def read(self):
            return b"{}"

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    monkeypatch.setattr(CTL, "_token", lambda: "jeton-nr")
    monkeypatch.setattr(CTL.urllib.request, "urlopen", lambda req, timeout=0: vues.append(req) or _R())
    monkeypatch.delenv("NOKIDO_CTL_AGENT", raising=False)
    CTL._call("/supervisor/status", "GET")
    assert vues[-1].get_header("Laforge-agent-name")
    monkeypatch.setenv("NOKIDO_CTL_AGENT", "A\r\nX: y")
    CTL._call("/supervisor/status", "GET")
    assert vues[-1].get_header("Laforge-agent-name") is None


def test_le_restart_hub_du_tray_se_nomme():
    """nokido_launcher (ordre restart-hub du tray) pose LaForge-Agent-Name sur ses POST au superviseur."""
    src = (RACINE / "tools" / "nokido_launcher.py").read_text(encoding="utf-8")
    debut = src.index('entetes = {"Authorization"')
    assert 'entetes["LaForge-Agent-Name"] = "TRAY_LAUNCHER"' in src[debut:debut + 400]


def test_le_hub_se_nomme_aupres_du_superviseur():
    """_sup_call_sync pose l'en-tete LaForge-Agent-Name."""
    src = (RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    debut = src.index("def _sup_call_sync(")
    assert '"LaForge-Agent-Name"' in src[debut:debut + 1500]
