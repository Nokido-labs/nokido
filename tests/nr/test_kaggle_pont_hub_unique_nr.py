"""NR pont Kaggle = point d'entree UNIQUE par le hub (owner 02/12 soir) : le MCP kaggle natif de Claude Code est
retire (son OAuth casse : client_secret_basic), donc le pont doit couvrir (1) la consultation du MCP officiel
(tools/list), (2) kagglehub, (3) l'ecriture, gardee par confirmer_owner. Transport et modules simules, aucun reseau."""
import asyncio
import json
import sys
import types

try:
    from nokido_agent.app import forge_kaggle_bridge as K
    from nokido_agent.app import forge_mcp_elicitation as E
    from nokido_agent.app import forge_mcp_registry as R
except ImportError:  # pragma: no cover
    from app import forge_kaggle_bridge as K
    from app import forge_mcp_elicitation as E
    from app import forge_mcp_registry as R

CLS = next(v for v in vars(R).values() if isinstance(v, type) and "handle_hub" in vars(v))


def _hub(args):
    return json.loads(asyncio.run(CLS.handle_hub(object.__new__(CLS), args, "agt_test", 1)))


def _faux_mcp(resultat, vu):
    def transport(url, corps, entetes):
        vu.append(corps)
        if corps.get("method") == "initialize":
            return 200, {}, json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}})
        return 200, {}, json.dumps({"jsonrpc": "2.0", "id": corps.get("id"), "result": resultat})
    return transport


def _kb():
    return K.KaggleBridge.__new__(K.KaggleBridge)


def test_consulter_le_mcp_liste_ses_outils(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    vu = []
    t = _faux_mcp({"tools": [{"name": "get_competition"}, {"name": "create_notebook_session"}]}, vu)
    r = _kb().appel_lecture("tools/list", {}, dossier=tmp_path, transport=t)
    assert r["ok"] is True and r["outils"] == ["get_competition", "create_notebook_session"]
    assert [c.get("method") for c in vu] == ["initialize", "tools/list"]


def test_ecriture_refusee_sans_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    vu = []
    r = _kb().appel_ecriture("create_notebook_session", {}, confirme=False, dossier=tmp_path,
                             transport=_faux_mcp({}, vu))
    assert r["ok"] is False and "confirm" in r["erreur"] and vu == []


def test_ecriture_confirmee_appelle_l_outil(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    vu = []
    r = _kb().appel_ecriture("create_notebook_session", {"a_b": 1}, confirme=True, dossier=tmp_path,
                             transport=_faux_mcp({"structuredContent": {"id": 7}}, vu))
    assert r["ok"] is True and json.loads(open(r["fichier"], encoding="utf-8").read()) == {"id": 7}
    assert vu[-1]["params"] == {"name": "create_notebook_session", "arguments": {"request": {"aB": 1}}}


def test_l_erreur_parlante_de_l_appel_enveloppe_n_est_pas_masquee(monkeypatch):
    # Mesure 02/12 (trace brute) : enveloppe -> « Only hosts, judges, or teammates of this hackathon can request
    # writeups. » ; l'essai a plat rendait « An error occurred invoking ... » et ECRASAIT la vraie cause.
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")

    def transport(url, corps, entetes):
        if corps.get("method") == "initialize":
            return 200, {}, json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}})
        enveloppe = "request" in corps["params"]["arguments"]
        txt = "Only hosts, judges, or teammates of this hackathon can request writeups." if enveloppe \
            else "An error occurred invoking 'list_hackathon_write_ups'."
        return 200, {}, json.dumps({"jsonrpc": "2.0", "id": corps["id"],
                                    "result": {"content": [{"type": "text", "text": txt}], "isError": True}})
    res, err = K._mcp_appel_enveloppe("list_hackathon_write_ups", {"competition_name": "c"}, transport=transport)
    assert res is None and "Only hosts, judges, or teammates" in err


