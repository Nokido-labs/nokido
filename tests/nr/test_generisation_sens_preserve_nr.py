"""NR -- la generisation des chemins machine ne change jamais le SENS du code ou des donnees publies.

Mesure du 15/12 (v0.23.0, avertissement `"\\R" is an invalid escape sequence` sur la suite pure hebergee) :
`V:[\\/]` etait remplace par `%NOKIDO_DATA%\\` quel que soit le separateur d'origine. `"%NOKIDO_DATA%/RAG"` devenait
`"%NOKIDO_DATA%\\RAG"` (echappement invalide, nokido_hub:7900), `"%NOKIDO_DATA%/faiss_index.bin"` devenait un SAUT DE PAGE
(`\\f`), `"%NOKIDO_DATA%/ancienne.db"` une SONNERIE (`\\a`), et deux JSON publies devenaient invalides (`\\e`).
Contrat : le separateur d'origine est conserve, et un controle refuse toute generisation dont les chaines
(constantes Python, valeurs JSON) ne sont pas exactement `generiser_texte(avant)`.
"""
import importlib.util
import json
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def fdp():
    spec = importlib.util.spec_from_file_location("fdp_generisation_sens_nr", RACINE / "tools" / "forge_dist_publish.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("avant,attendu", [
    ('p = "%NOKIDO_DATA%/RAG"', 'p = "%NOKIDO_DATA%/RAG"'),
    ('p = "%NOKIDO_DATA%/faiss_index.bin"', 'p = "%NOKIDO_DATA%/faiss_index.bin"'),
    ('p = r"%NOKIDO_DATA%\\recover.sql"', 'p = r"%NOKIDO_DATA%\\recover.sql"'),
    ('p = "%NOKIDO_DATA%\\\\embeddings.db"', 'p = "%NOKIDO_DATA%\\\\embeddings.db"'),
])
def test_separateur_conserve(fdp, avant, attendu):
    assert fdp.generiser_texte(avant)[0] == attendu


def test_lecteur_nu_devant_un_echappement_garde_son_sens(fdp):
    # Mesure du 15/12 (job_ec4842cf1830, refus du controle) : `"# lit %NOKIDO_DATA%\n"` -- le lookahead voyait le `\` de
    # l'echappement `\n` comme un separateur ; le texte devenait `%NOKIDO_DATA%\n` mais la VALEUR `V:<saut>` restait.
    avant = 'f.write_text("tests/nr/test_y_nr.py  # lit %NOKIDO_DATA%\\n", encoding="utf-8")\n'
    apres, n = fdp.generiser_texte(avant)
    assert n == 1 and "V:" not in apres
    assert fdp._controle_generisation(".py", avant, apres) is None


def test_code_python_genere_compile_sans_avertissement_et_garde_son_sens(fdp):
    avant = 'A = "%NOKIDO_DATA%/RAG"\nB = Path("%NOKIDO_DATA%/faiss_index.bin")\nC = f"%NOKIDO_DATA%/x={1}"\n'
    apres, _n = fdp.generiser_texte(avant)
    assert fdp._controle_generisation(".py", avant, apres) is None


def test_json_genere_reste_valide_et_garde_son_sens(fdp):
    avant = json.dumps({"source_db": "%NOKIDO_DATA%/embeddings.db", "l": ["%NOKIDO_DATA%\\ancienne.db"]})
    apres, _n = fdp.generiser_texte(avant)
    assert fdp._controle_generisation(".json", avant, apres) is None
    assert json.loads(apres)["source_db"] == "%NOKIDO_DATA%/embeddings.db"


@pytest.mark.parametrize("suffixe,avant,apres_casse", [
    (".py", 'p = "%NOKIDO_DATA%/faiss_index.bin"\n', 'p = "%NOKIDO_DATA%\\faiss_index.bin"\n'),   # \f : sens change
    (".py", 'p = "%NOKIDO_DATA%/RAG"\n', 'p = "%NOKIDO_DATA%\\RAG"\n'),                         # \R : echappement invalide
    (".json", '{"a": "%NOKIDO_DATA%/embeddings.db"}', '{"a": "%NOKIDO_DATA%\\embeddings.db"}'),  # \e : JSON invalide
])
def test_controle_refuse_une_generisation_qui_change_le_sens(fdp, suffixe, avant, apres_casse):
    assert fdp._controle_generisation(suffixe, avant, apres_casse)


def test_generisation_du_dist_refuse_avant_commit_si_le_sens_change(fdp, tmp_path, monkeypatch):
    (tmp_path / "m.py").write_text('p = "%NOKIDO_DATA%/faiss_index.bin"\n', encoding="utf-8")
    monkeypatch.setattr(fdp, "generiser_texte", lambda t: (t.replace("%NOKIDO_DATA%/", "%NOKIDO_DATA%\\"), 1))
    with pytest.raises(RuntimeError, match="sens"):
        fdp._generiser_chemins_owner(tmp_path)
