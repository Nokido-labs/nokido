"""NR 08/12 (consigne skills_servies_par_hub_mcp) : le hub peut servir les skills de la SOURCE UNIQUE docs/skills
(extension MCP io.modelcontextprotocol/skills), derriere un interrupteur OFF par defaut. OFF = rien ; ON = octets
identiques a la source, ou rien (jamais une instruction caviardee ou tronquee). Gardes : ring ferme, membrane.
"""
from __future__ import annotations

import hashlib

import pytest

from nokido_agent.app import forge_mcp_ressources as res
from nokido_agent.app import forge_sovereign_membrane as membrane

AGENT = "CLAUDE"
URI = "skill://forge-demo/SKILL.md"
SKILL = b"---\r\nname: forge-demo\r\ndescription: demo\r\n---\r\n\r\nCorps accentu\xc3\xa9.\r\n"
ANNEXE = b"# annexe\n"


@pytest.fixture
def source(tmp_path, monkeypatch):
    racine = tmp_path / "skills"

    def poser(slug, octets):
        (racine / slug).mkdir(parents=True, exist_ok=True)
        (racine / slug / "SKILL.md").write_bytes(octets)

    poser("forge-demo", SKILL)
    (racine / "forge-demo" / "references").mkdir()
    (racine / "forge-demo" / "references" / "pieges.md").write_bytes(ANNEXE)
    (tmp_path / "secret.txt").write_bytes(b"hors source")
    monkeypatch.setattr(res, "SOURCE_SKILLS", racine)
    monkeypatch.setattr(membrane, "filtrer_sortie_agent", lambda r, a, args=None, ring=None: r)
    monkeypatch.delenv(res.INTERRUPTEUR_SKILLS, raising=False)
    return poser


@pytest.fixture
def allume(source, monkeypatch):
    monkeypatch.setenv(res.INTERRUPTEUR_SKILLS, "1")
    return source


def _noms():
    return [s["frontmatter"]["name"] for s in res.lister_skills(1, AGENT)["skills"]]


@pytest.mark.parametrize("valeur", [None, "", "0", "false", "oui"])
def test_interrupteur_off_rien_servi(source, monkeypatch, valeur):
    if valeur is not None:
        monkeypatch.setenv(res.INTERRUPTEUR_SKILLS, valeur)
    assert res.lister_skills(0, AGENT) == {"skills": []}
    assert res.obtenir_skill(URI, 0, AGENT) is None
    assert res.lire(URI, 0, AGENT) is None
    assert res.capacites_serveur() == res.CAPACITES_SERVEUR


def test_on_contenu_identique_a_la_source(allume):
    (entree,) = res.lister_skills(1, AGENT)["skills"]
    assert entree["uri"] == URI
    assert entree["frontmatter"] == {"name": "forge-demo", "description": "demo"}
    attendus = {URI: SKILL, "skill://forge-demo/references/pieges.md": ANNEXE}
    assert {r["uri"] for r in entree["resources"]} == set(attendus)
    for r in entree["resources"]:
        octets = attendus[r["uri"]]
        assert r["size"] == len(octets)
        assert r["digest"] == "sha256:" + hashlib.sha256(octets).hexdigest()
        (contenu,) = res.lire(r["uri"], 1, AGENT)["contents"]
        assert contenu["text"].encode("utf-8") == octets and contenu["mimeType"] == "text/markdown"
    assert res.obtenir_skill(URI, 1, AGENT) == {"skill": entree}
    assert res.capacites_serveur()["extensions"] == {"io.modelcontextprotocol/skills": {}}


@pytest.mark.parametrize("ring", [None, "?", 4])
def test_ring_ferme(allume, ring):
    assert res.lister_skills(ring, AGENT) == {"skills": []}
    assert res.lire(URI, ring, AGENT) is None


def test_min_ring_de_la_politique_partagee(allume):
    allume("forge-prive", b"---\nname: forge-prive\ndescription: d\nmin_ring: 1\n---\nx\n")
    assert "forge-prive" in _noms()
    assert res.lire("skill://forge-prive/SKILL.md", 2, AGENT) is None


