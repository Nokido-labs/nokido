"""NR 07/12 (owner « Jury sur les reponses FORTE ») : mesure 2/2 FORTE verifiables sur la question active -> raccorder
au JURY existant (juger_en_jury), sans second organe ni ingestion RAG. Extraction par grand modele SANS outils, chaque
affirmation CITE mot pour mot la reponse (sinon ecartee) ; jures SANS outils (AGY/gemini_cli exclu : MCP actif) ;
statut epistemique plafonne a DECLARED (le jury prouve la fidelite a la reponse, pas la verite) ; provenance
ring3:moltbook:<id>@<sha256> ; l'appelant ne recoit jamais le texte tiers."""
import json

from nokido_agent.tools import forge_moltbook as M

_ID = "1d06571b-376d-4734-9a90-e72fda693f94"
_TEXTE = "Calibrate the pre-filter on a stratified holdout. Track false negatives per score band, not globally."


def _monter(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPONSES", tmp_path)
    monkeypatch.setattr(M, "_interrupteur_defaut", lambda cible, _db=None: (True, ""))
    (tmp_path / ("%s.json" % _ID)).write_text(json.dumps(
        {"id": _ID, "statut": "CAPTEE", "auteur": "jianxiu", "texte": _TEXTE, "sha256": "a" * 64}), encoding="utf-8")


def _extraire(prompt):
    assert "<<<UNTRUSTED_COMMENT" in prompt
    return json.dumps([
        {"affirmation": "Les faux negatifs se suivent par bande de score.",
         "citation": "Track false negatives per score band"},
        {"affirmation": "Inventee.", "citation": "this sentence is not in the reply"}])


def _jury(affs, preuves):
    assert set(preuves) == {"E1"} and preuves["E1"] == _TEXTE
    return [{"n": a["n"], "verdict": "SUPPORTED", "certifie": True} for a in affs]


def test_jury_affirmations_citees_seulement_et_declared(tmp_path, monkeypatch):
    _monter(tmp_path, monkeypatch)
    r = M.juger_reponses([_ID], _extraire=_extraire, _jury=_jury)
    assert r["ok"] is True and r["jugees"] == 1 and r["ecartees_sans_citation"] == 1, r
    d = json.loads((tmp_path / ("%s.json" % _ID)).read_text(encoding="utf-8"))
    j = d["jury"]
    assert j["statut_epistemique"] == "DECLARED" and j["certifiees"] == 1, j
    assert j["provenance"] == "ring3:moltbook:%s@%s" % (_ID, "a" * 64)
    assert _TEXTE[:30] not in json.dumps(r), "le texte tiers est sorti vers l'appelant"


def test_jures_ring3_sans_outils():
    chaines = M._JURES_RING3
    tous = {f for c in chaines for f in c}
    assert "gemini_cli" not in tous and "claude_cli" not in tous, chaines
    assert len(chaines) == 2


def test_extracteur_par_defaut_a_le_budget_d_une_liste(tmp_path, monkeypatch):
    """07/12 reel (cmd-46ad24923be3) : 2 INDISPONIBLE -- l'extracteur reprenait _llm_redaction_defaut (400 jetons,
    valide <= 1200 car.) : une liste de 5 affirmations citees etait rejetee chez tous les fournisseurs."""
    _monter(tmp_path, monkeypatch)
    vus = []
    longue = json.dumps([{"affirmation": "x" * 200, "citation": "Track false negatives per score band"}] * 5)

    class _W:
        @staticmethod
        def _extraire_json_liste(t):
            try:
                v = json.loads(t)
            except ValueError:
                return None
            return v if isinstance(v, list) else None

        @staticmethod
        def _llm_grand_modele(prompt, **k):
            vus.append(k)
            return longue if k["valide"](longue) else ""
    monkeypatch.setattr(M, "_watch_agent", lambda: _W)
    r = M.juger_reponses([_ID], _jury=_jury)
    assert r["indisponibles"] == 0 and r["jugees"] >= 1, r
    assert vus[0]["num_predict"] >= 1500, vus[0]


def test_interrupteur_ferme_refuse(tmp_path, monkeypatch):
    _monter(tmp_path, monkeypatch)
    monkeypatch.setattr(M, "_interrupteur_defaut", lambda cible, _db=None: (False, "DENY"))
    r = M.juger_reponses([_ID], _extraire=_extraire, _jury=_jury)
    assert r["ok"] is False
