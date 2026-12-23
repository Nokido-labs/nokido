"""NR 11/11 : route gouvernee des ECRITURES de la chaine de release (ordre `release-chaine`).

Decision owner 11/11 (choix multiple) : perimetre « chaine de release seule », chaque ecriture validee par un Oui
au tray ; les suppressions restent un geste de l'owner. Meme chemin que `ci-lancer` (6/11).

Contrats :
1. La cible vient d'une LISTE FERMEE (<operation>@vX.Y.Z ou wiki-pousser) ; toute autre forme est refusee, dont
   toute suppression et tout forcage.
2. Rien n'est execute au depot : l'ordre attend la decision.
3. Un agent ne s'auto-approuve pas.
4. Non = aucun executeur appele. Oui = l'executeur de CETTE operation, une fois, avec la version ; usage unique.
5. `pousser_dist` refuse un tag absent ou pose ailleurs que sur la tete du clone.
6. Le jeton ne passe JAMAIS en argument de commande (il voyage par l'environnement du sous-processus).
"""
from __future__ import annotations

import asyncio

import pytest

from nokido_agent.app import forge_ordres_bureau as ob
from nokido_agent.tools import forge_release_chaine as rc


@pytest.fixture(autouse=True)
def _reset_ordres_bureau():
    with ob._VERROU:
        ob._ORDRES.clear()
        ob._A_DECIDER.clear()
        ob._DECIDEURS.clear()
    yield
    with ob._VERROU:
        ob._ORDRES.clear()
        ob._A_DECIDER.clear()
        ob._DECIDEURS.clear()


MAUVAISES = ["", "dist-pousser", "dist-pousser@", "dist-pousser@0.21.0", "dist-pousser@v0.21", "wiki-pousser@v1.0.0",
             "release-supprimer@v0.21.0", "tag-supprimer@v0.21.0", "dist-pousser@v0.21.0 --force",
             "dist-pousser@v0.21.0;rm", "release-pieces@v0.21.0\n--draft=false", "miroir-inconnu"]


def test_cible_hors_liste_fermee_refusee():
    for mauvaise in MAUVAISES:
        assert rc.analyser_cible(mauvaise) is None, mauvaise
        res = asyncio.run(ob.demander_ordre("agt_test", "release-chaine", cible=mauvaise))
        assert res.get("etat") == ob.REFUSE, mauvaise
        assert "release-chaine exige `cible`" in res.get("raison", "")


def test_cibles_admises():
    assert rc.analyser_cible("dist-pousser@v0.21.0") == ("dist-pousser", "v0.21.0")
    assert rc.analyser_cible("release-brouillon@v1.2.3") == ("release-brouillon", "v1.2.3")
    assert rc.analyser_cible("release-pieces@v10.0.12") == ("release-pieces", "v10.0.12")
    assert rc.analyser_cible("wiki-pousser") == ("wiki-pousser", "")
    # 12/12 (owner) : release-notes@vX ajoute -- synthese en tete du corps, par nokido-agent[bot].
    # 15/12 (owner, REL-ORDER-001) : dist-taguer@vX -- le tag attend la Suite pure verte sur le SHA exact de main.
    assert set(rc.EXECUTEURS) == {"dist-pousser", "dist-taguer", "release-brouillon", "release-pieces",
                                  "release-notes", "wiki-pousser"}


def _decideur_espion(appels):
    executeurs = {nom: (lambda version, _n=nom: appels.append((_n, version)) or {"ok": True}) for nom in rc.EXECUTEURS}
    return lambda cible, oui: rc.decideur_release(cible, oui, executeurs=executeurs)


def test_rien_execute_avant_decision():
    appels = []
    ob.enregistrer_decideur("release-chaine-execution", _decideur_espion(appels))
    res = asyncio.run(ob.demander_ordre("agt_test", "release-chaine", cible="dist-pousser@v0.21.0", raison="essai"))
    assert res.get("etat") == ob.DEPOSE and res.get("a_valider") is True and res.get("ordre")
    assert appels == []


