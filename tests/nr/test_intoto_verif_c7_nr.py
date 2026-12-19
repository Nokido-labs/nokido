"""NR lot C7 -- verificateur de layout/links in-toto (in-toto Specification v1.0.0) (2026-12-17).

Point d'entree reel : tools/forge_intoto_verif.py (`verifier_layout`, `verifier_chaine`, `appliquer_regles`).
Links emis par l'organe existant `tools/forge_ci_reference.py::generer_link_intoto` ; signatures DSSE verifiees par
`app/forge_signature_hub.py::verifier_dsse_detail` (lot C3, non modifie).

Positif ET negatif pour chaque exigence :
  - INTOTO-LAYOUT-001        : layout signe par la cle du proprietaire ; autre cle / charge alteree -> refus
  - INTOTO-LAYOUT-EXP-001    : layout perime rejete (MUST NOT trust an expired file) ; expires absent/illisible -> refus
  - INTOTO-LAYOUT-FIELDS-001 : _type, expires, readme (optionnel), keys, steps, inspect ; keys couvre les pubkeys
  - INTOTO-STEP-001          : noms uniques ; threshold entier 1..len(pubkeys) ; pubkeys = cles autorisees du link
  - INTOTO-STEP-CMD-001      : ecart de commande = avertissement, jamais un echec ni une preuve
  - INTOTO-RULES-001         : MATCH/ALLOW/DISALLOW/REQUIRE/CREATE/DELETE/MODIFY appliquees en sequence
  - INTOTO-INSPECT-001       : `run` execute ; rc != 0 arrete la verification (inspections suivantes non lancees)
  - INTOTO-VERIFY-001        : verification finale §5.2 (1-5) : layout+signature, expiration, cles, links, regles
Hors perimetre : INTOTO-KEYAUTHZ-001 (qui a le droit de faire signer un layout par la cle TPM) = lot C9.
"""
from __future__ import annotations

import copy
import hashlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ci_reference as cref  # noqa: E402
import forge_intoto_verif as iv  # noqa: E402
import forge_signature_hub as sh  # noqa: E402

MAINTENANT = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
EXPIRES = "2027-06-30T00:00:00Z"


