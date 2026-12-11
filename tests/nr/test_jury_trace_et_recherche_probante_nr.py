"""NR 05/12 (owner « corrige les deux mesures ») sur la fiche colonies v3 promue :
(1) 12 affirmations sur 36 au seul secours lexical, et le journal ne disait pas QUEL jure avait flanche -- chaque jure
    porte desormais son compte de verdicts llm / secours dans le meta du jury (trace de promotion).
(2) 3 lacunes gardees sur des recherches d'identifiants HYPOTHETIQUES (0 occurrence ne prouve que l'absence du nom) --
    une recherche sans occurrence est jugee sur sa PERTINENCE (aurait-elle trouve le mecanisme ?) ; non probante -> UNKNOWN."""
import json
import re

from nokido_agent.app import forge_watch_agent as W

PREUVES = {"E1": "AEvo edits the procedure between segments.", "E2": "SLA keeps state in the harness."}
AFFS = [{"n": 1, "affirmation": "AEvo edite la procedure", "ids": ["E1"]},
        {"n": 2, "affirmation": "SLA garde l'etat dans le harnais", "ids": ["E2"]}]


def _juge(verdict, prefixe=r"[EGR]"):
    def juge(prompt, meta=None):
        out = []
        for bloc in re.split(r"(?m)(?=^AFFIRMATION \d+ :)", prompt):
            m = re.match(r"AFFIRMATION (\d+) :", bloc)
            if m:
                out.append({"n": int(m.group(1)), "verdict": verdict,
                            "preuves": sorted(set(re.findall(r"\[(%s\d+)\]" % prefixe, bloc))), "raison": "faux"})
        return json.dumps(out)
    return juge


def test_chaque_jure_porte_son_compte_de_secours():
    meta = {}
    W.juger_en_jury(AFFS, PREUVES, [_juge("SUPPORTED"), lambda p, meta=None: ""], meta=meta)
    j = meta["juges"]
    assert j[0]["llm"] == 2 and j[0]["secours"] == 0
    assert j[1]["llm"] == 0 and j[1]["secours"] == 2


def test_juger_candidat_delegue_rend_le_detail_du_jury():
    corps = "## 3. EVIDENCE\n- [DECLARED] AEvo edite la procedure (preuve: E1)\n"
    brouillon = "[E1 0123abcd chunk1 p.1 src] AEvo edits the procedure between segments.\n"
    jg = W.juger_candidat_delegue(corps, brouillon, juges=[_juge("SUPPORTED"), lambda p, meta=None: ""])
    assert "jury_detail" in jg and len(jg["jury_detail"]) == 2 and jg["jury_detail"][1]["secours"] >= 1


