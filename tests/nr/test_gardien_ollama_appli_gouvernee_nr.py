"""NR 05/12 (owner : « c'est une prothese, tu devrais pouvoir la gouverner ») : la MAJ du 04/12 15:12 a relance
l'appli de bureau `ollama app.exe` (15:13:43, APRES la fin de l'installeur silencieux : l'arret immediat du gardien
tombait dans le vide), et l'appli ressuscitait ollama.exe 1 s apres chaque sommeil superviseur (05/12 12:15:10 ->
12:15:11). Contrat : NokidoOllama seul maitre du serveur ; a CHAQUE passage du gardien l'appli est arretee si elle
tourne ; apres installation, son apparition TARDIVE est guettee ; chaque arret est RELU (REQUESTED != ACHIEVED)."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import nokido_launcher as L  # noqa: E402


class _Proc:
    def __init__(self, pid):
        self.pid, self.tue = pid, False

    def kill(self):
        self.tue = True


def test_appli_qui_apparait_tard_est_arretee():
    p = _Proc(42)
    vagues = [[], [], [p], []]  # l'installeur lance l'appli APRES coup
    r = L._arreter_appli_bureau_ollama(attente_s=10, pas_s=0, lister=lambda: vagues.pop(0) if vagues else [],
                                       dormir=lambda s: None)
    assert p.tue and r["arretees"] == 1 and r["survit"] is False, r


def test_appli_qui_survit_est_dite():
    p = _Proc(7)
    r = L._arreter_appli_bureau_ollama(attente_s=0, pas_s=0, lister=lambda: [p], dormir=lambda s: None)
    assert r["survit"] is True and r["arretees"] == 1, r


def test_rien_a_arreter():
    r = L._arreter_appli_bureau_ollama(attente_s=0, pas_s=0, lister=lambda: [], dormir=lambda s: None)
    assert r == {"vues": 0, "arretees": 0, "survit": False}, r


def test_lister_illisible_est_dit_jamais_sain():
    def panne():
        raise PermissionError("acces refuse")
    r = L._arreter_appli_bureau_ollama(attente_s=0, pas_s=0, lister=panne, dormir=lambda s: None)
    assert r.get("illisible") and r["survit"] is None, r


def test_branche_a_chaque_passage_et_apres_installation():
    import inspect
    src = inspect.getsource(L._action_ollama_maj)
    assert src.count("_arreter_appli_bureau_ollama(") >= 2, "chaque passage + guet apres installation"
