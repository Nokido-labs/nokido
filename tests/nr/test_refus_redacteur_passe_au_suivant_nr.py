"""NR 06/12 (wj_3629d9b4c6, rejets .rejets/ 22:22:39 et 22:23:04) : sur un sujet biomedical (cytokines), Opus via
claude_cli a rendu un REFUS (« ma reponse precedente a ete interrompue par un filtre de securite... »), sans aucune
section Pipeline B. La chaine _llm_grand_modele sait ecarter une reponse inexploitable (`valide`) et passer au
redacteur suivant, mais candidat_cli ne lui donnait aucun `valide` : le refus devenait un INCOMPLET « forme », et
gemini_cli n'etait jamais essaye. Une reponse sans aucune section Pipeline B est un essai rate."""
from nokido_agent.app import forge_watch_agent as W


def test_candidat_cli_passe_un_valide_qui_ecarte_un_refus(monkeypatch, tmp_path):
    vus = {}

    def faux_grand(prompt, **k):
        vus.update(k)
        return "x"

    def faux_candidat(br, **k):
        k["llm_fn"]("p", timeout=10, num_predict=10, meta={})
        return {"statut": "INCOMPLET"}

    monkeypatch.setattr(W, "_llm_grand_modele", faux_grand)
    monkeypatch.setattr(W, "candidat_depuis_brouillon", faux_candidat)
    W.candidat_cli(tmp_path / "b.md", racine=tmp_path)
    valide = vus.get("valide")
    assert callable(valide), "candidat_cli doit transmettre un `valide` a la chaine de redacteurs"
    refus = ("Je ne peux pas reprendre cette fiche : ma reponse precedente a ete interrompue par un filtre de "
             "securite, et je ne vais pas en regenerer le contenu.")
    assert not valide(refus)
    assert valide("## %s\n- motif\n\n## %s\n- x" % (W.SECTIONS_PIPELINE_B[0], W.SECTIONS_PIPELINE_B[1]))
