"""NR 04/12 (revue owner n°4, P0 NON clos) : le juge lexical repris de Reliable Deep Research était leur FILET DE
SECOURS, pris chez nous pour juge principal. Contre-exemple de la revue : « keeps the best 4 … discards the others »
contre « discards the best 4 … keeps the others » = 100 % des mots, mêmes nombres, aucune négation -> SUPPORTED à tort.

Architecture exigée (RDR claim_validation : juge structuré -> _sanitize_judgments -> déterministe en secours) :
  1. le JUGE LLM ne voit que les preuves LIÉES à chaque affirmation ;
  2. le code ASSAINIT sa sortie : verdict hors nomenclature -> NOT_SUPPORTED ; SUPPORTED sans preuve liée ->
     NOT_SUPPORTED ; nombre de l'affirmation absent des preuves -> NOT_SUPPORTED (veto objectif) ;
  3. preuve inexistante -> NOT_SUPPORTED déterministe, sans appeler le juge ;
  4. juge muet, en panne ou illisible -> secours lexical SIGNALÉ (`voie: secours`), qui ne CERTIFIE JAMAIS ;
  5. le candidat ne passe qu'avec au moins une affirmation certifiée PAR LE JUGE, et son manifeste dit la voie
     RÉELLE (un repli cloud ne se déclare jamais local), le modèle servi, le juge et son indépendance, la tête du code
     et l'empreinte du dossier anatomique montré au modèle.
La justesse SÉMANTIQUE du vrai modèle sur CAS_ADVERSARIAUX se mesure par RECETTE (modèle réel), jamais par un faux :
ce fichier teste le contrat, pas l'intelligence du juge."""
import json
import re
from pathlib import Path

from nokido_agent.app import forge_watch_agent as W

CAS_ADVERSARIAUX = [
    {"id": "inversion_roles", "attendu": "CONTRADICTED",
     "preuve": "The tournament selection keeps the best 4 programs of each generation and discards the others.",
     "affirmation": "The tournament selection discards the best 4 programs of each generation and keeps the others."},
    {"id": "causalite_inversee", "attendu": "NON_SOUTENU",
     "preuve": "A higher sampling temperature causes more diverse outputs.",
     "affirmation": "More diverse outputs cause a higher sampling temperature."},
    {"id": "comparaison_inversee", "attendu": "CONTRADICTED",
     "preuve": "FAISS search is faster than the numpy fallback on 1 million vectors.",
     "affirmation": "The numpy fallback is faster than FAISS search on 1 million vectors."},
    {"id": "negation", "attendu": "CONTRADICTED",
     "preuve": "The cache is not invalidated when the source document changes.",
     "affirmation": "The cache is invalidated when the source document changes."},
    {"id": "paraphrase_vraie", "attendu": "SUPPORTED",
     "preuve": "The tournament selection keeps the best 4 programs of each generation.",
     "affirmation": "Each round, tournament selection retains the four top-scoring candidates."},
    {"id": "unites", "attendu": "NON_SOUTENU",
     "preuve": "The vector index uses 4 GB of memory.",
     "affirmation": "The vector index uses 4 MB of memory."},
    {"id": "nombre_different", "attendu": "NON_SOUTENU",
     "preuve": "The model was evaluated on 22352 projects.",
     "affirmation": "The model was evaluated on 30000 projects."},
    {"id": "soutien_partiel", "attendu": "PARTIALLY_SUPPORTED",
     "preuve": "The method improves recall by 12 percent on the benchmark.",
     "affirmation": "The method improves recall by 12 percent and halves latency on the benchmark."},
    {"id": "soutien_direct", "attendu": "SUPPORTED",
     "preuve": "Claims are validated against their linked evidence identifiers before the report is written.",
     "affirmation": "Before the report is written, each claim is checked against its linked evidence identifiers."},
]
_PAR_ID = {c["id"]: c for c in CAS_ADVERSARIAUX}


def _aff(c, ids=("E1",), n=1):
    return [{"n": n, "qual": "DECLARED", "affirmation": c["affirmation"], "ids": list(ids)}]


