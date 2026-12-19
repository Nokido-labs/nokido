"""Reference GENEREE de l'interface externe MCP du hub (OpenSSF documentation_interface, matrice CI/CD 19/12).

Pourquoi un generateur : les references ecrites a la main (docs/HUB_MCP_USAGE.md, docs/LAFORGE_MCP_INVENTORY.md)
datent d'aout et ne suivent plus le catalogue. La source unique est `ToolRegistry._raw_tool_catalog`
(app/forge_mcp_registry.py), liste litterale lue sans instancier le registre ; le document produit est compare au
catalogue vivant par tests/nr/test_reference_interface_a_jour_nr.py, donc il ne peut plus vieillir en silence.

Usage : LAFORGE_PYTHON tools/forge_reference_interface.py [--verifier]
  sans option : ecrit docs/reference/INTERFACE_MCP.md ; --verifier : rc 1 si le fichier differe du catalogue.
"""
from __future__ import annotations

__FORGE_COLOR__ = "communication/reference-interface"

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SORTIE = ROOT / "docs" / "reference" / "INTERFACE_MCP.md"

_CONTRAT_SORTIE = """## Contrat de sortie (commun a tous les outils)

- Transport : JSON-RPC 2.0 MCP (`tools/call`), HTTP `POST /mcp` du hub (port 8766) ou pont stdio.
- Succes : `result.content[]` d'elements `{"type": "text", "text": ...}` ; le texte est le plus souvent un objet JSON
  serialise (`ok`, champs propres a l'outil). Une sortie longue est plafonnee et archivee : le texte rendu porte alors
  le pointeur de l'archive.
- Refus d'un garde (videur, pare-feu, RBAC, ring, budget) : texte explicite nommant le garde et la regle ; jamais un
  succes silencieux.
- Erreur : `result.isError = true` ou objet `{"error": ...}` ; le client lit `.get("result")`, jamais `["result"]`.
- Champ `explanation` : injecte dans le schema de chaque outil, journalise ; il dit pourquoi l'appel est fait.
- Routes HTTP du hub (hors MCP) : inventaire d'autorisation `docs/securite/INVENTAIRE_ROUTES_AUTH_HUB_2026-12-16.md`.
"""


def catalogue() -> list[dict]:
    """Catalogue brut des outils MCP, sans instancier le registre (la methode ne lit pas `self`)."""
    for p in (ROOT, ROOT / "app", ROOT / "tools"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from forge_mcp_registry import ToolRegistry

    return ToolRegistry._raw_tool_catalog(None)


def _cellule(texte) -> str:
    return " ".join(str(texte or "").split()).replace("|", "\\|")


def _type(spec: dict) -> str:
    t = spec.get("type", "")
    if t == "array":
        t = "array<%s>" % (spec.get("items", {}) or {}).get("type", "")
    if "enum" in spec:
        t += " : " + ", ".join("`%s`" % v for v in spec["enum"])
    return _cellule(t or "libre")


def rendre(outils: list[dict]) -> str:
    lignes = [
        "# Reference de l'interface MCP du hub Nokido",
        "",
        "Document GENERE par `tools/forge_reference_interface.py` depuis `ToolRegistry._raw_tool_catalog`"
        " (`app/forge_mcp_registry.py`). Ne pas editer a la main : regenerer.",
        "",
        "%d outils. Les entrees sont decrites par leur schema JSON ; la sortie suit le contrat commun en fin de"
        " document." % len(outils),
        "",
        "## Index",
        "",
    ]
    tries = sorted(outils, key=lambda o: o.get("name", ""))
    lignes += ["- [`%s`](#%s)" % (o["name"], o["name"].lower()) for o in tries]
    for o in tries:
        schema = o.get("inputSchema") or {}
        props = schema.get("properties") or {}
        requis = set(schema.get("required") or [])
        lignes += ["", "## %s" % o["name"], "", _cellule(o.get("description")), ""]
        if not props:
            lignes.append("Aucun parametre.")
            continue
        lignes += ["| Parametre | Type | Requis | Description |", "|---|---|---|---|"]
        for nom in sorted(props, key=lambda n: (n not in requis, n)):
            spec = props[nom] if isinstance(props[nom], dict) else {}
            lignes.append("| `%s` | %s | %s | %s |" % (nom, _type(spec), "oui" if nom in requis else "",
                                                       _cellule(spec.get("description"))))
    lignes += ["", _CONTRAT_SORTIE]
    return "\n".join(lignes) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verifier", action="store_true", help="rc 1 si le document differe du catalogue")
    a = ap.parse_args(argv)
    texte = rendre(catalogue())
    if a.verifier:
        actuel = SORTIE.read_text(encoding="utf-8") if SORTIE.exists() else ""
        if actuel.replace("\r\n", "\n") != texte:
            print("REFERENCE PERIMEE : regenerer %s" % SORTIE.relative_to(ROOT))
            return 1
        print("reference a jour")
        return 0
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(texte, encoding="utf-8", newline="\n")
    print("ecrit %s" % SORTIE.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
