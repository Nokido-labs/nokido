"""NR 03/12 (choix owner « Ajouter a la liste ») : l'image officielle postgres:17-alpine est admise par le broker
Docker pour les BANCS DE TEST (conteneur jetable nokido-test-pg, port sur 127.0.0.1). L'admission est etroite :
une autre version, l'image nue ou un homonyme restent retenus (PARK), et les gardes d'evasion restent souverains.
"""
from __future__ import annotations

from nokido_agent.app import forge_docker_agent as da

BANC = ["run", "-d", "--rm", "--name", "nokido-test-pg", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
        "-p", "127.0.0.1:55432:5432"]


def test_postgres_17_alpine_admis_pour_le_banc():
    decision, motif = da.decide(BANC + ["postgres:17-alpine"])
    assert decision == "ALLOW", motif


def test_admission_etroite():
    for image in ("postgres", "postgres:16", "postgres:latest", "evil/postgres:17-alpine"):
        assert da.decide(BANC + [image])[0] == "PARK", image


def test_evasion_reste_refusee_meme_avec_l_image_admise():
    assert da.decide(["run", "--privileged", "postgres:17-alpine"])[0] == "DENY"
    assert da.decide(["run", "-v", "C:\\:/host", "postgres:17-alpine"])[0] == "DENY"


def test_le_banc_s_arrete_par_la_route_gouvernee():
    assert da.decide(["stop", "nokido-test-pg"])[0] == "ALLOW"