def _j(*items):
    return json.dumps(list(items))


# --- 4. le secours lexical ne certifie jamais -------------------------------------------------------------------
def test_sans_juge_tout_est_secours_et_rien_n_est_certifie():
    for c in CAS_ADVERSARIAUX:  # inversion_roles compris, que le lexical juge SUPPORTED
        v = W.juger_par_preuves(_aff(c), {"E1": c["preuve"]}, juge_fn=None)
        assert v[0]["voie"] == "secours" and v[0]["certifie"] is False, (c["id"], v)


def test_juge_en_panne_muet_ou_illisible_donne_le_secours():
    c = _PAR_ID["inversion_roles"]

    def panne(p, **k):
        raise ConnectionError("ollama muet")
    for fn in (panne, lambda p, **k: "", lambda p, **k: "je pense que oui"):
        v = W.juger_par_preuves(_aff(c), {"E1": c["preuve"]}, juge_fn=fn)
        assert v[0]["voie"] == "secours" and not v[0]["certifie"], v


# --- 2. assainissement -----------------------------------------------------------------------------------------
def test_verdict_hors_nomenclature_refuse():
    c = _PAR_ID["soutien_direct"]
    v = W.assainir_jugements(_aff(c), _j({"n": 1, "verdict": "MOSTLY_TRUE", "preuves": ["E1"], "raison": "r"}),
                             {"E1": c["preuve"]})
    assert v[0]["verdict"] == "NOT_SUPPORTED" and v[0]["voie"] == "llm" and not v[0]["certifie"], v


def test_supported_sans_preuve_liee_refuse():
    c = _PAR_ID["soutien_direct"]
    for ids in ([], ["E7"]):  # aucune, ou une preuve qui n'est PAS liée à l'affirmation
        v = W.assainir_jugements(_aff(c), _j({"n": 1, "verdict": "SUPPORTED", "preuves": ids, "raison": "r"}),
                                 {"E1": c["preuve"], "E7": "autre"})
        assert v[0]["verdict"] == "NOT_SUPPORTED" and not v[0]["certifie"], (ids, v)


