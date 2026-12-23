"""NR 25/11 (choix owner, option 1) : repli tray Oui/Non pour `run action=integrer allow_critical`
quand l'elicitation MCP est INDISPONIBLE (patron `release-chaine-execution`, `go-accord`).

Contrats verifies :
1. INDISPONIBLE -> depot `integrer-critique` a_valider avec parametres stockes, reponse EN_ATTENTE_TRAY,
   rien d'applique.
2. Oui au tray -> `reconcilier` appele UNE fois avec allow_critical=True, apply=True et les parametres deposes
   (et `reconcilier_sauvegarde` en mode reconcilier_sauvegarde) ; ok=False si applique=False (un Oui != succes).
3. Non au tray -> rien appele ; 2e decision du meme ordre -> refusee (usage unique) ; agent -> refuse.
4. Parametres alteres apres depot / sha inexistant / fichier hors du commit / tests vides -> decideur refuse.
5. REFUSE d'elicitation -> refus sec, AUCUN depot ; ring > 1 -> refuse avant elicitation et sans depot.
6. Cablage hub (enregistrer_decideur) et tray (DECISIONS_TRAY, fenetre en clair, notification retour).
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from nokido_agent.app import forge_mcp_elicitation as eli
from nokido_agent.app import forge_mcp_registry as reg
from nokido_agent.app import forge_ordres_bureau as ob


@pytest.fixture(autouse=True)
def _reset_ordres_bureau():
    with ob._VERROU:
        ob._ORDRES.clear()
        ob._A_DECIDER.clear()
        ob._DECIDEURS.clear()
        if hasattr(ob, "_EMPREINTES_ORDRES"):
            ob._EMPREINTES_ORDRES.clear()
    yield
    with ob._VERROU:
        ob._ORDRES.clear()
        ob._A_DECIDER.clear()
        ob._DECIDEURS.clear()
        if hasattr(ob, "_EMPREINTES_ORDRES"):
            ob._EMPREINTES_ORDRES.clear()


def _registre(tmp_path):
    r = object.__new__(reg.ToolRegistry)
    r.root = str(tmp_path)
    return r


def _elicitation(monkeypatch, etat, raison=""):
    vu = []

    async def _faux(action, detail="", delai=0):
        vu.append((action, detail))
        res = {"etat": etat}
        if raison:
            res["raison"] = raison
        return res

    monkeypatch.setattr(eli, "confirmer_owner", _faux)
    return vu


def _args_integrer(**surcharges):
    base = {
        "action": "integrer",
        "mode": "reconcilier",
        "sha": "abc1234",
        "fichiers": ["tools/nokido_hub.py"],
        "tests": ["tests/nr/test_demo_nr.py"],
        "sujet": "repli tray critique",
        "agent": "agt_test",
        "allow_critical": True,
        "apply": True,
    }
    base.update(surcharges)
    return base


class _FauxGit:
    """Rejoue les reponses git pour la re-validation du decideur."""

    def __init__(self, *, sha_ok=True, fichiers_commit=None):
        self.sha_ok = sha_ok
        self.fichiers_commit = list(fichiers_commit or [])
        self.appels = []

    def __call__(self, argv, cwd):
        self.appels.append((list(argv), str(cwd)))
        if argv[:1] == ["rev-parse"]:
            return (0, "abc1234000000000000000000000000000000000", "") if self.sha_ok else (1, "", "bad object")
        if argv[:1] in (["diff"], ["show"]):
            return (0, "\n".join(self.fichiers_commit), "")
        return (1, "", "commande inattendue")


def test_indisponible_depose_ordre_et_applique_rien(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    vu = _elicitation(monkeypatch, eli.INDISPONIBLE, raison="requete sans Mcp-Session-Id")
    # S'assurer qu'aucune execution owner n'est lancee
    from nokido_agent.app import forge_sandbox_exec as sbx
    appels_exec = []
    monkeypatch.setattr(sbx, "run_argv_as_owner", lambda *a, **k: appels_exec.append((a, k)))

    brut = asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1))
    rep = json.loads(brut)

    assert vu, "l'elicitation doit avoir ete tentee"
    assert rep.get("applique") is False
    assert rep.get("decision") == "EN_ATTENTE_TRAY"
    assert rep.get("ordre", "").startswith("ordre-")
    assert appels_exec == []

    pris = ob.prendre("TRAY")
    assert pris.get("etat") == ob.ORDRE
    ordre = pris["ordre"]
    assert ordre["id"] == rep["ordre"]
    assert ordre["action"] == "integrer-critique"
    assert ordre.get("a_valider") is True
    assert ordre.get("cible") == "abc1234"
    params = ordre.get("parametres")
    assert isinstance(params, dict)
    assert params["sha"] == "abc1234"
    assert params["fichiers"] == ["tools/nokido_hub.py"]
    assert params["tests"] == ["tests/nr/test_demo_nr.py"]
    assert params["sujet"] == "repli tray critique"
    assert params["agent"] == "agt_test"
    assert params["mode"] == "reconcilier"
    assert params["sauvegarde"] is None


def test_oui_appelle_reconcilier_une_fois_avec_allow_critical_et_parametres_deposes(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    _elicitation(monkeypatch, eli.INDISPONIBLE, raison="requete sans Mcp-Session-Id")
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1)))
    ordre_id = rep["ordre"]

    appels = []

    def _faux_reconcilier(sha, fichiers_nommes, **kwargs):
        appels.append((sha, list(fichiers_nommes), dict(kwargs)))
        return {"sha": sha, "applique": True, "decision": "INTEGRE"}

    git = _FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py", "tests/nr/test_demo_nr.py"])
    ob.enregistrer_decideur(
        "integrer-critique",
        lambda cible, oui, parametres=None, ordre_id="": ob.decideur_integrer_critique(
            cible, oui, parametres=parametres, ordre_id=ordre_id,
            root=tmp_path, reconcilier_fn=_faux_reconcilier, git_fn=git,
        ),
    )

    assert ob.prendre("TRAY").get("etat") == ob.ORDRE
    dec = ob.decider("TRAY", ordre_id, True)
    assert dec.get("etat") == "DECIDE" and dec.get("oui") is True
    assert isinstance(dec.get("retour"), dict)
    assert dec["retour"].get("ok") is True
    assert dec["retour"].get("applique") is True
    assert len(appels) == 1
    sha_recu, fichiers_recus, kw = appels[0]
    assert sha_recu == "abc1234"
    assert fichiers_recus == ["tools/nokido_hub.py"]
    assert kw["allow_critical"] is True
    assert kw["apply"] is True
    assert kw["agent"] == "agt_test"
    assert kw["sujet"] == "repli tray critique"
    assert kw["tests"] == ["tests/nr/test_demo_nr.py"]

    # 2e decision du meme ordre -> refusee (usage unique)
    dec2 = ob.decider("TRAY", ordre_id, True)
    assert dec2.get("etat") == ob.REFUSE
    assert len(appels) == 1


def test_oui_avec_reconcilier_en_echec_rend_ok_false(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    _elicitation(monkeypatch, eli.INDISPONIBLE)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1)))
    ordre_id = rep["ordre"]

    git = _FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py"])
    ob.enregistrer_decideur(
        "integrer-critique",
        lambda cible, oui, parametres=None, ordre_id="": ob.decideur_integrer_critique(
            cible, oui, parametres=parametres, ordre_id=ordre_id,
            root=tmp_path,
            reconcilier_fn=lambda *a, **k: {"sha": "abc1234", "applique": False, "decision": "REJET : tests rouges"},
            git_fn=git,
        ),
    )
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", ordre_id, True)
    assert dec.get("etat") == "DECIDE" and dec.get("oui") is True
    assert dec["retour"].get("ok") is False
    assert dec["retour"].get("applique") is False


def test_issue_de_la_decision_consignee_et_notifiee_au_demandeur(tmp_path, monkeypatch):
    """Owner 02/12 : Oui au tray, rien integre, et le demandeur ne le voyait pas (ordre-03c6dd8579ea) -- le journal
    disait « decide » sans resultat. L'issue (ok, applique, decision) est consignee ET notifiee au demandeur."""
    r = _registre(tmp_path)
    _elicitation(monkeypatch, eli.INDISPONIBLE)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1)))
    ordre_id = rep["ordre"]
    consignes, notes = [], []
    monkeypatch.setattr(ob, "_consigner", lambda ev, **ch: consignes.append((ev, ch)))
    monkeypatch.setattr(ob, "_notifier_demandeur", lambda dest, msg: notes.append((dest, msg)) or True)
    git = _FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py"])
    ob.enregistrer_decideur(
        "integrer-critique",
        lambda cible, oui, parametres=None, ordre_id="": ob.decideur_integrer_critique(
            cible, oui, parametres=parametres, ordre_id=ordre_id, root=tmp_path,
            reconcilier_fn=lambda *a, **k: {"sha": "abc1234", "applique": False, "decision": "REJET : tests rouges"},
            git_fn=git,
        ),
    )
    ob.prendre("TRAY")
    ob.decider("TRAY", ordre_id, True)
    decide = [ch for ev, ch in consignes if ev == "decide"]
    assert decide and decide[-1]["resultat"]["ok"] is False
    assert decide[-1]["resultat"]["decision"] == "REJET : tests rouges"
    assert len(notes) == 1
    msg = json.loads(notes[0][1])
    assert msg["intent"] == "ERR_INTERNAL" and msg["pointer_ref"] == "ordre:%s" % ordre_id
    assert msg["resultat"]["applique"] is False


