# -*- coding: utf-8 -*-
"""NR 05/12 (job_874a84d66ade ; owner « la technique des pointeurs est dite depuis longtemps ») : le jury du code
envoyait 125 139 car. a gemini_cli ; le relais refusait (« > 30000 ») et GeminiCLI coupait en silence prompt[:30000].
Au-dela de la limite argv : prompt ENTIER en fichier, argv = pointeur court ; en dessous : tel quel ; le relais ne
refuse plus."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_agent_proxy as P  # noqa: E402


def test_prompt_court_tel_quel(tmp_path):
    argv, fichier = P.prompt_par_pointeur("court", str(tmp_path), limite=100)
    assert argv == "court" and fichier is None


def test_prompt_long_part_par_pointeur_sans_coupe(tmp_path):
    prompt = "Tu es un juge de preuves. " + "C1 app/forge_x.py:12 def f(): pass\n" * 4000
    argv, fichier = P.prompt_par_pointeur(prompt, str(tmp_path), limite=30000)
    assert fichier and Path(fichier).read_text(encoding="utf-8") == prompt  # entier, jamais coupe
    assert len(argv) < 1000 and fichier in argv and str(len(prompt)) in argv


def test_ecriture_impossible_dite_jamais_coupee(tmp_path):
    bloque = tmp_path / "fichier_pas_dossier"
    bloque.write_text("x")
    try:
        P.prompt_par_pointeur("y" * 50, str(bloque), limite=10)
    except RuntimeError as e:
        assert "jamais coupe" in str(e)
    else:
        raise AssertionError("un pointeur non pose doit etre DIT")


def test_le_relais_ne_refuse_plus_un_long_prompt():
    import forge_agy_relay as R
    vus = []
    rep = R.traiter({"provider": "gemini_cli", "prompt": "z" * 125139}, lambda p, s: vus.append(len(p)) or "OK")
    assert rep == {"response": "OK"} and vus == [125139]
