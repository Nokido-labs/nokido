"""NR -- coherence des extras de pyproject.toml (audit packaging, relu contre alpha le 2026-12-18).

Constats MESURES dans `pyproject.toml` avant correction :
  - `textual>=0.70.0` dans `ui` et `cli`, `textual>=8.2.4` dans `organisme` : deux planchers pour un meme paquet,
    selon l'extra installe on obtient une TUI qui n'a jamais tourne avec le code.
  - `all` (commentaire : « vraiment tout ») n'incluait ni `cli` (click) ni `sauvegarde` (py7zr).
  - `full` excluait `cli`, `sauvegarde` et `netcfg` sans que son contrat le dise.

Ce test ne FACTORISE rien : `organisme` garde sa liste explicite (la faire dependre de `[ml]` ou `[netcfg]`
elargirait l'installation). Il verrouille seulement :
  1. un meme paquet porte le MEME plancher dans tous les extras (exceptions bornees, justifiees) ;
  2. aucun doublon dans un meme extra ;
  3. `all` = union de tous les extras sauf `dev` ;
  4. chaque extra est classe DANS ou HORS `full`, avec la raison : un extra neuf force une decision.
"""
import re
import sys
from pathlib import Path

import pytest

if sys.version_info < (3, 11):  # pragma: no cover
    pytest.skip("tomllib requis (Python >= 3.11)", allow_module_level=True)
import tomllib

RACINE = Path(__file__).resolve().parents[2]
PROJET = "nokido-agent"

# Exceptions de plancher : {paquet_normalise: raison}. VIDE aujourd'hui ; toute entree doit dire pourquoi deux
# planchers coexistent (jamais « a cause de l'historique »).
EXCEPTIONS_PLANCHER: dict[str, str] = {}

# Contrat de `full` : stack d'usage courant, sans materiel lourd ni outillage de developpement.
FULL_DEDANS = {"hub", "rag", "llm", "cloud", "ui", "cli", "sauvegarde", "git", "docker", "docs"}
FULL_DEHORS = {
    "ml": "torch + torch-geometric + sentence-transformers : plusieurs Go",
    "organisme": "pile complete du superviseur (torch, qdrant, netcfg) : profil serveur, pas usage courant",
    "ami": "jax : lourd, recherche",
    "bench": "outillage de mesure (ragas, langfuse)",
    "security": "semgrep : lourd, outillage CI",
    "netcfg": "pilotage d'equipements reseau (SSH, Visio) : usage specialise",
    "dev": "outillage de developpement",
}
BUNDLES = {"full", "all"}
HORS_ALL = {"dev"}


def _extras() -> dict[str, list[str]]:
    data = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["optional-dependencies"]


def _norme(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", nom).lower()


def _decoupe(spec: str) -> tuple[str, set[str], str | None]:
    """'textual>=8.2.4' -> ('textual', set(), '8.2.4') ; 'nokido-agent[hub,rag]' -> ('nokido-agent', {hub, rag}, None)."""
    corps = spec.split(";", 1)[0].strip()
    m = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[([^\]]*)\])?\s*(.*)$", corps)
    assert m, f"specification illisible : {spec!r}"
    nom, sous, reste = m.group(1), m.group(2), m.group(3)
    plancher = re.search(r">=\s*([0-9][0-9A-Za-z.]*)", reste)
    return _norme(nom), {s.strip() for s in (sous or "").split(",") if s.strip()}, (plancher.group(1) if plancher else None)


def _inclus(extras: dict[str, list[str]], nom: str) -> set[str]:
    """Extras auto-references par `nokido-agent[...]` dans l'extra `nom` (un niveau, sans recursion)."""
    out: set[str] = set()
    for spec in extras[nom]:
        n, sous, _ = _decoupe(spec)
        if n == PROJET:
            out |= sous
    return out


def test_le_parseur_lit_les_extras_reels():
    ex = _extras()
    assert {"hub", "ui", "cli", "organisme", "full", "all"} <= set(ex), sorted(ex)
    assert _decoupe("textual>=8.2.4") == ("textual", set(), "8.2.4")
    assert _decoupe("nokido-agent[hub,rag]") == ("nokido-agent", {"hub", "rag"}, None)
    assert _decoupe("pywin32>=311; sys_platform == 'win32'")[2] == "311"


def test_un_meme_paquet_porte_le_meme_plancher_partout():
    planchers: dict[str, dict[str, str]] = {}
    for extra, specs in _extras().items():
        for spec in specs:
            nom, _, plancher = _decoupe(spec)
            if nom == PROJET or plancher is None:
                continue
            planchers.setdefault(nom, {})[extra] = plancher
    divergents = {n: p for n, p in planchers.items() if len(set(p.values())) > 1 and n not in EXCEPTIONS_PLANCHER}
    assert not divergents, f"planchers divergents entre extras : {divergents}"


def test_les_exceptions_de_plancher_sont_justifiees():
    for nom, raison in EXCEPTIONS_PLANCHER.items():
        assert len(raison.strip()) >= 20, f"exception {nom} sans raison"


def test_aucun_doublon_dans_un_meme_extra():
    for extra, specs in _extras().items():
        noms = [_decoupe(s)[0] for s in specs if _decoupe(s)[0] != PROJET]
        doublons = {n for n in noms if noms.count(n) > 1}
        assert not doublons, f"{extra} : {doublons}"


def test_all_contient_tous_les_extras_sauf_dev():
    ex = _extras()
    attendu = set(ex) - BUNDLES - HORS_ALL
    manque = attendu - _inclus(ex, "all")
    assert not manque, f"`all` (« vraiment tout ») oublie : {sorted(manque)}"


def test_chaque_extra_est_classe_dans_ou_hors_full():
    ex = _extras()
    elementaires = set(ex) - BUNDLES
    assert not (FULL_DEDANS & set(FULL_DEHORS)), "un extra ne peut etre a la fois dans et hors full"
    non_classes = elementaires - FULL_DEDANS - set(FULL_DEHORS)
    assert not non_classes, f"extra(s) neuf(s) sans decision pour `full` : {sorted(non_classes)}"
    fantomes = (FULL_DEDANS | set(FULL_DEHORS)) - elementaires
    assert not fantomes, f"contrat `full` cite des extras inexistants : {sorted(fantomes)}"


def test_full_respecte_son_contrat():
    inclus = _inclus(_extras(), "full")
    assert inclus == FULL_DEDANS, f"full : manque {sorted(FULL_DEDANS - inclus)}, en trop {sorted(inclus - FULL_DEDANS)}"


def test_les_bundles_ne_referencent_que_des_extras_existants():
    ex = _extras()
    for b in BUNDLES:
        inconnus = _inclus(ex, b) - set(ex)
        assert not inconnus, f"{b} reference des extras inexistants : {sorted(inconnus)}"