def test_non_n_appelle_rien_et_usage_unique_et_agent_refuse(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    _elicitation(monkeypatch, eli.INDISPONIBLE)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1)))
    ordre_id = rep["ordre"]

    appels = []
    git = _FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py"])
    ob.enregistrer_decideur(
        "integrer-critique",
        lambda cible, oui, parametres=None, ordre_id="": ob.decideur_integrer_critique(
            cible, oui, parametres=parametres, ordre_id=ordre_id,
            root=tmp_path, reconcilier_fn=lambda *a, **k: appels.append((a, k)) or {"applique": True}, git_fn=git,
        ),
    )

    ob.prendre("TRAY")
    # Un agent ne peut pas s'auto-approuver
    res_agent = asyncio.run(ob.demander_ordre("agt_test", "decision-oui", cible=ordre_id))
    assert res_agent.get("etat") == ob.REFUSE
    assert appels == []

    # Owner dit Non au tray
    dec = ob.decider("TRAY", ordre_id, False)
    assert dec.get("etat") == "DECIDE" and dec.get("oui") is False
    assert appels == []
    assert git.appels == []

    # 2e decision sur le meme ordre -> refusee
    dec2 = ob.decider("TRAY", ordre_id, True)
    assert dec2.get("etat") == ob.REFUSE
    assert appels == []