def _signataire(nom: str):
    coffre: dict = {}
    return sh.obtenir_signataire(nom_cle=nom, tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def _h(texte: str) -> dict:
    return {"sha256": hashlib.sha256(texte.encode("utf-8")).hexdigest()}


SRC = {"src/a.py": _h("a"), "src/b.py": _h("b")}
WHL = {"dist/app.whl": _h("wheel")}
TAR = {"dist/app.tar": _h("tar")}


@pytest.fixture(scope="module")
def cles():
    return {"owner": _signataire("c7-owner"), "build": _signataire("c7-build"),
            "pkg": _signataire("c7-pkg"), "intrus": _signataire("c7-intrus")}


def _layout(cles, **surcharges) -> dict:
    fb, fp = cles["build"], cles["pkg"]
    layout = {
        "_type": "layout",
        "expires": EXPIRES,
        "readme": "chaine de release C7 (fixture)",
        "keys": {fb.kid: fb.jwk_publique(), fp.kid: fp.jwk_publique()},
        "steps": [
            {"_type": "step", "name": "build", "threshold": 1, "pubkeys": [fb.kid],
             "expected_command": ["python", "-m", "build"],
             "expected_materials": [["ALLOW", "src/*"], ["DISALLOW", "*"]],
             "expected_products": [["MATCH", "src/*", "WITH", "MATERIALS", "FROM", "build"],
                                   ["CREATE", "dist/app.whl"], ["DISALLOW", "*"]]},
            {"_type": "step", "name": "package", "threshold": 1, "pubkeys": [fp.kid],
             "expected_command": ["tar", "cf", "dist/app.tar", "dist/app.whl"],
             "expected_materials": [["MATCH", "dist/app.whl", "WITH", "PRODUCTS", "FROM", "build"],
                                    ["DISALLOW", "*"]],
             "expected_products": [["MODIFY", "nothing"], ["ALLOW", "dist/app.whl"],
                                   ["CREATE", "dist/app.tar"], ["DISALLOW", "*"]]},
        ],
        "inspect": [
            {"_type": "inspection", "name": "untar", "run": ["tar", "xf", "dist/app.tar"],
             "expected_materials": [["MATCH", "dist/app.tar", "WITH", "PRODUCTS", "FROM", "package"],
                                    ["DISALLOW", "*"]],
             "expected_products": [["MATCH", "dist/app.whl", "WITH", "PRODUCTS", "FROM", "build"],
                                   ["ALLOW", "dist/app.tar"], ["DISALLOW", "*"]]},
        ],
    }
    layout.update(surcharges)
    return layout


def _env_layout(cles, layout=None, signataire=None):
    return sh.emettre_dsse(layout if layout is not None else _layout(cles), signataire or cles["owner"])


def _jwks_owner(cles):
    return {cles["owner"].kid: cles["owner"].jwk_publique()}


def _link(nom, commande, materials, products, signataire):
    env, motif = cref.generer_link_intoto(nom, commande, materials, products, signataire, executant_id="ci-runner")
    assert env is not None, motif
    return env


def _links(cles, *, whl_package=None, cmd_build=None, signataire_build=None):
    return [
        _link("build", cmd_build or ["python", "-m", "build"], SRC, {**SRC, **WHL},
              signataire_build or cles["build"]),
        _link("package", ["tar", "cf", "dist/app.tar", "dist/app.whl"], whl_package or WHL, {**WHL, **TAR},
              cles["pkg"]),
    ]


class _Executeur:
    def __init__(self, rcs=None):
        self.appels: list = []
        self.rcs = rcs or {}

    def __call__(self, inspection):
        self.appels.append(inspection["name"])
        return {"rc": self.rcs.get(inspection["name"], 0), "materials": dict(TAR), "products": {**TAR, **WHL}}


def _chaine(cles, *, layout=None, links=None, executer=None, maintenant=MAINTENANT):
    return iv.verifier_chaine(_env_layout(cles, layout), _jwks_owner(cles),
                              links if links is not None else _links(cles),
                              maintenant=maintenant, executer=executer or _Executeur())


# ── INTOTO-LAYOUT-001 ────────────────────────────────────────────────────────────────────────────────────────────────

def test_layout_intoto_signe_par_le_proprietaire_nr(cles):
    res = iv.verifier_layout(_env_layout(cles), _jwks_owner(cles), maintenant=MAINTENANT)
    assert res["ok"], res["motifs"]
    assert [s["name"] for s in res["layout"]["steps"]] == ["build", "package"]
    assert set(res["layout"]["keys"]) == {cles["build"].kid, cles["pkg"].kid}


def test_layout_signe_par_une_autre_cle_ou_altere_refuse_nr(cles):
    res = iv.verifier_layout(_env_layout(cles, signataire=cles["intrus"]), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not res["ok"] and res["layout"] is None
    assert any(m.startswith("signature_layout") for m in res["motifs"])
    # charge alteree apres signature : la signature du proprietaire ne couvre plus les octets
    env = _env_layout(cles)
    autre = _env_layout(cles, _layout(cles, readme="autre"))
    env_altere = dict(env, payload=autre["payload"])
    res2 = iv.verifier_layout(env_altere, _jwks_owner(cles), maintenant=MAINTENANT)
    assert not res2["ok"] and any(m.startswith("signature_layout") for m in res2["motifs"])
    # layout nu (non signe) : jamais accepte
    res3 = iv.verifier_layout(_layout(cles), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not res3["ok"]


# ── INTOTO-LAYOUT-EXP-001 ────────────────────────────────────────────────────────────────────────────────────────────

def test_layout_intoto_non_expire_accepte_nr(cles):
    res = iv.verifier_layout(_env_layout(cles), _jwks_owner(cles), maintenant=MAINTENANT)
    assert res["ok"] and "layout_expire" not in res["motifs"]


def test_layout_intoto_expire_rejete_nr(cles):
    apres = datetime(2027, 7, 1, tzinfo=timezone.utc)
    res = iv.verifier_layout(_env_layout(cles), _jwks_owner(cles), maintenant=apres)
    assert not res["ok"] and "layout_expire" in res["motifs"]
    # la verification de chaine s'arrete aussi : aucune inspection lancee sur un layout perime
    ex = _Executeur()
    res_c = _chaine(cles, executer=ex, maintenant=apres)
    assert not res_c["ok"] and "layout_expire" in res_c["motifs"] and ex.appels == []
    for valeur in (None, "pas-une-date"):
        lay = _layout(cles)
        if valeur is None:
            del lay["expires"]
        else:
            lay["expires"] = valeur
        r = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
        assert not r["ok"] and any(m.startswith(("champ_manquant:expires", "expires_illisible")) for m in r["motifs"])


# ── INTOTO-LAYOUT-FIELDS-001 ─────────────────────────────────────────────────────────────────────────────────────────

def test_layout_six_champs_readme_optionnel_nr(cles):
    lay = _layout(cles)
    del lay["readme"]
    res = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert res["ok"], res["motifs"]


@pytest.mark.parametrize("champ", ["_type", "expires", "keys", "steps", "inspect"])
def test_layout_champ_manquant_refuse_nr(cles, champ):
    lay = _layout(cles)
    del lay[champ]
    res = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not res["ok"] and ("champ_manquant:%s" % champ) in res["motifs"]


def test_layout_pubkey_non_declaree_dans_keys_refuse_nr(cles):
    lay = _layout(cles)
    lay["steps"][1]["pubkeys"] = [cles["intrus"].kid]
    res = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not res["ok"] and "pubkey_non_declaree:package" in res["motifs"]
    # keyid annonce != empreinte RFC 7638 de la cle : refus (une cle ne se renomme pas)
    lay2 = _layout(cles)
    lay2["keys"] = {cles["build"].kid: cles["pkg"].jwk_publique(), cles["pkg"].kid: cles["pkg"].jwk_publique()}
    res2 = iv.verifier_layout(_env_layout(cles, lay2), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not res2["ok"] and ("keyid_incoherent:%s" % cles["build"].kid) in res2["motifs"]


# ── INTOTO-STEP-001 ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_step_noms_uniques_et_threshold_valide_accepte_nr(cles):
    lay = _layout(cles)
    lay["steps"][0]["pubkeys"] = [cles["build"].kid, cles["pkg"].kid]
    lay["steps"][0]["threshold"] = 2
    res = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert res["ok"], res["motifs"]


def test_step_nom_repete_ou_threshold_invalide_refuse_nr(cles):
    lay = _layout(cles)
    lay["steps"][1]["name"] = "build"
    r = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not r["ok"] and "nom_etape_repete:build" in r["motifs"]
    for seuil in (0, 2, "1", None):
        lay = _layout(cles)
        lay["steps"][0]["threshold"] = seuil
        r = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
        assert not r["ok"] and "threshold_invalide:build" in r["motifs"], seuil
    lay = _layout(cles)
    lay["steps"][0]["pubkeys"] = []
    r = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not r["ok"] and "pubkeys_absents:build" in r["motifs"]


# ── INTOTO-STEP-CMD-001 ──────────────────────────────────────────────────────────────────────────────────────────────

def test_commande_identique_sans_avertissement_nr(cles):
    res = _chaine(cles)
    assert res["ok"], res["motifs"]
    assert not [a for a in res["avertissements"] if a.startswith("ecart_commande")]


def test_ecart_commande_avertit_sans_echouer_nr(cles):
    res = _chaine(cles, links=_links(cles, cmd_build=["make", "wheel"]))
    assert res["ok"], res["motifs"]
    assert "ecart_commande:build" in res["avertissements"]
    # la commande n'est pas une preuve : commande conforme + artefact altere -> echec quand meme
    res2 = _chaine(cles, links=_links(cles, whl_package={"dist/app.whl": _h("wheel-alteree")}))
    assert not res2["ok"]
    assert not [a for a in res2["avertissements"] if a.startswith("ecart_commande")]


# ── INTOTO-RULES-001 ─────────────────────────────────────────────────────────────────────────────────────────────────

def _liens_unitaires():
    return {"build": {"materials": dict(SRC), "products": {**SRC, **WHL}}}


@pytest.mark.parametrize("regles,materials,products,cote", [
    ([["MATCH", "dist/*", "WITH", "PRODUCTS", "FROM", "build"], ["DISALLOW", "*"]], WHL, WHL, "materials"),
    ([["MATCH", "app.whl", "IN", "out", "WITH", "PRODUCTS", "IN", "dist", "FROM", "build"], ["DISALLOW", "*"]],
     {"out/app.whl": WHL["dist/app.whl"]}, {}, "materials"),
    ([["ALLOW", "src/*"], ["DISALLOW", "*"]], SRC, {}, "materials"),
    ([["REQUIRE", "src/a.py"], ["ALLOW", "*"]], SRC, {}, "materials"),
    ([["CREATE", "dist/*"], ["DISALLOW", "*"]], {}, WHL, "products"),
    ([["DELETE", "src/*"], ["DISALLOW", "*"]], SRC, {}, "materials"),
    ([["MODIFY", "src/a.py"], ["ALLOW", "src/b.py"], ["DISALLOW", "*"]],
     SRC, {"src/a.py": _h("a2"), "src/b.py": SRC["src/b.py"]}, "products"),
])
def test_regles_artefacts_appliquees_en_sequence_nr(regles, materials, products, cote):
    motifs = iv.appliquer_regles(regles, cote, materials, products, _liens_unitaires(), etape="t")
    assert motifs == [], motifs


@pytest.mark.parametrize("regles,materials,products,cote,attendu", [
    # MATCH ne consomme pas un hash different -> le DISALLOW final le rattrape
    ([["MATCH", "dist/*", "WITH", "PRODUCTS", "FROM", "build"], ["DISALLOW", "*"]],
     {"dist/app.whl": _h("autre")}, {}, "materials", "regle_disallow:t:materials:dist/app.whl"),
    # artefact ajoute hors regle
    ([["ALLOW", "src/*"], ["DISALLOW", "*"]], {**SRC, "evil.sh": _h("x")}, {}, "materials",
     "regle_disallow:t:materials:evil.sh"),
    ([["REQUIRE", "src/c.py"], ["ALLOW", "*"]], SRC, {}, "materials", "regle_require:t:materials:src/c.py"),
    # CREATE ne consomme pas un produit deja present en materiau
    ([["CREATE", "src/*"], ["DISALLOW", "*"]], SRC, SRC, "products", "regle_disallow:t:products:src/a.py"),
    # MODIFY ne consomme pas un fichier inchange
    ([["MODIFY", "src/*"], ["DISALLOW", "*"]], SRC, SRC, "products", "regle_disallow:t:products:src/a.py"),
    # MATCH vers une etape inconnue : rien n'est consomme
    ([["MATCH", "*", "WITH", "PRODUCTS", "FROM", "fantome"], ["DISALLOW", "*"]], WHL, {}, "materials",
     "regle_disallow:t:materials:dist/app.whl"),
    (["MATCH"], {}, {}, "materials", "regle_malformee:t:materials:0"),
])
def test_regles_artefacts_violation_refusee_nr(regles, materials, products, cote, attendu):
    regles_liste = regles if regles and isinstance(regles[0], list) else [regles]
    motifs = iv.appliquer_regles(regles_liste, cote, materials, products, _liens_unitaires(), etape="t")
    assert attendu in motifs, motifs


def test_regles_disallow_final_recommande_avertit_nr(cles):
    # positif : toutes les listes de la fixture finissent par DISALLOW * -> aucun avertissement
    assert iv.verifier_layout(_env_layout(cles), _jwks_owner(cles), maintenant=MAINTENANT)["avertissements"] == []
    # negatif : une liste finissant par ALLOW * avertit (SHOULD §4.3.3.1), sans faire echouer
    lay = _layout(cles)
    lay["inspect"][0]["expected_products"] = [["ALLOW", "*"]]
    res = iv.verifier_layout(_env_layout(cles, lay), _jwks_owner(cles), maintenant=MAINTENANT)
    assert res["ok"] and res["avertissements"] == ["sans_disallow_final:untar:expected_products"]


# ── INTOTO-INSPECT-001 ───────────────────────────────────────────────────────────────────────────────────────────────

def test_inspection_run_execute_rc_zero_nr(cles):
    ex = _Executeur()
    res = _chaine(cles, executer=ex)
    assert res["ok"], res["motifs"]
    assert ex.appels == ["untar"] and res["inspections_executees"] == ["untar"]


def test_inspection_rc_non_nul_arrete_la_verification_nr(cles):
    lay = _layout(cles)
    seconde = copy.deepcopy(lay["inspect"][0])
    seconde["name"] = "untar-bis"
    lay["inspect"].append(seconde)
    ex = _Executeur(rcs={"untar": 2})
    res = _chaine(cles, layout=lay, executer=ex)
    assert not res["ok"] and "inspection_echec:untar:rc=2" in res["motifs"]
    assert ex.appels == ["untar"], "une inspection apres un rc != 0 ne doit pas etre lancee"
    lay2 = _layout(cles)
    del lay2["inspect"][0]["run"]
    r2 = iv.verifier_layout(_env_layout(cles, lay2), _jwks_owner(cles), maintenant=MAINTENANT)
    assert not r2["ok"] and "run_absent:untar" in r2["motifs"]


def test_executeur_inspection_reel_rc_et_produits_nr(tmp_path):
    """Executeur par defaut (sans shell) : rc reel remonte, produits = empreintes apres `run`."""
    (tmp_path / "entree.txt").write_text("e", encoding="utf-8")
    ok = iv.executer_inspection({"name": "ecrit", "run": [sys.executable, "-c",
                                "open('sortie.txt','w').write('s')"]}, dossier=tmp_path)
    assert ok["rc"] == 0 and "entree.txt" in ok["materials"] and "sortie.txt" not in ok["materials"]
    assert ok["products"]["sortie.txt"] == _h("s")
    ko = iv.executer_inspection({"name": "echoue", "run": [sys.executable, "-c", "import sys; sys.exit(3)"]},
                                dossier=tmp_path)
    assert ko["rc"] == 3
    absent = iv.executer_inspection({"name": "absent", "run": ["commande-inexistante-c7"]}, dossier=tmp_path)
    assert absent["rc"] != 0


# ── INTOTO-VERIFY-001 ────────────────────────────────────────────────────────────────────────────────────────────────

def test_verification_finale_intoto_nr(cles):
    res = _chaine(cles)
    assert res["ok"], res["motifs"]
    assert res["motifs"] == [] and res["avertissements"] == []
    assert res["etapes_verifiees"] == ["build", "package"]
    assert res["links_valides"]["build"] == [cles["build"].kid]
    assert res["links_valides"]["package"] == [cles["pkg"].kid]


def test_verification_finale_link_manquant_refuse_nr(cles):
    res = _chaine(cles, links=_links(cles)[:1])
    assert not res["ok"] and "seuil_links_non_atteint:package:0/1" in res["motifs"]


def test_verification_finale_link_signe_hors_pubkeys_refuse_nr(cles):
    res = _chaine(cles, links=_links(cles, signataire_build=cles["intrus"]))
    assert not res["ok"] and "seuil_links_non_atteint:build:0/1" in res["motifs"]


def test_verification_finale_artefact_altere_entre_etapes_refuse_nr(cles):
    res = _chaine(cles, links=_links(cles, whl_package={"dist/app.whl": _h("wheel-alteree")}))
    assert not res["ok"]
    assert "regle_disallow:package:materials:dist/app.whl" in res["motifs"]


def test_verification_finale_seuil_deux_avec_un_seul_link_refuse_nr(cles):
    lay = _layout(cles)
    lay["steps"][0]["pubkeys"] = [cles["build"].kid, cles["pkg"].kid]
    lay["steps"][0]["threshold"] = 2
    res = _chaine(cles, layout=lay)
    assert not res["ok"] and "seuil_links_non_atteint:build:1/2" in res["motifs"]
    # deux links concordants de deux fonctionnaires distincts : seuil atteint
    links = _links(cles) + [_link("build", ["python", "-m", "build"], SRC, {**SRC, **WHL}, cles["pkg"])]
    res2 = _chaine(cles, layout=lay, links=links)
    assert res2["ok"], res2["motifs"]


def test_verification_finale_links_discordants_refuse_nr(cles):
    lay = _layout(cles)
    lay["steps"][0]["pubkeys"] = [cles["build"].kid, cles["pkg"].kid]
    lay["steps"][0]["threshold"] = 2
    links = _links(cles) + [_link("build", ["python", "-m", "build"], SRC, {**SRC, "dist/app.whl": _h("x")},
                                  cles["pkg"])]
    res = _chaine(cles, layout=lay, links=links)
    assert not res["ok"] and "links_discordants:build" in res["motifs"]


def test_verification_finale_layout_non_proprietaire_aucun_link_lu_nr(cles):
    ex = _Executeur()
    env = _env_layout(cles, signataire=cles["intrus"])
    res = iv.verifier_chaine(env, _jwks_owner(cles), _links(cles), maintenant=MAINTENANT, executer=ex)
    assert not res["ok"] and ex.appels == [] and res["etapes_verifiees"] == []


def test_expiration_frontiere_nr(cles):
    exp = datetime(2027, 6, 30, tzinfo=timezone.utc)
    assert not iv.verifier_layout(_env_layout(cles), _jwks_owner(cles), maintenant=exp)["ok"]
    assert iv.verifier_layout(_env_layout(cles), _jwks_owner(cles), maintenant=exp - timedelta(seconds=1))["ok"]
