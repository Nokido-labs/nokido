# -*- coding: utf-8 -*-
"""One-shot : fabrique C:/tmp/kaggle_cfg/kaggle.json depuis la cle regeneree
de Nokido.env (KAGGLE_API_TOKEN, 2026-07-06). Appels de fonctions uniquement
(forge_secrets._dotenv), AUCUNE valeur affichee. Le paquet kaggle lira ce
fichier via KAGGLE_CONFIG_DIR (pull output detache).

Run : run action=trusted_script path=tools/forge_kaggle_cfg_from_env.py
"""
import json
import sys
from pathlib import Path

# Chemin DERIVE du fichier (phase 0 renommage Nokido) : tools/ -> parent.parent.
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

from nokido_agent.app.forge_secrets import _dotenv, get_secret

# 20/12 (NR test_aucune_lecture_secret_hors_coffre_nr, rouge) : la CLE se lit au COFFRE DPAPI, jamais dans le .env
# (CLAUDE.md regle 3). Absente du coffre -> arret DIT (fail-closed), aucun repli vers le .env.
key = get_secret("KAGGLE_API_TOKEN")
if not key:
    print("ABORT: KAGGLE_API_TOKEN absent du coffre (forge_secrets set KAGGLE_API_TOKEN), aucun repli .env")
    sys.exit(2)
# L'identifiant Kaggle portait le nom civil EN DUR (decision owner 2026-09-30 :
# pseudonyme dans tout le code publie) -- il se lit comme la cle.
username = __import__("os").environ.get("KAGGLE_USERNAME") or _dotenv("KAGGLE_USERNAME")
if not username:
    print("ABORT: KAGGLE_USERNAME absent (environnement ou Nokido.env)")
    sys.exit(2)

cfg = Path(r"C:\tmp\kaggle_cfg")
# 20/12 (tri CodeQL clear-text-storage) : C:\tmp herite d'une ACL ouverte aux utilisateurs authentifies ;
# la cle y etait lisible par tout compte de la machine. Lecteurs : SYSTEM, Administrateurs, compte qui ecrit
# (le puller tourne sous le meme compte ; sinon l'echec est BRUYANT, jamais une cle exposee).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.forge_sandbox_setup import ecrire_fichier_prive  # noqa: E402

# Nouveau format token (KGAT, len!=32) : s'utilise via env KAGGLE_API_TOKEN.
# On depose les DEUX formats ; le puller essaie token d'abord, json en repli.
for _nom, _contenu in (("kaggle.json", json.dumps({"username": username, "key": key})), ("token.txt", key)):
    _ok, _motif = ecrire_fichier_prive(cfg / _nom, _contenu)
    if not _ok:
        print(f"ABORT: ecriture privee de {_nom} refusee ({_motif})")
        sys.exit(3)
print(f"OK: kaggle.json + token.txt ecrits (len_key={len(key)}, valeur non affichee)")
