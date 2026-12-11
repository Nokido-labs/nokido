"""NR gain n°2 v2 : chaque description d'outil MCP dit QUAND l'utiliser, par une vraie phrase.

La v1 (e16689285) ajoutait « À utiliser selon le besoin. » a tout outil sans clause : ne disait rien
et alourdissait tools/list. Ici :
  - chaque outil du catalogue porte une clause d'usage (situation declenchante) ;
  - aucune formule generique (« selon le besoin », « si necessaire », « au besoin »...) ;
  - aucune clause identique sur deux outils (pas de suffixe partage) ;
  - la description servie est celle ECRITE dans le catalogue (pas de reecriture a la volee) ;
  - le poids total des descriptions reste <= +10 % de la mesure d'avant.
Enumeration : ToolRegistry._all_tools() et get_tool_list(ring=0). Les docker_* du gateway (description
amont, catalogue en cache) sont hors perimetre : ils ne sont pas dans le catalogue ecrit.
"""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from nokido_agent.app.forge_mcp_registry import ToolRegistry

SRC = Path(__file__).resolve().parents[2] / "app" / "forge_mcp_registry.py"

# Clause d'usage : la situation qui declenche l'appel.
CLAUSE = re.compile(
    r"(?i)(?:\b[àa] (?:utiliser|appeler|lancer|preferer|préférer)\b|\bquand\b|\blorsqu|"
    r"\bavant (?:de|d['’])|\bapr[eè]s (?:avoir|un|une|le|la)\b|\ben cas de\b|"
    r"\buse (?:it )?(?:when|before|after)\b)")
# Formules qui ne disent rien.
GENERIQUE = re.compile(
    r"(?i)(?:selon (?:le|les|vos|tes) besoins?|si n[ée]cessaire|au besoin|en fonction du besoin|"
    r"as needed|if needed|when needed|if necessary|[àa] utiliser selon)")

# Mesure d'AVANT les clauses (somme des len(description), catalogue ecrit, _all_tools hors forges
# dynamiques nommes) : 9 636 caracteres sur 57 outils, 51 sans clause (22/11/2026). Objectif owner : <= +10 %.
TAILLE_AVANT = 9636
TAILLE_MAX = int(TAILLE_AVANT * 1.10)


@pytest.fixture(scope="module")
def reg(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("reg")
    with patch("pathlib.Path.home", return_value=tmp):
        r = ToolRegistry(root_dir=tmp)
        r._event_bus = MagicMock()
        yield r


def _ecrits(reg):
    """Catalogue ECRIT : le brut + les 2 enveloppes forge (noms d'outils forges retires, ils varient)."""
    return reg._raw_tool_catalog() + reg._forge_dynamic_catalog()


def _servis(reg, monkeypatch):
    monkeypatch.delenv("LAFORGE_TOOLS_COMPACT", raising=False)
    monkeypatch.delenv("LAFORGE_DOCKER_TOOLS_LIST", raising=False)
    noms_ecrits = {t["name"] for t in _ecrits(reg)}
    vus = {}
    for t in list(reg._all_tools()) + list(reg.get_tool_list(ring=0)):
        if t["name"].startswith("docker_") and t["name"] not in noms_ecrits:
            continue  # gateway Docker : description amont, rapport a part
        vus.setdefault(t["name"], t)
    return vus


def _desc_sans_forges(t):
    d = t.get("description") or ""
    return d.split(" Outils forges : ", 1)[0]


def _clause(desc):
    """La phrase qui porte la clause d'usage (None si absente)."""
    for phrase in re.split(r"(?<=[.;:!?])\s+|\n", desc):
        if CLAUSE.search(phrase):
            return phrase.strip()
    return None


def test_chaque_outil_dit_quand_l_utiliser(reg, monkeypatch):
    fautifs = sorted(n for n, t in _servis(reg, monkeypatch).items() if not _clause(_desc_sans_forges(t)))
    assert not fautifs, f"{len(fautifs)} outil(s) sans clause d'usage : {fautifs}"


def test_aucune_formule_generique(reg, monkeypatch):
    fautifs = sorted(n for n, t in _servis(reg, monkeypatch).items() if GENERIQUE.search(t.get("description") or ""))
    assert not fautifs, f"formule generique dans : {fautifs}"


def test_aucune_clause_partagee(reg, monkeypatch):
    par_clause = {}
    for n, t in _servis(reg, monkeypatch).items():
        c = _clause(_desc_sans_forges(t))
        if c:
            par_clause.setdefault(c.lower(), []).append(n)
    doublons = {c: ns for c, ns in par_clause.items() if len(ns) > 1}
    assert not doublons, f"clause identique sur plusieurs outils (suffixe generique) : {doublons}"


def test_aucun_suffixe_final_partage(reg, monkeypatch):
    fins = {}
    for n, t in _servis(reg, monkeypatch).items():
        d = _desc_sans_forges(t).strip()
        fin = re.split(r"(?<=[.!?])\s+", d)[-1].lower() if d else ""
        fins.setdefault(fin, []).append(n)
    doublons = {f: ns for f, ns in fins.items() if f and len(ns) > 1}
    assert not doublons, f"derniere phrase identique sur plusieurs outils : {doublons}"


def test_description_servie_est_celle_du_catalogue(reg, monkeypatch):
    ecrits = {t["name"]: t["description"] for t in _ecrits(reg)}
    for n, t in _servis(reg, monkeypatch).items():
        assert t["description"] == ecrits[n], f"{n} : description reecrite entre catalogue et tools/list"


def test_pas_de_boucle_qui_suffixe_les_descriptions():
    src = SRC.read_text(encoding="utf-8")
    mutations = [l.strip() for l in src.splitlines()
                 if re.search(r"""\[["']description["']\]\s*(?:\+=|=\s*[^=\n]*\+)""", l)
                 and "Outils forges" not in l          # noms d'outils forges : contenu, pas clause
                 and "_COMPACT_PROP_DESC_MAX" not in l]  # vue compacte negociee : troncature de proprietes
    assert not mutations, f"description modifiee a la volee : {mutations}"
    assert not GENERIQUE.search(src.split("def _raw_tool_catalog", 1)[1].split("# -- HANDLERS", 1)[0])


def test_taille_totale_bornee(reg):
    total = sum(len(_desc_sans_forges(t)) for t in _ecrits(reg))
    print(f"\n[taille descriptions] avant={TAILLE_AVANT} apres={total} "
          f"delta={total - TAILLE_AVANT:+d} ({(total - TAILLE_AVANT) * 100 / TAILLE_AVANT:+.1f} %)")
    assert total <= TAILLE_MAX, f"{total} > {TAILLE_MAX} (avant {TAILLE_AVANT}, +10 % max)"
