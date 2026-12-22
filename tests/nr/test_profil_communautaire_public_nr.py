"""NR (16/12, owner « remplir le profil communautaire ») -- le profil public de Nokido-labs/nokido etait a 75 % :
modeles d'issue et de PR absents, alors que CONTRIBUTING.md annonce « Bug report », « Feature request » et une issue
`security` avant toute PR sensible. GitHub ne coche un modele d'issue que dans `.github/ISSUE_TEMPLATE/` avec
`name:` + `description:` (formulaire .yml). Un fichier present ici mais bloque par le profil public du manifeste
n'atteindrait jamais le depot : le juge est le VRAI `_path_blocked` du gate egress."""
from __future__ import annotations

from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]
MODELES = RACINE / ".github" / "ISSUE_TEMPLATE"
PR = RACINE / ".github" / "PULL_REQUEST_TEMPLATE.md"
ACCESSIBILITE = RACINE / "ACCESSIBILITY.md"
ATTENDUS = {"bug_report.yml", "feature_request.yml", "security_change.yml"}


def test_formulaires_valides_pour_github():
    presents = {p.name for p in MODELES.glob("*.yml") if p.name != "config.yml"}
    assert ATTENDUS <= presents, "modeles annonces par CONTRIBUTING absents : %s" % sorted(ATTENDUS - presents)
    for p in sorted(MODELES.glob("*.yml")):
        if p.name == "config.yml":
            continue
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        assert d.get("name") and d.get("description"), "%s : name/description requis par GitHub" % p.name
        assert d.get("body"), "%s : formulaire sans champ" % p.name


def test_vulnerabilites_jamais_en_issue_publique():
    conf = yaml.safe_load((MODELES / "config.yml").read_text(encoding="utf-8"))
    assert conf.get("blank_issues_enabled") is False
    assert any("security/advisories/new" in (c.get("url") or "") for c in conf.get("contact_links", []))


def test_modele_pr_present():
    texte = PR.read_text(encoding="utf-8")
    assert "alpha" in texte and "git commit -s" in texte and "security" in texte


def test_declaration_accessibilite_honnete():
    texte = ACCESSIBILITE.read_text(encoding="utf-8")
    for rubrique in ("## Our commitment", "## Known limitations", "## Report a barrier"):
        assert rubrique in texte, "ACCESSIBILITY.md sans %s (rubriques attendues par GitHub)" % rubrique
    assert "No formal accessibility audit" in texte, "ne jamais pretendre a un audit qui n'existe pas"


def test_rien_n_est_bloque_pour_le_public():
    from nokido_agent.app import forge_git_egress as E

    bloques = E.load_manifest()["profiles"]["public"]["blocked_paths"]
    chemins = [p.relative_to(RACINE).as_posix() for p in list(MODELES.glob("*.yml")) + [PR, ACCESSIBILITE]]
    refuses = {c: E._path_blocked(c, bloques) for c in chemins if E._path_blocked(c, bloques)}
    assert not refuses, "modeles bloques par le profil public : %s" % refuses
