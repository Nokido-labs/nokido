"""NR 20/12 : la regle veille_url_create_job (config/pipelines_officiels.json) refusait C:/tmp/mammouth_veilleur_20.py,
un script de diagnostic (lecteur de journal, aucun crawl) : « veilleur » n'est pas « veille ». Un vrai script de veille
maison reste refuse."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _regex():
    doc = json.loads((ROOT / "config" / "pipelines_officiels.json").read_text(encoding="utf-8"))
    pipes = doc["pipelines"] if isinstance(doc, dict) and "pipelines" in doc else doc
    p = next(x for x in pipes if x.get("id") == "veille_url_create_job")
    motifs = []

    def _fouiller(o):
        if isinstance(o, dict):
            if isinstance(o.get("regex"), str) and "veille" in o["regex"]:
                motifs.append(o["regex"])
            for v in o.values():
                _fouiller(v)
        elif isinstance(o, list):
            for v in o:
                _fouiller(v)
    _fouiller(p)
    assert motifs
    return [re.compile(m, re.I) for m in motifs]


def test_veilleur_n_est_pas_une_veille():
    for rx in _regex():
        assert not rx.search('python "C:/tmp/mammouth_veilleur_20.py"')


def test_vraie_veille_maison_reste_refusee():
    assert any(rx.search('python "C:/tmp/veille_rapide_20.py"') for rx in _regex())
    assert any(rx.search('python "C:/tmp/crawl_docs_20.py"') for rx in _regex())
