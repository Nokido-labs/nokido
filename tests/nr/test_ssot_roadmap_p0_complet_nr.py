# -*- coding: utf-8 -*-
"""NR — le SSoT publie TOUS les P0 que son propre decompte compte comme NON CLOS.

LE DEFAUT MESURE (audit job_4bacf04af4a6, 2026-11-16)
====================================================
`docs/roadmap_state.json` expose `P0 = []` alors que le meme fichier publie
`roadmap_decompte` qui compte **9 P0 NON CLOS** dans son perimetre. Deux lectures
divergentes du MEME tableau noir :

  - `decompte_roadmap` lit les zones `architecture_rules` + `roadmap` +
    `active_bugs`, SANS filtre de categorie, motif `P[0-3]_` / alias / en-tete
    `P0:` ;
  - `_roadmap_build_doc` ne lisait que `architecture_rules` avec
    `category="roadmap"` (limit 200) et n'acceptait qu'un en-tete `P0:` ou une
    cle `roadmap_p0_*`.

Consequence : un P0 porte par la zone `roadmap` (JSON ROADMAP_ITEM, sa priorite
est le champ `prio`) ou par une cle `P0_*` d'une autre categorie etait COMPTE
mais JAMAIS PUBLIE. Le SSoT annoncait « rien en P0 » a cote d'un decompte qui
disait le contraire — un mensonge par omission, pas une liste vide honnete.

LE CONTRAT
==========
Les listes P0/P1/P2 sont derivees du MEME perimetre que `decompte_roadmap`
(une seule iteration partagee, `iter_roadmap_items`). Un item n'en sort que
s'il est PROUVE clos : liste BLANCHE via `etat_roadmap_fin`, `CLOS` seul.
`SANS_MARQUEUR` et un etat inconnu restent VISIBLES (liste blanche, jamais
noire). Le plafond continue de dire « N autre(s) non affiche(s) » en NOMMANT
les cles, et l'inventaire `roadmap_cles` rend le plafond reversible.

Tableau noir JETABLE (double de `read_zone`) : aucune base vivante touchee.
"""

import json
import re
import sys
import types

import pytest

from app import forge_ssot_maintainer as M

ZONES = ("architecture_rules", "roadmap", "active_bugs")

# Motif d'entree dans la roadmap pour la zone architecture_rules : une cle qui se
# NOMME roadmap, ou un en-tete de priorite. Les autres zones sont roadmap par
# construction (c'est la regle que `decompte_roadmap` documente).
_MOTIF_CLE = re.compile(r"^(?:P[0-3]|roadmap|bug|chantier)[_\-]", re.I)
_MOTIF_TETE = re.compile(r"^\s*P[0-3]\s*[:\-]")


@pytest.fixture
def bac(monkeypatch, tmp_path):
    """Pose un tableau noir factice ET isole le doc du state.json reel."""
    monkeypatch.setattr(M, "ROOT", tmp_path)
    monkeypatch.setattr(M, "_ROADMAP_ALIAS_PATH", tmp_path / "alias_absent.json")

    def poser(zones):
        faux = types.ModuleType("nokido_agent.app.forge_swarm_blackboard")
        # `category` non nul -> [] : c'est exactement le filtre qui affamait le doc.
        faux.read_zone = (
            lambda zone, *, category=None, min_trust=None, limit=200, key=None,
            key_prefix=None: list(zones.get(zone, []) if category is None else [])
        )
        monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_swarm_blackboard", faux)
        return zones

    return poser


def _item(cle, etat, prio, titre):
    """Valeur ROADMAP_ITEM telle que la zone `roadmap` la porte (champ `prio`)."""
    return {"key": cle, "value": json.dumps(
        {"intent": "ROADMAP_ITEM", "etat": etat, "prio": prio, "titre": titre},
        ensure_ascii=False)}


