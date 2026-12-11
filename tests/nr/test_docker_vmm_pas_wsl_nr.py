import inspect
from tools import forge_docker_keeper as k
from app import forge_resource_manager as rm


def test_demarrage_et_recyclage_sans_wsl():
    for f in (k._launch_docker_desktop, k._force_recycle_docker):
        src = inspect.getsource(f)
        assert "_wsl_shutdown(" not in src and "_wsl_unmount(" not in src
        assert '"wsl"' not in src


def test_vmmem_cmzygote_est_docker_soi():
    assert "vmmemcmzygote" in rm._DOCKER_PROCS
    assert "vmmemcmzygote" not in rm._DOCKER_PROCS_PARTAGES
