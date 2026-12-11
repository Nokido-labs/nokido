"""NR 01/12 : la voie 1 (candidat_depuis_brouillon) tronquait la fiche Pipeline B.

Mesure job_5bc56b39187e : num_predict=400 -> done_reason=length, 4-5 sections sur 7 (INCOMPLET a tort) ;
num_predict=1500 -> done_reason=stop, 605 tokens, 7/7. Le budget de generation d'une fiche doit couvrir
les 7 sections ; la trame (_step_digest) garde son budget court."""
import io
import json
import re

from nokido_agent.app import forge_watch_agent as fwa


def test_llm_souverain_transmet_num_predict(monkeypatch):
    vus = {}

    class _Rep(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def faux_urlopen(req, timeout=None):
        vus["body"] = json.loads(req.data.decode("utf-8"))
        return _Rep(json.dumps({"response": "ok"}).encode("utf-8"))

    monkeypatch.setattr(fwa.urllib.request, "urlopen", faux_urlopen)
    fwa._llm_digest_souverain("p", timeout=5, num_predict=1500)
    assert vus["body"]["options"]["num_predict"] == 1500
    fwa._llm_digest_souverain("p", timeout=5)
    assert vus["body"]["options"]["num_predict"] == 400  # trame : budget court inchange


def test_candidat_demande_un_budget_fiche_complet(tmp_path, monkeypatch):
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_x.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — sujet\nwj_abcdef1234\ncontenu\n", encoding="utf-8")
    vus = {}

    def faux_llm(prompt, **kw):
        vus.update(kw)
        return ""

    monkeypatch.setattr(fwa, "_llm_digest_souverain", faux_llm)
    r = fwa.candidat_depuis_brouillon(br, racine=tmp_path)
    assert r["statut"] == "INCOMPLET"
    assert vus.get("num_predict", 0) >= fwa._NUM_PREDICT_FICHE >= 1200


def test_prompt_candidat_impose_la_concision(tmp_path, monkeypatch):
    """01/12 (job_8c692030b58d) : done=length a 1500 tokens, PATTERNS = 3121 car. (table des extraits recopiee) ->
    NR et DECISION jamais ecrites. Le prompt interdit de recopier et borne chaque section ; budget >= 2000."""
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_c.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — sujet\nwj_abcdef1234\n## 1. PATTERNS\n| x | y |\n", encoding="utf-8")
    vus = {}

    def faux_llm(prompt, **kw):
        vus.update(kw, prompt=prompt)
        return ""

    monkeypatch.setattr(fwa, "_llm_digest_souverain", faux_llm)
    fwa.candidat_depuis_brouillon(br, racine=tmp_path)
    consignes = vus["prompt"].split("BROUILLON (", 1)[0].lower()
    assert "ne recopie pas" in consignes and "6 puces" in consignes
    assert vus["num_predict"] >= 2000


def test_prompt_candidat_donne_un_exemple_exact(tmp_path, monkeypatch):
    """01/12 (forme passee, controles refuses) : le modele ecrivait « - `UNKNOWN` (source: wj_...) » sans affirmation
    et oubliait `valeur:`. Le prompt donne une ligne EVIDENCE exemplaire et la ligne `valeur:` attendue."""
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_e.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — sujet\nwj_abcdef1234\n## 1. PATTERNS\n| x | y |\n", encoding="utf-8")
    vus = {}
    monkeypatch.setattr(fwa, "_llm_digest_souverain", lambda p, **kw: vus.update(prompt=p) or "")
    fwa.candidat_depuis_brouillon(br, racine=tmp_path)
    consignes = vus["prompt"].split("BROUILLON (", 1)[0]
    # 06/12 (NR test_consigne_analyse_coherente_nr) : l'exemple `[OBSERVED] ... (source: wj_...)` (trou Letta, refuse
    # par le jury) est remplace par une ligne DECLARED citant sa preuve E<n> ; ce NR n'avait pas suivi.
    assert re.search(r"- \[DECLARED\] \S.+\(preuve: E1\)", consignes)
    assert "valeur: NOUVEAU" in consignes


def test_prompt_candidat_sans_gabarits_a_verifier(tmp_path, monkeypatch):
    """01/12 (Ollama enfin epargne) : le modele recopiait les gabarits du brouillon (« À VÉRIFIER », « BROUILLON —
    NON VALIDÉ ») -> INCOMPLET « marqueur de brouillon non etabli ». Le prompt ne porte que la MATIERE (PATTERNS)."""
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_z.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — sujet\n\n> **BROUILLON — NON VALIDÉ** · wj_abcdef1234\n\n"
                  "## 1. PATTERNS\n\n| Extrait PROSE_UTILE sur le sujet | `https://ex` |\n\n"
                  "## 2. NOKIDO_EXISTING\n\n- **À VÉRIFIER** : rien\n\n## 7. DECISION\n\n- EN ATTENTE\n", encoding="utf-8")
    vus = {}

    def faux_llm(prompt, **kw):
        vus["prompt"] = prompt
        return ""

    monkeypatch.setattr(fwa, "_llm_digest_souverain", faux_llm)
    fwa.candidat_depuis_brouillon(br, racine=tmp_path)
    corps = vus["prompt"].split("BROUILLON (", 1)[1]
    assert "PROSE_UTILE" in corps
    assert "À VÉRIFIER" not in corps and "NON VALIDÉ" not in corps and "EN ATTENTE" not in corps


def test_prompt_candidat_impose_les_titres_que_le_validateur_lit(tmp_path, monkeypatch):
    """job_f4cb97f55bbd : 151 s de generation, 6 sections « manquantes » -- le prompt nommait les sections sans
    imposer le titre markdown que valider_contenu_fiche_pipeline_b reconnait (^#{1,3} SECTION)."""
    br = tmp_path / "docs" / "veilles" / "brouillons" / "brouillon_y.md"
    br.parent.mkdir(parents=True)
    br.write_text("# Brouillon Pipeline B — sujet\nwj_abcdef1234\ncontenu\n", encoding="utf-8")
    vus = {}

    def faux_llm(prompt, **kw):
        vus["prompt"] = prompt
        return ""

    monkeypatch.setattr(fwa, "_llm_digest_souverain", faux_llm)
    fwa.candidat_depuis_brouillon(br, racine=tmp_path)
    for sec in fwa.SECTIONS_PIPELINE_B:
        assert f"## {sec}" in vus["prompt"], sec
