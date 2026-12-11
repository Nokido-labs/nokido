"""NR pont Kaggle (owner 02/12) : lecture des write-ups de hackathons par le MCP officiel. Transport FACTICE, aucun
appel reseau ; jeton factice qui ne doit jamais ressortir."""
import json

try:
    from nokido_agent.app import forge_kaggle_bridge as K
except ImportError:  # pragma: no cover
    from app import forge_kaggle_bridge as K

JETON = "jeton-factice-0123456789"


class Faux:
    """Repond selon la methode JSON-RPC ; `pages` = liste de (statut, entetes, corps) pour tools/call, dans l'ordre."""

    def __init__(self, pages, sse=False):
        self.pages, self.sse, self.appels = list(pages), sse, []

    def __call__(self, url, corps, entetes):
        self.appels.append((corps.get("method"), corps.get("params"), dict(entetes)))
        if corps.get("method") == "initialize":
            return 200, {"Mcp-Session-Id": "s1"}, json.dumps({"jsonrpc": "2.0", "id": corps["id"], "result": {}})
        if corps.get("method") == "notifications/initialized":
            return 202, {}, ""
        statut, ent, res = self.pages.pop(0)
        texte = json.dumps({"jsonrpc": "2.0", "id": corps["id"], **res})
        return statut, ent, ("event: message\ndata: %s\n\n" % texte) if self.sse else texte


def _page(writeups, suivant=""):
    return 200, {}, {"result": {"content": [{"type": "text", "text": json.dumps(
        {"writeUps": writeups, "nextPageToken": suivant})}]}}


def _bridge(monkeypatch):
    monkeypatch.setattr(K, "_token", lambda: JETON)
    return K.KaggleBridge.__new__(K.KaggleBridge)


def test_pagination_et_doublons(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([_page([{"id": 1}, {"id": 2}], "p2"), _page([{"id": 2}, {"id": 3}])])
    r = b.list_hackathon_write_ups("kaggle-measuring-agi", transport=t, dormir=lambda s: None)
    assert [w["id"] for w in r["writeups"]] == [1, 2, 3] and r["pages"] == 2 and r["complet"] is True
    assert r["erreur"] is None
    appels = [a for a in t.appels if a[0] == "tools/call"]
    assert appels[0][1]["name"] == "list_hackathon_write_ups"
    assert appels[1][1]["arguments"]["request"]["pageToken"] == "p2"
    assert appels[0][1]["arguments"]["request"] == {"competitionName": "kaggle-measuring-agi", "pageSize": 50}
    assert appels[0][2].get("Mcp-Session-Id") == "s1"


def test_429_puis_succes_respecte_retry_after(monkeypatch):
    b = _bridge(monkeypatch)
    dormi = []
    t = Faux([(429, {"Retry-After": "7"}, {"error": {"code": 429, "message": "trop"}}), _page([{"id": 1}])])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=dormi.append)
    assert r["complet"] is True and dormi == [7.0]


