"""NR -- la sante de crawl4ai se mesure sur le SERVICE, pas sur la taille de la VM Docker.

Mesure 2026-11-19 (docker inspect laforge-crawl4ai-1 + docker info) : le conteneur etait
`unhealthy`, 6 echecs de suite, alors que gunicorn et redis tournaient. Le healthcheck de
l'image amont (unclecode/crawl4ai:0.9.4) commence par `free -m` et sort 1 sous 2 048 Mio ;
or `free` dans un conteneur rend la memoire de la VM Docker, qui fait 1 961 Mio
(MemTotal=2056454144). Faux `unhealthy` pour 87 Mio, sans rapport avec l'etat du service :
TRANSPORT != APPLICATIF != CAPACITE. Un capteur toujours rouge n'est plus lu, et le jour ou
le service tombe vraiment personne ne le voit.

Le compose doit donc SURCHARGER le healthcheck par une sonde du service lui-meme.
"""

from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.crawl4ai.yml"


def _texte_sans_commentaires() -> str:
    if not COMPOSE.exists():
        # Fichier LOCAL (ignore par git) : absent d'un clone ou de la CI. Illisible n'est pas faux.
        import pytest

        pytest.skip("docker-compose.crawl4ai.yml absent (fichier local ignore par git)")
    lignes = COMPOSE.read_text(encoding="utf-8").splitlines()
    return "\n".join(l for l in lignes if not l.lstrip().startswith("#"))


def test_le_compose_surcharge_le_healthcheck():
    assert "healthcheck:" in _texte_sans_commentaires()


def test_la_sonde_interroge_le_service():
    assert "11235/health" in _texte_sans_commentaires()


def test_la_sonde_ne_depend_pas_de_la_ram_de_la_vm():
    t = _texte_sans_commentaires()
    assert "free -m" not in t and "free " not in t
