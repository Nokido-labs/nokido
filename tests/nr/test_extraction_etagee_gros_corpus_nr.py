"""NR 06/12 (decision owner « Extraction etagee, bornee » ; mesure job_50bfcab833e1 : mediane 171 fragments, 16/20
veilles au-dela des ~63 que voyait la redaction, max 3 524). Une matiere plus grande que le cap du prompt est lue
PAR LOTS de fragments entiers : chaque lot passe a un extracteur (grand modele gratuit) qui rend des affirmations
citees E<n> de SON lot ; la redaction palier L travaille sur ces extraits. Au plus _LOTS_MAX_ETAGE lots ; au-dela,
les fragments NON lus sont comptes et DITS. Une citation hors du lot est jetee (jamais une preuve inventee)."""
import re

from nokido_agent.app import forge_watch_agent as W


def _matiere(n, taille=900):
    frags = ["[E%d %08x c%d https://src/%d] %s" % (i, i, i, i % 3, ("mot%d " % i) * (taille // 6))
             for i in range(1, n + 1)]
    return "## 0. MATIERE (fragments complets)\n\n> matiere : test\n\n" + "\n".join(frags)


def test_lots_de_fragments_entiers_bornes_et_non_lus_dits():
    appels = []

    def ext(prompt, **k):
        ids = re.findall(r"^\[(E\d+) ", prompt, re.M)
        appels.append(ids)
        return "- [DECLARED] fait du lot (preuve: %s)\n- [DECLARED] invente (preuve: E9999)\n" % ids[0]

    m = _matiere(120)
    neuf, bilan = W.extraction_etagee(m, theme="t", extracteur_fn=ext, cap=20000, lots_max=3)
    assert len(appels) == 3 and bilan["lots_lus"] == 3 and bilan["lots"] > 3
    assert all(len("\n".join(a)) for a in appels)
    assert bilan["fragments_lus"] == sum(len(a) for a in appels)
    assert bilan["fragments_non_lus"] == 120 - bilan["fragments_lus"] > 0
    assert "E9999" not in neuf, "une citation hors du lot est jetee"
    assert neuf.count("- [DECLARED] fait du lot") == 3
    assert "NON lus" in neuf.splitlines()[0]


def test_extraction_vide_garde_le_premier_lot_et_le_dit():
    m = _matiere(60)
    neuf, bilan = W.extraction_etagee(m, theme="t", extracteur_fn=lambda p, **k: "rien", cap=20000, lots_max=2)
    assert bilan["repli"] and neuf == m


def test_la_redaction_recoit_les_extraits_d_une_grosse_matiere(tmp_path):
    rep = tmp_path / "docs" / "veilles" / "brouillons"
    rep.mkdir(parents=True)
    br = rep / "brouillon_wj_0123456789_theme_2026-12-06.md"
    br.write_text("# Brouillon wj_0123456789 theme\n\n" + _matiere(150) + "\n\n## 1. SUITE\nrien\n", encoding="utf-8")
    vus = {}

    def ext(prompt, **k):
        ids = re.findall(r"^\[(E\d+) ", prompt, re.M)
        return "- [DECLARED] extrait %s (preuve: %s)" % (ids[0], ids[0])

    def red(prompt, **k):
        vus["prompt"] = prompt
        return ""

    W.candidat_depuis_brouillon(br, racine=tmp_path, llm_fn=red, juge_fn=lambda *a, **k: None,
                                contexte_fn=lambda t: [], extracteur_fn=ext)
    assert "extraction etagee" in vus["prompt"]
    assert "- [DECLARED] extrait E1 (preuve: E1)" in vus["prompt"]
