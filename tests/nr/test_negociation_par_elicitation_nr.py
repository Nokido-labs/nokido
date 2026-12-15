"""NR 13/12 (owner « regarde la doc sur l'elicitation ») : une negociation du pare-feu d'intention
(`requires_negotiation`) n'avait AUCUNE voie de resolution -- l'accord dit en conversation, `confirmer_owner` et le
depot d'une commande au tray etaient eux-memes bloques par le motif lexical. Elle passe desormais par l'elicitation
MCP (`forge_mcp_elicitation.confirmer_owner`, dialogue affiche par le CLIENT) : seul ACCEPTE laisse passer.

Chemin reel : `dispatch` du registre ; le garde et l'elicitation sont simules, et le premier controle APRES le garde
(`check_unicode_concealment`) est remplace par une sentinelle qui prouve que l'appel a franchi le garde."""
import asyncio
import importlib
import inspect

import pytest

reg = importlib.import_module("nokido_agent.app.forge_mcp_registry")
eli = importlib.import_module("nokido_agent.app.forge_mcp_elicitation")

NEGO = {"status": "requires_negotiation", "categorie": "DESTRUCTIVE", "famille": "arret_processus_service",
        "intent_id": "req_NR0001"}


class _Franchi(Exception):
    pass


def _classe_dispatch():
    for c in vars(reg).values():
        if inspect.isclass(c) and c.__module__ == reg.__name__ and inspect.iscoroutinefunction(
                inspect.unwrap(getattr(c, "dispatch", None) or (lambda: None))):
            return c
    raise AssertionError("classe portant `async def dispatch` introuvable")


@pytest.fixture
def monte(monkeypatch):
    vus = []

    def sentinelle(_nom):
        raise _Franchi()

    monkeypatch.setattr(reg, "check_unicode_concealment", sentinelle)

    def armer(verdict, etat_owner):
        monkeypatch.setattr(reg, "evaluate_intent", lambda _p: dict(verdict))

        async def confirmer(action, detail, delai=None):
            vus.append((action, detail))
            return {"etat": etat_owner}

        monkeypatch.setattr(eli, "confirmer_owner", confirmer)
        C = _classe_dispatch()
        return asyncio.run(C.dispatch(object.__new__(C), "run", {"action": "shell", "code": "arret pid 1"},
                                      "TEST_NR", 1))
    return armer, vus


def test_negociation_acceptee_par_l_owner_franchit_le_garde(monte):
    armer, vus = monte
    with pytest.raises(_Franchi):
        armer(NEGO, eli.ACCEPTE)
    assert len(vus) == 1 and "run" in vus[0][0] and "req_NR0001" in vus[0][1]


@pytest.mark.parametrize("etat", [eli.REFUSE, eli.ANNULE, eli.EXPIRE, eli.INDISPONIBLE])
def test_tout_autre_etat_garde_le_refus_et_le_dit(monte, etat):
    armer, vus = monte
    rendu = armer(NEGO, etat)
    assert "SECURITY" in str(rendu) and etat in str(rendu) and len(vus) == 1


# ---------------------------------------------------------------- repli tray (owner 13/12 « les deux »)
ARGS = {"action": "shell", "code": "arret pid 1"}


@pytest.fixture
def tray(monkeypatch, tmp_path):
    """Elicitation INDISPONIBLE ; le vrai depot au tray et le vrai decideur, sceau HMAC compris.
    14/12 : journal et file d'ordres ISOLES (tmp_path) -- le vrai `deposer` ecrivait des negociations TEST_NR
    dans le vrai logs/ordres_bureau.jsonl (6 depots mesures les 13-14/12, comptes comme des demandes reelles)."""
    ob = importlib.import_module("nokido_agent.app.forge_ordres_bureau")
    monkeypatch.setattr(ob, "JOURNAL", tmp_path / "ordres_bureau.jsonl")
    monkeypatch.setattr(ob, "_ORDRES", [])
    monkeypatch.setattr(ob, "_EMPREINTES_ORDRES", {})
    monkeypatch.setattr(reg, "check_unicode_concealment", lambda _n: (_ for _ in ()).throw(_Franchi()))
    monkeypatch.setattr(reg, "evaluate_intent", lambda _p: dict(NEGO))

    async def indisponible(action, detail, delai=None):
        return {"etat": eli.INDISPONIBLE, "raison": "nr"}

    monkeypatch.setattr(eli, "confirmer_owner", indisponible)
    deposes = []
    vrai_deposer = ob.deposer

    def deposer(*a, **k):
        d = vrai_deposer(*a, **k)
        deposes.append(d)
        return d

    monkeypatch.setattr(ob, "deposer", deposer)
    C = _classe_dispatch()

    def appel(args):
        return asyncio.run(C.dispatch(object.__new__(C), "run", dict(args), "TEST_NR", 1))
    return appel, deposes