def _priorite(cle, texte):
    """Oracle LOCAL de la priorite : declaration explicite, puis cle. "" si muette."""
    t = texte or ""
    if t.lstrip().startswith("{"):
        try:
            obj = json.loads(t)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            p = str(obj.get("prio") or obj.get("priorite") or "").strip().upper()
            if re.fullmatch(r"P[0-3]", p):
                return p
    m = re.match(r"^\s*(P[0-3])\s*[:\-]", t)
    if m:
        return m.group(1).upper()
    m = re.match(r"^(P[0-3])[_\-]", cle or "", re.I)
    if m:
        return m.group(1).upper()
    m = re.match(r"^roadmap[_\-]?(P[0-3])", cle or "", re.I)
    return m.group(1).upper() if m else ""


def _p0_non_clos(zones):
    """Perimetre RESTITUE INDEPENDAMMENT du code corrige (oracle du contrat).

    Memes regles que `decompte_roadmap` : zones sans filtre de categorie, fait
    PERMANENT exclu, zone architecture_rules soumise au motif, et seul `CLOS`
    (`etat_roadmap_fin`) sort un item.
    """
    out = set()
    for zone in ZONES:
        for f in zones.get(zone, []):
            if not isinstance(f, dict):
                continue
            cle = f.get("key") or ""
            txt = f.get("value") or f.get("fact") or ""
            if M._marqueur_roadmap(txt).startswith("PERMANENT"):
                continue
            if zone == "architecture_rules" and not (
                    _MOTIF_CLE.match(cle) or _MOTIF_TETE.match(txt)):
                continue
            if M.etat_roadmap_fin(txt) == "CLOS":
                continue
            if cle and _priorite(cle, txt) == "P0":
                out.add(cle)
    return out


def _cles(doc, prio):
    """Inventaire des cles exposees pour une priorite.

    Acces TOLERANT : avant le correctif, `roadmap_cles` n'existe pas ; le NR doit
    alors echouer par ASSERTION sur la liste exposee (vide), jamais par KeyError
    sur un champ neuf -- sinon le RED ne prouve pas le defaut (verif 16/11,
    job_08e14bd2be47 : 6 rouges KeyError 'roadmap_cles', RED invalide).
    """
    return list((doc.get("roadmap_cles") or {}).get(prio) or [])


def _autres(entrees):
    """Cles nommees par la ligne de plafond (« … N autre(s) … bb:.../{k1, k2} »)."""
    lignes = [e for e in entrees if e.startswith("\u2026")]
    assert len(lignes) <= 1, "plusieurs lignes de plafond : %r" % (lignes,)
    if not lignes:
        return []
    m = re.search(r"\{([^}]*)\}", lignes[0])
    assert m, "la ligne de plafond ne NOMME aucune cle : %r" % (lignes[0],)
    return [c.strip() for c in m.group(1).split(",") if c.strip()]


def test_roadmap_item_zone_roadmap_prio_p0_est_publie(bac):
    """Cas 1 : la zone `roadmap` porte des ROADMAP_ITEM ; leur prio est le champ `prio`."""
    bac({"roadmap": [_item("rm_p0", "A_FAIRE", "P0", "item roadmap a faire")]})
    doc = M._roadmap_build_doc()
    assert any("item roadmap a faire" in e for e in doc["roadmap"]["P0"]), doc["roadmap"]["P0"]
    assert _cles(doc, "P0") == ["rm_p0"], doc["roadmap"]


def test_cle_p0_d_une_autre_categorie_est_publiee(bac):
    """Cas 2 : une cle P0_* d'une categorie AUTRE que roadmap etait comptee, jamais publiee."""
    bac({"architecture_rules": [
        {"key": "P0_partiel_autre_categorie", "value": "[PARTIEL] moitie faite",  # gitleaks:allow
         "category": "moteur"},
    ]})
    doc = M._roadmap_build_doc()
    assert any("moitie faite" in e for e in doc["roadmap"]["P0"]), doc["roadmap"]["P0"]
    assert _cles(doc, "P0") == ["P0_partiel_autre_categorie"], doc["roadmap"]


def test_p0_clos_sort_mais_reste_adressable(bac):
    """Cas 3 : seul CLOS sort de la liste — et il reste dans l'inventaire des clos."""
    bac({"architecture_rules": [
        {"key": "P0_clos", "value": "P0: [CLOS le 2026-11-01] livrable rendu"},
    ]})
    doc = M._roadmap_build_doc()
    assert "P0_clos" not in _cles(doc, "P0"), doc["roadmap"]
    assert not any("livrable rendu" in e for e in doc["roadmap"]["P0"]), (
        "un P0 CLOS est republie comme du travail : %r" % (doc["roadmap"]["P0"],))
    clos = [c for c in doc["roadmap_clos"] if c.get("priorite") == "P0"]
    assert [c["cle"] for c in clos] == ["P0_clos"] and clos[0]["etat"] == "CLOS", clos


