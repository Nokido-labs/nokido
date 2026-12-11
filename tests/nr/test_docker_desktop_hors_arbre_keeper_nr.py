"""NR 27/11 : Docker Desktop ne doit PAS etre un descendant du keeper.

Mesure : Desktop lance par CreateProcessAsUserW avait le keeper pour parent (psutil : 12584 <- 21992
NokidoDockerKeeper). Redemarrage de la pile vers 20:45Z : keeper ET backend Desktop muets a la meme seconde
(com.docker.backend.exe.log l.676, battement keeper perime 3291 s a 21:39:49Z), VM orpheline (crawl4ai vivant,
pipe absent) jusqu'a la releve de 21:39:55Z. Le lancement passe par un intermediaire qui se termine aussitot.
"""
import importlib.util
import inspect
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "tools" / "forge_docker_keeper.py"


def _module():
    spec = importlib.util.spec_from_file_location("forge_docker_keeper_nr_arbre", _SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_ligne_passe_par_un_intermediaire_ephemere():
    m = _module()
    exe = r"C:\Program Files\Docker\Docker\Docker Desktop.exe"
    app, ligne = m._ligne_lancement_detachee(exe, "")
    assert app.lower().endswith("cmd.exe")
    assert '/c start ""' in ligne and ('"%s"' % exe) in ligne


def test_arguments_conserves():
    m = _module()
    _, ligne = m._ligne_lancement_detachee(r"C:\x\a.exe", "--minimized")
    assert ligne.endswith('"C:\\x\\a.exe" --minimized')


def test_lancement_session_utilise_la_ligne_detachee():
    m = _module()
    src = inspect.getsource(m._launch_in_user_session)
    assert "_ligne_lancement_detachee(" in src
