"""NR 06/12 (owner « la suite de moltbook : les ecritures gouvernees » ; analyse : lecture autonome, preparation
autonome, publication GOUVERNEE). Deux phases liees par l'empreinte du texte EXACT :
- preparer (hub, agents) : texte au pre_flight (refus s'il est modifie ou refuse), sujet prive, chemins prives et
  take-home refuses ; brouillon range avec sha ; le hub n'a AUCUNE operation de publication ;
- publier (CLI lancee par l'owner au tray) : refus hors compte owner, refus si l'empreinte ne correspond plus,
  une seule tentative (delai = INCERTAIN, jamais de renvoi), plafonds prudents, defi de verification montre a
  l'owner et soumis UNE fois."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "app", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_moltbook as M  # noqa: E402

CLE = "moltbook_sk_TESTCLE0123456789"
TEXTE = "Une commande acceptee n'est pas un etat atteint : nous verifions l'effet avant de conclure."


class _PareFeu:
    def __init__(self, modifie=False, refuse=False):
        self.modifie, self.refuse = modifie, refuse

    def pre_flight(self, texte, **k):
        return SimpleNamespace(ok=not self.refuse, safe_task=(texte + " [CAVIARDE]") if self.modifie else texte,
                               reason="dlp")

    def post_flight(self, texte, **k):
        return SimpleNamespace(ok=True, response=texte)


@pytest.fixture(autouse=True)
def _isole(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "JOURNAL", tmp_path / "journal.jsonl")
    monkeypatch.setattr(M, "BROUILLONS", tmp_path / "brouillons")
    monkeypatch.setattr(M, "_analyser_defaut", lambda t: {"ok": True, "motif": "test"})
    monkeypatch.setattr(M, "_sujet_prive_defaut", lambda t: None)
    M._reinitialiser_debit()
    yield


def _prep(**k):
    base = dict(post_id="abc_1", contenu=TEXTE, _pare_feu=_PareFeu())
    base.update(k)
    return M.preparer("commentaire", **base)


def test_preparer_range_le_texte_exact_avec_son_empreinte():
    r = _prep()
    assert r["ok"] and r["texte"] == TEXTE and len(r["sha12"]) == 12
    d = json.loads((M.BROUILLONS / ("%s.json" % r["id"])).read_text(encoding="utf-8"))
    assert d["contenu"] == TEXTE and d["statut"] == "PREPARE" and d["post_id"] == "abc_1"


@pytest.mark.parametrize("texte", [
    "voir C:\\Users\\quelqu\\depot\\fichier.py", "chemin sandbox/jobs/job_1.log", "notre take-home avance",
    "la veille wj_0123456789 dit"])
def test_preparer_refuse_chemins_prives_et_take_home(texte):
    assert not _prep(contenu=texte)["ok"]


def test_preparer_refuse_si_le_pare_feu_modifie_ou_refuse():
    assert not _prep(_pare_feu=_PareFeu(modifie=True))["ok"]
    assert not _prep(_pare_feu=_PareFeu(refuse=True))["ok"]


def test_le_hub_n_a_aucune_operation_de_publication():
    assert not any("publi" in op for op in M.OPERATIONS)
    assert not M.lire("publier", _secret=lambda n: CLE, _pare_feu=_PareFeu())["ok"]


def _pub(r, appels, reponse='{"success": true, "comment": {"id": "c1"}}', **k):
    def poster(url, corps, headers, timeout):
        appels.append((url, corps))
        if isinstance(reponse, Exception):
            raise reponse
        return 201, reponse
    base = dict(_poster=poster, _secret=lambda n: CLE, _est_owner=lambda: True, _repondre=lambda q: "")
    base.update(k)
    return M.publier(r["id"], r["sha12"], **base)


def test_publier_refuse_hors_compte_owner_sans_appel():
    appels = []
    assert not _pub(_prep(), appels, _est_owner=lambda: False)["ok"] and not appels


def test_publier_refuse_si_empreinte_differente_sans_appel():
    appels, r = [], _prep()
    r = dict(r, sha12="000000000000")
    assert not _pub(r, appels)["ok"] and not appels


def test_publier_envoie_le_texte_exact_une_seule_fois():
    appels, r = [], _prep()
    res = _pub(r, appels)
    assert res["ok"] and appels[0][0] == M.BASE + "posts/abc_1/comments"
    assert json.loads(appels[0][1])["content"] == TEXTE
    assert not _pub(r, appels)["ok"] and len(appels) == 1, "un brouillon publie ne repart jamais"


def test_delai_depasse_donne_incertain_sans_renvoi():
    appels, r = [], _prep()
    res = _pub(r, appels, reponse=TimeoutError("lecture expiree"))
    assert not res["ok"] and res["statut"] == "INCERTAIN"
    assert not _pub(r, appels)["ok"] and len(appels) == 1


def test_defi_de_verification_montre_et_soumis_une_fois():
    appels, vus, r = [], [], _prep()
    rep = json.dumps({"success": True, "verification_required": True, "comment": {"verification": {
        "verification_code": "moltbook_verify_x", "challenge_text": "tw]eNn-Tyy pLuS fI[vE",
        "instructions": "nombre a 2 decimales"}}})
    res = _pub(r, appels, reponse=rep, _repondre=lambda q: vus.append(q) or "25.00")
    assert len(vus) == 1 and "tw]eNn-Tyy" in vus[0]
    verif = [a for a in appels if a[0] == M.BASE + "verify"]
    assert len(verif) == 1 and json.loads(verif[0][1]) == {"verification_code": "moltbook_verify_x", "answer": "25.00"}
    assert res["statut"] in ("PUBLIE", "VERIFICATION_ECHOUEE")


def test_defi_sans_drapeau_racine_est_quand_meme_montre():
    """07/12 : la reponse reelle (doc skill.md) porte post.verification SANS verification_required a la racine ;
    le defi n'etait jamais montre, statut PUBLIE alors que le post restait pending (invisible)."""
    appels, vus = [], []
    r = M.preparer("post", titre="Titre", contenu=TEXTE, submolt="general", _pare_feu=_PareFeu())
    rep = json.dumps({"success": True, "message": "Post created!", "post": {
        "id": "p1", "verification_status": "pending", "verification": {
            "verification_code": "moltbook_verify_y", "challenge_text": "A] lO^bSt-Er", "instructions": "2 decimales"}}})
    res = _pub(r, appels, reponse=rep, _repondre=lambda q: vus.append(q) or "")
    assert len(vus) == 1 and res["statut"] == "VERIFICATION_ABANDONNEE" and not res["ok"]