def test_agent_auto_approbation_refusee():
    res = asyncio.run(ob.demander_ordre("agt_test", "release-chaine", cible="wiki-pousser"))
    assert ob.prendre("TRAY").get("etat") == ob.ORDRE
    res_agent = asyncio.run(ob.demander_ordre("agt_test", "decision-oui", cible=res["ordre"]))
    assert res_agent.get("etat") == ob.REFUSE
    assert "ne peut pas decider" in res_agent.get("raison", "")


def test_non_aucun_executeur():
    appels = []
    ob.enregistrer_decideur("release-chaine-execution", _decideur_espion(appels))
    res = asyncio.run(ob.demander_ordre("agt_test", "release-chaine", cible="release-brouillon@v0.21.0"))
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", res["ordre"], False)
    assert dec.get("etat") == "DECIDE" and dec.get("oui") is False
    assert dec.get("retour") == "ecriture de release refusee par l'owner"
    assert appels == []


def test_oui_un_seul_appel_de_la_bonne_operation_et_usage_unique():
    appels = []
    ob.enregistrer_decideur("release-chaine-execution", _decideur_espion(appels))
    res = asyncio.run(ob.demander_ordre("agt_test", "release-chaine", cible="release-pieces@v0.21.0"))
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", res["ordre"], True)
    assert dec.get("etat") == "DECIDE" and dec.get("oui") is True
    assert appels == [("release-pieces", "v0.21.0")]
    assert ob.decider("TRAY", res["ordre"], True).get("etat") == ob.REFUSE
    assert appels == [("release-pieces", "v0.21.0")]


def test_decideur_refuse_une_cible_forgee_meme_apres_oui():
    # Defense en profondeur : le decideur re-valide la cible, il ne fait pas confiance au depot.
    appels = []
    retour = _decideur_espion(appels)("dist-pousser@v0.21.0 --force", True)
    assert isinstance(retour, dict) and retour.get("ok") is False
    assert appels == []


class _FauxGit:
    """Rejoue des reponses git par sous-commande et enregistre argv + env de chaque appel."""

    def __init__(self, reponses):
        self.reponses, self.appels = reponses, []

    def __call__(self, argv, env=None):
        self.appels.append((list(argv), dict(env or {})))
        for cle, rep in self.reponses.items():
            if cle in " ".join(argv):
                return rep
        return 0, ""


def test_pousser_dist_refuse_un_tag_absent_ou_mal_pose():
    absent = _FauxGit({"rev-parse -q --verify refs/tags/v0.21.0": (1, "")})
    r = rc.pousser_dist("v0.21.0", lancer=absent, jeton="JETON-FACTICE")
    assert r.get("ok") is False and "tag" in r.get("error", "")
    assert not any("push" in a[0] for a in absent.appels)

    ailleurs = _FauxGit({"rev-parse -q --verify refs/tags/v0.21.0": (0, "aaa"),
                         "rev-parse v0.21.0^{commit}": (0, "aaa"), "rev-parse HEAD": (0, "bbb")})
    r = rc.pousser_dist("v0.21.0", lancer=ailleurs, jeton="JETON-FACTICE")
    assert r.get("ok") is False and "tete" in r.get("error", "")
    assert not any("push" in a[0] for a in ailleurs.appels)


