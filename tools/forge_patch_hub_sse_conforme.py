#!/usr/bin/env python
"""forge_patch_hub_sse_conforme.py — l'ouverture du flux SSE de `tools/call` devient un
COMMENTAIRE SSE (fichier CRITIQUE `tools/nokido_hub.py`).

POURQUOI : le hub ouvrait chaque flux SSE par `data: {"type":"progress","status":"running"}`.
Ce n'est pas un message JSON-RPC. Le client MCP de Claude Code (2.1.283) valide chaque
`data:` comme tel : il le rejette (`invalid_union ... unrecognized_keys: type, status`) et
journalise `HTTP connection dropped` a CHAQUE appel servi en SSE (run, ask, orchestrate,
elicitation...). Mesure : journal MCP de Claude Code du 2026-09-26, une paire de lignes par
appel. Les appels aboutissaient quand meme, mais le transport se disait coupe sans raison.

POURQUOI UN COMMENTAIRE, pas `notifications/progress` : une notification de progression
n'est permise que si le client a fourni un `progressToken` ; la plupart n'en donnent pas.
Un commentaire SSE (`: ...`) est ignore de tout client conforme, et garde ce que l'evenement
apportait : un premier octet tout de suite, avant le premier `: ping` a 15 s.

CLIENTS VERIFIES (2026-09-26, decision owner : garder les acces stdio de Claude Desktop) :
  - `tools/mcp_stdio_bridge.py::_post` garde le DERNIER `data: {` du flux et ignore le reste :
    le commentaire est ignore, le resultat final inchange.
  - `tools/nokido_stdio_bridge.py` n'envoie pas `Accept: text/event-stream` : jamais servi en SSE.
  - aucun lecteur de `"type":"progress"` dans tests/, app/web_hub, proxy_deno, tools/.

USAGE
  --verifier   ancre unique + AST apres patch ; n'ecrit RIEN.
  (defaut)     applique : tout ou rien. Deja applique -> rien a faire (idempotent).
  Retour arriere : `git checkout -- tools/nokido_hub.py`.
  Effet reel : au prochain redemarrage du hub seulement (geste coordonne, accord owner).
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

__FORGE_COLOR__ = "reseau/transport MCP : flux SSE du hub conforme JSON-RPC"

RACINE = Path(__file__).resolve().parent.parent
HUB = RACINE / "tools" / "nokido_hub.py"
TEMOIN = 'yield ": progress running'

# (etiquette, ancre exacte et UNIQUE, remplacement) — ecrits en LF, adaptes au CRLF du fichier.
PATCH_HUB = [
    ("S1 ouverture du flux SSE",
     '                        yield "data: " + \'{"type":"progress","status":"running"}\' + "\\n\\n"\n',
     '                        # Ouverture = COMMENTAIRE SSE, jamais un `data:` hors JSON-RPC : le client\n'
     '                        # MCP valide chaque `data:` comme un message JSON-RPC et rejetait l\'ancien\n'
     '                        # evenement de progression a chaque appel (2026-09-26,\n'
     '                        # tools/forge_patch_hub_sse_conforme.py). Premier octet immediat conserve.\n'
     '                        yield ": progress running\\n\\n"\n'),
]


def _preparer(cible: Path, patch: list, temoin: str) -> tuple:
    """(texte_patche | None, rapport, ok). None = rien a ecrire (deja applique) ou ABANDON.

    Moteur des patchs du hub par ancre (multi-ancres tout ou rien, CRLF preserve, AST). Venu de
    forge_patch_hub_elicitation.py, retire le 09/12 avec forge_patch_hub_ordres_bureau.py (decision owner :
    migrations faites, cablage couvert par tests/nr/test_cablage_hub_accord_owner_et_ordres_nr.py) ; ce
    patcher en est le seul consommateur. Distinct de tools/forge_patch_socle.py (une ancre, fichier de
    secours, lecture en newline universel). `temoin` = chaine dont la presence dit « deja applique »."""
    if not cible.exists():
        return None, ["%s : ABSENT" % cible.name], False
    src = cible.read_bytes().decode("utf-8")
    if temoin in src:
        return None, ["%s : deja applique (temoin %r present)" % (cible.name, temoin)], True
    nl = "\r\n" if "\r\n" in src else "\n"
    out, rapport, ok = src, [], True
    for etiquette, ancre, remplacement in patch:
        a, r = ancre.replace("\n", nl), remplacement.replace("\n", nl)
        n = out.count(a)
        rapport.append("%s : %s — ancre trouvee %d fois" % (cible.name, etiquette, n))
        if n != 1:
            ok = False
            continue
        out = out.replace(a, r, 1)
    if not ok:
        return None, rapport + ["%s : ABANDON, une ancre n'est pas unique" % cible.name], False
    try:
        ast.parse(out, filename=str(cible))
    except SyntaxError as e:
        return None, rapport + ["%s : AST CASSE apres patch (%s) — ABANDON" % (cible.name, e)], False
    rapport.append("%s : AST OK, +%d octets" % (cible.name, len(out) - len(src)))
    return out, rapport, True


def appliquer(plan: list, argv: list, temoin: str) -> int:
    """Tout ou rien sur `plan` = [(cible, patch), ...] ; `--verifier` n'ecrit jamais."""
    verifier = "--verifier" in argv
    prets, tout_ok = [], True
    for cible, patch in plan:
        out, rapport, ok = _preparer(cible, patch, temoin)
        print("\n".join("[patch] " + ligne for ligne in rapport))
        tout_ok = tout_ok and ok
        if out is not None:
            prets.append((cible, out))
    if not tout_ok:
        print("[patch] ABANDON : RIEN n'est ecrit (tout ou rien)")
        return 2
    if verifier:
        print("[patch] --verifier : %d fichier(s) a patcher, RIEN n'est ecrit" % len(prets))
        return 0
    for cible, out in prets:
        cible.write_bytes(out.encode("utf-8"))
        print("[patch] ecrit : %s" % cible)
    print("[patch] effet au prochain redemarrage du hub seulement (accord owner)")
    return 0


def main(argv: list) -> int:
    # Patch par ancre : tout ou rien, CRLF, AST, --verifier (moteur ci-dessus).
    return appliquer([(HUB, PATCH_HUB)], argv, TEMOIN)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
