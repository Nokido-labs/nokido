"""NR 03/12 (choix owner « Ajouter au hub ») : tools/nokido_hub.py ANNONCE les ressources a l'initialize et AIGUILLE
resources/list, resources/read, resources/templates/list et subscriptions/listen vers app/forge_mcp_ressources (logique
testee par test_mcp_ressources_listen_nr). Avant : capabilities {"tools": {}} seul, aucune de ces methodes servie.
"""
from __future__ import annotations

from pathlib import Path

HUB = (Path(__file__).resolve().parents[2] / "tools" / "nokido_hub.py").read_text(encoding="utf-8")


def test_initialize_annonce_les_ressources():
    assert '"capabilities": {"tools": {}}' not in HUB
    assert "_res.CAPACITES_SERVEUR" in HUB


def test_discover_et_initialize_partagent_une_seule_source_de_capacites():
    """04/12 (revue du pair + test reel job_90de7798107f) : le client MCP v2.4.0 en 2026-07-28 prend ses capacites
    dans server/discover (`this._serverCapabilities = result.discover.capabilities`). Le hub y annoncait
    `{"tools": {}}` seul pendant qu'initialize annoncait les ressources : resources=null cote client, ecoute
    abandonnee (« capabilities »). Une seule source, lue par les deux chemins."""
    assert '_res_discover({"tools": {}}' not in HUB
    debut = HUB.index("_res_discover(")
    assert "CAPACITES_SERVEUR" in HUB[debut:debut + 200]
    debut_init = HUB.index('"serverInfo": {"name": "Nokido-Hub"')
    assert "CAPACITES_SERVEUR" in HUB[debut_init:debut_init + 600]


def test_listes_2026_portent_ttl_et_portee_de_cache():
    """04/12 job_fbd67b03d307 : en 2026-07-28 le client v2.4.0 rejette resources/list sans `ttlMs` (nombre) ni
    `cacheScope` (public|private). 2025 : resultat inchange."""
    from app import forge_mcp_ressources as res

    for methode, brut in (("resources/list", {"resources": []}), ("resources/templates/list", {"resourceTemplates": []})):
        r26 = res.habiller_resultat(methode, brut, True)
        assert isinstance(r26["ttlMs"], int) and r26["cacheScope"] in ("public", "private")
        assert r26["resultType"] == "complete"
        assert res.habiller_resultat(methode, brut, False) == brut
    # (04/12) l'assertion « read sans ttlMs » figeait un defaut que le SDK v2.4.0 refute : la lecture est
    # couverte par test_lecture_2026_porte_ttl_et_portee_de_cache.
    assert "habiller_resultat(" in HUB


def test_lecture_2026_porte_ttl_et_portee_de_cache():
    """Constat 04/12 (client v2.4.0, job_30a2a6dc436a) : resources/read en 2026-07-28 rejete par le SDK,
    « ttlMs expected number, received undefined ». Le resultat de lecture porte lui aussi ttlMs + cacheScope.
    Lecture = contenu vivant (etat du corps) : TTL court, portee privee."""
    from nokido_agent.app import forge_mcp_ressources as r

    out = r.habiller_resultat("resources/read", {"contents": []}, True)
    assert isinstance(out.get("ttlMs"), int) and out["ttlMs"] <= r.TTL_LISTES_MS
    assert out.get("cacheScope") == "private"
    assert r.habiller_resultat("resources/read", {"contents": []}, False) == {"contents": []}


def test_ring_illisible_ne_lit_rien():
    """UNKNOWN != autorise : un ring absent ou illisible refuse (None), jamais une TypeError en 500."""
    from app import forge_mcp_ressources as res

    for ring in (None, "?", object()):
        assert res.lire(res.URI_BESOINS, ring) is None
        assert res.lister(ring) == {"resources": []}


def test_capacites_annoncees_egales_capacites_servies():
    """N'annoncer que ce qui est servi : subscribe = listen honore une URI ; listChanged faux tant que le filtre ne
    l'honore jamais (filtre_honore)."""
    from app import forge_mcp_ressources as res

    caps = res.CAPACITES_SERVEUR["resources"]
    honore = res.filtre_honore({"resourceSubscriptions": [res.URI_BESOINS], "resourcesListChanged": True}, 0)
    assert caps["subscribe"] is (res.URI_BESOINS in honore.get("resourceSubscriptions", []))
    assert caps["listChanged"] is bool(honore.get("resourcesListChanged"))


def test_methodes_aiguillees_vers_le_module():
    for methode in ('"resources/list"', '"resources/read"', '"resources/templates/list"', '"subscriptions/listen"'):
        assert ("method == %s" % methode) in HUB, methode
    assert "forge_mcp_ressources" in HUB


def test_listen_rend_un_flux_et_refuse_un_filtre_absent():
    debut = HUB.index('method == "subscriptions/listen"')
    bloc = HUB[debut:debut + 2500]
    assert "StreamingResponse" in bloc and "flux_listen(" in bloc
    assert "-32602" in bloc and "analyser_filtre(" in bloc
