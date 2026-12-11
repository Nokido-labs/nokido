"""NR score sante 02/12 : NokidoGraphExplorer mis en SOMMEIL par la regulation (POST /supervisor/sleep a 22:01, machine
saturee) puis non reveille faute d'intention -- etat VOULU -- et compte « DOWN non critique » (-3) par le bilan.
STALE != DEAD, DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE : un service que le superviseur declare `sleeping` est au
repos. Registre illisible = on n'excuse rien."""
try:
    from nokido_agent.app import forge_health_diagnostic as H
except ImportError:  # pragma: no cover
    from app import forge_health_diagnostic as H


def test_port_d_un_service_endormi_par_le_superviseur():
    """Le port d'un service `sleeping` est rendu."""
    assert 7420 in H._ports_endormis({"NokidoGraphExplorer": "sleeping"})


def test_service_actif_n_est_pas_excuse():
    """Un service `running` muet n'est pas excuse."""
    assert 7420 not in H._ports_endormis({"NokidoGraphExplorer": "running"})


def test_registre_illisible_n_excuse_rien():
    """Sans registre, aucune excuse."""
    assert H._ports_endormis({}) == set()


def test_service_endormi_sans_penalite():
    """Endormi = au repos, 0 point retire."""
    p = H._penalite_services_http({"graph_explorer": {"up": False, "err": "URLError", "endormi": True}})
    assert p["points"] == 0 and p["down"] == [] and "graph_explorer" in p["idle"]


def test_vraie_panne_reste_penalisee():
    """Une panne reelle coute toujours 3 points."""
    p = H._penalite_services_http({"graph_explorer": {"up": False, "err": "URLError"}})
    assert p["points"] == 3 and p["down"] == ["graph_explorer"]
