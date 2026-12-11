"""NR : le pouls d'organes sonde le pont des pairs PAR LE CHEMIN PUBLIC (DNS public -> entree Funnel) et date
chaque resultat dans sandbox/logs/sonde_funnel.jsonl. Owner 17/11 : « je veux que le pont MCP vers ChatGPT web
soit pleinement fonctionnel » ; ChatGPT voyait « Connection failed » sans aucune trace serveur.

Trois etats, jamais deux : OK (clear), COUPE (warn), ILLISIBLE (warn, jamais clear : un agregat ne range pas
l'inconnu du cote sain).
"""

import json

import forge_organ_pulse as fop


def _brancher(monkeypatch, tmp_path, url="https://exemple.ts.net", ips=("1.2.3.4",), code=200, dns_ko=False,
              get_ko=False):
    journal = tmp_path / "sonde_funnel.jsonl"
    monkeypatch.setattr(fop, "SONDE_FUNNEL_LOG", journal)
    monkeypatch.setattr(fop, "_url_pont_public", lambda: url)

    def _doh(hote):
        if dns_ko:
            raise OSError("pas d'egress")
        return list(ips)

    def _get(ip, hote, chemin, timeout):
        if get_ko:
            raise ConnectionResetError("coupe")
        return code

    monkeypatch.setattr(fop, "_doh_ips", _doh)
    monkeypatch.setattr(fop, "_get_public", _get)
    return journal


def _lignes(journal):
    return [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines()]


def test_chemin_public_ok_clear_et_date(monkeypatch, tmp_path):
    j = _brancher(monkeypatch, tmp_path)
    statut, detail = fop._check_pont_public()
    assert statut == fop.CLEAR
    assert _lignes(j)[-1]["etat"] == "OK" and "ts" in _lignes(j)[-1]


def test_chemin_public_coupe_warn(monkeypatch, tmp_path):
    j = _brancher(monkeypatch, tmp_path, get_ko=True)
    statut, detail = fop._check_pont_public()
    assert statut == fop.WARN and "COUPE" in detail
    assert _lignes(j)[-1]["etat"] == "COUPE"


def test_dns_public_injoignable_illisible_jamais_clear(monkeypatch, tmp_path):
    j = _brancher(monkeypatch, tmp_path, dns_ko=True)
    statut, detail = fop._check_pont_public()
    assert statut == fop.WARN and "ILLISIBLE" in detail
    assert _lignes(j)[-1]["etat"] == "ILLISIBLE"


def test_url_non_configuree_illisible(monkeypatch, tmp_path):
    _brancher(monkeypatch, tmp_path, url="")
    statut, detail = fop._check_pont_public()
    assert statut == fop.WARN and "ILLISIBLE" in detail


def test_journal_ne_contient_pas_le_nom_public(monkeypatch, tmp_path):
    j = _brancher(monkeypatch, tmp_path, url="https://machine-secrete.tailnet.ts.net")
    fop._check_pont_public()
    assert "machine-secrete" not in j.read_text(encoding="utf-8")


def test_check_enregistre_dans_le_pouls():
    assert ("pont_public", fop._check_pont_public) in fop.CHECKS
