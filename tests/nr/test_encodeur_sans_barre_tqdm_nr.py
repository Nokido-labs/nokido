# -*- coding: utf-8 -*-
"""NR 16/11 (score a 100) : logs/supervisor/NokidoTraceSidecar.log = barres tqdm « Batches: 1/1 » sans date.
TQDM_DISABLE=1 (services.toml, 3/11) n'agit pas : sentence-transformers passe disable= explicitement a tqdm.
Contrat : tout model.encode( de forge_state_encoder porte show_progress_bar=False."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "app" / "forge_state_encoder.py"


def test_tout_encode_coupe_la_barre():
    fautifs = []
    for n in ast.walk(ast.parse(SRC.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "encode":
            if isinstance(n.func.value, ast.Name) and n.func.value.id == "model":
                kw = {k.arg: k.value for k in n.keywords}
                v = kw.get("show_progress_bar")
                if not (isinstance(v, ast.Constant) and v.value is False):
                    fautifs.append(n.lineno)
    assert not fautifs, f"model.encode sans show_progress_bar=False : lignes {fautifs}"
