"""NR 13/12 -- CI de reference 31521c596 : 2 NR Lean rouges en CI (`lake build rc 1`), verts hors CI, cause
ILLISIBLE : `forge_lean_verify.verifier` ne gardait que les 1 500 DERNIERS caracteres de la sortie de `lake build`,
la premiere erreur (la cause) etait coupee. Attendu : les lignes `error` sont gardees en entier, et le `lake`
utilise est nomme. Aucun contenu Lean du depot n'est lu ici (sortie simulee)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_lean_verify as flv  # noqa: E402


def test_un_echec_de_build_garde_la_premiere_erreur_et_nomme_lake(tmp_path, monkeypatch):
    projet = tmp_path / "formel"
    projet.mkdir()
    (projet / "lakefile.lean").write_text("-- vide\n", encoding="utf-8")
    monkeypatch.setattr(flv, "controler_sources", lambda _p: [])
    sortie = "error: CAUSE_RACINE_premiere_erreur\n" + ("bruit de compilation\n" * 400) + "error: build failed\n"
    v = flv.verifier(projet, lancer=lambda cmd, cwd: (1, sortie), lake="C:/chemin/lake.exe")
    assert v["etat"] == "REFUSE", v
    assert any("CAUSE_RACINE_premiere_erreur" in l for l in v.get("erreurs", [])), v.get("erreurs")
    assert v.get("lake") == "C:/chemin/lake.exe", v
