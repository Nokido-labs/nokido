"""NR 20/12 -- un refus de CONSENTEMENT owner (slot headless sans autorisation) est une POLITIQUE, partagee par tous les
executeurs, jamais effacee par le temps ; le registre partage n'est jamais lu « disponible » quand il est illisible ;
deux processus qui ecrivent en meme temps ne perdent aucune entree.

Mesure 20/12 : AGY refuse « slot non autorise : consentement owner requis » a 13 h 53 (`_fin(..., verdict=
"SLOT_NON_AUTORISE")` sans aucune marque), puis l'executeur MAMMOUTH_HEADLESS -- autre processus -- reaffecte une tache
vers ANTIGRAVITY a 14 h 29, qui echoue pareil. `marquer_surface_indisponible` sans `jusqu_a` ne vit que dans la memoire
du processus qui l'a posee. Registre factice en tmp_path : jamais le registre reel."""
from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "app"), str(ROOT)]

import forge_task_executor as E  # noqa: E402
import pytest  # noqa: E402

MOTIF_AGY = ("slot non autorise : consentement owner requis (profil C:/x/agy_1 sans mcp_oauth_tokens.json ; "
             "autorisation initiale : lancer agy avec USERPROFILE=C:/x/agy_1)")


@pytest.fixture()
def reg(tmp_path, monkeypatch):
    p = tmp_path / "surfaces_indisponibles.json"
    monkeypatch.setattr(E, "_FICHIER_INDISPO", p)
    E.reinitialiser_surfaces_indisponibles()
    yield p
    E.reinitialiser_surfaces_indisponibles()


def _autre_processus():
    """Un autre executeur : il ne partage QUE le registre, pas la memoire de celui qui a marque."""
    E.reinitialiser_surfaces_indisponibles()


def test_refus_de_consentement_classe_en_politique_jamais_en_auth():
    assert E.classer_indisponibilite(MOTIF_AGY) == "DISABLED_BY_POLICY"
    assert E.classer_indisponibilite("slot non autorise : MCP nokido-oauth « Not logged in » pour le profil codex_1 "
                                     "; consentement owner : codex mcp login") == "DISABLED_BY_POLICY"
    # temoin : un vrai echec d'authentification reste AUTH, un quota reste QUOTA
    assert E.classer_indisponibilite("authentication failed (401)") == "AUTH"
    assert E.classer_indisponibilite("usage limit reached") == "QUOTA"


def test_refus_visible_par_un_autre_processus(reg):
    E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy")
    d = json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]
    assert d["classe"] == "DISABLED_BY_POLICY"
    assert d.get("jusqu_a") in (None, "")          # aucune echeance : levee = decision, pas horloge
    assert d["verif"] == "agy"
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY")


def test_politique_jamais_effacee_par_le_temps(reg):
    E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy")
    plus_tard = time.time() + 40 * 86400.0
    assert E.surface_est_indisponible("ANTIGRAVITY", maintenant=plus_tard)
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY", maintenant=plus_tard)


def test_levee_seulement_apres_reconnexion_verifiee(reg, monkeypatch):
    E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy")

    def _toujours_refuse():
        raise E.SlotHeadlessNonAutorise("slot non autorise : consentement owner requis (toujours)")

    monkeypatch.setattr(E, "_env_agy", _toujours_refuse)
    assert E.reverifier_surface_politique("ANTIGRAVITY", par="test") is False
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY")

    monkeypatch.setattr(E, "_env_agy", lambda: {"USERPROFILE": "C:/x/agy_1"})
    assert E.reverifier_surface_politique("ANTIGRAVITY", par="test") is True
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY") is None
    assert json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]["levee"]["par"] == "test"


def test_reverifier_sans_verification_connue_ne_leve_rien(reg):
    E._ecrire_entree_indispo("CLAUDE_HEADLESS_API", {"marque": time.time(), "motif": "pause owner",
                                                     "classe": "DISABLED_BY_POLICY"})
    assert E.reverifier_surface_politique("CLAUDE_HEADLESS_API", par="test") is False
    assert E.surface_est_indisponible("CLAUDE_HEADLESS_API")


def test_registre_illisible_jamais_lu_disponible(reg):
    reg.write_text("{ pas du json", encoding="utf-8")
    assert E.surface_est_indisponible("OPENCODE_GLM")          # INCERTAIN, pas « disponible »


def test_registre_absent_ne_ferme_personne(reg):
    assert not reg.exists()
    assert E.surface_est_indisponible("OPENCODE_GLM") is None


def test_ecriture_refusee_sur_registre_illisible(reg):
    reg.write_text("{ pas du json", encoding="utf-8")
    assert E._ecrire_entree_indispo("CODEX", {"marque": time.time(), "motif": "x", "jusqu_a": time.time() + 60}) is False
    assert reg.read_text(encoding="utf-8") == "{ pas du json"   # rien ecrase : les marques existantes survivent