def test_reponse_de_creation_gardee_apres_defi():
    """07/12 : apres un defi resolu, la reponse de creation (id du post) n'etait pas gardee -> --supprimer ne
    reconnaissait plus le post comme cree par Nokido."""
    r = M.preparer("post", titre="Titre", contenu=TEXTE, submolt="general", _pare_feu=_PareFeu())
    rep = json.dumps({"success": True, "post": {"id": "p-defi-1", "verification_status": "pending", "verification": {
        "verification_code": "moltbook_verify_z", "challenge_text": "x", "instructions": "y"}}})
    appels = []

    def poster(url, corps, headers, timeout):
        appels.append(url)
        return 201, (rep if url.endswith("/posts") else '{"success": true}')
    res = M.publier(r["id"], r["sha12"], _poster=poster, _secret=lambda n: CLE, _est_owner=lambda: True,
                    _repondre=lambda q: "40.00")
    assert res["statut"] == "PUBLIE"
    f, _d = M._post_de_nokido("p-defi-1")
    assert f is not None, "le post cree apres defi doit rester reconnaissable"


def test_pending_sans_defi_n_est_jamais_publie():
    appels = []
    rep = json.dumps({"success": True, "comment": {"id": "c2", "verification_status": "pending"}})
    res = _pub(_prep(), appels, reponse=rep)
    assert not res["ok"] and res["statut"] == "EN_ATTENTE_VERIFICATION"


def test_message_de_moltbook_remonte_dans_la_raison():
    """07/12 : « You already posted this! » (dedoublonnage, aucun nouveau defi) n'etait pas montre a l'owner."""
    rep = json.dumps({"success": True, "message": "You already posted this! Here is your existing post.",
                      "post": {"id": "p1", "verification_status": "pending"}})
    res = _pub(_prep(), [], reponse=rep)
    assert res["statut"] == "EN_ATTENTE_VERIFICATION" and "already posted" in res["raison"]


