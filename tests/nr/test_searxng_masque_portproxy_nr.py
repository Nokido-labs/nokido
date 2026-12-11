"""NR -- un portproxy Windows devant 127.0.0.1:8080 se NOMME, il ne se lit plus « SearXNG muet / Docker down » (20/11).

Mesure 20/11 : conteneur searxng-laforge running, IP de la machine:8080 = HTTP 200, 127.0.0.1:8080 = timeout. Un
portproxy relique du pivot dockerd-WSL (127.0.0.1:8080 -> IP WSL, svchost/iphlpsvc) est plus precis que la liaison
0.0.0.0 de Docker : les veilles degradaient en academic et reveillaient Docker pour rien. Contrats :
  1. table netsh avec une ecoute 127.0.0.1:<port> -> la cible « adresse:port » ;
  2. pas d'ecoute sur ce port (ou une autre adresse) -> None ;
  3. netsh qui echoue -> "ILLISIBLE", jamais None (UNKNOWN n'est pas NO).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_watch_agent as W  # noqa: E402

_TABLE = """
Écouter sur ipv4 :             Connecter à ipv4 :

Adresse         Port        Adresse         Port
--------------- ----------  --------------- ----------
127.0.0.1       8080        localhost     8080
127.0.0.1       2375        localhost     2375
"""


def test_ecoute_locale_du_port_rend_sa_cible():
    assert W._portproxy_masque(8080, _netsh=lambda: _TABLE) == "localhost:8080"


def test_port_sans_portproxy_rend_none():
    assert W._portproxy_masque(9999, _netsh=lambda: _TABLE) is None
    autre = _TABLE.replace("127.0.0.1       8080", "localhost        8080")
    assert W._portproxy_masque(8080, _netsh=lambda: autre) is None


def test_netsh_en_echec_est_illisible():
    def _boom():
        raise OSError("netsh absent")

    assert W._portproxy_masque(8080, _netsh=_boom) == "ILLISIBLE"