def test_429_persistant_rend_incomplet(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([(429, {}, {"error": {"code": 429, "message": "trop"}})] * 3)
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert r["complet"] is False and r["erreur"] and r["writeups"] == []


def test_reponse_sse_decodee(monkeypatch):
    b = _bridge(monkeypatch)
    r = b.list_hackathon_write_ups("c", transport=Faux([_page([{"id": 9}])], sse=True), dormir=lambda s: None)
    assert [w["id"] for w in r["writeups"]] == [9] and r["complet"] is True


def test_parametres_a_plat_si_l_enveloppe_est_refusee(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([(200, {}, {"error": {"code": -32602, "message": "Invalid params"}}), _page([{"id": 4}])])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    appels = [a for a in t.appels if a[0] == "tools/call"]
    assert r["complet"] is True and appels[1][1]["arguments"].get("competitionName") == "c"


def _outil_en_erreur(texte):
    return 200, {}, {"result": {"isError": True, "content": [{"type": "text", "text": texte}]}}


def test_outil_en_erreur_dit_son_texte_puis_essaie_a_plat(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([_outil_en_erreur("unknown field request"), _page([{"id": 7}])])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    appels = [a for a in t.appels if a[0] == "tools/call"]
    assert r["complet"] is True and [w["id"] for w in r["writeups"]] == [7]
    assert "request" in appels[0][1]["arguments"] and appels[1][1]["arguments"]["competitionName"] == "c"


def test_outil_en_erreur_persistant_rend_le_texte(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([_outil_en_erreur("competition introuvable " + JETON), _outil_en_erreur("toujours introuvable")])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert "toujours introuvable" in r["erreur"] and JETON not in r["erreur"]


def test_appel_lecture_refuse_ce_qui_ecrit(monkeypatch, tmp_path):
    b = _bridge(monkeypatch)
    t = Faux([])
    for outil in ("submit_to_competition", "save_notebook", "create_dataset", "authorize", ""):
        r = b.appel_lecture(outil, {}, dossier=tmp_path, transport=t)
        assert r["ok"] is False and "lecture seule" in r["erreur"]
    assert t.appels == [] and list(tmp_path.iterdir()) == []


def test_appel_lecture_ecrit_un_fichier_et_rend_un_apercu(monkeypatch, tmp_path):
    b = _bridge(monkeypatch)
    gros = {"rows": ["x" * 50] * 200}
    t = Faux([(200, {}, {"result": {"content": [{"type": "text", "text": json.dumps(gros)}]}})])
    r = b.appel_lecture("get_competition", {"competition_name": "c"}, dossier=tmp_path, transport=t)
    assert r["ok"] is True and r["taille"] > 10000 and len(r["apercu"]) <= 600
    assert json.loads(open(r["fichier"], encoding="utf-8").read()) == gros
    assert JETON not in json.dumps(r)


def test_appel_lecture_echec_ne_cree_pas_de_fichier(monkeypatch, tmp_path):
    b = _bridge(monkeypatch)
    t = Faux([_outil_en_erreur("boom"), _outil_en_erreur("boom a plat")])
    r = b.appel_lecture("list_hackathon_tracks", {"competition_id": 1}, dossier=tmp_path, transport=t)
    assert r["ok"] is False and "boom a plat" in r["erreur"] and list(tmp_path.iterdir()) == []


def test_lecture_d_un_write_up(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([(200, {}, {"result": {"content": [{"type": "text", "text": json.dumps({"id": 5, "body": "x"})}]}})])
    assert b.get_hackathon_write_up(5, "comp", transport=t)["body"] == "x"
    args = [a for a in t.appels if a[0] == "tools/call"][0][1]["arguments"]["request"]
    # Champs de la doc en snake_case, mais le serveur lit le JSON proto en lowerCamelCase (mesure 02/12 hub :
    # get_competition {competition_name} -> erreur, {competitionName} -> OK)
    assert args == {"competitionName": "comp", "hackathonWriteUpId": 5}


def test_conversion_camel_case_laisse_le_camel_intact(monkeypatch):
    assert K._camel({"competition_name": 1, "pageSize": 2, "hackathon_track_ids": [3]}) == \
        {"competitionName": 1, "pageSize": 2, "hackathonTrackIds": [3]}


def test_export_csv_en_un_appel(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([(200, {}, {"result": {"content": [{"type": "text", "text": "id,title\n1,a\n2,b\n"}]}})])
    r = b.download_hackathon_write_ups("comp", transport=t, dormir=lambda s: None)
    assert r["erreur"] is None and r["csv"].startswith("id,title")
    appel = [a for a in t.appels if a[0] == "tools/call"][0][1]
    assert appel["name"] == "download_hackathon_write_ups"
    assert appel["arguments"]["request"] == {"competitionName": "comp"}


def test_jeton_absent_aucun_appel(monkeypatch):
    monkeypatch.setattr(K, "_token", lambda: "")
    b = K.KaggleBridge.__new__(K.KaggleBridge)
    t = Faux([])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert r["complet"] is False and "jeton" in r["erreur"] and t.appels == []


class FauxInit(Faux):
    """initialize refuse (statut + corps donnes) : le motif doit nommer la phase et citer le corps, jeton expurge."""

    def __init__(self, statut, corps):
        super().__init__([])
        self.statut, self.corps = statut, corps

    def __call__(self, url, corps, entetes):
        self.appels.append((corps.get("method"), corps.get("params"), dict(entetes)))
        return self.statut, {}, self.corps


def test_echec_http_dit_la_phase_et_le_corps_sans_le_jeton(monkeypatch):
    b = _bridge(monkeypatch)
    t = FauxInit(404, "Not Found: no route /mcp for " + JETON)
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert r["complet"] is False and "initialize" in r["erreur"] and "404" in r["erreur"]
    assert "no route" in r["erreur"] and JETON not in r["erreur"]
    assert [a[0] for a in t.appels] == ["initialize"]


def test_motif_dit_qui_repond_et_ua_explicite(monkeypatch):
    b = _bridge(monkeypatch)

    class T(FauxInit):
        def __call__(self, url, corps, entetes):
            self.appels.append((corps.get("method"), corps.get("params"), dict(entetes)))
            return 404, {"Server": "frontal-x", "Via": "proxy-y"}, ""
    t = T(404, "")
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert "server=frontal-x" in r["erreur"] and "via=proxy-y" in r["erreur"]
    assert t.appels[0][2].get("User-Agent", "").startswith("nokido-kaggle-bridge")


def test_echec_tools_call_dit_la_phase(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([(404, {}, {"error": {"code": 404, "message": "competition introuvable"}})])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert "tools/call" in r["erreur"] and "404" in r["erreur"] and "introuvable" in r["erreur"]


def test_le_jeton_ne_ressort_jamais(monkeypatch):
    b = _bridge(monkeypatch)
    t = Faux([(500, {"X": JETON}, {"error": {"code": -1, "message": "panne"}})])
    r = b.list_hackathon_write_ups("c", transport=t, dormir=lambda s: None)
    assert JETON not in json.dumps(r)
    r2 = b.get_hackathon_write_up(1, transport=Faux([(401, {}, {"error": {"code": 401, "message": "refuse"}})]))
    assert JETON not in json.dumps(r2) and r2.get("erreur")