def test_camel_descend_dans_les_objets_imbriques():
    # Mesure 02/12 (job_9422b3db58b2) : filters.competition_ids restait en snake_case, Kaggle l'ignorait en silence
    # et search_content rendait 3255 documents hors competition (exercices Kaggle Learn en tete).
    assert K._camel({"page_size": 5, "filters": {"competition_ids": [1], "query": "q"}}) == \
        {"pageSize": 5, "filters": {"competitionIds": [1], "query": "q"}}
    assert K._camel({"items": [{"track_id": 1}]}) == {"items": [{"trackId": 1}]}


def test_ecriture_text_depuis_fichier_dans_l_espace_kaggle(monkeypatch, tmp_path):
    # Pilote bge-m3 02/12 : le source d'un notebook (~470 Ko, lot inclus) ne transite ni par le contexte de l'agent
    # ni par la confirmation owner ; le pont le lit lui-meme, et SEULEMENT sous l'espace Kaggle.
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    monkeypatch.setattr(K.KaggleBridge, "DOSSIER_KAGGLE", tmp_path)
    (tmp_path / "nb.py").write_text("print('bge-m3')", encoding="utf-8")
    vu = []
    r = _kb().appel_ecriture("save_notebook", {"slug": "s", "text_depuis_fichier": str(tmp_path / "nb.py")},
                             confirme=True, dossier=tmp_path, transport=_faux_mcp({"structuredContent": {"ok": 1}}, vu))
    assert r["ok"] is True
    assert vu[-1]["params"]["arguments"] == {"request": {"slug": "s", "text": "print('bge-m3')"}}


