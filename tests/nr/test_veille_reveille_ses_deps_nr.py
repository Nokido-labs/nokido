"""NR 27/11 : reveiller le worker de veille sans reveiller ses deps a la demande = interblocage.

Mesure : NokidoWatchAgent deps = [8766, 8080] (proxy_deno/core/services.toml:2455) ; :8080 = NokidoSearxng,
disabled=true (on-demand). searxng arrete 19:58Z -> veille wj_15bd968092 `pending keywords` ~50 min, worker reparti
30 s apres le demarrage de searxng (logs/supervisor/NokidoWatchAgent.log 22:07:19Z). Angle mort du NR voisin
test_deps_on_demand_ont_un_rallumeur_vivant_nr : il saute les consommateurs disabled.
"""
import inspect

import nokido_agent.app.forge_watch_agent as _W


def _module():
    return _W


def test_le_worker_reel_ne_depend_plus_durement_de_searxng():
    """Owner 03/12 (services.toml, deps = [8766]) : 8080 RETIRÉ des deps du worker -- en dep dure searxng tuait TOUT
    l'organe (digestion nocturne comprise) Docker éteint ; les étapes de recherche gèrent BLOQUE_PAR_DEPENDANCE par
    noeud. 04/12 : l'ancienne assertion (« dépend de searxng ») figeait le contrat révoqué. SSoT illisible = None,
    jamais lu comme « aucune dep » ; le mécanisme de réveil des deps reste couvert par les trois tests suivants."""
    W = _module()
    deps = W._dependances_a_la_demande("NokidoWatchAgent")
    assert deps is not None, "SSoT des services ILLISIBLE"
    assert "NokidoSearxng" not in deps, deps


def test_seuls_les_proprietaires_disabled_sont_reveilles(tmp_path):
    W = _module()
    t = tmp_path / "services.toml"
    t.write_text(
        '[[service]]\nname = "Conso"\ndisabled = true\ndeps = [8766, 9000]\n\n'
        '[[service]]\nname = "Hub"\ndisabled = false\nport = 8766\n\n'
        '[[service]]\nname = "Dep"\ndisabled = true\nport = 9000\n', encoding="utf-8")
    assert W._dependances_a_la_demande("Conso", chemin=t) == ["Dep"]


def test_ssot_illisible_n_est_pas_aucune_dep(tmp_path):
    W = _module()
    assert W._dependances_a_la_demande("Conso", chemin=tmp_path / "absent.toml") is None


def test_le_reveil_passe_par_les_deps_avant_le_consommateur():
    W = _module()
    src = inspect.getsource(W._reveiller_consommateur)
    assert "_dependances_a_la_demande(" in src
    assert src.index("_dependances_a_la_demande(") < src.index('_url_reveil("NokidoWatchAgent")')