def _racine_code(tmp_path):
    (tmp_path / "app").mkdir(exist_ok=True)
    (tmp_path / "app" / "m.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return tmp_path


CORPS_CODE = "## 2. NOKIDO_EXISTING\n- [OBSERVED] `app/m.py:f` rend 1.\n## 3. X\n- rien\n"


def test_jury_du_code_trace_verdicts_et_jures(tmp_path):
    """05/12 repromotion colonies : 0/10 au jury du code, verdicts NON traces -> cause illisible."""
    jc = W.verifier_affirmations_code(CORPS_CODE, racine=_racine_code(tmp_path), code_head="abc123",
                                      juges=[_juge("SUPPORTED", r"C"), lambda p, meta=None: ""])
    assert jc["jury_detail"] and len(jc["jury_detail"]) == 2 and jc["jury_detail"][1]["secours"] == 1
    assert jc["verdicts"][0]["voie"]


def test_jury_du_code_au_seul_secours_dit_juge_indisponible(tmp_path):
    """Tous les jures muets : INCOMPLET pour JUGE_INDISPONIBLE, jamais « aucune affirmation soutenue » (UNKNOWN != NO)."""
    jc = W.verifier_affirmations_code(CORPS_CODE, racine=_racine_code(tmp_path), code_head="abc123",
                                      juges=[lambda p, meta=None: "", lambda p, meta=None: ""])
    assert jc["certifiees"] == 0
    assert W._raison_jury_code(jc).startswith("JUGE_INDISPONIBLE")
    jc2 = W.verifier_affirmations_code(CORPS_CODE, racine=_racine_code(tmp_path), code_head="abc123",
                                       juges=[_juge("NOT_SUPPORTED", r"C"), _juge("NOT_SUPPORTED", r"C")])
    assert "aucune affirmation" in W._raison_jury_code(jc2)


def test_exemple_du_prompt_cite_un_identifiant_reel_jamais_E3():
    """05/12 (revue ChatGPT) : l'exemple JSON du prompt portait "E3" en dur ; un juge du code (preuves C<n>) qui le
    recopie est invalide par l'assainisseur (preuve non liee) -> 0/10 sans vrai rejet."""
    affs = [{"n": 1, "affirmation": "f rend 1", "ids": ["C1"]}]
    p = W.prompt_juge(affs, {"C1": "def f():\n    return 1"}, nature="code")
    assert '"E3"' not in p and '"preuves": ["C1"]' in p


def test_juge_qui_cite_C1_certifie_et_identifiant_faux_rejete(tmp_path):
    racine = _racine_code(tmp_path)
    def juge_cite(ident):
        def j(prompt, meta=None):
            return json.dumps([{"n": 1, "verdict": "SUPPORTED", "preuves": [ident], "raison": "ok"}])
        return j
    ok = W.verifier_affirmations_code(CORPS_CODE, racine=racine, code_head="abc123", juge_fn=juge_cite("C1"))
    assert ok["certifiees"] == 1
    ko = W.verifier_affirmations_code(CORPS_CODE, racine=racine, code_head="abc123", juge_fn=juge_cite("E3"))
    assert ko["certifiees"] == 0 and ko["verdicts"][0]["voie"] == "llm"


def test_reponse_de_jure_inexploitable_passe_au_fournisseur_suivant(monkeypatch):
    """05/12 promotion v3b (job_099a5307d59b) : cohere repondait, mais rien de lisible -> 10/10 au secours, jury
    incomplet a l'unanimite ; la chaine (cohere -> mistral_free) ne basculait que sur PANNE d'appel."""
    import asyncio
    from nokido_agent.app import forge_agent_proxy, forge_semantic_firewall
    monkeypatch.setattr(forge_semantic_firewall, "redact_text", lambda t, **k: t)
    vus = []

    async def faux_ask(f, p, **k):
        vus.append(f)
        return {"text": "Voici mon analyse en prose." if f == "f1" else '[{"n": 1, "verdict": "SUPPORTED"}]',
                "model": f}
    monkeypatch.setattr(forge_agent_proxy, "ask", faux_ask)
    meta = {}
    out = W._juge_grand_modele("AFFIRMATION 1 : x", meta=meta, fournisseurs=("f1", "f2"))
    assert vus == ["f1", "f2"] and meta["fournisseur"] == "f2" and '"n": 1' in out
    assert any(e.startswith("f1:inexploitable") for e in meta["essais"])
    asyncio.set_event_loop(asyncio.new_event_loop())


def test_raison_jury_incomplet_nomme_le_jure_au_secours():
    jc = {"affirmations": 2, "verdicts": [{"verdict": "JURY_INCOMPLET", "voie": "llm"}] * 2,
          "jury_detail": [{"modele_servi": "g", "llm": 2, "secours": 0}, {"modele_servi": "c", "llm": 0, "secours": 2}]}
    r = W._raison_jury_code(jc)
    assert r.startswith("JURY_INCOMPLET") and "c" in r and "aucune affirmation" not in r


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text("def direction_evaluer():\n    return 'stagne'\n", encoding="utf-8")
    return tmp_path


def _corps(g):
    return "## 4. GAPS\n- %s\n## 5. X\n- rien\n" % g


def test_recherche_sans_occurrence_non_probante_unknown(tmp_path):
    v = W.verifier_lacunes(_corps("Aucune meta-edition (recherche: meta_edition_inventee dans app/)."),
                           racine=_racine(tmp_path), juge_fn=_juge("NOT_SUPPORTED"), code_head="abc123")
    l1 = v["corps"].splitlines()[1]
    assert l1.startswith("- [UNKNOWN]") and "non probante" in l1


def test_recherche_sans_occurrence_probante_gardee(tmp_path):
    vus = []
    def juge(p, meta=None):
        vus.append(p)
        return _juge("SUPPORTED")(p)
    v = W.verifier_lacunes(_corps("Aucune meta-edition (recherche: proc[ée]dure; procedure dans app/)."),
                           racine=_racine(tmp_path), juge_fn=juge, code_head="abc123")
    assert not v["corps"].splitlines()[1].startswith("- [UNKNOWN]") and "non trouve" in v["corps"]
    assert vus and "identifiants" in vus[0] and "meta_edition" not in vus[0].split("AFFIRMATION")[0]


def test_juge_muet_sur_la_pertinence_ne_garde_pas(tmp_path):
    v = W.verifier_lacunes(_corps("Aucune meta-edition (recherche: procedure dans app/)."),
                           racine=_racine(tmp_path), juge_fn=lambda p, meta=None: "", code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [UNKNOWN]")
