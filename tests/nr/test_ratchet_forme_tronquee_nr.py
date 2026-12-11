"""NR score sante 02/12 : ratchet_check=REGRESSION depuis 238 cycles sur 5 faux BLOCK.
1. run job_status : la matrice ne garde que les 8 premieres cles TRIEES (forge_regression_matrix, cles[:8]) ; l'AJOUT
   de err_fichier/err_tail/fin a pousse rc/started/status hors de la fenetre -- un ajout lu comme une perte.
2. governed_edit : `note` (premier avis) / `deja_dit` (avis deja donne) sont conditionnels, comme avertissement_reflexe.
Une perte REELLE de cle observable reste un contrat change."""
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[2] / "tools" / "forge_capability_ratchet.py"
_spec = importlib.util.spec_from_file_location("forge_capability_ratchet_nr", _p)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


def test_ajout_de_cles_qui_tronque_la_fenetre_n_est_pas_une_perte():
    gele = "obj:job_id,log_tail,ok,pid,progress,rc,started,status"
    observe = "obj:err_fichier,err_tail,fin,job_id,log_tail,ok,pid,progress"
    assert R._meme_forme(observe, gele)


def test_note_et_deja_dit_sont_conditionnels():
    gele = "obj:avertissement_reflexe,bytes,note,ok,path,text,verified,warnings"
    observe = "obj:bytes,deja_dit,ok,path,verified,warnings"
    assert R._meme_forme(observe, gele)


def test_une_cle_observable_perdue_reste_un_contrat_change():
    gele = "obj:bytes,ok,path,verified,warnings"
    observe = "obj:bytes,ok,verified,warnings"
    assert not R._meme_forme(observe, gele)


def test_perte_dans_la_fenetre_d_une_forme_tronquee_reste_visible():
    gele = "obj:a,b,c,d,e,f,g,h"
    observe = "obj:a,b,d,e,f,g,h,i"
    assert not R._meme_forme(observe, gele)
