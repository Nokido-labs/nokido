"""NR amendement owner 02/12 de l'essai RSI prospectif : blocs permutes de 4 a partir du rang 2, probabilite
conditionnelle ecrite, verdict avec bras effectif, TTL « expire sans verdict », fin repoussee au 23/12."""
import datetime as dt
import json

try:
    from nokido_agent.tools import forge_rsi_adaptateur_routage as ar
except ImportError:  # pragma: no cover
    from tools import forge_rsi_adaptateur_routage as ar

T0 = dt.datetime(2026, 12, 3, 10, 0, 0)


def _tirer(j, maintenant=T0, alea=None):
    return ar.tirer_affectation_prospective("consigne moderee", {}, journal=j, maintenant=maintenant, alea=alea,
                                            suspendu=lambda b: False, classe_de=lambda d: "moderee")


def _journal_avec_rang1(tmp_path):
    j = tmp_path / "j.jsonl"
    j.write_text(json.dumps({"essai": ar.ESSAI_PROSPECTIF["id"], "task_id": "essai_rang1", "executant": "OPENCODE_GPTOSS",
                             "rang_essai": 1, "timestamp": "2026-12-02T16:00:00"}) + "\n", encoding="utf-8")
    return j


def test_amendement_pre_enregistre():
    e = ar.ESSAI_PROSPECTIF
    assert e["fin"].startswith("2026-12-23")
    assert e["amendement"]["a_partir_du_rang"] == 1 and e["amendement"]["taille_bloc"] == 4
    assert e["ttl_verdict_h"] == 72


def test_amendement_porte_un_nouvel_id_et_v1_reste_fige():
    """02/12 : amender un essai en cours sans changer d'id invalide l'essai (regle du module) -- V2, V1 intact."""
    v1, v2 = ar.ESSAI_PROSPECTIF_V1, ar.ESSAI_PROSPECTIF
    assert v1["id"] == "rsi_routage_moderee_20261202" and v2["id"] != v1["id"] and v2["precede"] == v1["id"]
    assert v1["fin"].startswith("2026-12-09") and "amendement" not in v1 and "ttl_verdict_h" not in v1


def test_rang_v1_ne_compte_pas_dans_v2(tmp_path):
    j = tmp_path / "j.jsonl"
    j.write_text(json.dumps({"essai": ar.ESSAI_PROSPECTIF_V1["id"], "task_id": "essai_v1", "rang_essai": 1}) + "\n",
                 encoding="utf-8")
    assert _tirer(j)[1]["rang_essai"] == 1


def test_bloc_de_4_equilibre_et_ordre_ecrit_avant_usage(tmp_path):
    j = tmp_path / "j.jsonl"
    tires = [_tirer(j)[0] for _ in range(4)]
    assert sorted(tires) == ["OPENCODE_GLM", "OPENCODE_GLM", "OPENCODE_GPTOSS", "OPENCODE_GPTOSS"]
    lignes = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines()]
    blocs = [l for l in lignes if "essai_bloc" in l]
    assert len(blocs) == 1 and blocs[0]["ordre"] == tires
    assert lignes.index(blocs[0]) < next(i for i, l in enumerate(lignes) if l.get("rang_essai") == 1)


def test_probabilite_conditionnelle_ecrite(tmp_path):
    j = tmp_path / "j.jsonl"
    affs = [_tirer(j)[1] for _ in range(4)]
    assert affs[0]["prob"] == 0.5
    assert affs[3]["prob"] == 1.0  # dernier creneau du bloc : force
    assert all(a["bloc"] == 0 for a in affs) and [a["pos_bloc"] for a in affs] == [0, 1, 2, 3]


def test_bloc_suivant_tire_a_neuf(tmp_path):
    j = tmp_path / "j.jsonl"
    for _ in range(5):
        _tirer(j)
    blocs = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines() if "essai_bloc" in l]
    assert [b["bloc"] for b in blocs] == [0, 1]


def test_fin_repoussee_accepte_le_15_decembre(tmp_path):
    agent, aff, err = _tirer(_journal_avec_rang1(tmp_path), maintenant=dt.datetime(2026, 12, 15, 9, 0, 0))
    assert err is None and agent in ar.ESSAI_PROSPECTIF["bras"]


