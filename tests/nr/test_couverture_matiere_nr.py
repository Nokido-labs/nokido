"""NR 06/12 (critique ChatGPT P2 « couverture de matiere non synthetisee » : « digere » ne dit pas que toute la
matiere a ete examinee). A chaque promotion, l'organe MESURE : fragments E<n> du brouillon, fragments montres au
modele (la consigne est plafonnee a _CAP_BROUILLON_PROMPT), fragments cites par la fiche. Trace au journal de
promotion et en pied de fiche ; mesure, pas un garde (MESURER avant de durcir)."""
from nokido_agent.app import forge_watch_agent as W

BR = ("# Brouillon pipeline B -- theme\nveille wj_ab12cd34ef\n## 0. MATIERE\n"
      "[E1 0123abcd https://a.org] premier fragment\n"
      "[E2 0123abce https://a.org] deuxieme fragment\n"
      "[E3 0123abcf https://b.org] troisieme fragment\n"
      "[E4 0123abd0 https://c.org] %s\n"
      "## 1. PATTERNS\n- motif\n")
CORPS = ("## EVIDENCE\n- [DECLARED] a (preuve: E1)\n- [DECLARED] b (preuve: E3, E1)\n\n## DECISION\nvaleur: NOUVEAU\n")


def test_couverture_compte_vus_et_cites():
    c = W.couverture_matiere(BR % "quatrieme fragment", CORPS)
    assert (c["fragments"], c["cites"], c["vus"]) == (4, 2, 4), c
    assert c["non_cites"] == ["E2", "E4"] and c["non_vus"] == []


def test_fragment_au_dela_du_plafond_est_non_vu(monkeypatch):
    texte = BR % ("x" * 5000)
    monkeypatch.setattr(W, "_CAP_BROUILLON_PROMPT", len(W._matiere_brouillon(texte).split("[E4")[0]) + 5)
    c = W.couverture_matiere(texte, CORPS)
    assert c["vus"] == 3 and c["non_vus"] == ["E4"], c


def test_marqueur_inclus_contenu_tronque_est_partiel(monkeypatch):
    """Critique externe 06/12 (P1) : le marqueur [E4 ...] tient sous le plafond mais son contenu est coupe -- E4 etait
    compte « vu » alors que le modele n'en a recu qu'un debut. Vu = contenu ENTIER transmis ; sinon partiel."""
    texte = BR % ("x" * 5000)
    monkeypatch.setattr(W, "_CAP_BROUILLON_PROMPT", len(W._matiere_brouillon(texte).split("[E4")[0]) + 60)
    c = W.couverture_matiere(texte, CORPS)
    assert c["vus"] == 3 and c["partiels"] == ["E4"] and c["non_vus"] == [], c
    pied = W.corps_avec_couverture(CORPS, c)
    assert "3/4 montres en entier" in pied and "tronques : E4" in pied, pied


def test_pied_de_fiche_dit_la_couverture():
    c = W.couverture_matiere(BR % "quatrieme fragment", CORPS)
    pied = W.corps_avec_couverture(CORPS, c)
    assert pied.startswith(CORPS.rstrip("\n")) and "2/4 fragments" in pied and "E2, E4" in pied
    assert W.corps_avec_couverture(pied, c) == pied  # idempotent : DEJA_PROMUE reste exact


def test_brouillon_sans_matiere_illisible_pas_zero():
    c = W.couverture_matiere("# brouillon sans matiere\n", CORPS)
    assert c["fragments"] == 0 and c["etat"] == "SANS_MATIERE"
