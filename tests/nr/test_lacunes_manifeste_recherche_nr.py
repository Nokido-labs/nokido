"""NR 05/12 (owner, plan colle) : une LACUNE (GAPS) ne se prouve pas par un silence. Le redacteur declare sa recherche
`(recherche: motif1; motif2 dans app/,tools/)`, l'ORGANE l'execute et garde un manifeste (perimetre, motifs, fichiers
parcourus, occurrences, troncature, sha). Au mieux « non trouve dans <perimetre> », jamais « inexistant ». UNKNOWN :
aucune recherche declaree, motif illisible, recherche tronquee, occurrence jugee contradictoire, juge muet."""
import json
import re

from nokido_agent.app import forge_watch_agent as W


def _racine(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "a.py").write_text("def direction_evaluer():\n    return 'stagne'\n", encoding="utf-8")
    (tmp_path / "app" / "b.py").write_text("\n".join("x%d = 'pivot'" % i for i in range(60)) + "\n", encoding="utf-8")
    return tmp_path


def _corps(*gaps):
    return "## 4. GAPS\n" + "".join("- %s\n" % g for g in gaps) + "## 5. MINIMAL_EXPERIMENT\n- rien\n"


def _juge(verdict):
    def juge(prompt, meta=None):
        out = []
        for bloc in re.split(r"(?m)(?=^AFFIRMATION \d+ :)", prompt):
            m = re.match(r"AFFIRMATION (\d+) :", bloc)
            if m:
                out.append({"n": int(m.group(1)), "verdict": verdict,
                            "preuves": sorted(set(re.findall(r"\[([GR]\d+)\]", bloc))), "raison": "faux juge"})
        return json.dumps(out)
    return juge


def test_sans_recherche_declaree_unknown(tmp_path):
    v = W.verifier_lacunes(_corps("Aucun controleur de relance."), racine=_racine(tmp_path),
                           juge_fn=_juge("NOT_SUPPORTED"), code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [UNKNOWN]") and "aucune recherche" in v["corps"]


def test_zero_occurrence_non_trouve_dans_le_perimetre(tmp_path):
    # 05/12 : une recherche sans occurrence est jugee sur sa PERTINENCE (NR test_jury_trace_et_recherche_probante_nr)
    v = W.verifier_lacunes(_corps("Aucun controleur de relance (recherche: reflechir; consolider dans app/)."),
                           racine=_racine(tmp_path), juge_fn=_juge("SUPPORTED"), code_head="abc123")
    l1 = v["corps"].splitlines()[1]
    assert not l1.startswith("- [UNKNOWN]") and "non trouve dans app/" in l1 and "abc123" in l1
    m = v["manifeste"][0]
    assert m["occurrences"] == 0 and m["tronque"] is False and m["fichiers_parcourus"] == 2
    assert m["motifs"] == ["reflechir", "consolider"] and m["perimetre"] == ["app/"]
    assert "inexistant" not in v["corps"]


def test_occurrence_contradictoire_unknown(tmp_path):
    v = W.verifier_lacunes(_corps("Rien ne detecte la stagnation (recherche: stagne dans app/)."),
                           racine=_racine(tmp_path), juge_fn=_juge("CONTRADICTED"), code_head="abc123")
    l1 = v["corps"].splitlines()[1]
    assert l1.startswith("- [UNKNOWN]") and "contredite" in l1


def test_occurrences_non_contradictoires_gardees(tmp_path):
    v = W.verifier_lacunes(_corps("Rien ne detecte la stagnation (recherche: stagne dans app/)."),
                           racine=_racine(tmp_path), juge_fn=_juge("SUPPORTED"), code_head="abc123")
    assert not v["corps"].splitlines()[1].startswith("- [UNKNOWN]") and "1 occurrence(s) jugee(s)" in v["corps"]


def test_backquotes_markdown_tolerees(tmp_path):
    """05/12 1er candidat reel (AGY) : `(recherche: `a; b` dans `app/`)` -- les backquotes avalaient le perimetre."""
    v = W.verifier_lacunes(_corps("Aucun controleur (recherche: `reflechir; consolider` dans `app/`)."),
                           racine=_racine(tmp_path), juge_fn=_juge("SUPPORTED"), code_head="abc123")
    assert v["manifeste"][0]["motifs"] == ["reflechir", "consolider"] and v["manifeste"][0]["perimetre"] == ["app/"]


def test_liste_numerotee_lue(tmp_path):
    corps = "## 4. GAPS\n1. **Aucun controleur** (recherche: reflechir dans app/).\n## 5. X\n"
    v = W.verifier_lacunes(corps, racine=_racine(tmp_path), juge_fn=_juge("SUPPORTED"), code_head="abc123")
    assert v["lacunes"] == 1 and v["corps"].splitlines()[1].startswith("1. ") and "non trouve" in v["corps"]


def test_recherche_tronquee_unknown(tmp_path):
    v = W.verifier_lacunes(_corps("Aucun pivot (recherche: pivot dans app/)."), racine=_racine(tmp_path),
                           juge_fn=_juge("NOT_SUPPORTED"), code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [UNKNOWN]") and "tronquee" in v["corps"]
    assert v["manifeste"][0]["tronque"] is True


def test_motif_illisible_unknown(tmp_path):
    v = W.verifier_lacunes(_corps("Aucun X (recherche: ([ dans app/)."), racine=_racine(tmp_path),
                           juge_fn=_juge("NOT_SUPPORTED"), code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [UNKNOWN]") and "ILLISIBLE" in v["corps"]


def test_juge_muet_ne_garde_pas_la_lacune(tmp_path):
    v = W.verifier_lacunes(_corps("Rien ne detecte la stagnation (recherche: stagne dans app/)."),
                           racine=_racine(tmp_path), juge_fn=lambda p, meta=None: "", code_head="abc123")
    assert v["corps"].splitlines()[1].startswith("- [UNKNOWN]")
