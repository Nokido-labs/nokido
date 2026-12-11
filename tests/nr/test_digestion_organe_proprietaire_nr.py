"""NR doctrine digestion option 3 (owner 30/11, decision_digestion_veille_organe_proprietaire) :
l'organe de veille possede le cycle brouillon -> candidat -> fiche ; les delegues ne preparent que des CANDIDATS
bornes par un brouillon identifie (id + SHA) ; l'organe confronte, qualifie, mesure et decide ; la garde reste
obligatoire et s'etend de facon explicite et bornee. Jamais `completed` sur un simple retour LLM."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from nokido_agent.app import forge_watch_agent as fwa

ORGANE = fwa.SURFACE_ORGANE_VEILLE


def _brouillon(racine: Path, nom: str = "brouillon_egraph_2026-11-30.md") -> Path:
    p = racine / "docs" / "veilles" / "brouillons" / nom
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# brouillon e-graph\nextraits de veille wj_abc123\n", encoding="utf-8")
    return p


def _corps_fiche(job_id: str = "wj_abc123", cite: str = "app/module_vivant.py:2", valeur: str = "NOUVEAU",
                 qualif: str = "OBSERVED", source: bool = True, decision_extra: str = "") -> str:
    src = f" (source: {job_id} | {cite})" if source else ""
    return "\n".join([
        f"# Fiche e-graph — veille {job_id}",
        "## PATTERNS", "- saturation d'egalite bornee",
        "## NOKIDO_EXISTING", f"- {cite} porte deja un extracteur",
        "## EVIDENCE", f"- [{qualif}] l'extraction au cout machine reduit le DAG{src}",
        "## GAPS", "- aucune regle multi-etages",
        "## MINIMAL_EXPERIMENT", "- saturer 3 regles sur un noeud",
        "## NR", "- tests/nr/test_x.py",
        "## DECISION", f"- valeur: {valeur}", decision_extra,
    ])


def _candidat(racine: Path, brouillon: Path, *, sha: str | None = None, corps: str | None = None,
              fiche: str = "fiche_egraph_candidat_2026-12-01.md", nom: str = "cand_egraph.md") -> Path:
    rel = brouillon.relative_to(racine).as_posix()
    entete = "\n".join([
        "---",
        f"brouillon: {rel}",
        f"brouillon_sha12: {sha or fwa.empreinte_brouillon(brouillon)}",
        "modele: gemini-test",
        "provenance: ANTIGRAVITY_GCP job_test",
        f"fiche: {fiche}",
        "job_id: wj_abc123",
        "---",
    ])
    p = racine / "docs" / "veilles" / fwa.ZONE_CANDIDATS / nom
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(entete + "\n" + (corps if corps is not None else _corps_fiche()), encoding="utf-8")
    return p


@pytest.fixture
def racine(tmp_path: Path) -> Path:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "module_vivant.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
    return tmp_path


@pytest.fixture(autouse=True)
def _jury_factice(monkeypatch):
    """05/12 soir (job_2ba2d0d6db0f : 11 rouges, avec ou sans lots) : ces NR promeuvent sans jure -> jury PAR DEFAUT,
    reel (claude_cli, gemini...) -> dans le bac hors ligne, tout au secours lexical -> INCOMPLET. Ils testent la
    DOCTRINE de l'organe, pas les jures : jure factice deterministe qui soutient chaque affirmation par les preuves
    citees dans son prompt ; aucun appel reseau."""
    import json as _json
    import re as _re

    def _juge(prompt, **_k):
        ids = sorted(set(_re.findall(r"\b[CE]\d+\b", str(prompt))))
        return _json.dumps([{"n": n, "verdict": "SUPPORTED", "raison": "lu", "preuves": ids} for n in range(1, 60)])
    monkeypatch.setattr(fwa, "jury_par_defaut", lambda: [_juge])
    monkeypatch.setattr(fwa, "_llm_grand_modele", lambda *a, **k: "")
    # 06/12 (NR test_promotion_sans_matiere_nr) : ces brouillons n'ont pas de matiere numerotee -> SANS_MATIERE, refuse
    # desormais a la promotion. Ces NR testent la DOCTRINE des controles, pas le jury des preuves (ses NR propres) :
    # le jury de l'organe est simule (JUGE, corps inchange).
    monkeypatch.setattr(fwa, "juger_candidat_delegue",
                        lambda corps, txt, **k: {"statut": "JUGE", "corps": corps, "certifiees": 1, "jury_detail": [],
                                                 "bilan": "jury simule (NR doctrine)"})


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, n_stored INT, n_ingested INT, status TEXT, step TEXT,"
              " error TEXT, updated_at TEXT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_abc123', 3, 3, 'ingere_non_digere', 'digest', NULL, NULL)")
    return c


def _statut(conn) -> str:
    return conn.execute("SELECT status FROM watch_jobs WHERE id='wj_abc123'").fetchone()[0]


def _promouvoir(cand, racine, conn, surface=ORGANE):
    return fwa.promouvoir_candidat(cand, surface=surface, racine=racine, docs_dir=racine / "docs" / "veilles",
                                   conn=conn)


def test_nr1_organe_promeut_seul_une_fiche_conforme(racine, conn):
    r = _promouvoir(_candidat(racine, _brouillon(racine)), racine, conn)
    assert r["statut"] == "PROMUE", r
    fiche = racine / "docs" / "veilles" / "fiche_egraph_candidat_2026-12-01.md"
    assert fiche.is_file()
    assert "brouillon_sha12" not in fiche.read_text(encoding="utf-8"), "l'en-tete candidat ne fuit pas dans la fiche"


def test_nr1b_surface_non_organe_refusee(racine, conn):
    r = _promouvoir(_candidat(racine, _brouillon(racine)), racine, conn, surface="ANTIGRAVITY_GCP")
    assert r["statut"] == "REFUSE_SURFACE"
    assert not (racine / "docs" / "veilles" / "fiche_egraph_candidat_2026-12-01.md").exists()


@pytest.mark.parametrize("corps, motif", [
    (_corps_fiche(cite="app/module_vivant.py:99"), "ligne"),          # (1) confrontation au vivant
    (_corps_fiche(cite="app/absent.py:1"), "absent"),                 # (1) fichier cite inexistant
    (_corps_fiche(source=False), "source"),                           # (2) provenance
    (_corps_fiche(qualif="CERTAIN"), "qualification"),                # (3) qualification
    (_corps_fiche(valeur="GENIAL"), "valeur"),                        # (4) valeur operationnelle
])
def test_nr2_fiche_incomplete_reste_non_validee(racine, conn, corps, motif):
    r = _promouvoir(_candidat(racine, _brouillon(racine), corps=corps), racine, conn)
    assert r["statut"] == "INCOMPLET", r
    assert motif in r["raison"].lower()
    assert not (racine / "docs" / "veilles" / "fiche_egraph_candidat_2026-12-01.md").exists()


def test_nr3_delegue_prepare_mais_ne_publie_pas():
    ok, _ = fwa.verifier_gate_digestion("governed_edit", {"path": "docs/veilles/fiche_x_2026-12-01.md",
                                                          "content": _corps_fiche()}, agent="ANTIGRAVITY_GCP")
    assert ok is False, "une surface deleguee ne publie jamais une fiche"


def test_nr3b_delegue_ecrit_en_zone_candidats_sur_brouillon_identifie(racine):
    br = _brouillon(racine)
    cand = _candidat(racine, br)
    ok, motif = fwa.verifier_gate_digestion(
        "governed_edit", {"path": f"docs/veilles/{fwa.ZONE_CANDIDATS}/cand.md",
                          "content": cand.read_text(encoding="utf-8")},
        agent="ANTIGRAVITY_GCP", docs_dir=racine / "docs" / "veilles")
    assert ok is True, motif
    ok2, _ = fwa.verifier_gate_digestion(
        "governed_edit", {"path": f"docs/veilles/{fwa.ZONE_CANDIDATS}/cand.md", "content": _corps_fiche()},
        agent="ANTIGRAVITY_GCP", docs_dir=racine / "docs" / "veilles")
    assert ok2 is False, "candidat sans brouillon identifie refuse"


def test_nr3c_delegation_explicite_par_brouillon_identifie(racine):
    br = _brouillon(racine)
    marq = f"brouillon:{br.relative_to(racine).as_posix()}@{fwa.empreinte_brouillon(br)}"
    ok, motif = fwa.verifier_gate_digestion(
        "task", {"action": "assign", "description": f"digestion de veille du {marq} vers la zone candidats"},
        agent="CLAUDE", docs_dir=racine / "docs" / "veilles")
    assert ok is True, motif
    ok2, _ = fwa.verifier_gate_digestion(
        "task", {"action": "assign", "description": "digère cette veille et fais la synthèse de veille"},
        agent="CLAUDE", docs_dir=racine / "docs" / "veilles")
    assert ok2 is False, "« digère cette veille » generique refuse"


def test_nr4_sha_falsifie_ou_brouillon_substitue_refuse(racine, conn):
    br = _brouillon(racine)
    r = _promouvoir(_candidat(racine, br, sha="000000000000"), racine, conn)
    assert r["statut"] == "REFUSE_SHA"
    cand = _candidat(racine, br, nom="cand2.md")
    br.write_text("# brouillon SUBSTITUE\n", encoding="utf-8")
    r2 = _promouvoir(cand, racine, conn)
    assert r2["statut"] == "REFUSE_SHA"


def test_nr5_erreur_de_validation_ne_clot_jamais_la_veille(racine, conn):
    avant = _statut(conn)
    _promouvoir(_candidat(racine, _brouillon(racine), corps=_corps_fiche(valeur="GENIAL")), racine, conn)
    _promouvoir(_candidat(racine, _brouillon(racine), sha="000000000000", nom="c3.md"), racine, conn)
    assert _statut(conn) == avant


def test_nr6_promotion_idempotente(racine, conn):
    cand = _candidat(racine, _brouillon(racine))
    assert _promouvoir(cand, racine, conn)["statut"] == "PROMUE"
    r = _promouvoir(cand, racine, conn)
    assert r["statut"] == "DEJA_PROMUE"
    journal = (racine / "docs" / "veilles" / fwa.JOURNAL_PROMOTIONS).read_text(encoding="utf-8").splitlines()
    assert sum(1 for l in journal if json.loads(l)["statut"] == "PROMUE") == 1


def test_nr7_fiche_takehome_sans_report_bloquee(racine, conn):
    cand = _candidat(racine, _brouillon(racine), fiche="fiche_takehome_egraph_2026-12-01.md")
    r = fwa.promouvoir_candidat(cand, surface=ORGANE, racine=racine, docs_dir=racine / "docs" / "veilles",
                                conn=conn, journal_takehome="### D1\nrien\n", registre_takehome="# Registre\n")
    assert r["statut"] == "BLOQUE_TAKEHOME", r
    assert not (racine / "docs" / "veilles" / "fiche_takehome_egraph_2026-12-01.md").exists()


def test_nr8_tracabilite_de_chaque_decision(racine, conn):
    _promouvoir(_candidat(racine, _brouillon(racine), corps=_corps_fiche(valeur="GENIAL")), racine, conn)
    _promouvoir(_candidat(racine, _brouillon(racine), nom="ok.md"), racine, conn)
    lignes = [json.loads(l) for l in (racine / "docs" / "veilles" / fwa.JOURNAL_PROMOTIONS)
              .read_text(encoding="utf-8").splitlines()]
    assert [l["statut"] for l in lignes] == ["INCOMPLET", "PROMUE"]
    for l in lignes:
        for cle in ("ts", "candidat", "brouillon", "brouillon_sha12", "modele", "provenance", "surface", "raison"):
            assert cle in l, f"tracabilite : {cle} manquant"


def test_voie1_llm_incapable_rend_incomplet_sans_fausse_fiche(racine, conn):
    """Voie 1 (organe) : un LLM local muet ou hors format -> INCOMPLET, aucune fiche, veille intacte."""
    br = _brouillon(racine)
    for sortie in (None, "", "texte libre sans sections"):
        r = fwa.candidat_depuis_brouillon(br, racine=racine, llm_fn=lambda prompt, **k: sortie)
        assert r["statut"] == "INCOMPLET", r
    assert not list((racine / "docs" / "veilles").glob("fiche_*.md"))
    assert _statut(conn) == "ingere_non_digere"


def test_voie1_candidat_borne_puis_promotion_par_l_organe(racine, conn):
    """Voie 1 : le candidat porte le brouillon IDENTIFIE (sha exact), ne publie rien lui-meme ; la promotion
    reste a promouvoir_candidat."""
    br = _brouillon(racine)
    r = fwa.candidat_depuis_brouillon(br, racine=racine, llm_fn=lambda prompt, **k: _corps_fiche(),
                                      fiche="fiche_egraph_voie1_2026-12-01.md")
    assert r["statut"] == "CANDIDAT", r
    cand = Path(r["candidat"])
    assert cand.parent.name == fwa.ZONE_CANDIDATS
    tete, _ = fwa.entete_candidat(cand.read_text(encoding="utf-8"))
    assert tete["brouillon_sha12"] == fwa.empreinte_brouillon(br)
    assert tete["provenance"].startswith(fwa.SURFACE_ORGANE_VEILLE)
    assert not (racine / "docs" / "veilles" / "fiche_egraph_voie1_2026-12-01.md").exists(), "voie 1 ne publie pas"
    assert _promouvoir(cand, racine, conn)["statut"] == "PROMUE"


def test_nr9_jamais_completed_sur_simple_retour_llm(racine, conn, monkeypatch):
    """Promotion reussie : le statut de la veille n'est change QUE par revalider_verdict_veille (fiche validee
    + chaine) ; aucun chemin de promouvoir_candidat n'ecrit `completed` lui-meme."""
    appels = []
    monkeypatch.setattr(fwa, "revalider_verdict_veille",
                        lambda job_id, conn=None, docs_dir=None: appels.append(job_id) or {"status": "x"})
    r = _promouvoir(_candidat(racine, _brouillon(racine)), racine, conn)
    assert r["statut"] == "PROMUE"
    assert appels == ["wj_abc123"]
    assert _statut(conn) == "ingere_non_digere", "promouvoir_candidat ne force jamais le statut"
