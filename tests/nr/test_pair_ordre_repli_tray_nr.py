"""NR 03/12 (owner : « pourquoi j'ai ENCORE ete oblige de lancer cette commande manuellement et en admin ? ») :
`demander_ordre pair-repondre|pair-approuver` depuis un client OAuth (requete sans Mcp-Session-Id) rendait
l'elicitation INDISPONIBLE, et le repli deposait une COMMANDE BRUTE a coller (cmd-36b6c3d6e908). Le repli passe
desormais par la fenetre Oui/Non du tray (patron `integrer-critique`) : le Oui execute cote hub.

Contrats verifies :
1. INDISPONIBLE ou EXPIRE -> depot `pair-ordre` a_valider avec parametres stockes, AUCUNE commande deposee,
   rien d'envoye au pair.
2. Oui au tray -> `repondre` (ou `approuver`) appele UNE fois avec les parametres deposes ; 2e decision refusee.
3. Non -> rien appele.
4. Parametres alteres apres depot, ou empreinte absente -> refus, rien appele (fail-closed).
5. Cablage : DECISIONS, decideur enregistre par le hub, DECISIONS_TRAY et fenetre en clair cote tray.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from nokido_agent.app import forge_mcp_elicitation as eli
from nokido_agent.app import forge_ordres_bureau as ob

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _reset_ordres_bureau():
    def _vider():
        with ob._VERROU:
            ob._ORDRES.clear()
            ob._A_DECIDER.clear()
            ob._DECIDEURS.clear()
            ob._EMPREINTES_ORDRES.clear()
    _vider()
    yield
    _vider()


class _FausseQuarantaine:
    def __init__(self, ok=True):
        self.ok = ok
        self.appels = []

    def repondre(self, cible, pointeur, intent, texte, preuve=None):
        self.appels.append(("repondre", cible, pointeur, intent, texte, bool(preuve)))
        return {"ok": self.ok, "id": "apr_test"}

    def approuver(self, cible, preuve=None):
        self.appels.append(("approuver", cible, bool(preuve)))
        return {"ok": self.ok}


@pytest.fixture
def quarantaine(monkeypatch):
    q = _FausseQuarantaine()
    monkeypatch.setattr(ob, "_quarantaine", lambda: q)
    return q


@pytest.fixture
def commandes(monkeypatch):
    deposees = []
    monkeypatch.setattr(ob, "deposer_commande",
                        lambda demandeur, texte, raison="": deposees.append(texte) or {"id": "cmd-test"})
    return deposees


def _confirmer(etat):
    async def _faux(titre, detail="", delai=0):
        return {"etat": etat, "raison": "requete sans Mcp-Session-Id"}
    return _faux


def _demander(ordre="pair-repondre", etat=eli.INDISPONIBLE, **kw):
    args = dict(cible="chatgpt", texte="diff pret", pointeur="annexe:pr_nod/pr_nod.diff") if ordre == "pair-repondre" \
        else dict(cible="dep_123")
    args.update(kw)
    return asyncio.run(ob.demander_ordre("OAUTH_claude", ordre, confirmer=_confirmer(etat), **args))


def _enregistrer():
    ob.enregistrer_decideur("pair-ordre", ob.decideur_pair_ordre)


@pytest.mark.parametrize("etat", [eli.INDISPONIBLE, "EXPIRE"])
def test_indisponible_depose_fenetre_tray_sans_commande(quarantaine, commandes, etat):
    rep = _demander(etat=etat)
    assert rep.get("depose") is False
    assert rep.get("repli_tray", "").startswith("ordre-")
    assert "repli_commande" not in rep
    assert commandes == [], "plus jamais de commande brute a coller pour un ordre du pair"
    assert quarantaine.appels == []

    pris = ob.prendre("TRAY")
    assert pris.get("etat") == ob.ORDRE
    ordre = pris["ordre"]
    assert ordre["action"] == "pair-ordre" and ordre.get("a_valider") is True
    assert ordre.get("cible") == "chatgpt"
    assert ordre["parametres"] == {"ordre": "pair-repondre", "cible": "chatgpt", "texte": "diff pret",
                                   "pointeur": "annexe:pr_nod/pr_nod.diff", "demandeur": "OAUTH_claude"}


def test_oui_execute_repondre_une_fois(quarantaine, commandes):
    ordre_id = _demander()["repli_tray"]
    _enregistrer()
    assert ob.prendre("TRAY").get("etat") == ob.ORDRE
    dec = ob.decider("TRAY", ordre_id, True)
    assert dec.get("etat") == "DECIDE" and dec["retour"].get("ok") is True
    assert quarantaine.appels == [("repondre", "chatgpt", "annexe:pr_nod/pr_nod.diff", "OK_DONE", "diff pret", True)]
    assert ob.decider("TRAY", ordre_id, True).get("etat") == ob.REFUSE
    assert len(quarantaine.appels) == 1


def test_oui_execute_approuver(quarantaine, commandes):
    ordre_id = _demander(ordre="pair-approuver")["repli_tray"]
    _enregistrer()
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", ordre_id, True)
    assert dec["retour"].get("ok") is True
    assert quarantaine.appels == [("approuver", "dep_123", True)]


def test_echec_quarantaine_rend_ok_false(monkeypatch, commandes):
    q = _FausseQuarantaine(ok=False)
    monkeypatch.setattr(ob, "_quarantaine", lambda: q)
    ordre_id = _demander()["repli_tray"]
    _enregistrer()
    ob.prendre("TRAY")
    assert ob.decider("TRAY", ordre_id, True)["retour"].get("ok") is False


def test_non_n_execute_rien(quarantaine, commandes):
    ordre_id = _demander()["repli_tray"]
    _enregistrer()
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", ordre_id, False)
    assert dec.get("etat") == "DECIDE" and dec.get("oui") is False
    assert quarantaine.appels == []


def test_parametres_alteres_refuses(quarantaine, commandes):
    ordre_id = _demander()["repli_tray"]
    pris = ob.prendre("TRAY")["ordre"]
    falsifies = dict(pris["parametres"], texte="autre texte vers le cloud")
    ret = ob.decideur_pair_ordre("chatgpt", True, parametres=falsifies, ordre_id=ordre_id)
    assert ret.get("ok") is False
    assert quarantaine.appels == []


def test_empreinte_absente_refusee(quarantaine):
    params = {"ordre": "pair-repondre", "cible": "chatgpt", "texte": "x", "pointeur": "p", "demandeur": "A"}
    ret = ob.decideur_pair_ordre("chatgpt", True, parametres=params, ordre_id="ordre-inconnu")
    assert ret.get("ok") is False
    assert quarantaine.appels == []


def test_surface_interactive_prouvee_ouvre_la_fenetre_sans_commande(quarantaine, commandes, monkeypatch):
    """03/12, 1er usage reel : un CLI interactif prouve prenait la branche A_DEMANDER, qui rendait encore la
    commande a coller. Pour un ordre du pair, cette branche depose aussi la fenetre Oui/Non du tray."""
    monkeypatch.setattr(ob, "_surface_de", lambda demandeur: "interactive")
    rep = asyncio.run(ob.demander_ordre("OAUTH_claude", "pair-repondre", cible="chatgpt", texte="t",
                                        pointeur="annexe:x/y", confirmer=_confirmer(eli.INDISPONIBLE),
                                        demandeur_prouve=True))
    assert rep.get("etat") == ob.DEPOSE and rep.get("a_valider") is True
    assert "commande" not in rep and commandes == []
    ordre = ob.prendre("TRAY")["ordre"]
    assert ordre["action"] == "pair-ordre" and ordre["parametres"]["pointeur"] == "annexe:x/y"
    assert quarantaine.appels == []


def test_cablage_module_et_tray():
    assert "pair-ordre" in ob.DECISIONS
    src = (RACINE / "app" / "forge_ordres_bureau.py").read_text(encoding="utf-8")
    assert '\nenregistrer_decideur("pair-ordre", decideur_pair_ordre)' in src, "auto-enregistrement a l'import"
    tray = (RACINE / "tools" / "nokido_tray.py").read_text(encoding="utf-8")
    debut = tray.index("DECISIONS_TRAY = (")
    assert '"pair-ordre"' in tray[debut:tray.index(")", debut)]
    assert 'elif action == "pair-ordre":' in tray, "la fenetre doit montrer le texte qui sort vers le cloud"