def test_pousser_dist_pousse_sans_force_et_sans_jeton_en_argument(tmp_path, monkeypatch):
    import hashlib
    import json
    git = _FauxGit({"rev-parse -q --verify refs/tags/v0.21.0": (0, "aaa"), "rev-parse v0.21.0^{commit}": (0, "aaa"),
                    "rev-parse HEAD": (0, "aaa"), "push": (0, "ok")})
    # 15/12 PROOF-PROMO-001 + FERMETURE_167 lot 1 : le lot porte une preuve RE-JUGEABLE (chemin + empreintes) et le
    # juge de promotion est re-execute au push (doublure ici ; refus : test_publication_sans_preuve_valide_refusee_nr)
    art = tmp_path / "preuves" / "ci-reference-x" / "artefacts"
    art.mkdir(parents=True)
    (art / "ci_proof.json").write_text("{}", encoding="utf-8")
    (art / "ci_proof.jws").write_text("jeton", encoding="utf-8")
    emp = {f: hashlib.sha256((art / f).read_bytes()).hexdigest() for f in ("ci_proof.json", "ci_proof.jws")}
    monkeypatch.setattr(rc, "_certifications_promotion", lambda sha, racine: [art])
    monkeypatch.setattr(rc, "_racine_preuves", lambda: str(tmp_path / "preuves"))
    (tmp_path / "v0.21.0").mkdir()
    (tmp_path / "v0.21.0" / "dist-manifest.json").write_text(json.dumps(
        {"dist": {"commit": "aaa"}, "certification": {"verdict_preuve": {
            "ok": True, "sha_preuve": "a" * 40, "preuve": "ci-reference-x/artefacts", "empreintes": emp}}}),
        encoding="utf-8")
    monkeypatch.setattr(rc, "_refus_brouillon", lambda version, jeton, lot, api=None: "")  # NR brouillon : dedie
    # REL-SIGN-001 (15/12) : plus de git push jeton owner ; le bot publie (doublure), puis pose un tag LEGER
    bot = {"arbre": [], "ref": []}
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **kw: bot["arbre"].append(a) or {"verdict": True, "oid_final": "b" * 40, "verified": True},
        lambda *a, **kw: bot["ref"].append(a)))
    # Mode DIRECT declare ici : la politique vivante (active depuis le 22/12) ne decide pas de ce NR.
    monkeypatch.setattr(rc, "_release_par_pr", lambda: (
        lambda: {"actif": False, "controles_requis": [], "merge_method": "merge"}, None,
        lambda *a, **k: None, lambda *a, **k: None))
    r = rc.pousser_dist("v0.21.0", lancer=git, jeton="JETON-FACTICE", lot=tmp_path)
    assert r.get("ok") is True and r.get("signe_par") == "nokido-agent[bot]"
    assert not [a for a in git.appels if "push" in a[0]]            # aucun push, donc aucun --force possible
    # REL-ORDER-001 (15/12) : main seul ; le tag part par dist-taguer apres la Suite pure verte
    assert len(bot["arbre"]) == 1 and bot["ref"] == []
    assert all("JETON-FACTICE" not in str(x) for a in git.appels for x in a[0])  # jamais en argument


def test_le_hub_enregistre_le_decideur_et_le_tray_connait_la_decision():
    # Sans l'enregistrement, l'ordre est inerte (« aucun decideur enregistre ») ; sans le tray, il expire muet.
    from pathlib import Path
    racine = Path(__file__).resolve().parents[2]
    hub = (racine / "tools" / "nokido_hub.py").read_text(encoding="utf-8", errors="replace")
    assert 'enregistrer_decideur("release-chaine-execution"' in hub
    tray = (racine / "tools" / "nokido_tray.py").read_text(encoding="utf-8", errors="replace")
    bloc = tray[tray.index("DECISIONS_TRAY = ("):]
    assert '"release-chaine-execution"' in bloc[:bloc.index(")")]
    fenetre = tray[tray.index("def _valider_par_fenetre"):]
    assert 'action == "release-chaine-execution"' in fenetre and "PUBLIC" in fenetre[:3000]


def test_sans_jeton_refus_dit():
    git = _FauxGit({})
    r = rc.pousser_dist("v0.21.0", lancer=git, jeton="")
    assert r.get("ok") is False and "jeton" in r.get("error", "").lower()
    assert git.appels == []