def test_parametres_alteres_apres_depot_refuses_par_decideur(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    _elicitation(monkeypatch, eli.INDISPONIBLE)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1)))
    ordre_id = rep["ordre"]

    # Alteration des parametres apres depot (meme vers un fichier present dans le commit)
    ob._ORDRES[0]["parametres"]["fichiers"].append("tools/nokido_tray.py")

    appels = []
    git = _FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py", "tools/nokido_tray.py"])
    ob.enregistrer_decideur(
        "integrer-critique",
        lambda cible, oui, parametres=None, ordre_id="": ob.decideur_integrer_critique(
            cible, oui, parametres=parametres, ordre_id=ordre_id,
            root=tmp_path, reconcilier_fn=lambda *a, **k: appels.append(a) or {"applique": True}, git_fn=git,
        ),
    )
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", ordre_id, True)
    assert isinstance(dec.get("retour"), dict) and dec["retour"].get("ok") is False
    assert "alter" in str(dec["retour"].get("error", "")).lower()
    assert appels == []


def test_sha_inexistant_et_fichiers_hors_commit_et_tests_vides_refuses(tmp_path):
    appels = []

    def _faux_rec(*a, **k):
        appels.append((a, k))
        return {"applique": True}

    params_valides = {
        "mode": "reconcilier",
        "sha": "deadbee",
        "sauvegarde": None,
        "fichiers": ["tools/nokido_hub.py"],
        "tests": ["tests/nr/test_demo_nr.py"],
        "sujet": "test",
        "agent": "agt_test",
    }

    # 1. sha inexistant
    ret_sha = ob.decideur_integrer_critique(
        "deadbee", True, parametres=params_valides,
        root=tmp_path, reconcilier_fn=_faux_rec, git_fn=_FauxGit(sha_ok=False),
    )
    assert isinstance(ret_sha, dict) and ret_sha.get("ok") is False
    assert "sha" in str(ret_sha.get("error", "")).lower()

    # 2. fichier hors du commit
    ret_hors = ob.decideur_integrer_critique(
        "deadbee", True, parametres=params_valides,
        root=tmp_path, reconcilier_fn=_faux_rec,
        git_fn=_FauxGit(sha_ok=True, fichiers_commit=["app/autre.py"]),
    )
    assert isinstance(ret_hors, dict) and ret_hors.get("ok") is False
    assert "hors du commit" in str(ret_hors.get("error", "")).lower()

    # 3. tests vides
    params_sans_tests = dict(params_valides, tests=[])
    ret_tests = ob.decideur_integrer_critique(
        "deadbee", True, parametres=params_sans_tests,
        root=tmp_path, reconcilier_fn=_faux_rec,
        git_fn=_FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py"]),
    )
    assert isinstance(ret_tests, dict) and ret_tests.get("ok") is False
    assert appels == []