def test_veto_du_nombre_absent_des_preuves():
    c = _PAR_ID["nombre_different"]
    v = W.assainir_jugements(_aff(c), _j({"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "r"}),
                             {"E1": c["preuve"]})
    assert v[0]["verdict"] == "NOT_SUPPORTED" and not v[0]["certifie"], v


def test_paraphrase_vraie_certifiee_par_le_juge():
    c = _PAR_ID["paraphrase_vraie"]  # le lexical la rejette ; le juge, lui, peut la certifier
    v = W.assainir_jugements(_aff(c), _j({"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "meme fait"}),
                             {"E1": c["preuve"]})
    assert v[0]["verdict"] == "SUPPORTED" and v[0]["voie"] == "llm" and v[0]["certifie"], v


def test_reflexion_et_balises_avant_le_json_tolerees():
    c = _PAR_ID["soutien_direct"]
    sortie = ("<think>je compare [E1] et l'affirmation</think>\n```json\n"
              + _j({"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"}) + "\n```")
    v = W.assainir_jugements(_aff(c), sortie, {"E1": c["preuve"]})
    assert v[0]["certifie"], v


def test_affirmation_oubliee_par_le_juge_passe_seule_en_secours():
    a, b = _PAR_ID["soutien_direct"], _PAR_ID["negation"]
    affs = _aff(a, ids=("E1",), n=1) + _aff(b, ids=("E2",), n=2)
    v = W.assainir_jugements(affs, _j({"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"}),
                             {"E1": a["preuve"], "E2": b["preuve"]})
    assert v[0]["voie"] == "llm" and v[0]["certifie"] and v[1]["voie"] == "secours" and not v[1]["certifie"], v


# --- 1 et 3. le juge ne voit que les preuves liées ; preuve inexistante = déterministe ------------------------------
def test_le_juge_ne_voit_que_les_preuves_liees_et_les_pieges():
    vus = []
    c = _PAR_ID["soutien_direct"]
    W.juger_par_preuves(_aff(c), {"E1": c["preuve"], "E2": "SENTINELLE_NON_LIEE"},
                        juge_fn=lambda p, **k: vus.append(p) or "[]")
    assert vus and c["preuve"] in vus[0] and "SENTINELLE_NON_LIEE" not in vus[0], vus
    assert "CONTRADICTED" in vus[0] and re.search(r"(?i)invers", vus[0]), "le juge doit etre averti des inversions"


def test_preuve_inexistante_rejetee_sans_appeler_le_juge():
    appels = []
    c = _PAR_ID["soutien_direct"]
    v = W.juger_par_preuves(_aff(c, ids=("E9",)), {"E1": c["preuve"]}, juge_fn=lambda p, **k: appels.append(p) or "[]")
    assert v[0]["verdict"] == "NOT_SUPPORTED" and v[0]["voie"] == "deterministe" and not appels, v


# --- 5. candidat : certification par le juge et manifeste vrai -----------------------------------------------------
JOB = "wj_abcdef0123"
CODE = "import os\n\n\ndef selection_tournoi(pop, k=4):\n    return sorted(pop)[:k]\n"
EVID = "- [OBSERVED] tournament selection keeps the best 4 programs of each generation (preuve: E1)\n"


def _fiche(evidence=EVID):
    parts = []
    for s in W.SECTIONS_PIPELINE_B:
        if s == "EVIDENCE":
            parts.append("## EVIDENCE\n" + evidence)
        elif s == "DECISION":
            parts.append(f"## DECISION\nvaleur: NOUVEAU ({JOB})")
        else:
            parts.append(f"## {s}\n- `app/forge_x.py:4` selection_tournoi ({JOB})")
    return "\n".join(parts) + "\n"


def _br(tmp_path):
    (tmp_path / "app").mkdir(exist_ok=True)
    (tmp_path / "app" / "forge_x.py").write_text(CODE, encoding="utf-8")
    p = tmp_path / "docs" / "veilles" / "brouillons" / f"brouillon_{JOB}_colonies_2026-12-04.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# Brouillon Pipeline B — colonies ({JOB})\n\n> Veille : `{JOB}`\n\n"
                 "## 0. MATIERE (fragments complets, selectionner_matiere)\n\n"
                 "[E1 0123abcd c1 https://ex/a] The tournament selection keeps the best 4 programs of each "
                 "generation and discards the others.\n\n## 1. PATTERNS\n\n| x | y |\n", encoding="utf-8")
    return p


def _candidat(tmp_path, llm, juge):
    return W.candidat_depuis_brouillon(_br(tmp_path), racine=tmp_path, llm_fn=llm, juge_fn=juge,
                                       contexte_fn=lambda t: ["`app/forge_x.py:4` selection_tournoi (Cognition)"])


def _juge_ok(p, **k):
    if k.get("meta") is not None:
        k["meta"].update({"voie": "local", "fournisseur": "ollama_local", "modele_servi": "gemma3:12b"})
    return _j({"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "meme fait"})


def test_juge_indisponible_candidat_incomplet_dit(tmp_path):
    def panne(p, **k):
        raise ConnectionError("ollama muet")
    r = _candidat(tmp_path, lambda p, **k: _fiche(), panne)
    assert r["statut"] == "INCOMPLET" and "JUGE_INDISPONIBLE" in r["raison"], r


def test_manifeste_dit_la_voie_reelle_jamais_local_souverain(tmp_path):
    def llm(p, **k):
        if k.get("meta") is not None:
            k["meta"].update({"voie": "cloud", "fournisseur": "mistral", "modele_demande": "qwen2.5-coder:latest",
                              "modele_servi": "mistral-small-latest"})
        return _fiche()
    r = _candidat(tmp_path, llm, _juge_ok)
    assert r["statut"] == "CANDIDAT", r
    entete = Path(r["candidat"]).read_text(encoding="utf-8").split("---")[1]
    assert "local_souverain" not in entete, entete
    for attendu in ("voie: cloud", "fournisseur: mistral", "modele: mistral-small-latest",
                    "modele_demande: qwen2.5-coder:latest", "juge_modele: gemma3:12b", "juge_voie: local",
                    "juge_independant: oui", "code_head:", "1/1 certifiees"):
        assert attendu in entete, (attendu, entete)
    assert re.search(r"dossier_sha12: [0-9a-f]{12}", entete), entete


def test_redacteur_sans_provenance_dit_illisible(tmp_path):
    r = _candidat(tmp_path, lambda p, **k: _fiche(), _juge_ok)
    entete = Path(r["candidat"]).read_text(encoding="utf-8").split("---")[1]
    assert "modele: ILLISIBLE" in entete and "voie: ILLISIBLE" in entete, entete


# --- la voie LLM elle-même rend sa provenance, locale comme cloud --------------------------------------------------
def test_voie_locale_rend_sa_provenance_et_fixe_sa_fenetre(monkeypatch):
    vus = {}

    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"response": "ok", "model": "qwen2.5-coder:7b", "prompt_eval_count": 1234}).encode()

    def _urlopen(req, timeout=None):
        vus["body"] = json.loads(req.data)
        return _R()
    monkeypatch.setattr("nokido_agent.app.forge_resource_manager.declare_ollama_intent", lambda *a, **k: None)
    monkeypatch.setattr(W.urllib.request, "urlopen", _urlopen)
    meta = {}
    assert W._llm_digest_souverain("x" * 30000, meta=meta, num_predict=400) == "ok"
    assert meta["voie"] == "local" and meta["modele_servi"] == "qwen2.5-coder:7b" and meta["prompt_tokens"] == 1234
    assert vus["body"]["options"]["num_ctx"] >= 10000, vus["body"]["options"]  # jamais le defaut serveur, muet


def test_repli_cloud_se_declare_cloud(monkeypatch):
    from nokido_agent.app import forge_agent_proxy as P
    from nokido_agent.app import forge_veille_digest as D

    def _refuse(req, timeout=None):
        raise ConnectionError("local muet")

    async def _ask(f, p, **k):
        return {"text": "fiche", "model": "mistral-small-latest"}
    monkeypatch.setattr("nokido_agent.app.forge_resource_manager.declare_ollama_intent", lambda *a, **k: None)
    monkeypatch.setattr(W.urllib.request, "urlopen", _refuse)
    monkeypatch.setattr("nokido_agent.app.forge_semantic_firewall.redact_text", lambda t, **k: (t, {}))
    monkeypatch.setattr(D, "sante_endpoints", lambda: {})
    monkeypatch.setattr(D, "relayer_fournisseur", lambda *a, **k: ("mistral", None, None, None))
    monkeypatch.setattr(P, "ask", _ask)
    meta = {}
    assert W._llm_digest_souverain("x", use_cloud_fallback=True, meta=meta) == "fiche"
    assert meta["voie"] == "cloud" and meta["fournisseur"] == "mistral", meta
    assert meta["modele_servi"] == "mistral-small-latest", meta


def test_l_escalade_transmet_la_provenance(monkeypatch, tmp_path):
    # 05/12 (lot C) : la couverture ajoute ses appels APRES le redacteur ; le 1er appel est celui du redacteur.
    # 05/12 soir (owner « corriger la voie puis lancer » le rattrapage des 191) : la redaction passe par un GRAND
    # modele (_GRANDS_REDACTION, doctrine 05/12), jamais par le souverain local d'abord.
    appels = []

    def _faux(prompt, **k):
        appels.append(k)
        return _fiche() if len(appels) == 1 else ""
    monkeypatch.setattr(W, "_llm_grand_modele", _faux)
    monkeypatch.setattr(W, "_llm_digest_souverain",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("redaction locale d'abord")))
    monkeypatch.setattr(W, "_juge_llm_defaut", _juge_ok)
    # 05/12 (job_2518a26ec767, CancelledError oauth_mutex) : jury injecte, test hermetique.
    monkeypatch.setattr(W, "jury_par_defaut", lambda: [_juge_ok])
    monkeypatch.setattr(W, "jury_couverture_par_defaut", lambda: [])
    monkeypatch.setattr(W, "_contexte_du_vivant", lambda t: ["`app/forge_x.py:4` selection_tournoi (Cognition)"])
    W._escalade_llm_defaut(_br(tmp_path), racine=tmp_path)
    vus = appels[0]
    # 06/12 ~21 h 15 (decision owner « Palier L par defaut ») : Claude puis AGY au palier L, gratuits en repli
    assert tuple(vus.get("fournisseurs") or ()) == tuple(W._REDACTION_DEFAUT) and vus.get("taille") == "L", appels
    assert isinstance(vus.get("meta"), dict), appels


# --- 4 (provenance) : le tag de preuve garde l'identifiant du fragment --------------------------------------------
def test_tag_de_preuve_garde_le_chunk_id():
    s = W._section_matiere([("c_abc123", "https://ex/a", "The tournament selection keeps the best programs.")],
                           budget=5000)
    assert "[E1 " in s and " c_abc123 " in s, s
    assert W.preuves_de_matiere(s) == {"E1": "The tournament selection keeps the best programs."}


def test_prose_apres_le_json_toleree():
    """Un juge peut commenter APRES son tableau (« voir [E1] ») : la derniere « ] » du texte n'est pas la fin du
    JSON. La premiere valeur JSON complete est lue, le reste ignore."""
    sortie = '```json\n[{"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"}]\n```\nNote : voir [E1].'
    assert W._extraire_json_liste(sortie) == [{"n": 1, "verdict": "SUPPORTED", "preuves": ["E1"], "raison": "ok"}]


def _reponse_ollama(monkeypatch, corps: dict, vus: dict):
    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(corps).encode()

    def _urlopen(req, timeout=None):
        vus["body"] = json.loads(req.data)
        return _R()
    monkeypatch.setattr("nokido_agent.app.forge_resource_manager.declare_ollama_intent", lambda *a, **k: None)
    monkeypatch.setattr(W.urllib.request, "urlopen", _urlopen)


def test_sortie_coupee_par_num_predict_dite_par_la_voie(monkeypatch):
    """Mesure 04/12 (job_b615ffc39851) : gemma4 juge rendait 413 car. coupes en plein JSON, sa reflexion cachee
    consommant num_predict ; la voie le taisait. Elle DIT la coupure : tronque, jetons produits, reflexion."""
    _reponse_ollama(monkeypatch, {"response": '```json\n[{"n": 1, "verd', "model": "gemma4:e4b",
                                  "prompt_eval_count": 694, "eval_count": 1500, "done_reason": "length",
                                  "thinking": "x" * 4000}, {})
    meta = {}
    W._llm_digest_souverain("p", meta=meta, num_predict=1500)
    assert meta["tronque"] is True and meta["eval_count"] == 1500 and meta["reflexion_car"] == 4000, meta


def test_penser_transmis_au_modele_seulement_si_demande(monkeypatch):
    """La reflexion se regle par appel (Ollama « think ») : absente de la requete si l'appelant ne la demande pas."""
    vus = {}
    _reponse_ollama(monkeypatch, {"response": "ok", "model": "m", "done_reason": "stop"}, vus)
    W._llm_digest_souverain("p", meta={}, penser=False)
    assert vus["body"]["think"] is False, vus["body"]
    W._llm_digest_souverain("p", meta={})
    assert "think" not in vus["body"], vus["body"]


def test_manifeste_dit_la_sortie_coupee_du_redacteur(tmp_path):
    def llm(p, **k):
        if k.get("meta") is not None:
            k["meta"].update({"voie": "local", "modele_servi": "qwen2.5-coder:7b", "tronque": True})
        return _fiche()
    r = _candidat(tmp_path, llm, _juge_ok)
    entete = Path(r["candidat"]).read_text(encoding="utf-8").split("---")[1]
    assert "sortie_tronquee: True" in entete, entete