def _brouillon_publie(post_id="a75d598c-52ee-4e1e-81ea-b8963a1c569c"):
    r = M.preparer("post", titre="Titre", contenu=TEXTE, submolt="general", _pare_feu=_PareFeu())
    f = M.BROUILLONS / ("%s.json" % r["id"])
    d = json.loads(f.read_text(encoding="utf-8"))
    d.update(statut="EN_ATTENTE_VERIFICATION",
             reponse='{"success":true,"message":"Post created!","post":{"id":"%s","title":"Titre"' % post_id)
    f.write_text(json.dumps(d), encoding="utf-8")
    return post_id


def _sup(post_id, reponses, **k):
    appels = []

    def requete(methode, url, headers, timeout):
        appels.append((methode, url))
        return reponses.pop(0)
    base = dict(_requete=requete, _secret=lambda n: CLE, _est_owner=lambda: True)
    base.update(k)
    return M.supprimer(post_id, **base), appels


def test_supprimer_refuse_hors_compte_owner_sans_appel():
    res, appels = _sup(_brouillon_publie(), [], _est_owner=lambda: False)
    assert not res["ok"] and not appels


def test_supprimer_refuse_un_post_qui_n_est_pas_a_nous_sans_appel():
    _brouillon_publie()
    res, appels = _sup("00000000-0000-0000-0000-000000000000", [])
    assert not res["ok"] and not appels and "pas cree par Nokido" in res["raison"]


def test_supprimer_un_appel_puis_constat_par_lecture():
    pid = _brouillon_publie()
    res, appels = _sup(pid, [(200, '{"success":true}'), (404, '{"error":"not found"}')])
    assert res["ok"] and res["statut"] == "SUPPRIME"
    assert appels == [("DELETE", M.BASE + "posts/" + pid), ("GET", M.BASE + "posts/" + pid)]


def test_supprimer_sans_disparition_constatee_n_est_pas_un_succes():
    pid = _brouillon_publie()
    res, _ = _sup(pid, [(200, '{"success":true}'), (200, '{"post":{"id":"%s","is_deleted":false}}' % pid)])
    assert not res["ok"] and res["statut"] == "NON_CONSTATE"


def test_supprimer_delai_depasse_incertain_sans_renvoi():
    pid = _brouillon_publie()
    res, appels = _sup(pid, [TimeoutError("expire")] and [], _requete=lambda *a: (_ for _ in ()).throw(TimeoutError("x")))
    assert not res["ok"] and res["statut"] == "INCERTAIN"


def test_brouillon_non_inscriptible_aucun_envoi(monkeypatch):
    """Le statut est pose AVANT l'envoi : s'il ne peut pas l'etre, rien ne part (sinon un brouillon resterait
    PREPARE apres publication et pourrait repartir)."""
    appels, r = [], _prep()
    vrai = M.Path.write_text

    def refuse(self, *a, **k):
        if self.name == "%s.json" % r["id"]:
            raise PermissionError("acces refuse")
        return vrai(self, *a, **k)
    monkeypatch.setattr(M.Path, "write_text", refuse)
    res = _pub(r, appels)
    assert not res["ok"] and not appels and "inscriptible" in res["raison"]


def test_imports_de_repli_sans_alias_nokido_agent(monkeypatch):
    """La CLI owner tourne hors du hub : sans l'alias nokido_agent, coffre, pare-feu et garde se chargent quand meme."""
    import builtins
    vrai_import = builtins.__import__

    def sans_alias(name, *a, **k):
        if name.startswith("nokido_agent"):
            raise ImportError("pas d'alias")
        return vrai_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", sans_alias)
    assert callable(getattr(M._module_app("forge_secrets"), "get_secret"))
    assert callable(getattr(M._module_app("forge_prompt_guard"), "analyser_contenu_tiers"))


def test_plafond_commentaires_un_par_minute():
    appels = []
    assert _pub(_prep(), appels)["ok"]
    res = _pub(_prep(contenu=TEXTE + " Deuxieme."), appels)
    assert not res["ok"] and "PLAFOND" in res["raison"] and len(appels) == 1
