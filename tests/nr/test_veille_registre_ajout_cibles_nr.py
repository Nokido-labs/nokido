"""NR — ajouter une cible a un registre EXISTANT, sans le renumeroter ni le dupliquer.

Contexte (owner 15/11) : les veilles du 14/11 demandent des depots qui ne sont
pas encore au registre. Le consommateur (`forge_veille_clone_ingest`) ne traite
QUE les cibles du registre : une cible inconnue est une ERREUR, jamais « tout ».
Il manquait donc le geste EXPLICITE d'inscription — aucun module ne l'offrait.

Le piege que ce NR ferme : inscrire une cible en REECRIVANT le registre
(`construire_registre`) renumérote les ordinaux et fait glisser les lots d'une
campagne en cours. `ajouter_cibles` ajoute a la SUITE (max+1) et ne touche
jamais un ordinal existant.

Tests PURS : aucun reseau, aucune base. `mkdtemp` court (les chemins longs
cassent sous Windows bien avant pytest).
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if str(_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(_ROOT / "tools"))

# Meme nom d'import que les consommateurs (`forge_veille_registre`, PAS
# `tools.forge_veille_registre`) : deux chemins d'import = deux classes
# `RegistreInvalide` distinctes, et `pytest.raises` ne rattrape plus rien.
import forge_veille_registre as reg  # noqa: E402


@pytest.fixture()
def court():
    """Dossier TEMPORAIRE court, hors pytest (chemins Windows)."""
    d = Path(tempfile.mkdtemp(prefix="nr_ajout_"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _entrees(*repos):
    return [{"repo": r, "priorite": "demande", "mentions_owner": i,
             "mentions_agent": 0, "premiere_demande": "2026-07-01",
             "origine": "conv", "etat": "?", "detail": "-"}
            for i, r in enumerate(repos)]


def _doc(*repos):
    return reg.construire_registre(_entrees(*repos), source="test",
                                   generated_at="2026-08-31T00:00:00+00:00")


def _ordinal(doc, repo):
    for c in doc["cibles"].values():
        if c["repo"] == repo:
            return c["ordinal"]
    raise AssertionError("cible absente du registre : %s" % repo)


# ── 1. ajout : a la SUITE, jamais de renumerotation ─────────────────────────
def test_ajout_continue_les_ordinaux_sans_renumeroter(court):
    doc = _doc("a/un", "b/deux")
    avant = {c["repo"]: c["ordinal"] for c in doc["cibles"].values()}

    out = reg.ajouter_cibles(doc, ["c/trois", "https://github.com/D/quatre"],
                             source="owner 15/11")

    assert out is doc, "le registre rendu n'est pas celui qu'on a modifie"
    assert {c["repo"]: c["ordinal"] for c in out["cibles"].values() if c["repo"] in avant} == avant
    assert _ordinal(out, "c/trois") == 2
    assert _ordinal(out, "D/quatre") == 3
    assert out["count"] == 4
    assert out["generation_id"] == reg.calcul_generation_id(out["cibles"])
    assert out["generation_id"] != _doc("a/un", "b/deux")["generation_id"]

    nouveau = [c for c in out["cibles"].values() if c["repo"] == "c/trois"][0]
    assert nouveau["url"] == "https://github.com/c/trois"
    assert nouveau["target_id"] == reg.target_id(nouveau["url"])
    assert nouveau["origine"] == "owner 15/11"
    assert nouveau["mentions_owner"] == 0 and nouveau["mentions_agent"] == 0


def test_trou_dans_les_ordinaux_est_respecte(court):
    """Un ordinal retire laisse un TROU : on ajoute apres le MAX, pas au compte."""
    doc = _doc("a/un", "b/deux", "c/trois")
    doc["cibles"] = {k: c for k, c in doc["cibles"].items() if c["repo"] != "b/deux"}
    doc["count"] = len(doc["cibles"])
    doc["generation_id"] = reg.calcul_generation_id(doc["cibles"])
    reg.valider_registre(doc)

    reg.ajouter_cibles(doc, ["d/quatre"], source="test")

    assert _ordinal(doc, "d/quatre") == 3
    assert _ordinal(doc, "a/un") == 0 and _ordinal(doc, "c/trois") == 2


# ── 2. idempotence : une URL deja presente n'est PAS dupliquee ──────────────
def test_ajout_idempotent_quelle_que_soit_la_forme(court):
    doc = _doc("a/un")
    reg.ajouter_cibles(doc, ["c/trois"], source="owner")
    empreinte = doc["generation_id"]
    ordre = {k: c["ordinal"] for k, c in doc["cibles"].items()}

    reg.ajouter_cibles(doc, ["C/Trois", "https://github.com/c/trois/"], source="owner")

    assert doc["count"] == 2, "une URL deja presente a ete dupliquee"
    assert doc["generation_id"] == empreinte
    assert {k: c["ordinal"] for k, c in doc["cibles"].items()} == ordre


# ── 3. URL invalide : refusee, DITE, et sans ajout partiel ──────────────────
def test_url_invalide_est_refusee_et_dite(court):
    doc = _doc("a/un")
    avant = dict(doc)

    with pytest.raises(reg.RegistreInvalide) as exc:
        reg.ajouter_cibles(doc, ["c/trois", "pas-une-url"], source="owner")

    assert "pas-une-url" in str(exc.value)
    assert doc["count"] == avant["count"]
    assert doc["generation_id"] == avant["generation_id"]
    assert "c/trois" not in [c["repo"] for c in doc["cibles"].values()], \
        "un ajout valide a ete applique malgre le refus : le geste n'est pas atomique"


def test_registre_deja_invalide_est_refuse(court):
    doc = _doc("a/un")
    doc["generation_id"] = "0" * 16
    with pytest.raises(reg.RegistreInvalide, match="generation_id"):
        reg.ajouter_cibles(doc, ["c/trois"], source="owner")


# ── 4. ce qui est ecrit PASSE le contrat du consommateur ────────────────────
def test_registre_ecrit_passe_valider_et_se_recharge(court):
    chemin = court / "r.json"
    doc = _doc("a/un")
    reg.ajouter_cibles(doc, ["c/trois"], source="owner")
    reg.ecrire_registre(chemin, doc)

    relu = reg.charger_registre(chemin)
    assert relu["count"] == 2
    assert reg.calcul_generation_id(relu["cibles"]) == relu["generation_id"]
    assert any(c["repo"] == "c/trois" for c in relu["cibles"].values())


# ── 5. CLI `--ajouter` : le geste est scriptable, refus compris ─────────────
def test_cli_ajouter_ecrit_un_registre_valide(court):
    chemin = court / "r.json"
    reg.ecrire_registre(chemin, _doc("a/un"))

    rc = reg.main(["--registre", str(chemin), "--ajouter",
                   "c/trois", "https://github.com/d/quatre"])

    assert rc == 0
    relu = reg.charger_registre(chemin)
    assert {c["repo"] for c in relu["cibles"].values()} == {"a/un", "c/trois", "d/quatre"}


def test_cli_ajouter_refuse_et_n_ecrit_rien_sur_url_invalide(court):
    chemin = court / "r.json"
    reg.ecrire_registre(chemin, _doc("a/un"))
    avant = chemin.read_text(encoding="utf-8")

    rc = reg.main(["--registre", str(chemin), "--ajouter", "pas-une-url"])

    assert rc == 2
    assert chemin.read_text(encoding="utf-8") == avant