def test_verdict_porte_bras_assigne_et_effectif(tmp_path):
    j = _journal_avec_rang1(tmp_path)
    ok, err = ar.consigner_verdict("essai_rang1", False, "OPENCODE_GLM", "repli fournisseur", journal=j, maintenant=T0)
    assert ok and err is None
    v = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines() if "essai_verdict" in l][0]
    assert v["executant_assigne"] == "OPENCODE_GPTOSS" and v["executant_reel"] == "OPENCODE_GLM"
    assert v["critere_atteint"] is False


def test_verdict_refuse_tache_inconnue_et_doublon(tmp_path):
    j = _journal_avec_rang1(tmp_path)
    assert ar.consigner_verdict("essai_absent", True, "OPENCODE_GLM", "", journal=j)[0] is False
    assert ar.consigner_verdict("essai_rang1", True, "OPENCODE_GPTOSS", "", journal=j)[0] is True
    assert ar.consigner_verdict("essai_rang1", False, "OPENCODE_GPTOSS", "", journal=j)[0] is False


def test_etat_essai_ttl_et_itt(tmp_path):
    j = _journal_avec_rang1(tmp_path)
    _tirer(j, maintenant=dt.datetime(2026, 12, 6, 10, 0, 0))
    etat = ar.etat_essai(journal=j, maintenant=dt.datetime(2026, 12, 6, 12, 0, 0))
    statuts = {a["task_id"]: a["statut"] for a in etat["affectations"]}
    assert statuts["essai_rang1"] == "EXPIRE_SANS_VERDICT"  # > 72 h sans verdict
    assert list(statuts.values()).count("EN_COURS") == 1
    assert sum(etat["itt"][b]["affectees"] for b in ar.ESSAI_PROSPECTIF["bras"]) == 2


def test_classe_lue_sur_la_consigne_pointee_pas_sur_le_pointeur():
    """02/12 : la tache Kaggle (pointeur de 113 car.) etait classee « legere » et sortait de l'essai."""
    vus = []

    def _resoudre(d):
        vus.append(d)
        return d + "\n\nTEXTE RESOLU"
    ptr = "consigne:x_20261202.md@abcdef012345 -- pont"
    ar._classe_sans_agent(ptr, resoudre=_resoudre)
    assert vus == [ptr]


def test_pointeur_irresolu_rend_illisible():
    def _casse(d):
        raise OSError("consigne introuvable")
    assert ar._classe_sans_agent("consigne:x.md@abcdef012345", resoudre=_casse) is None


def test_resolveur_par_defaut_lit_le_md_et_verifie_l_empreinte(tmp_path, monkeypatch):
    import hashlib
    (tmp_path / "consignes").mkdir()
    texte = "# consigne\nAjouter une fonction et son NR.\n"
    (tmp_path / "consignes" / "c_20261202.md").write_text(texte, encoding="utf-8")
    sha = hashlib.sha256(texte.encode("utf-8")).hexdigest()[:12]
    monkeypatch.setattr(ar, "JOURNAL_ESSAI", tmp_path / "rsi" / "j.jsonl")
    assert ar._classe_sans_agent("consigne:c_20261202.md@%s -- x" % sha) is not None
    assert ar._classe_sans_agent("consigne:c_20261202.md@000000000000 -- x") is None
    assert ar._classe_sans_agent("consigne:absente.md@%s -- x" % sha) is None


def test_sans_pointeur_le_resolveur_n_est_pas_appele():
    def _interdit(d):
        raise AssertionError("appele a tort")
    ar._classe_sans_agent("tache ordinaire", resoudre=_interdit)


def test_take_home_exclu_meme_moderee(tmp_path):
    agent, aff, err = ar.tirer_affectation_prospective(
        "Banc perf_takehome : reordonner le noyau", {}, journal=tmp_path / "j.jsonl", maintenant=T0,
        suspendu=lambda b: False, classe_de=lambda d: "moderee")
    assert agent is None and aff is None and "TAKE-HOME" in err
    assert not (tmp_path / "j.jsonl").exists()  # refus = rien d'ecrit


def test_verdict_ancien_format_compte(tmp_path):
    """La ligne ecrite a la main le 02/12 (cle `executant`, sans `executant_assigne`) reste lue."""
    j = _journal_avec_rang1(tmp_path)
    with j.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"essai_verdict": ar.ESSAI_PROSPECTIF["id"], "task_id": "essai_rang1",
                            "executant": "OPENCODE_GPTOSS", "critere_atteint": False}) + "\n")
    etat = ar.etat_essai(journal=j, maintenant=T0)
    assert etat["affectations"][0]["statut"] == "ECHEC"
    assert etat["itt"]["OPENCODE_GPTOSS"]["echecs"] == 1