def test_le_depot_tray_du_nr_reste_dans_tmp_path(tray, tmp_path):
    """Le journal REEL n'est jamais ecrit par ce NR : le depot atterrit dans le journal isole."""
    ob = importlib.import_module("nokido_agent.app.forge_ordres_bureau")
    appel, deposes = tray
    appel(ARGS)
    assert len(deposes) == 1
    assert ob.JOURNAL == tmp_path / "ordres_bureau.jsonl"
    assert deposes[0]["id"] in ob.JOURNAL.read_text(encoding="utf-8")


def _decider(ordre, oui):
    return reg._decideur_negociation(ordre["cible"], oui, parametres=ordre["parametres"], ordre_id=ordre["id"])


def test_indisponible_depose_au_tray_les_arguments_exacts(tray):
    appel, deposes = tray
    rendu = appel(ARGS)
    assert "SECURITY" in rendu and len(deposes) == 1
    o = deposes[0]
    assert o["action"] == "negociation-pare-feu" and o["a_valider"] is True
    assert o["parametres"]["contenu"] == {"outil": "run", "arguments": ARGS}
    assert o["id"] in rendu and "_accord_negociation" in rendu


def test_le_depot_tray_affiche_l_intention_avant_la_requete(tray):
    """Owner 13/12 : « l'intention devrait etre affichee plutot que la requete ». Comportement observe sur le depot
    reel (remplace un test qui lisait le source : cliquet d'hermetisme CI-HERM-SOURCE-002)."""
    appel, deposes = tray
    appel(dict(ARGS, explanation="intention de test lisible"))
    assert len(deposes) == 1
    textes = [v for v in deposes[0].values() if isinstance(v, str) and v.startswith("INTENTION : ")]
    assert textes and textes[0].startswith("INTENTION : intention de test lisible"), deposes[0]
    assert textes[0].index("BLOQUE CAR") < textes[0].index("REQUETE"), textes[0]


def test_oui_du_tray_laisse_passer_une_seule_fois(tray):
    appel, deposes = tray
    appel(ARGS)
    assert _decider(deposes[0], True)["accorde"] is True
    with pytest.raises(_Franchi):
        appel(dict(ARGS, _accord_negociation=deposes[0]["id"], explanation="relance"))
    rendu = appel(dict(ARGS, _accord_negociation=deposes[0]["id"]))  # rejeu
    assert "SECURITY" in rendu and "ACCORD_REFUSE" in rendu


def test_non_du_tray_ne_donne_aucun_accord(tray):
    appel, deposes = tray
    appel(ARGS)
    assert _decider(deposes[0], False)["accorde"] is False
    rendu = appel(dict(ARGS, _accord_negociation=deposes[0]["id"]))
    assert "SECURITY" in rendu and "ACCORD_REFUSE" in rendu


def test_argument_modifie_apres_accord_est_refuse(tray):
    appel, deposes = tray
    appel(ARGS)
    _decider(deposes[0], True)
    rendu = appel({"action": "shell", "code": "autre chose", "_accord_negociation": deposes[0]["id"]})
    assert "SECURITY" in rendu and "ACCORD_REFUSE" in rendu


def test_parametres_alteres_avant_decision_refuses(tray):
    appel, deposes = tray
    appel(ARGS)
    o = dict(deposes[0], parametres=dict(deposes[0]["parametres"], outil="governed_edit"))
    assert _decider(o, True)["accorde"] is False


def test_un_statut_inconnu_n_ouvre_aucun_dialogue(monte):
    armer, vus = monte
    rendu = armer({"status": "error", "raison": "embedding absent"}, eli.ACCEPTE)
    assert "SECURITY" in str(rendu) and vus == []