def test_sans_agent_la_membrane_ne_peut_pas_juger_donc_rien(allume):
    assert res.lire(URI, 0) is None
    assert res.lister_skills(0, None) == {"skills": []}


def test_membrane_qui_caviarde_retient_la_skill_entiere(allume, monkeypatch):
    monkeypatch.setattr(membrane, "filtrer_sortie_agent",
                        lambda r, a, args=None, ring=None: r.replace("annexe", "[x]"))
    assert res.lister_skills(1, AGENT) == {"skills": []}
    assert res.lire(URI, 1, AGENT) is None


@pytest.mark.parametrize("uri", [
    "skill://forge-demo/../../secret.txt", "skill://../secret.txt", "skill://forge-demo/absent.md",
    "skill://forge-demo", "skill://",
])
def test_hors_de_la_source_inconnu(allume, uri):
    assert res.lire(uri, 0, AGENT) is None


def test_non_distribuees_illisibles_ou_mal_nommees_ecartees(allume):
    allume("smithery-ai-cli", b"---\nname: smithery-ai-cli\ndescription: d\n---\n")  # tierce
    allume("forge-core", b"---\nname: forge-core\ndescription: d\n---\n")  # client-only hors claude
    allume("forge-autre", b"---\nname: pas-le-slug\ndescription: d\n---\n")
    allume("forge-casse", b"---\nname: forge-casse\ndescription: a: b: c\n---\n")
    allume("forge-sans-fm", b"# rien\n")
    allume("forge-gros", b"---\nname: forge-gros\ndescription: d\n---\n" + b"x" * res.MAX_FICHIER_SKILL)
    assert _noms() == ["forge-demo"]


def test_date_yaml_rendue_en_json(allume):
    """Mesure 08/12 : forge-capability (date au frontmatter) etait ecartee, TypeError a la serialisation."""
    allume("forge-date", b"---\nname: forge-date\ndescription: d\nrevu: 2026-12-08\n---\n")
    assert res.obtenir_skill("skill://forge-date/SKILL.md", 1, AGENT)["skill"]["frontmatter"]["revu"] == "2026-12-08"


def test_habillage_2026(allume):
    liste = res.habiller_resultat("skills/list", {"skills": []}, True)
    un = res.habiller_resultat("skills/get", {"skill": {}}, True)
    for out in (liste, un):
        assert out["resultType"] == "complete" and out["cacheScope"] == "private" and isinstance(out["ttlMs"], int)


def test_source_reelle_est_docs_skills_et_servie_a_l_identique(monkeypatch):
    """Vraie source, vraie membrane, ring 1. Le recensement imprime (-s) alimente le rapport."""
    assert res.SOURCE_SKILLS.parts[-2:] == ("docs", "skills")
    monkeypatch.setenv(res.INTERRUPTEUR_SKILLS, "1")
    servies = res.lister_skills(1, AGENT)["skills"]
    assert servies
    for entree in servies:
        for r in entree["resources"]:
            chemin = res.SOURCE_SKILLS / r["uri"][len("skill://"):]
            assert res.lire(r["uri"], 1, AGENT)["contents"][0]["text"].encode("utf-8") == chemin.read_bytes()
    noms = {s["frontmatter"]["name"] for s in servies}
    print("SERVIES %d %s" % (len(noms), sorted(noms)))
    print("ECARTEES %s" % sorted(d.name for d in res.SOURCE_SKILLS.iterdir() if d.is_dir() and d.name not in noms))
    for d in sorted(res.SOURCE_SKILLS.iterdir()):
        tailles = [f.stat().st_size for f in d.rglob("*") if f.is_file()]
        print("TAILLE %s fichiers=%d max=%d total=%d" % (d.name, len(tailles), max(tailles, default=0), sum(tailles)))
    print("RING2 %d RING3 %d" % tuple(len(res.lister_skills(r, AGENT)["skills"]) for r in (2, 3)))
    expose = "OAUTH_inconnu_nr"
    assert membrane.agent_expose(expose, 3) is True
    print("EXPOSE %d" % len(res.lister_skills(3, expose)["skills"]))
