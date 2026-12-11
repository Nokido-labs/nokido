"""NR 04/12 (owner) : un conteneur TIERS declare consommateur (n8n) garde searxng-laforge en vie.

Mesure : searxng-laforge arrete proprement (granian shutdown) ~2 min apres son ensure, n8n renvoyant
« fetch failed » : NokidoSearxng est endormi faute d'intention (docker.wanted perime). Tant qu'un consommateur
DECLARE tourne, le tick du keeper rafraichit docker.wanted et reveille NokidoSearxng si :8080 est ferme.
Une presence non declaree ne vaut toujours pas demande ; docker ps illisible ne rafraichit rien.
"""
import os
import sys
import time

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (_ROOT, os.path.join(_ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_docker_keeper as K  # noqa: E402


def _isoler(monkeypatch, tmp_path, declares="n8n", intention=True):
    monkeypatch.setattr(K, "WANT_FLAG", tmp_path / "docker.wanted")
    # 04/12 (choix owner « Intention ou sommeil ») : en marche ne vaut demande qu'avec une intention FRAICHE.
    dossier = tmp_path / "consommateurs"
    dossier.mkdir(exist_ok=True)
    monkeypatch.setattr(K, "INTENTIONS_CONSOMMATEURS", dossier)
    if intention:
        for nom in (n.strip() for n in declares.split(",") if n.strip()):
            (dossier / ("%s.wanted" % nom)).write_text(str(time.time()), encoding="utf-8")
    monkeypatch.setattr(K, "_audit", lambda *a, **k: None)
    monkeypatch.setitem(K._ETAT_CONSOMMATEURS, "dernier_reveil", float("-inf"))
    monkeypatch.setenv("DOCKER_KEEPER_CONSOMMATEURS", declares)
    reveils = []
    return reveils, (lambda: reveils.append(1))


def test_en_marche_sans_intention_ne_vaut_pas_demande(monkeypatch, tmp_path):
    """Relance du moteur -> unless-stopped faisait renaitre n8n : presence sans intention = aucune demande."""
    reveils, rev = _isoler(monkeypatch, tmp_path, intention=False)
    r = K._tick_consommateurs(1000.0, _ps=lambda: ["n8n"], _port_ouvert=lambda p: False, _reveiller=rev)
    assert not K.WANT_FLAG.exists()
    assert reveils == []
    assert r == {"consommateurs": [], "sans_intention": ["n8n"]}


def test_intention_perimee_ne_vaut_pas_demande(monkeypatch, tmp_path):
    reveils, rev = _isoler(monkeypatch, tmp_path)
    vieux = time.time() - K.consommateur_ttl_s() - 60
    (K.INTENTIONS_CONSOMMATEURS / "n8n.wanted").write_text(str(vieux), encoding="utf-8")
    r = K._tick_consommateurs(1000.0, _ps=lambda: ["n8n"], _port_ouvert=lambda p: False, _reveiller=rev)
    assert not K.WANT_FLAG.exists()
    assert r["sans_intention"] == ["n8n"]


def test_intention_illisible_ne_vaut_pas_demande(monkeypatch, tmp_path):
    reveils, rev = _isoler(monkeypatch, tmp_path)
    (K.INTENTIONS_CONSOMMATEURS / "n8n.wanted").write_text("pas un nombre", encoding="utf-8")
    r = K._tick_consommateurs(1000.0, _ps=lambda: ["n8n"], _port_ouvert=lambda p: False, _reveiller=rev)
    assert not K.WANT_FLAG.exists()
    assert r["sans_intention"] == ["n8n"]


def test_consommateur_declare_en_marche_rafraichit_la_demande(monkeypatch, tmp_path):
    reveils, reveiller = _isoler(monkeypatch, tmp_path)
    d = K._tick_consommateurs(1000.0, _ps=lambda: ["n8n", "autre"], _port_ouvert=lambda p: True,
                              _reveiller=reveiller)
    assert d == {"consommateurs": ["n8n"]}
    assert K.WANT_FLAG.exists() and time.time() - K.WANT_FLAG.stat().st_mtime < 5
    assert K._docker_wanted() is True or K.AUTO_LAUNCH
    assert reveils == []  # :8080 ouvert : rien a reveiller


def test_port_ferme_reveille_searxng_une_fois_par_fenetre(monkeypatch, tmp_path):
    reveils, reveiller = _isoler(monkeypatch, tmp_path)
    ferme = lambda p: False  # noqa: E731
    d1 = K._tick_consommateurs(5.0, _ps=lambda: ["n8n"], _port_ouvert=ferme, _reveiller=reveiller)
    d2 = K._tick_consommateurs(35.0, _ps=lambda: ["n8n"], _port_ouvert=ferme, _reveiller=reveiller)
    d3 = K._tick_consommateurs(5.0 + K._REVEIL_SEARXNG_ANTI_RAFALE_S, _ps=lambda: ["n8n"], _port_ouvert=ferme,
                               _reveiller=reveiller)
    assert d1["searxng"] == "reveil demande"   # premier tick apres boot (monotonic petit) : reveil quand meme
    assert d2["searxng"] == "anti_rafale"
    assert d3["searxng"] == "reveil demande"
    assert len(reveils) == 2


def test_presence_non_declaree_ne_vaut_pas_demande(monkeypatch, tmp_path):
    reveils, reveiller = _isoler(monkeypatch, tmp_path)
    assert K._tick_consommateurs(1000.0, _ps=lambda: ["n8n-sandbox-sandbox-api-1", "x"],
                                 _port_ouvert=lambda p: False, _reveiller=reveiller) is None
    assert not K.WANT_FLAG.exists() and reveils == []


def test_docker_ps_illisible_ne_rafraichit_rien(monkeypatch, tmp_path):
    reveils, reveiller = _isoler(monkeypatch, tmp_path)
    d = K._tick_consommateurs(1000.0, _ps=lambda: None, _port_ouvert=lambda p: False, _reveiller=reveiller)
    assert d == {"consommateurs": "ILLISIBLE"}
    assert not K.WANT_FLAG.exists() and reveils == []


def test_liste_vide_desactive(monkeypatch, tmp_path):
    reveils, reveiller = _isoler(monkeypatch, tmp_path, declares="")
    assert K.consommateurs_declares() == ()
    assert K._tick_consommateurs(1000.0, _ps=lambda: ["n8n"], _port_ouvert=lambda p: False,
                                 _reveiller=reveiller) is None
    assert not K.WANT_FLAG.exists()


def test_branche_dans_la_boucle_avant_la_relache():
    """Structurel : le tick consommateurs precede la decision de relache dans main()."""
    src = open(K.__file__, encoding="utf-8").read()
    i_conso = src.index("conso = _tick_consommateurs(time.monotonic())")
    i_relache = src.index("relache = _tick_release_at(time.time()) or _maybe_release(time.monotonic())")
    assert i_conso < i_relache
