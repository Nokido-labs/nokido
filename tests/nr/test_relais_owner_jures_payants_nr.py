"""NR 05/12 (owner « utiliser les LLM payants pour le jury : Claude Code et AGY CLI OAuth ») :
(1) le relais owner (:8770) ignorait `provider` et repondait TOUJOURS par AGY -- une demande claude_cli recevait une
    reponse AGY etiquetee Claude (provenance fausse) ; il aiguille desormais par fournisseur, inconnu = refus dit ;
(2) ClaudeCLI rappelait le relais depuis le relais lui-meme (boucle) : LAFORGE_AGY_RELAY_INTERNE le coupe ;
(3) hors session owner (job, trusted_script) le binaire est invisible -> « backend non pret » alors que le relais
    owner sert : disponible si binaire visible OU relais joignable."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))

from tools import forge_agy_relay as R  # noqa: E402
from nokido_agent.app import forge_agent_proxy as P  # noqa: E402


def test_relais_aiguille_par_fournisseur():
    assert R.choisir_demandeur("claude_cli") is R._demander_claude
    assert R.choisir_demandeur("gemini_cli") is R._demander_agy
    assert R.choisir_demandeur(None) is R._demander_agy
    assert R.choisir_demandeur("groq") is None


def test_long_prompt_relaye_pour_les_deux_cli():
    # 05/12 soir : le refus « > PROMPT_MAX » pour agy est remplace par le POINTEUR pose en aval par GeminiCLI
    # (forge_agent_proxy.prompt_par_pointeur, NR test_agy_prompt_par_pointeur_nr) ; le relais transmet entier.
    long = "x" * (R.PROMPT_MAX + 10)
    assert R.traiter({"prompt": long, "provider": "gemini_cli"}, lambda p, s: "ok") == {"response": "ok"}
    assert R.traiter({"prompt": long, "provider": "claude_cli"}, lambda p, s: "ok") == {"response": "ok"}


def test_claude_cli_ne_rappelle_pas_le_relais_depuis_le_relais():
    import inspect
    src = inspect.getsource(P.ClaudeCLI.ask)
    assert "LAFORGE_AGY_RELAY_INTERNE" in src


def test_disponible_par_le_relais_si_binaire_invisible(monkeypatch):
    for cls in (P.ClaudeCLI, P.GeminiCLI):
        monkeypatch.setattr(cls, "_BIN", r"C:\nulle_part\absent.exe")
        monkeypatch.setattr(P, "_relais_owner_joignable", lambda: True)
        assert cls().is_available()
        monkeypatch.setattr(P, "_relais_owner_joignable", lambda: False)
        assert not cls().is_available()
