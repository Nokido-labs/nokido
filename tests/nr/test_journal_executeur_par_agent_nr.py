"""NR 22/11 : tous les executeurs ecrivaient logs/task_executor.log en RotatingFileHandler ; sous Windows la rotation
d'un fichier tenu par N processus echoue (WinError 32) et chaque ligne produisait un « --- Logging error --- »
(journal superviseur OpencodeGlm 4,5 Mo de bruit). Contrat : un fichier PAR AGENT (un seul ecrivain), nom derive de
--agent ; sans --agent (import, tests), le nom historique."""
import importlib

te = importlib.import_module("nokido_agent.tools.forge_task_executor")


def test_un_fichier_par_agent():
    p = te._chemin_journal_executeur(["forge_task_executor.py", "--agent", "OPENCODE_GLM"])
    assert p.name == "task_executor_opencode_glm.log"


def test_deux_agents_deux_fichiers():
    a = te._chemin_journal_executeur(["x", "--agent", "MAMMOUTH_HEADLESS"])
    b = te._chemin_journal_executeur(["x", "--agent", "ANTIGRAVITY"])
    assert a != b


def test_sans_agent_nom_historique():
    assert te._chemin_journal_executeur(["x"]).name == "task_executor.log"
    assert te._chemin_journal_executeur(["x", "--agent"]).name == "task_executor.log"
