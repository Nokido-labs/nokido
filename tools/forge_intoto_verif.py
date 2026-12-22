# -*- coding: utf-8 -*-
"""Verificateur de layout/links in-toto (in-toto Specification v1.0.0, §4.3-4.4, §5.2 etapes 1-5) -- lot C7.
Couleur d'organe : `__FORGE_COLOR__` ci-dessous (qualite/build/spec).

Cote CLIENT de la chaine in-toto dont Nokido possede deja l'autre moitie :
  - emission des links : `tools/forge_ci_reference.py::generer_link_intoto` (INTOTO-SEP-001, lot C3) ;
  - enveloppe et signature : `app/forge_signature_hub.py::emettre_dsse` / `verifier_dsse_detail` (DSSE, lot C3).
Ce module n'ajoute AUCUN mecanisme de signature : il lit le layout et les links que ces organes produisent et
applique la verification. `app/forge_delivery_integrity.py::auditer_chaine_attestations` audite des statements
(E2..E6) et non un layout : il n'est pas etendu ici (contrats distincts).

Hors perimetre : qui a le droit de faire signer un layout par la cle TPM du proprietaire = INTOTO-KEYAUTHZ-001 (lot C9).
Ici la cle publique du proprietaire est DONNEE par l'appelant (racine de confiance du client, §5.2 (1)).

Points d'entree :
  verifier_layout(env_layout, jwks_proprietaire, *, maintenant)            -> {ok, layout, motifs}
  verifier_chaine(env_layout, jwks_proprietaire, links, *, maintenant, executer) -> {ok, motifs, avertissements, ...}
  appliquer_regles(regles, cote, materials, products, liens, *, etape)     -> [motifs]
Aucune exception n'est levee vers l'appelant pour une entree invalide : tout ecart est un motif nomme.
"""
from __future__ import annotations

import hashlib
import subprocess
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, Callable, Optional

try:
    from nokido_agent.app import forge_signature_hub as sh
except ImportError:
    from app import forge_signature_hub as sh
__FORGE_COLOR__ = "qualite/build/spec : verificateur client in-toto (layout, links, regles, inspections) -- lot C7"

CHAMPS_LAYOUT = ("_type", "expires", "keys", "steps", "inspect")   # + `readme` optionnel (§4.3)
OPERATEURS = ("MATCH", "ALLOW", "DISALLOW", "REQUIRE", "CREATE", "DELETE", "MODIFY")   # §4.3.3