_ECRIVAIN = r"""
import sys, time
sys.path[:0] = [sys.argv[1] + "/tools", sys.argv[1] + "/app", sys.argv[1]]
import forge_task_executor as E
from pathlib import Path
E._FICHIER_INDISPO = Path(sys.argv[2])
for i in range(int(sys.argv[4])):
    assert E._ecrire_entree_indispo("%s_%d" % (sys.argv[3], i), {"marque": time.time(), "motif": "nr",
                                                                 "jusqu_a": time.time() + 3600})
"""


def test_refus_journalise_sans_secret(reg, monkeypatch):
    """22/12 (CodeQL public #318/#319/#321) : le motif vient parfois de la sortie d'un CLI tiers ; jamais journalise."""
    dits = []
    monkeypatch.setattr(E.log, "warning", lambda m, *a, **k: dits.append(str(m)))
    assert E._ecrire_entree_indispo("CLI_NR", {"classe": "DISABLED_BY_POLICY", "marque": time.time(), "motif": MOTIF_AGY,
                                               "jusqu_a": None})
    faux = "ghp" + "_" + "aB3dE6gH9k" * 4   # forme de jeton, fabriquee ici, jamais un vrai
    assert E._ecrire_entree_indispo("CLI_NR", {"classe": "QUOTA", "marque": time.time(), "motif": "jeton " + faux,
                                               "jusqu_a": time.time() + 60}) is False
    assert dits and "politique owner en vigueur" in dits[-1] and "CLI_NR" in dits[-1]
    assert faux[:20] not in "\n".join(dits) and "jeton" not in "\n".join(dits)


def test_ecritures_concurrentes_multiprocessus_sans_perte(reg, tmp_path):
    script = tmp_path / "ecrivain.py"
    script.write_text(_ECRIVAIN, encoding="utf-8")
    env = {**os.environ, "PYTHONNOUSERSITE": "1"}
    n, par_proc = 4, 15
    procs = [subprocess.Popen([sys.executable, str(script), str(ROOT), str(reg), "P%d" % k, str(par_proc)], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) for k in range(n)]
    for p in procs:
        _, err = p.communicate(timeout=240)
        assert p.returncode == 0, err.decode("utf-8", "replace")[-800:]
    d = json.loads(reg.read_text(encoding="utf-8"))
    attendues = {"P%d_%d" % (k, i) for k in range(n) for i in range(par_proc)}
    assert attendues <= set(d), "entrees perdues : %s" % sorted(attendues - set(d))[:10]


def test_quota_ou_etat_sain_n_ecrasent_pas_une_politique(reg):
    """Owner 14 h 57 : le refus de politique n'est pas leve par le mecanisme des quotas (marque QUOTA a echeance qui
    remplacait l'entree, puis expirait)."""
    E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy")
    t = time.time()
    E.marquer_surface_indisponible("ANTIGRAVITY", "usage limit reached", jusqu_a=t + 60)
    assert E._ecrire_entree_indispo("ANTIGRAVITY", {"marque": t, "motif": "ok", "jusqu_a": t}) is False
    d = json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]
    assert d["classe"] == "DISABLED_BY_POLICY" and "levee" not in d
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY", maintenant=t + 7200)


def test_refus_slot_n_ecrase_pas_une_pause_owner(reg, monkeypatch):
    """Une pause owner (POLICY sans `verif`) n'est jamais remplacee par un refus de slot : sinon une simple reconnexion
    leverait une decision owner."""
    E._ecrire_entree_indispo("ANTIGRAVITY", {"marque": time.time(), "motif": "exclusion owner", "classe": "DISABLED_BY_POLICY"})
    assert E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy") is True   # deja bloquee : rien a propager
    monkeypatch.setattr(E, "_env_agy", lambda: {"USERPROFILE": "C:/x/agy_1"})
    assert E.reverifier_surface_politique("ANTIGRAVITY", par="test") is False
    d = json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]
    assert d["motif"] == "exclusion owner" and "verif" not in d and "levee" not in d


def test_politique_owner_echue_ne_bloque_pas_le_nouveau_refus(reg):
    """Mesure 15 h 08 : exclusion owner AGY du 07/12 a ECHEANCE explicite (13/12, « retour seul ») ; echue, elle ne
    protege plus rien. La garde la prenait pour une pause en vigueur et refusait d'inscrire le refus de slot du jour :
    AGY restait lu disponible et recevait des reaffectations."""
    t = time.time()
    E._ecrire_entree_indispo("ANTIGRAVITY", {"marque": t - 13 * 86400, "classe": "DISABLED_BY_POLICY",
                                             "jusqu_a": t - 7 * 86400, "motif": "owner 07/12 : exclu jusqu'au 13/12"})
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY") is None          # echue : l'echeance owner est respectee
    assert E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy") is True
    d = json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]
    assert d.get("verif") == "agy" and d.get("jusqu_a") in (None, "")
    _autre_processus()
    assert E.surface_est_indisponible("ANTIGRAVITY")
    # et une marque QUOTA peut de nouveau s'ecrire par-dessus une politique ECHUE (elle n'est plus en vigueur)
    E._ecrire_entree_indispo("CODEX", {"marque": t - 9 * 86400, "classe": "DISABLED_BY_POLICY", "jusqu_a": t - 86400,
                                       "motif": "pause owner echue"})
    assert E._ecrire_entree_indispo("CODEX", {"marque": t, "motif": "usage limit", "jusqu_a": t + 60}) is True


