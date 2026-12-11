# -*- coding: utf-8 -*-
"""NR decision owner 06/12 (« la technique du pointeur existe » ; choix « pointeur pour les juges CLI ») : un prompt de
TACHE d'organe (ask(consigne_systeme=) -> tache_organe) part vers Claude/AGY par POINTEUR -- prompt ENTIER dans
<workdir>/agy_dossiers/<sha12>.md, CONSERVE (audit du texte exact : le 06/12 on ne pouvait pas savoir ce que Claude
avait recu), message court ; le sha12 remonte dans la trace. Le drapeau traverse le relais :8770."""
import asyncio
import json
import types

from nokido_agent.app import forge_agent_proxy as fap
from nokido_agent.tools import forge_agy_relay as relais

PROMPT = "Pour chaque question, dis si les affirmations y repondent. Reponds en JSON."


def test_relais_transmet_le_drapeau_tache_organe():
    vus = {}

    def demander(p, sp, **kw):
        vus.update(kw)
        return {"response": "r", "prompt_sha12": "abc123def456"}
    r = relais.traiter({"prompt": "p", "tache_organe": True}, demander)
    assert vus.get("tache_organe") is True and r["prompt_sha12"] == "abc123def456"


def test_claude_cli_tache_organe_par_pointeur_conserve(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_AGY_RELAY_INTERNE", "1")  # lancement direct (comme dans le relais)
    monkeypatch.setenv("LAFORGE_AGY_WORKDIR", str(tmp_path))
    monkeypatch.setattr(fap, "_synchroniser_identifiants_claude", lambda *a, **k: "A_JOUR")
    vu = {}

    def _run(cmd, input=None, **kw):
        vu.update(cmd=cmd, input=input)
        return types.SimpleNamespace(stdout=json.dumps({"result": "ok", "modelUsage": {"claude-haiku-5-5": {}}}),
                                     stderr="", returncode=0)
    monkeypatch.setattr("subprocess.run", _run)
    c = fap.ClaudeCLI()
    c.tache_organe = True
    assert asyncio.run(c.ask(PROMPT, [], "CONSIGNE", 100, 10)) == "ok"
    # 06/12 mesure (job_3698c7330c49) : par pointeur, l'outil Read de Claude coupe les lignes > 2000 car. -- 11 lignes
    # du prompt de redaction v22 (consigne 2284, fragments) : le prompt ENTIER passe par stdin, le fichier est l'ARCHIVE
    assert vu["input"] == PROMPT and "--add-dir" not in vu["cmd"]
    fichier = tmp_path / "agy_dossiers" / ("%s.md" % c.prompt_sha12)
    assert fichier.read_text(encoding="utf-8") == PROMPT  # conserve apres l'appel (audit, sha12 trace)


def test_claude_cli_hors_tache_inchange(monkeypatch, tmp_path):
    monkeypatch.setenv("LAFORGE_AGY_RELAY_INTERNE", "1")
    monkeypatch.setenv("LAFORGE_AGY_WORKDIR", str(tmp_path))
    monkeypatch.setattr(fap, "_synchroniser_identifiants_claude", lambda *a, **k: "A_JOUR")
    vu = {}
    monkeypatch.setattr("subprocess.run", lambda cmd, input=None, **kw: vu.update(input=input) or
                        types.SimpleNamespace(stdout=json.dumps({"result": "ok"}), stderr="", returncode=0))
    asyncio.run(fap.ClaudeCLI().ask(PROMPT, [], None, 100, 10))
    assert vu["input"] == PROMPT and not (tmp_path / "agy_dossiers").exists()


def test_les_deux_jurys_tracent_les_prompts():
    # rejeu v22 (job_1a3eb4351230) : jury des preuves « prompts: 1 », jury du code « prompts: 0 » -- cle absente
    import inspect
    from nokido_agent.app import forge_watch_agent as W
    src = inspect.getsource(W)
    assert src.count('"essais", "prompts")') == 2, "jury_detail des preuves ET du code"


def test_geminicli_pointeur_systematique_et_conserve_pour_une_tache():
    import inspect
    src = inspect.getsource(fap.GeminiCLI.ask)
    assert "_archiver_prompt_tache(self, prompt, _wd)" in src  # archive (sha12) pour une tache d'organe
    # 07/12 (test_agy_texte_isole_nr) : le pointeur vit dans un dossier ISOLE rendu apres l'appel ; l'audit d'une tache
    # d'organe repose sur l'ARCHIVE ci-dessus (meme sha12), plus sur le pointeur laisse dans C:\tmp.
    assert "_os.rmdir(_iso)" in src