# ── outils ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def _instant(valeur: Any) -> Optional[datetime]:
    if not isinstance(valeur, str) or not valeur.strip():
        return None
    texte = valeur.strip()
    if texte.endswith("Z"):
        texte = texte[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(texte)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _liste_str(valeur: Any) -> bool:
    return isinstance(valeur, list) and all(isinstance(x, str) for x in valeur)


def _analyser_regle(regle: Any) -> Optional[dict]:
    """Regle §4.3.3 sous forme de liste de jetons -> dict, ou None si malformee."""
    if not _liste_str(regle) or len(regle) < 2 or regle[0] not in OPERATEURS:
        return None
    op, motif = regle[0], regle[1]
    if op != "MATCH":
        return {"op": op, "motif": motif} if len(regle) == 2 else None
    # MATCH <pattern> [IN <src>] WITH (MATERIALS|PRODUCTS) [IN <dst>] FROM <step>
    r, i, src, dst = regle, 2, "", ""
    if i + 1 < len(r) and r[i] == "IN":
        src, i = r[i + 1], i + 2
    if i + 1 >= len(r) or r[i] != "WITH" or r[i + 1] not in ("MATERIALS", "PRODUCTS"):
        return None
    cote, i = r[i + 1].lower(), i + 2
    if i + 1 < len(r) and r[i] == "IN":
        dst, i = r[i + 1], i + 2
    if i + 2 != len(r) or r[i] != "FROM" or not r[i + 1]:
        return None
    return {"op": op, "motif": motif, "src": src, "dst": dst, "cote": cote, "etape": r[i + 1]}


def _prefixe(p: str) -> str:
    return (p.rstrip("/") + "/") if p else ""


# ── INTOTO-RULES-001 ─────────────────────────────────────────────────────────────────────────────────────────────────

def appliquer_regles(regles: Any, cote: str, materials: dict, products: dict, liens: dict, *,
                     etape: str) -> list:
    """Applique en SEQUENCE les regles d'artefacts (§4.3.3) a la file des materiaux ou produits d'une etape.

    Chaque artefact est consomme par la premiere regle qui l'admet (MATCH a hash egal, ALLOW, CREATE, DELETE,
    MODIFY) ; DISALLOW echoue sur tout artefact encore en file ; REQUIRE exige la presence dans l'ensemble complet.
    `liens` : {nom_etape: {"materials": {...}, "products": {...}}} des etapes deja verifiees (cible des MATCH)."""
    materials = materials if isinstance(materials, dict) else {}
    products = products if isinstance(products, dict) else {}
    complet = materials if cote == "materials" else products
    file = dict(complet)
    motifs: list = []
    if not isinstance(regles, list):
        return ["regle_malformee:%s:%s:liste" % (etape, cote)]
    for idx, brute in enumerate(regles):
        r = _analyser_regle(brute)
        if r is None:
            motifs.append("regle_malformee:%s:%s:%d" % (etape, cote, idx))
            continue
        op, motif = r["op"], r["motif"]
        if op == "REQUIRE":
            if not any(fnmatchcase(n, motif) for n in complet):
                motifs.append("regle_require:%s:%s:%s" % (etape, cote, motif))
            continue
        if op == "DISALLOW":
            for n in sorted(n for n in file if fnmatchcase(n, motif)):
                motifs.append("regle_disallow:%s:%s:%s" % (etape, cote, n))
            continue
        consommes = []
        for n in file:
            if op == "MATCH":
                src = _prefixe(r["src"])
                if not n.startswith(src):
                    continue
                rel = n[len(src):]
                if not fnmatchcase(rel, motif):
                    continue
                cible = (liens.get(r["etape"]) or {}).get(r["cote"]) or {}
                if cible.get(_prefixe(r["dst"]) + rel) == file[n]:
                    consommes.append(n)
                continue
            if not fnmatchcase(n, motif):
                continue
            if op == "ALLOW" \
                    or (op == "CREATE" and n not in materials) \
                    or (op == "DELETE" and n not in products) \
                    or (op == "MODIFY" and n in materials and n in products and materials[n] != products[n]):
                consommes.append(n)
        for n in consommes:
            file.pop(n, None)
    return motifs


# ── INTOTO-LAYOUT-001 / LAYOUT-EXP-001 / LAYOUT-FIELDS-001 / STEP-001 / INSPECT-001 (schema) ─────────────────────────

def _verifier_schema(layout: dict, maintenant: datetime) -> list:
    motifs: list = []
    for champ in CHAMPS_LAYOUT:
        if champ not in layout:
            motifs.append("champ_manquant:%s" % champ)
    if "_type" in layout and layout.get("_type") != "layout":
        motifs.append("type_invalide:%r" % (layout.get("_type"),))
    if "readme" in layout and not isinstance(layout.get("readme"), str):
        motifs.append("readme_invalide")

    if "expires" in layout:
        instant = _instant(layout.get("expires"))
        if instant is None:
            motifs.append("expires_illisible")
        elif instant <= maintenant:
            motifs.append("layout_expire")   # §4.3 : « Clients MUST NOT trust an expired file »

    keys = layout.get("keys")
    if "keys" in layout and (not isinstance(keys, dict) or not keys):
        motifs.append("keys_invalide")
        keys = {}
    keys = keys if isinstance(keys, dict) else {}
    for kid, jwk in keys.items():
        if not isinstance(jwk, dict) or "d" in jwk:
            motifs.append("cle_non_publique:%s" % kid)
        elif sh.empreinte_jwk(jwk) != kid:
            motifs.append("keyid_incoherent:%s" % kid)

    noms_vus: set = set()

    def _nom(element: Any, rang: str) -> Optional[str]:
        nom = element.get("name") if isinstance(element, dict) else None
        if not isinstance(nom, str) or not nom.strip():
            motifs.append("nom_absent:%s" % rang)
            return None
        if nom in noms_vus:
            motifs.append("nom_etape_repete:%s" % nom)   # §4.3.1 : NAME MUST not repeat
        noms_vus.add(nom)
        return nom

    def _regles(element: dict, nom: str) -> None:
        for cle in ("expected_materials", "expected_products"):
            regles = element.get(cle, [])
            if not isinstance(regles, list):
                motifs.append("regle_malformee:%s:%s:liste" % (nom, cle))
                continue
            for idx, r in enumerate(regles):
                if _analyser_regle(r) is None:
                    motifs.append("regle_malformee:%s:%s:%d" % (nom, cle, idx))

    steps = layout.get("steps")
    if "steps" in layout and not isinstance(steps, list):
        motifs.append("steps_invalide")
    for i, st in enumerate(steps if isinstance(steps, list) else []):
        nom = _nom(st, "steps[%d]" % i)
        if nom is None:
            continue
        pubkeys = st.get("pubkeys")
        if not _liste_str(pubkeys) or not pubkeys:
            motifs.append("pubkeys_absents:%s" % nom)
            pubkeys = []
        elif len(set(pubkeys)) != len(pubkeys):
            motifs.append("pubkey_repetee:%s" % nom)
        if any(k not in keys for k in pubkeys):
            motifs.append("pubkey_non_declaree:%s" % nom)
        seuil = st.get("threshold")
        if not isinstance(seuil, int) or isinstance(seuil, bool) or seuil < 1 or seuil > max(1, len(set(pubkeys))):
            motifs.append("threshold_invalide:%s" % nom)
        if "expected_command" in st and not _liste_str(st.get("expected_command")):
            motifs.append("expected_command_invalide:%s" % nom)
        _regles(st, nom)

    inspect = layout.get("inspect")
    if "inspect" in layout and not isinstance(inspect, list):
        motifs.append("inspect_invalide")
    for i, ins in enumerate(inspect if isinstance(inspect, list) else []):
        nom = _nom(ins, "inspect[%d]" % i)
        if nom is None:
            continue
        if not _liste_str(ins.get("run")) or not ins.get("run"):
            motifs.append("run_absent:%s" % nom)
        _regles(ins, nom)
    return motifs


def verifier_layout(env_layout: Any, jwks_proprietaire: dict, *, maintenant: Optional[datetime] = None) -> dict:
    """§5.2 (1)-(2) : signature du layout par la cle du PROPRIETAIRE (DSSE), puis schema et expiration.
    Un layout nu (non enveloppe) n'est jamais accepte."""
    maintenant = maintenant or datetime.now(timezone.utc)
    if not isinstance(env_layout, dict) or "payloadType" not in env_layout or "signatures" not in env_layout:
        return {"ok": False, "layout": None, "motifs": ["layout_non_signe"]}
    det = sh.verifier_dsse_detail(env_layout, jwks_proprietaire, payload_type_attendu=sh.DSSE_PAYLOAD_TYPE_INTOTO)
    if not det.get("ok"):
        return {"ok": False, "layout": None, "motifs": ["signature_layout:%s" % det.get("motif")]}
    layout = det["charge"]
    motifs = _verifier_schema(layout, maintenant)
    return {"ok": not motifs, "layout": layout, "motifs": motifs, "avertissements": _avert_disallow_final(layout)}


def _avert_disallow_final(layout: dict) -> list:
    """§4.3.3.1 « generally recommended » (SHOULD) : chaque liste de regles finit par DISALLOW * -> avertissement."""
    out = []
    for groupe in ("steps", "inspect"):
        for el in layout.get(groupe) or []:
            if not isinstance(el, dict):
                continue
            for cle in ("expected_materials", "expected_products"):
                regles = el.get(cle) or []
                if isinstance(regles, list) and (not regles or regles[-1] != ["DISALLOW", "*"]):
                    out.append("sans_disallow_final:%s:%s" % (el.get("name"), cle))
    return out


# ── INTOTO-INSPECT-001 : execution par defaut ────────────────────────────────────────────────────────────────────────

def _empreintes(dossier: Path) -> dict:
    out = {}
    for p in sorted(dossier.rglob("*")):
        if p.is_file():
            out[p.relative_to(dossier).as_posix()] = {"sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    return out


def executer_inspection(inspection: dict, dossier: Optional[Path] = None, delai: float = 600.0) -> dict:
    """Execute `run` (sans shell) dans `dossier` ; materiaux = empreintes avant, produits = empreintes apres."""
    base = Path(dossier) if dossier else Path.cwd()
    avant = _empreintes(base)
    try:
        rc = subprocess.run(list(inspection["run"]), cwd=str(base), capture_output=True, timeout=delai,
                            shell=False).returncode
    except (OSError, subprocess.SubprocessError) as e:
        return {"rc": -1, "materials": avant, "products": {}, "erreur": type(e).__name__}
    return {"rc": rc, "materials": avant, "products": _empreintes(base)}


# ── INTOTO-VERIFY-001 (§5.2 etapes 1-5) ──────────────────────────────────────────────────────────────────────────────

def _charger_links(layout: dict, links: list, motifs: list, avertissements: list) -> tuple:
    """§5.2 (3)-(4) : cles des fonctionnaires = `keys` du layout restreintes aux `pubkeys` de l'etape ; chaque link
    verifie par DSSE ; seuil compte en keyids DISTINCTS ; links d'une meme etape concordants."""
    liens: dict = {}
    valides: dict = {}
    for st in layout["steps"]:
        nom = st["name"]
        jwks_etape = {k: layout["keys"][k] for k in st["pubkeys"]}
        kids: list = []
        charges: list = []
        for env in links or []:
            det = sh.verifier_dsse_detail(env, jwks_etape, payload_type_attendu=sh.DSSE_PAYLOAD_TYPE_INTOTO)
            if not det.get("ok"):
                continue
            charge = det["charge"]
            if charge.get("_type") != "link" or charge.get("name") != nom:
                continue
            nouveaux = [s["keyid"] for s in det["signatures_valides"] if s["keyid"] not in kids]
            if nouveaux:
                kids.extend(nouveaux)
                charges.append(charge)
        valides[nom] = kids
        if len(kids) < st["threshold"]:
            motifs.append("seuil_links_non_atteint:%s:%d/%d" % (nom, len(kids), st["threshold"]))
            continue
        ref = charges[0]
        if any(c.get("materials") != ref.get("materials") or c.get("products") != ref.get("products")
               for c in charges[1:]):
            motifs.append("links_discordants:%s" % nom)
            continue
        attendue = st.get("expected_command")
        if attendue is not None and any(list(c.get("command") or []) != attendue for c in charges):
            # §4.3.1 : expected_command n'est PAS un controle de securite -> avertissement seulement
            avertissements.append("ecart_commande:%s" % nom)
        liens[nom] = {"materials": dict(ref.get("materials") or {}), "products": dict(ref.get("products") or {})}
    return liens, valides


def verifier_chaine(env_layout: Any, jwks_proprietaire: dict, links: list, *, maintenant: Optional[datetime] = None,
                    executer: Optional[Callable[[dict], dict]] = None) -> dict:
    """Verification finale par le client (§5.2 etapes 1-5 relues ; la suite de §5.2 n'est pas couverte).

    Ordre : layout signe + schema + expiration -> links (signature, seuil, concordance) -> regles d'artefacts des
    etapes -> inspections dans l'ordre (rc != 0 = arret, les suivantes ne sont pas lancees) et leurs regles.
    Toute etape en echec arrete la suite : rien n'est execute sur une chaine deja refusee."""
    res = {"ok": False, "motifs": [], "avertissements": [], "etapes_verifiees": [], "links_valides": {},
           "inspections_executees": []}
    lay = verifier_layout(env_layout, jwks_proprietaire, maintenant=maintenant)
    if not lay["ok"]:
        res["motifs"] = lay["motifs"]
        return res
    layout = lay["layout"]
    motifs, avert = res["motifs"], res["avertissements"]
    avert.extend(lay["avertissements"])

    liens, res["links_valides"] = _charger_links(layout, links, motifs, avert)
    if motifs:
        return res

    for st in layout["steps"]:
        lien = liens[st["name"]]
        for cote, cle in (("materials", "expected_materials"), ("products", "expected_products")):
            motifs.extend(appliquer_regles(st.get(cle, []), cote, lien["materials"], lien["products"], liens,
                                           etape=st["name"]))
        res["etapes_verifiees"].append(st["name"])
    if motifs:
        return res

    executer = executer or executer_inspection
    for ins in layout["inspect"]:
        nom = ins["name"]
        res["inspections_executees"].append(nom)
        try:
            sortie = executer(ins) or {}
        except Exception as e:  # noqa: BLE001 -- un executeur qui casse = inspection en echec, jamais un succes
            sortie = {"rc": -1, "erreur": type(e).__name__}
        rc = sortie.get("rc")
        if rc != 0:
            motifs.append("inspection_echec:%s:rc=%s" % (nom, rc))
            return res
        liens[nom] = {"materials": dict(sortie.get("materials") or {}), "products": dict(sortie.get("products") or {})}
        for cote, cle in (("materials", "expected_materials"), ("products", "expected_products")):
            motifs.extend(appliquer_regles(ins.get(cle, []), cote, liens[nom]["materials"], liens[nom]["products"],
                                           liens, etape=nom))
        if motifs:
            return res

    res["ok"] = True
    return res