def test_echec_de_propagation_rendu_a_l_appelant(reg):
    """Registre illisible : le refus n'est connu que de ce processus, et l'appelant le SAIT (jamais une propagation
    reussie affichee alors que seule la memoire locale a ete mise a jour)."""
    reg.write_text("{ pas du json", encoding="utf-8")
    assert E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy") is False
    assert E._marquer_refus_slot({"agent": "ANTIGRAVITY"}, "ANTIGRAVITY", MOTIF_AGY, "agy") is False


def test_refus_slot_marque_l_agent_de_la_tache_et_le_nom_de_repli(reg):
    assert E._marquer_refus_slot({"agent": "AGY"}, "ANTIGRAVITY", MOTIF_AGY, "agy") is True
    d = json.loads(reg.read_text(encoding="utf-8"))
    assert d["AGY"]["classe"] == d["ANTIGRAVITY"]["classe"] == "DISABLED_BY_POLICY"


def test_reverification_ne_leve_pas_une_marque_changee_pendant_la_verification(reg, monkeypatch):
    """Revue 20/12 constat 3 : la decision de lever reposait sur une lecture HORS verrou. Pendant la verification de
    reconnexion, l'owner pose une pause (POLICY sans verif) : elle ne doit PAS etre levee."""
    E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy")

    def _verif_pendant_laquelle_l_owner_pause():
        E._ecrire_entree_indispo("ANTIGRAVITY", {"marque": time.time(), "motif": "pause owner",
                                                 "classe": "DISABLED_BY_POLICY"})
        return {"USERPROFILE": "C:/x/agy_1"}

    monkeypatch.setattr(E, "_env_agy", _verif_pendant_laquelle_l_owner_pause)
    assert E.reverifier_surface_politique("ANTIGRAVITY", par="test") is False
    d = json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]
    assert d["motif"] == "pause owner" and "levee" not in d


def test_ecrivains_decident_sous_le_verrou(reg, monkeypatch):
    """Revue 20/12 constats 1, 2, 4 : toute lecture du registre faite par un chemin ECRIVAIN (marquer_refus_politique,
    lever_surface_indisponible) a lieu verrou TENU (decision sur l'etat courant, jamais sur un instantane perime)."""
    etat = {"tenu": False, "lectures_hors_verrou": []}

    class _Verrou:
        def __enter__(self):
            etat["tenu"] = True

        def __exit__(self, *a):
            etat["tenu"] = False

    monkeypatch.setattr(E, "_verrou_indispo", lambda: _Verrou())
    vrai_lisible = E._registre_indispo_lisible

    import inspect

    def _lisible_espion():
        if not etat["tenu"]:   # pile entiere : un appelant passe parfois par un relais (_lire_indispo)
            etat["lectures_hors_verrou"].extend(f.function for f in inspect.stack()[1:5])
        return vrai_lisible()

    monkeypatch.setattr(E, "_registre_indispo_lisible", _lisible_espion)
    monkeypatch.setattr(E, "_lire_indispo", lambda: _lisible_espion() or {})
    E.marquer_refus_politique("ANTIGRAVITY", MOTIF_AGY, verif="agy")
    E.lever_surface_indisponible("ANTIGRAVITY", "test", "nr")
    ecrivains = {"marquer_refus_politique", "lever_surface_indisponible"}
    assert not (set(etat["lectures_hors_verrou"]) & ecrivains), etat["lectures_hors_verrou"]
    assert "levee" in json.loads(reg.read_text(encoding="utf-8"))["ANTIGRAVITY"]


def test_les_deux_branches_slot_marquent_le_registre():
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    from pathlib import Path
    for f in (E._delegate_to_agy, E._delegate_to_codex_corps):
        arbre = ast.parse(Path(inspect.getsourcefile(f)).read_text(encoding="utf-8"))
        fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == f.__name__)
        appels = {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
                  for c in ast.walk(fn) if isinstance(c, ast.Call)}
        assert "_marquer_refus_slot" in appels, f.__name__
        # l'echec de propagation est dit dans le rendu : `msg += _MENTION_PROPAGATION_KO`. L'ancien test lisait la
        # phrase dans un COMMENTAIRE ; ici l'ajout au message est exige, et le texte de la constante verifie.
        assert any(isinstance(a, ast.AugAssign) and getattr(a.value, "id", None) == "_MENTION_PROPAGATION_KO"
                   for a in ast.walk(fn)), f.__name__
    assert "registre partage NON ecrit" in E._MENTION_PROPAGATION_KO