def test_ecriture_text_depuis_fichier_hors_espace_refuse(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    monkeypatch.setattr(K.KaggleBridge, "DOSSIER_KAGGLE", tmp_path / "kaggle")
    (tmp_path / "secret.txt").write_text("x", encoding="utf-8")
    vu = []
    r = _kb().appel_ecriture("save_notebook", {"text_depuis_fichier": str(tmp_path / "secret.txt")}, confirme=True,
                             dossier=tmp_path, transport=_faux_mcp({}, vu))
    assert r["ok"] is False and "hors" in r["erreur"] and vu == []


def test_reponse_error_seule_est_un_echec(monkeypatch, tmp_path):
    # Mesure 02/12 (geste owner save_notebook) : Kaggle rend {"error": "Invalid slug: ..."} sans isError ; le pont
    # le rendait ok:true. Un objet reduit a `error` est un ECHEC.
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    vu = []
    r = _kb().appel_ecriture("save_notebook", {"slug": "s"}, confirme=True, dossier=tmp_path,
                             transport=_faux_mcp({"structuredContent": {"error": "Invalid slug: 's'"}}, vu))
    assert r["ok"] is False and "Invalid slug" in r["erreur"]


def test_lecture_refuse_toujours_l_ecriture():
    r = _kb().appel_lecture("create_notebook_session", {})
    assert r["ok"] is False and "lecture seule" in r["erreur"]


def test_kagglehub_telecharge_par_handle(monkeypatch, tmp_path):
    monkeypatch.setattr(K, "_token", lambda: "jeton-test")
    (tmp_path / "w.bin").write_bytes(b"xx")
    vu = {}

    def model_download(handle, **kw):
        vu.update(handle=handle, kw=kw)
        return str(tmp_path)
    monkeypatch.setitem(sys.modules, "kagglehub", types.SimpleNamespace(model_download=model_download))
    r = _kb().kagglehub_telecharger("model_download", {"handle": "google/gemma/x/1"})
    assert r["ok"] is True and r["chemin"] == str(tmp_path) and r["fichiers"] == 1
    assert vu["handle"] == "google/gemma/x/1"


def test_kagglehub_cache_dans_l_espace_kaggle_pas_systemprofile(monkeypatch, tmp_path):
    # Mesure 02/12 apres restart : le hub tourne en compte systeme, le cache tombait dans
    # C:\WINDOWS\system32\config\systemprofile\.cache\kagglehub.
    monkeypatch.setattr(K, "_token", lambda: None)
    monkeypatch.delenv("KAGGLEHUB_CACHE", raising=False)
    vu = {}

    def dataset_download(handle, **kw):
        import os
        vu["cache"] = os.environ.get("KAGGLEHUB_CACHE")
        return str(tmp_path)
    monkeypatch.setitem(sys.modules, "kagglehub", types.SimpleNamespace(dataset_download=dataset_download))
    r = _kb().kagglehub_telecharger("dataset_download", {"handle": "uciml/iris"})
    assert r["ok"] is True
    assert vu["cache"] and vu["cache"].replace("\\", "/").endswith("sandbox/workspace/kaggle/kagglehub")
    import os
    assert "KAGGLEHUB_CACHE" not in os.environ


def test_kagglehub_fonction_hors_liste_refusee(monkeypatch):
    monkeypatch.setitem(sys.modules, "kagglehub", types.SimpleNamespace(login=lambda: None))
    r = _kb().kagglehub_telecharger("login", {"handle": "x"})
    assert r["ok"] is False and "hors liste" in r["erreur"]


def test_kagglehub_absent_est_dit(monkeypatch):
    monkeypatch.setitem(sys.modules, "kagglehub", None)
    r = _kb().kagglehub_telecharger("model_download", {"handle": "a/b/c/1"})
    assert r["ok"] is False and "kagglehub non installe" in r["erreur"]


def test_hub_ecriture_refusee_par_l_owner_n_appelle_rien(monkeypatch):
    vu = {}

    async def _refus(message, detail=""):
        vu["question"] = message
        return {"etat": "REFUSE", "raison": "l'owner a refuse"}
    monkeypatch.setattr(E, "confirmer_owner", _refus)
    monkeypatch.setattr(K.KaggleBridge, "appel_ecriture", lambda *a, **k: vu.update(appel=True))
    r = _hub({"action": "kaggle_mcp", "outil": "create_notebook_session", "champs": {}})
    assert r["ok"] is False and r["etat"] == "REFUSE" and "appel" not in vu
    assert "create_notebook_session" in vu["question"]


def test_hub_ecriture_acceptee_passe(monkeypatch):
    async def _ok(message, detail=""):
        return {"etat": "ACCEPTE", "contenu": {}}
    monkeypatch.setattr(E, "confirmer_owner", _ok)
    monkeypatch.setattr(K.KaggleBridge, "appel_ecriture",
                        lambda self, outil, champs, confirme=False: {"ok": confirme, "outil": outil})
    r = _hub({"action": "kaggle_mcp", "outil": "create_notebook_session", "champs": {}})
    assert r == {"ok": True, "outil": "create_notebook_session"}


def test_hub_download_est_une_lecture_sans_confirmation(monkeypatch):
    # tools/list mesure 02/12 : download_dataset, download_competition_data_file, download_notebook_output... lisent.
    async def _interdit(message, detail=""):
        raise AssertionError("confirmation demandee pour une lecture")
    monkeypatch.setattr(E, "confirmer_owner", _interdit)
    monkeypatch.setattr(K.KaggleBridge, "appel_lecture", lambda self, outil, champs: {"ok": True, "outil": outil})
    r = _hub({"action": "kaggle_mcp", "outil": "download_dataset", "champs": {}})
    assert r == {"ok": True, "outil": "download_dataset"}


def test_hub_kagglehub_par_prefixe(monkeypatch):
    monkeypatch.setattr(K.KaggleBridge, "kagglehub_telecharger",
                        lambda self, fonction, champs: {"ok": True, "fonction": fonction, "champs": champs})
    r = _hub({"action": "kaggle_mcp", "outil": "kagglehub:dataset_download", "champs": {"handle": "a/b"}})
    assert r == {"ok": True, "fonction": "dataset_download", "champs": {"handle": "a/b"}}
