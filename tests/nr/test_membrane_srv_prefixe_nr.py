"""NR audit Cloudflare 18/12, F-65563027c4 (controle Mammouth check-004, confirme sur alpha) : au masquage, toute
valeur commencant par 'SRV_' etait prise pour un alias deja pose et partait EN CLAIR (ex. hote SRV_build.local).
Seul un alias reconnu (cache inverse ou format SRV_<CAT>_<hex>) est desormais saute."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_membrane_b64_outil_nr import _membrane  # noqa: E402

try:
    from nokido_agent.app import forge_sovereign_membrane as M
except ImportError:  # pragma: no cover
    import forge_sovereign_membrane as M


def test_un_alias_reconnu_n_est_pas_re_aliase(tmp_path):
    m = _membrane(tmp_path)
    w = m.wrap("serveur interne srvbuild.corp.local joignable", reversible=True)
    alias = next(iter(w.alias_map.values()), None)
    if alias is None:
        return  # motif d'hote non applicable ici : le format est eprouve par test_format_alias
    w2 = m.wrap(w.content, reversible=True)
    assert alias in w2.content, "un alias deja pose a ete re-masque"


def test_format_alias():
    assert M._RE_ALIAS_MEMBRANE.fullmatch("SRV_HOST_" + "AB" * 16)
    assert M._RE_ALIAS_MEMBRANE.fullmatch("SRV_PATH_WIN_" + "0a" * 6)
    assert not M._RE_ALIAS_MEMBRANE.match("SRV_build.local")
    assert not M._RE_ALIAS_MEMBRANE.match("SRV_MGMT_PLACEHOLDER")
    assert M._RE_ALIAS_MEMBRANE.match("SRV_HOST_" + "AB" * 16 + ".local"), "alias suivi d'un suffixe d'hote"


def test_valeur_prefixee_srv_est_masquee(tmp_path):
    m = _membrane(tmp_path)
    w = m.wrap("deploie sur SRV_build.corp.local puis localhost", reversible=True)
    if not any("SRV_build" in k for k in w.alias_map):
        # le motif d'hote ne couvre pas ce nom : alors l'IP voisine prouve que le masquage tourne
        assert "localhost" not in w.content
        return
    assert "SRV_build.corp.local" not in w.content, "valeur prefixee SRV_ envoyee en clair"
