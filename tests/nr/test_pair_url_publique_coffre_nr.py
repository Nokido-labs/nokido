"""NR -- l'URL publique du pont se recopie au COFFRE depuis la declaration du service, et d'elle seule.

17/11 : le check `pont_public` du pouls rendait ILLISIBLE partout -- NOKIDO_PAIR_PUBLIC_URL ne vivait que
dans l'env injecte au service NokidoPairMCP (services.toml), absente du coffre et des jobs. Le mode
`--poser-url-publique` la recopie (par trusted_script : le compte des jobs ne peut pas ecrire le coffre).
Gardes : une SEULE declaration distincte, https exige, relecture du coffre ; jamais de valeur devinee.
Chemin reel : `_main()` de forge_organ_pulse (consommateur de l'URL), argv `--poser-url-publique`, coffre
remplace par un faux. JAMAIS dans forge_pair_mcp : la surface des pairs ne touche pas au coffre (57d274040
l'y avait mis, test_pair_mcp_nr l'a refuse ; deplace le 17/11).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PUBLIQUE = "https://noeud-test.tailnet-test.ts.net"


@pytest.fixture
def module():
    spec = importlib.util.spec_from_file_location("nr_pulse_url_coffre", ROOT / "tools/forge_organ_pulse.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _toml(tmp_path, *urls):
    blocs = []
    for i, u in enumerate(urls):
        blocs.append('[services.pont%d]\nport = %d\nenv = { PYTHONUTF8 = "1", NOKIDO_PAIR_PUBLIC_URL = "%s" }\n'
                     % (i, 8793 + i, u))
    blocs.append('[services.autre]\nport = 9000\nenv = { PYTHONUTF8 = "1" }\n')
    p = tmp_path / "services.toml"
    p.write_text("\n".join(blocs), encoding="utf-8")
    return p


class FauxCoffre:
    def __init__(self, divergent=False):
        self.valeurs, self.divergent = {}, divergent

    def poser(self, nom, valeur):
        self.valeurs[nom] = valeur

    def lire(self, nom):
        return "https://autre.example" if self.divergent else self.valeurs.get(nom)


def test_url_lue_dans_la_declaration_du_service(module, tmp_path):
    assert module.url_publique_du_service(_toml(tmp_path, PUBLIQUE + "/")) == PUBLIQUE


def test_aucune_ou_plusieurs_declarations_illisible(module, tmp_path):
    with pytest.raises(ValueError):
        module.url_publique_du_service(_toml(tmp_path))
    with pytest.raises(ValueError):
        module.url_publique_du_service(_toml(tmp_path, PUBLIQUE, "https://deux.tailnet-test.ts.net"))


def test_http_refuse(module, tmp_path):
    with pytest.raises(ValueError):
        module.url_publique_du_service(_toml(tmp_path, "http://noeud-test.tailnet-test.ts.net"))


def test_pose_puis_relecture_conforme(module, tmp_path):
    coffre = FauxCoffre()
    verdict = module.poser_url_publique(_toml(tmp_path, PUBLIQUE), poser=coffre.poser, lire=coffre.lire)
    assert verdict == "CONFORME"
    assert coffre.valeurs == {"NOKIDO_PAIR_PUBLIC_URL": PUBLIQUE}


def test_relecture_divergente_dite(module, tmp_path):
    verdict = module.poser_url_publique(_toml(tmp_path, PUBLIQUE), poser=FauxCoffre(True).poser,
                                        lire=FauxCoffre(True).lire)
    assert verdict == "DIVERGENTE"


def test_point_d_entree_cli_sans_imprimer_la_valeur(module, tmp_path, monkeypatch, capsys):
    coffre = FauxCoffre()
    monkeypatch.setattr(module, "_coffre", lambda: (coffre.poser, coffre.lire))
    monkeypatch.setattr(module, "CHEMIN_SERVICES", _toml(tmp_path, PUBLIQUE))
    monkeypatch.setattr("sys.argv", ["forge_organ_pulse.py", "--poser-url-publique"])
    assert module._main() == 0
    sortie = capsys.readouterr()
    assert "CONFORME" in sortie.out
    assert "tailnet-test" not in sortie.out + sortie.err
    assert coffre.valeurs["NOKIDO_PAIR_PUBLIC_URL"] == PUBLIQUE


def test_point_d_entree_cli_illisible_rc_non_nul(module, tmp_path, monkeypatch):
    monkeypatch.setattr(module, "_coffre", lambda: (FauxCoffre().poser, FauxCoffre().lire))
    monkeypatch.setattr(module, "CHEMIN_SERVICES", _toml(tmp_path))
    monkeypatch.setattr("sys.argv", ["forge_organ_pulse.py", "--poser-url-publique"])
    assert module._main() != 0


def test_la_surface_des_pairs_ne_porte_pas_le_coffre():
    source = (ROOT / "tools/forge_pair_mcp.py").read_text(encoding="utf-8")
    assert "get_secret" not in source and "poser_url_publique" not in source
