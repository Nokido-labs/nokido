"""NR : py/bad-tag-filter — les balises </script > avec espace ou attributs doivent etre filtrees."""
from app.forge_web_fetch import extract_text


def test_extract_text_filtre_script_fermant_avec_espace():
    html = "<p>Bonjour</p><script>alert(1)</script ><p>Monde</p>"
    res = extract_text(html)
    assert "alert(1)" not in res
    assert "Bonjour" in res
    assert "Monde" in res
