"""NR choix owner 07/12 (« Fiche versionnee ») : deux veilles DISTINCTES sur le meme sujet derivent le meme nom de
fiche. La seconde passait tout le jury puis tombait en REFUSE_ECRASEMENT, rejugee a chaque lot (25 tours payes,
job_1e8e343080e2 : github_actions wj_14f7b19d25 / wj_5548501e8c, flaky, wsl), et restait `ingere_non_digere`.
Desormais : fiche existante issue d'une AUTRE veille -> promotion sous un nom versionne (`<fiche>__<wj>.md`), qui
porte « Complete [[fiche]] » ; meme veille -> refus d'ecrasement inchange ; origine inconnue -> refus (UNKNOWN != NO)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from nokido_agent.app import forge_watch_agent as fwa

ORGANE = fwa.SURFACE_ORGANE_VEILLE
FICHE = "fiche_egraph_candidat_2026-12-01.md"


def _brouillon(racine: Path, wj: str) -> Path:
    p = racine / "docs" / "veilles" / "brouillons" / f"brouillon_{wj}_egraph_2026-11-30.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# brouillon e-graph\nextraits de veille {wj}\n", encoding="utf-8")
    return p


def _corps(wj: str, motif: str = "saturation d'egalite bornee") -> str:
    return "\n".join([
        f"# Fiche e-graph — veille {wj}",
        "## PATTERNS", f"- {motif}",
        "## NOKIDO_EXISTING", "- app/module_vivant.py:2 porte deja un extracteur",
        "## EVIDENCE", f"- [OBSERVED] l'extraction au cout machine reduit le DAG (source: {wj} | app/module_vivant.py:2)",
        "## GAPS", "- aucune regle multi-etages",
        "## MINIMAL_EXPERIMENT", "- saturer 3 regles sur un noeud",
        "## NR", "- tests/nr/test_x.py",
        "## DECISION", "- valeur: NOUVEAU",
    ])


def _candidat(racine: Path, wj: str, nom: str, motif: str = "saturation d'egalite bornee") -> Path:
    br = _brouillon(racine, wj)
    entete = "\n".join(["---", f"brouillon: {br.relative_to(racine).as_posix()}",
                        f"brouillon_sha12: {fwa.empreinte_brouillon(br)}", "modele: gemini-test",
                        "provenance: ANTIGRAVITY_GCP job_test", f"fiche: {FICHE}", f"job_id: {wj}", "---"])
    p = racine / "docs" / "veilles" / fwa.ZONE_CANDIDATS / nom
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(entete + "\n" + _corps(wj, motif), encoding="utf-8")
    return p


@pytest.fixture
def racine(tmp_path: Path) -> Path:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "module_vivant.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
    return tmp_path


@pytest.fixture(autouse=True)
def _jury_factice(monkeypatch):
    import re as _re

    def _juge(prompt, **_k):
        ids = sorted(set(_re.findall(r"\b[CE]\d+\b", str(prompt))))
        return json.dumps([{"n": n, "verdict": "SUPPORTED", "raison": "lu", "preuves": ids} for n in range(1, 60)])
    monkeypatch.setattr(fwa, "jury_par_defaut", lambda: [_juge])
    monkeypatch.setattr(fwa, "_llm_grand_modele", lambda *a, **k: "")
    monkeypatch.setattr(fwa, "juger_candidat_delegue",
                        lambda corps, txt, **k: {"statut": "JUGE", "corps": corps, "certifiees": 1, "jury_detail": [],
                                                 "bilan": "jury simule (NR doctrine)"})


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, n_stored INT, n_ingested INT, status TEXT, step TEXT,"
              " error TEXT, updated_at TEXT)")
    for wj in ("wj_abc123", "wj_def456"):
        c.execute("INSERT INTO watch_jobs VALUES (?, 3, 3, 'ingere_non_digere', 'digest', NULL, NULL)", (wj,))
    return c


def _promouvoir(cand, racine, conn):
    return fwa.promouvoir_candidat(cand, surface=ORGANE, racine=racine, docs_dir=racine / "docs" / "veilles",
                                   conn=conn)


def test_autre_veille_meme_sujet_promue_en_fiche_versionnee(racine, conn):
    assert _promouvoir(_candidat(racine, "wj_abc123", "c1.md"), racine, conn)["statut"] == "PROMUE"
    originale = racine / "docs" / "veilles" / FICHE
    avant = originale.read_text(encoding="utf-8")
    r = _promouvoir(_candidat(racine, "wj_def456", "c2.md", motif="extraction par cout appris"), racine, conn)
    assert r["statut"] == "PROMUE", r
    v = racine / "docs" / "veilles" / "fiche_egraph_candidat_2026-12-01__wj_def456.md"
    assert v.is_file() and Path(r["fiche"]).name == v.name
    # 07/12 (choix owner « Lien retour ») : la canonique gagne UNE ligne « Completee par [[version]] » et rien d'autre
    apres = originale.read_text(encoding="utf-8")
    assert apres.startswith(avant.rstrip("\n")), "jamais d'ecrasement de la fiche de l'autre veille"
    assert apres[len(avant.rstrip("\n")):].strip() == (
        "Completee par [[fiche_egraph_candidat_2026-12-01__wj_def456]] (veille wj_def456, meme sujet).")
    assert "[[fiche_egraph_candidat_2026-12-01]]" in v.read_text(encoding="utf-8")
    # la fiche versionnee est reconnue jugee par l'organe (liste blanche fiches_sans_jury)
    sans_jury = fwa.fiches_sans_jury(racine)
    assert sans_jury is not None and v.name not in sans_jury, sans_jury
    ligne = json.loads((racine / "docs" / "veilles" / fwa.JOURNAL_PROMOTIONS).read_text(
        encoding="utf-8").splitlines()[-1])
    assert ligne["fiche_surchargee"]["cible"] == v.name and ligne.get("versionnee_de") == "wj_abc123"


def test_lien_retour_ne_change_pas_l_empreinte_jugee(racine, conn):
    """P1-1 (empreinte du contenu JUGE) tient : la ligne de lien retour est de la navigation, hors empreinte."""
    assert _promouvoir(_candidat(racine, "wj_abc123", "c1.md"), racine, conn)["statut"] == "PROMUE"
    j = racine / "docs" / "veilles" / fwa.JOURNAL_PROMOTIONS
    sha_jugee = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])["fiche_sha256"]
    _promouvoir(_candidat(racine, "wj_def456", "c2.md", motif="extraction par cout appris"), racine, conn)
    originale = racine / "docs" / "veilles" / FICHE
    assert "Completee par [[" in originale.read_text(encoding="utf-8")
    assert fwa.empreinte_fiche(originale.read_text(encoding="utf-8")) == sha_jugee
    assert json.loads(j.read_text(encoding="utf-8").splitlines()[-1]).get("lien_retour") == "POSE"


def test_lien_retour_idempotent_et_texte_libre_reste_dans_l_empreinte(racine, conn):
    assert _promouvoir(_candidat(racine, "wj_abc123", "c1.md"), racine, conn)["statut"] == "PROMUE"
    originale = racine / "docs" / "veilles" / FICHE
    nom_v = "fiche_egraph_candidat_2026-12-01__wj_def456"
    assert fwa.poser_lien_retour(originale, nom_v, "wj_def456") == "POSE"
    assert fwa.poser_lien_retour(originale, nom_v, "wj_def456") == "DEJA"
    assert originale.read_text(encoding="utf-8").count("Completee par [[") == 1
    # seule la forme EXACTE est exclue : un texte ajoute sous ce prefixe change l'empreinte
    base = fwa.empreinte_fiche(originale.read_text(encoding="utf-8"))
    assert fwa.empreinte_fiche(originale.read_text(encoding="utf-8") + "Completee par [[x]] et une affirmation\n") != base
    assert fwa.poser_lien_retour(racine / "absente.md", nom_v, "wj_def456").startswith("DIFFERE")


def test_rattrapage_des_paires_existantes_par_l_organe(racine):
    """Paires anterieures au lien retour (7 au 07/12) : l'ORGANE les rattrape (seul ecrivain de docs/veilles, gate
    digestion) ; idempotent ; empreinte de la canonique inchangee."""
    v = racine / "docs" / "veilles"
    v.mkdir(parents=True)
    (v / "fiche_a_2026-12-06.md").write_text("# a\ncorps juge\n", encoding="utf-8")
    (v / "fiche_a_2026-12-06__wj_0aa8e9dd5c.md").write_text("# a v2\nComplete [[fiche_a_2026-12-06]]\n",
                                                            encoding="utf-8")
    (v / "fiche_orpheline_2026-12-06__wj_123abc.md").write_text("# sans canonique\n", encoding="utf-8")
    sha = fwa.empreinte_fiche((v / "fiche_a_2026-12-06.md").read_text(encoding="utf-8"))
    r = fwa.poser_liens_retour_manquants(v)
    assert r["POSE"] == ["fiche_a_2026-12-06.md"] and len(r["DIFFERE"]) == 1, r
    assert fwa.poser_liens_retour_manquants(v)["POSE"] == []
    assert fwa.empreinte_fiche((v / "fiche_a_2026-12-06.md").read_text(encoding="utf-8")) == sha


def test_meme_veille_contenu_different_reste_refusee(racine, conn):
    assert _promouvoir(_candidat(racine, "wj_abc123", "c1.md"), racine, conn)["statut"] == "PROMUE"
    r = _promouvoir(_candidat(racine, "wj_abc123", "c3.md", motif="autre motif"), racine, conn)
    assert r["statut"] == "REFUSE_ECRASEMENT", r
    assert not list((racine / "docs" / "veilles").glob("fiche_*__wj_*.md"))


def test_ligne_illisible_sur_la_fiche_rend_l_origine_inconnue(racine, conn):
    assert _promouvoir(_candidat(racine, "wj_abc123", "c1.md"), racine, conn)["statut"] == "PROMUE"
    j = racine / "docs" / "veilles" / fwa.JOURNAL_PROMOTIONS
    j.write_text(j.read_text(encoding="utf-8") + '{"statut": "PROMUE", "fiche": "%s", tronq\n' % FICHE,
                 encoding="utf-8")
    r = _promouvoir(_candidat(racine, "wj_def456", "c2.md"), racine, conn)
    assert r["statut"] == "REFUSE_ECRASEMENT", r


def test_origine_inconnue_reste_refusee(racine, conn):
    d = racine / "docs" / "veilles"
    d.mkdir(parents=True, exist_ok=True)
    (d / FICHE).write_text("# fiche ecrite hors journal\n", encoding="utf-8")
    r = _promouvoir(_candidat(racine, "wj_def456", "c2.md"), racine, conn)
    assert r["statut"] == "REFUSE_ECRASEMENT", r
    assert not list(d.glob("fiche_*__wj_*.md"))
