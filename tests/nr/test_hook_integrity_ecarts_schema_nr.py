"""NR 25/11 nuit (morphologie cible, proposition 2 ; docs/morphogenese/morphologie_cible_mesure_20261125.md §3) :
le keeper Docker est reste MORT 38 h sans que rien ne le dise au demarrage de session. `hook_integrity_check --detail`
porte desormais une rubrique `écarts_schema` : tout service de services.toml dont le pouls declare est perime au-dela de
3 cycles du contrat DECLARE (objectif « hb<N », sinon heartbeat_max_s, sinon tier du superviseur) est un ecart.
Constitution : DISABLED_BY_POLICY n'est pas une panne ; pouls absent d'un service qui peut dormir = INCERTAIN, pas NON ;
services.toml illisible = ILLISIBLE, jamais « 0 ecart »."""
import io
import os
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
import hook_integrity_check as H  # noqa: E402

TOML = """
[[service]]
name = "Garde"
objectif = "hb<100 | listen"
heartbeat = "sandbox/garde.heartbeat"
intention = "garde du corps"

[[service]]
name = "Delestage"
objectif = "hb<100"
heartbeat = "sandbox/delestage.heartbeat"
neverSleep = true

[[service]]
name = "Lent"
heartbeat = "sandbox/lent.heartbeat"
heartbeat_tier = "slow"

[[service]]
name = "Frais"
objectif = "hb<100"
heartbeat = "sandbox/frais.heartbeat"

[[service]]
name = "Coupe"
objectif = "hb<100"
heartbeat = "sandbox/coupe.heartbeat"
disabled = true

[[service]]
name = "Dort"
objectif = "hb<100"
heartbeat = "sandbox/dort.heartbeat"

[[service]]
name = "SansPouls"
"""


def _monde(tmp_path, maintenant):
    (tmp_path / "sandbox").mkdir()
    toml = tmp_path / "services.toml"
    toml.write_text(TOML, encoding="utf-8")
    ages = {"garde": 400, "lent": 3600 * 4, "frais": 50, "coupe": 99999, "delestage": 400}
    for nom, age in ages.items():
        p = tmp_path / "sandbox" / ("%s.heartbeat" % nom)
        p.write_text("{}", encoding="utf-8")
        os.utime(p, (maintenant - age, maintenant - age))
    return toml


def test_ecarts_classes_sans_fausse_panne(tmp_path):
    maintenant = time.time()
    toml = _monde(tmp_path, maintenant)
    r = H._ecarts_schema(toml, tmp_path, maintenant)
    assert r["illisible"] is None
    par_nom = {e["service"]: e for e in r["ecarts"]}
    assert set(par_nom) == {"Garde"}, r
    assert par_nom["Garde"]["severite"] == "critical"      # intention declaree : il DOIT etre eveille
    # neverSleep = delestage RAM, pas le repos (regle de boot owner 23/11) : sans intention il dort -> INCERTAIN
    assert "Delestage" in r["incertains"]
    # tier slow (3600 s) x 4, service qui peut dormir : repos du superviseur (mesure 25/11 : 48 services naissent
    # sleeping), donc INCERTAIN et jamais une panne fabriquee
    assert "Lent" in r["incertains"]
    assert par_nom["Garde"]["attendu_s"] == 100            # contrat DECLARE hb<100, pas un seuil invente
    assert "Coupe" in r["politique"]                       # DISABLED_BY_POLICY != panne
    assert "Dort" in r["incertains"]                       # pouls absent, service qui peut dormir : INCERTAIN
    assert "SansPouls" not in par_nom and "SansPouls" not in r["incertains"]


def test_toml_illisible_ne_dit_pas_zero_ecart(tmp_path):
    r = H._ecarts_schema(tmp_path / "absent.toml", tmp_path, time.time())
    assert r["illisible"] and r["ecarts"] == []


def test_rubrique_dans_detail(tmp_path):
    maintenant = time.time()
    r = H._ecarts_schema(_monde(tmp_path, maintenant), tmp_path, maintenant)
    sortie = "\n".join(H._lignes_ecarts_schema(r))
    assert "écarts_schema" in sortie and "Garde" in sortie and "critical" in sortie, sortie
    assert "INCERTAIN" in sortie and "DISABLED_BY_POLICY" in sortie, sortie
    # cable dans la sortie --detail (collectee a chaque demarrage, imprimee sur --detail ou alerte)
    import inspect
    assert "_lignes_ecarts_schema(" in inspect.getsource(H.main)


def test_illisible_se_dit(tmp_path):
    r = H._ecarts_schema(tmp_path / "absent.toml", tmp_path, time.time())
    assert "ILLISIBLE" in "\n".join(H._lignes_ecarts_schema(r))