def test_p0_sans_marqueur_reste_visible(bac):
    """Cas 4 : liste BLANCHE. L'absence de marqueur n'est pas une preuve de cloture."""
    bac({"architecture_rules": [{"key": "P0_muet", "value": "P0: sans marqueur du tout"}]})
    doc = M._roadmap_build_doc()
    assert any("sans marqueur du tout" in e for e in doc["roadmap"]["P0"]), doc["roadmap"]["P0"]
    assert _cles(doc, "P0") == ["P0_muet"], doc["roadmap"]


def test_invariant_de_completude_p0(bac):
    """Le coeur du correctif : perimetre du decompte == cles P0 exposees.

    Jeu mixte : un P0 de chaque zone, un CLOS, un SANS_MARQUEUR, un P0 d'une autre
    categorie, et des P1/P2/P3 qui ne doivent PAS fuiter en P0.
    """
    zones = bac({
        "architecture_rules": [
            {"key": "P0_partiel", "value": "[PARTIEL] moitie faite", "category": "moteur"},
            {"key": "P0_clos", "value": "P0: [CLOS le 2026-11-01] rendu"},
            {"key": "P0_muet", "value": "P0: etat inconnu"},
            {"key": "regle_perm", "value": "[PERMANENT] consigne permanente"},
            {"key": "P1_autre", "value": "[OUVERT] pas P0"},
            {"key": "P2_autre", "value": "[EN COURS] pas P0"},
            {"key": "P3_autre", "value": "[A FAIRE] pas P0"},
        ],
        "roadmap": [
            _item("rm_p0", "A_FAIRE", "P0", "item roadmap a faire"),
            _item("rm_p0_partiel", "PARTIEL", "P0", "item roadmap partiel"),
            _item("rm_p1", "OUVERT", "P1", "item roadmap p1"),
        ],
        "active_bugs": [
            {"key": "P0_bug_actif", "value": "[OUVERT] bug ouvert"},
            {"key": "bug_sans_prio", "value": "[OUVERT] pas de priorite"},
        ],
    })
    doc = M._roadmap_build_doc()
    attendu = _p0_non_clos(zones)
    assert attendu == {"P0_partiel", "P0_muet", "P0_bug_actif", "rm_p0", "rm_p0_partiel"}, attendu
    assert set(_cles(doc, "P0")) == attendu, doc.get("roadmap_cles")
    assert doc["roadmap_decompte"]["total"] == len(attendu) + 6, doc["roadmap_decompte"]
    assert not (set(_cles(doc, "P1")) & attendu)
    assert not (set(_cles(doc, "P2")) & attendu)


def test_plafond_dit_les_cles_et_n_en_perd_aucune(bac):
    """Cas 5 : 15 P0 ouverts -> 10 affiches + 5 cles nommees, aucune perdue."""
    bac({"roadmap": [_item("k%02d" % i, "A_FAIRE", "P0", "item %02d" % i) for i in range(15)]})
    doc = M._roadmap_build_doc()
    entrees = doc["roadmap"]["P0"]
    affiches = [e for e in entrees if not e.startswith("\u2026")]
    cles_autres = _autres(entrees)
    assert len(affiches) == 10, entrees
    assert [e for e in affiches] == ["item %02d" % i for i in range(10)], affiches
    assert cles_autres == ["k%02d" % i for i in range(10, 15)], cles_autres
    cles = _cles(doc, "P0")
    assert cles == ["k%02d" % i for i in range(15)], cles
    assert set(cles[:10]) | set(cles_autres) == set(cles), "une cle P0 a disparu entre liste et plafond"
    assert set(cles) == _p0_non_clos({"roadmap": [
        _item("k%02d" % i, "A_FAIRE", "P0", "item %02d" % i) for i in range(15)]})
