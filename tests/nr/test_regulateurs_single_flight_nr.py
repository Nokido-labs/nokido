"""NR revue externe 18/12, point A (mesure job_cadea7246b71) : les regulateurs periodiques du sampler de
forge_resource_manager ne tournent jamais en double. Un declenchement pendant qu'un thread du meme nom vit
est saute et compte ; une fois le thread fini, le declenchement suivant part.
Cliquet : les 7 sites du sampler passent par _ThreadUnique, jamais par threading.Thread nu."""
import inspect
import threading

from nokido_agent.app import forge_resource_manager as RM


def test_second_declenchement_saute_tant_que_le_premier_vit():
    RM._SINGLE_FLIGHT_SAUTES.pop("nr_regulateur", None)
    lache = threading.Event()
    appels = []

    def tick():
        appels.append(1)
        lache.wait(5)

    assert RM._ThreadUnique(target=tick, name="nr_regulateur").start() is True
    assert RM._ThreadUnique(target=tick, name="nr_regulateur").start() is False
    assert RM._ThreadUnique(target=tick, name="nr_regulateur").start() is False
    assert RM._SINGLE_FLIGHT_SAUTES["nr_regulateur"] == 2
    lache.set()
    for t in threading.enumerate():
        if t.name == "nr_regulateur":
            t.join(5)
    assert len(appels) == 1, "le regulateur a tourne en double"
    fini = threading.Event()
    assert RM._ThreadUnique(target=fini.set, name="nr_regulateur").start() is True
    assert fini.wait(5)


def test_noms_differents_independants():
    a, b = threading.Event(), threading.Event()
    assert RM._ThreadUnique(target=lambda: a.wait(2), name="nr_a").start() is True
    assert RM._ThreadUnique(target=b.set, name="nr_b").start() is True
    assert b.wait(2)
    a.set()


def test_cliquet_sampler_sans_thread_nu_pour_les_regulateurs():
    src = inspect.getsource(RM._sampler_loop)
    for cible in ("lmstudio_arret_si_inactif", "_arbitrage_consolidation_tick", "tick_llama_non_justifies",
                  "expirer_baux", "_regulation_disque_tick", "_regulation_hamilton_tick", "_alerter_organe_gonfle"):
        assert f"threading.Thread(target={cible}" not in src
        assert f"threading.Thread(target=lambda: {cible}" not in src
        assert cible in src, f"{cible} n'est plus lance par le sampler : mettre a jour ce cliquet"
    assert src.count("_ThreadUnique(") >= 7
