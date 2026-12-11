# -*- coding: utf-8 -*-
"""NR -- 24/11 le garde anti-recopie lit le CONTENU de la consigne pointee, pas seulement la description.

Revue de 76fb2055e : servir_consignes_a_l_assignation appelait refuser_si_recopie(description), soit un pointeur et
15 mots -- une consigne qui recopie passait toujours. Backtest (job_29a4caf4c47c, 290 consignes) : 1 refus juste,
1 ILLISIBLE a tort (`\\Energy` : le `\\E` ferme le \\Q...\\E de git grep). Contrat :
(a) consigne qui recopie une ligne d'un fichier suivi -> refus nommant le fichier ;
(b) consigne qui pointe -> acceptee ;
(c) ligne contenant `\\E` -> jamais ILLISIBLE.
"""
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT.parent), str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_task_executor as ex  # noqa: E402

LIGNE_SUIVIE = None


def _ligne_suivie():
    for l in (ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8").splitlines():
        if len(l.strip()) >= 70 and "\\" not in l:
            return l.strip()
    pytest.skip("aucune ligne longue trouvee")


def _deposer(monkeypatch, tmp_path, texte):
    monkeypatch.setattr(ex, "_CONSIGNES_DIR", tmp_path)
    (tmp_path / "c.md").write_text(texte, encoding="utf-8")
    sha = hashlib.sha256(texte.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:12]
    return "consigne:c.md@%s — essai" % sha


def test_consigne_qui_recopie_refusee(monkeypatch, tmp_path):
    desc = _deposer(monkeypatch, tmp_path, "faire X.\n%s\n" % _ligne_suivie())
    _d, err = ex.servir_consignes_a_l_assignation(desc)
    assert err and "recopie" in err and "forge_task_executor.py" in err


def test_consigne_qui_pointe_acceptee(monkeypatch, tmp_path):
    # 05/12 : la ligne (>= 60 car.) ecrite EN CLAIR ici etait trouvee par le garde dans CE fichier, suivi par git
    # (« recopie refusee ... test_garde_recopie_cible_consigne_nr.py (ligne 47) ») : le garde avait raison. Elle est
    # assemblee a l'execution pour n'exister dans aucun fichier suivi.
    pointeur = "/".join(("tools", "forge_task_executor.py")) + "::refuser_si_recopie"
    desc = _deposer(monkeypatch, tmp_path, "faire X : voir %s.\n" % pointeur)
    _d, err = ex.servir_consignes_a_l_assignation(desc)
    assert err is None


def test_ligne_avec_backslash_E_jamais_illisible():
    _t, err = ex.refuser_si_recopie("- energie : \\Energy Meter(*)\\Energy instance RAPL, cumulatif sur la fenetre de mesure\n",
                                    racine=ROOT)
    assert not (err or "").startswith("ILLISIBLE")