def test_empreinte_absente_refuse(tmp_path):
    """25/11 nuit (revue Claude) : l'empreinte HMAC vit en memoire du hub. Absente (hub redemarre, ordre inconnu,
    appel sans ordre_id), le decideur sautait le controle et executait : fail-open. Il refuse desormais."""
    appels = []

    def _faux_rec(*a, **k):
        appels.append((a, k))
        return {"applique": True}

    params = {"mode": "reconcilier", "sha": "deadbee", "sauvegarde": None, "fichiers": ["tools/nokido_hub.py"],
              "tests": ["tests/nr/test_demo_nr.py"], "sujet": "test", "agent": "agt_test"}
    git_ok = _FauxGit(sha_ok=True, fichiers_commit=["tools/nokido_hub.py"])
    for oid in ("ordre-inconnu", ""):
        ret = ob.decideur_integrer_critique("deadbee", True, parametres=params, ordre_id=oid,
                                            root=tmp_path, reconcilier_fn=_faux_rec, git_fn=git_ok)
        assert isinstance(ret, dict) and ret.get("ok") is False, ret
        assert "empreinte" in str(ret.get("error", "")).lower(), ret
    assert appels == []


def test_mode_reconcilier_sauvegarde_appelle_reconcilier_sauvegarde(tmp_path, monkeypatch):
    sauv_rel = "sandbox/sauvegardes_executeurs/agy/tache_1"
    sauv_dir = tmp_path / sauv_rel
    sauv_dir.mkdir(parents=True)
    (sauv_dir / "manifeste.json").write_text(
        json.dumps({"tache": "tache_1", "fichiers": ["tools/nokido_hub.py"]}),
        encoding="utf-8",
    )

    r = _registre(tmp_path)
    _elicitation(monkeypatch, eli.INDISPONIBLE)
    args = _args_integrer(mode="reconcilier_sauvegarde", sha=None, sauvegarde=sauv_rel)
    args.pop("sha")
    rep = json.loads(asyncio.run(r._handle_integrer(args, "OAUTH_claude", 1)))
    assert rep.get("decision") == "EN_ATTENTE_TRAY"
    ordre_id = rep["ordre"]

    appels = []

    def _faux_rec_sauv(dossier, fichiers_nommes, **kwargs):
        appels.append((dossier, list(fichiers_nommes), dict(kwargs)))
        return {"sauvegarde": dossier, "applique": True, "decision": "INTEGRE"}

    ob.enregistrer_decideur(
        "integrer-critique",
        lambda cible, oui, parametres=None, ordre_id="": ob.decideur_integrer_critique(
            cible, oui, parametres=parametres, ordre_id=ordre_id,
            root=tmp_path, reconcilier_sauvegarde_fn=_faux_rec_sauv,
        ),
    )
    ob.prendre("TRAY")
    dec = ob.decider("TRAY", ordre_id, True)
    assert dec.get("etat") == "DECIDE" and dec["retour"].get("ok") is True
    assert len(appels) == 1
    assert appels[0][0] == sauv_rel
    assert appels[0][1] == ["tools/nokido_hub.py"]
    assert appels[0][2]["allow_critical"] is True and appels[0][2]["apply"] is True


def test_refuse_elicitation_reste_refus_sec_sans_depot(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    vu = _elicitation(monkeypatch, eli.REFUSE)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_claude", 1)))
    assert vu
    assert rep.get("applique") is False
    assert "non confirmee" in rep.get("decision", "")
    assert ob.prendre("TRAY").get("etat") == ob.RIEN


def test_ring_superieur_a_1_toujours_refuse_avant_elicitation_et_sans_depot(tmp_path, monkeypatch):
    r = _registre(tmp_path)
    vu = _elicitation(monkeypatch, eli.INDISPONIBLE)
    rep = json.loads(asyncio.run(r._handle_integrer(_args_integrer(), "OAUTH_ring2", 2)))
    assert not vu
    assert rep.get("applique") is False
    assert "ring <= 1" in rep.get("decision", "")
    assert ob.prendre("TRAY").get("etat") == ob.RIEN


def test_hub_enregistre_decideur_et_tray_connait_integrer_critique():
    racine = Path(__file__).resolve().parents[2]
    hub = (racine / "tools" / "nokido_hub.py").read_text(encoding="utf-8", errors="replace")
    assert 'enregistrer_decideur("integrer-critique"' in hub

    tray = (racine / "tools" / "nokido_tray.py").read_text(encoding="utf-8", errors="replace")
    bloc = tray[tray.index("DECISIONS_TRAY = ("):]
    assert '"integrer-critique"' in bloc[:bloc.index(")")]

    fenetre = tray[tray.index("def _valider_par_fenetre"):]
    assert 'action == "integrer-critique"' in fenetre[:4000]
    assert "critiques" in fenetre[:4000] and "tests" in fenetre[:4000]

    prise = tray[tray.index("def _prendre_ordre"):]
    assert 'action == "integrer-critique"' in prise[:6000]   # la fonction a grandi (ci-lancer, 20/12)
