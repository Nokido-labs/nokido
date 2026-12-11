"""NR 04/12 (décision owner « moelle des veilles », P0 geste 2) : le brouillon réduisait une veille à 12 extraits de
220 caractères, et le modèle ne lisait QUE cette section PATTERNS (_matiere_brouillon). La matière substantielle
(forge_veille_digest.selectionner_matiere : résumé d'abord, corps dans l'ordre, décor écarté) entre dans le
brouillon, dans une section MATIERE qui dit combien elle retient et combien elle écarte, et atteint le prompt."""
import inspect

from nokido_agent.app import forge_watch_agent as W

PHRASE = "Le mecanisme de selection par tournoi conserve les meilleurs programmes a chaque generation. "


def test_section_matiere_garde_le_corps_et_dit_combien():
    chunks = [("c%d" % i, "https://ex/%d" % i, PHRASE * 30) for i in range(4)]  # 4 x ~2 900 car.
    s = W._section_matiere(chunks, budget=6000)
    assert s.startswith("## 0. MATIERE"), s[:80]
    assert len(s) > 5000, len(s)                       # bien plus que 12 x 220
    assert "retenus sur" in s and "NON retenus" in s   # une borne dit combien
    assert "https://ex/0" in s                         # provenance des fragments conservée


def test_le_brouillon_porte_la_section_et_le_prompt_la_lit():
    assert "_section_matiere(" in inspect.getsource(W._step_digest)
    texte = ("# Brouillon\n\n## 0. MATIERE (fragments complets)\n\n" + PHRASE * 20
             + "\n\n## 1. PATTERNS\n\n| extrait | src |\n\n## 2. NOKIDO_EXISTING\n- x\n")
    m = W._matiere_brouillon(texte)
    assert PHRASE.strip() in m and m.index("MATIERE") < m.index("PATTERNS"), m[:200]
