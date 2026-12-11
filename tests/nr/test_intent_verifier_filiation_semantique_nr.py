from tools.forge_intent_verifier import _filiation, _idf_enonces


def test_filiation_semantique_lie_proches_et_ignore_generique():
    # Corpus de 250 enonces avec "interface" frequent (> 0.5% -> df > 2)
    res = [
        {
            "texte": f"generic {i}",
            "vu_le": 100 + i,
            "termes_rares": ["interface"],
            "surfaces": ["conv_claude"],
        }
        for i in range(250)
    ]
    # Deux enonces proches semantiquement et partageant un terme rare ("goap")
    res[0]["texte"] = "A roadmap goap"
    res[0]["termes_rares"] = ["interface", "goap"]
    res[1]["texte"] = "B roadmap goap v2"
    res[1]["termes_rares"] = ["interface", "goap"]
    # Un enonce partageant seulement "interface" (generique) et vecteur orthogonal
    res[2]["texte"] = "C pihole interface"
    res[2]["termes_rares"] = ["interface"]

    def fake_embed(textes):
        vecs = []
        for t in textes:
            if t.startswith("A roadmap"):
                vecs.append([1.0, 0.0, 0.0])
            elif t.startswith("B roadmap"):
                vecs.append([0.99, 0.1, 0.0])
            else:
                vecs.append([0.0, 0.0, 1.0])
        return vecs

    idf = _idf_enonces(res)
    assert idf["goap"] > idf["interface"]

    mode = _filiation(res, mode="semantique", embed_fn=fake_embed)
    assert mode == "semantique"
    assert res[1]["parent"] == 0
    assert res[2]["parent"] is None


def test_filiation_semantique_repli_lexical_si_embedder_leve(capsys):
    res = [
        {"texte": "A roadmap goap", "vu_le": 1, "termes_rares": ["roadmap", "goap"]},
        {"texte": "B roadmap goap", "vu_le": 2, "termes_rares": ["roadmap", "goap"]},
    ]

    def failing_embed(_textes):
        raise ConnectionError("8099 injoignable")

    mode = _filiation(res, mode="semantique", embed_fn=failing_embed)
    out = capsys.readouterr().out
    assert mode == "lexical"
    assert "ILLISIBLE" in out
    assert res[1]["parent"] == 0
