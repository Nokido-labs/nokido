"""NR 01/12 -- digestion DETERMINISTE de veille dans l'organe (forge_watch_agent), sans LLM ni dependance nouvelle.

Decision owner 01/12 « Deterministe + escalade », base technique « existant seul » (scikit-learn, numpy, stdlib) avec
cinq contraintes : (1) taxonomie regex, alias tries par longueur decroissante, re.escape, frontieres compatibles
symboles techniques (., +, -) ; (2) LexRank TF-IDF + iteration de puissance, seuil cosinus, d=0.85, garde lignes
nulles, ordre du document, tie-break deterministe ; (3) MinHash : un blake2b 32 bits par shingle + 128 permutations
universelles numpy uint64 mod (2^31 - 1), graine fixe, signature uint32[128] (512 o) + bandes LSH ; (4) mots-cles
n-grammes (1,2) frequence x position (bonus titre/H2/debut), stopwords FR/EN, dedup unigramme/bigramme ;
(5) NR : determinisme strict sur 2 executions, alias multi-mots/symboles, doc court/vide, doublon Jaccard >= 0.85.
Collage de reference : memoire reference_collage_digestion_deterministe_2026-12-01.
"""
from __future__ import annotations

import numpy as np
import pytest

wa = pytest.importorskip("forge_watch_agent")

ALIAS = {
    "C++": ["C++", "cpp"],
    "Node.js": ["Node.js", "nodejs"],
    "MCP_Serveur": ["MCP server", "serveur MCP"],
    "MCP": ["MCP", "Model Context Protocol"],
    "VLIW": ["VLIW", "very long instruction word"],
}

DOC = (
    "# Merlin : compilateur agentique VLIW\n\n"
    "## Contexte\n\n"
    "Merlin s'appuie sur xDSL pour reecrire l'IR SSA. Le compilateur cible une machine VLIW a cinq moteurs. "
    "Chaque bundle VLIW regroupe des operations independantes. Le cout d'un bundle depend des moteurs occupes. "
    "Un serveur MCP expose le compilateur aux agents. Le MCP server accepte des requetes JSON-RPC. "
    "Les auteurs comparent Merlin a un compilateur C++ classique ecrit avec LLVM. "
    "La recherche d'ordonnancement explore les bundles VLIW par recuit simule. "
    "Les gains mesures atteignent 12 % sur les noyaux de reference. "
    "Node.js sert seulement au tableau de bord, pas au compilateur.\n"
)


def _long(n=60, change=None):
    mots = ["ordonnancement", "bundle", "moteur", "registre", "cycle", "latence", "pipeline", "operande",
            "dependance", "chemin", "critique", "fusion", "noyau", "vecteur", "scalaire"]
    toks = [mots[(i * 7) % len(mots)] + str(i % 11) for i in range(n * 6)]
    if change is not None:
        toks[change] = "remplace"
    return " ".join(toks)


# --- (1) taxonomie regex -------------------------------------------------------------------------------------------

def test_taxonomie_alias_multi_mots_et_symboles():
    concepts = dict(wa.taxonomie_deterministe(DOC, ALIAS))
    assert concepts.get("C++") == 1
    assert concepts.get("Node.js") == 1
    # « MCP server » et « serveur MCP » rattaches au concept long, pas recomptes en « MCP » seul
    assert concepts.get("MCP_Serveur") == 2
    assert "MCP" not in concepts
    assert concepts.get("VLIW") == 4  # titre H1, machine, bundle, bundles


def test_taxonomie_frontieres_techniques():
    alias = {"C++": ["C++"], "MCP": ["MCP"], "Node.js": ["Node.js"]}
    texte = "C+++ n'est pas C++ ; MCPX n'est pas MCP ; Node.jsx n'est pas Node.js ; xC++ non plus."
    assert dict(wa.taxonomie_deterministe(texte, alias)) == {"C++": 1, "MCP": 1, "Node.js": 1}


def test_taxonomie_tri_frequence_puis_alpha():
    texte = "VLIW VLIW cpp MCP"
    assert wa.taxonomie_deterministe(texte, ALIAS) == [("VLIW", 2), ("C++", 1), ("MCP", 1)]


# --- (2) LexRank ---------------------------------------------------------------------------------------------------

def test_lexrank_ordre_du_document_et_borne():
    phrases = wa.lexrank_extractif(DOC, n=3)
    assert 1 <= len(phrases) <= 3
    positions = [DOC.index(p) for p in phrases]
    assert positions == sorted(positions), "restitution dans l'ordre du document"
    assert all(p in DOC for p in phrases), "extractif : phrases verbatim"


def test_lexrank_lignes_nulles_et_egalites():
    # phrases sans token utile (lignes nulles de la matrice) + phrases identiques (egalite de score)
    texte = "!!! ??? ... . Le moteur VLIW calcule. Le moteur VLIW calcule. Le moteur VLIW calcule."
    a = wa.lexrank_extractif(texte, n=2)
    b = wa.lexrank_extractif(texte, n=2)
    assert a == b
    assert all("VLIW" in p for p in a)


# --- (3) MinHash / LSH ---------------------------------------------------------------------------------------------

def test_minhash_signature_forme():
    sig = wa.minhash_signature(_long())
    assert isinstance(sig, np.ndarray) and sig.dtype == np.uint32 and sig.shape == (128,)
    assert sig.nbytes == 512


def test_minhash_doublon_jaccard():
    base = _long()
    assert wa.jaccard_estime(wa.minhash_signature(base), wa.minhash_signature(base)) == 1.0
    proche = _long(change=40)
    assert wa.jaccard_estime(wa.minhash_signature(base), wa.minhash_signature(proche)) >= 0.85
    autre = " ".join("mot%d" % i for i in range(400))
    assert wa.jaccard_estime(wa.minhash_signature(base), wa.minhash_signature(autre)) < 0.3


def test_bandes_lsh_deterministes_et_partagees_par_les_doublons():
    s1 = wa.minhash_signature(_long())
    s2 = wa.minhash_signature(_long(change=40))
    b1, b2 = wa.bandes_lsh(s1), wa.bandes_lsh(s2)
    assert b1 == wa.bandes_lsh(wa.minhash_signature(_long()))
    assert len(b1) == 32 and len(set(b1)) == 32
    assert set(b1) & set(b2), "un quasi-doublon partage au moins une bande"


# --- (4) mots-cles -------------------------------------------------------------------------------------------------

def test_mots_cles_sans_stopwords_ni_redite():
    kw = wa.mots_cles_deterministes(DOC, top=8)
    assert 1 <= len(kw) <= 8
    stop = {"le", "la", "les", "de", "des", "un", "une", "the", "of", "and", "a", "au", "pas"}
    for k in kw:
        assert not set(k.lower().split()) <= stop
    bigrammes = [k for k in kw if " " in k]
    for u in (k for k in kw if " " not in k):
        assert not any(u.lower() in b.lower().split() for b in bigrammes), "unigramme deja porte par un bigramme"
    assert any("vliw" in k.lower() for k in kw), "le terme du titre et du H1 remonte"


# --- (5) determinisme strict + doc court/vide ----------------------------------------------------------------------

def test_determinisme_strict_deux_executions():
    for _ in range(2):
        assert wa.taxonomie_deterministe(DOC, ALIAS) == wa.taxonomie_deterministe(DOC, ALIAS)
        assert wa.lexrank_extractif(DOC, n=4) == wa.lexrank_extractif(DOC, n=4)
        assert wa.mots_cles_deterministes(DOC) == wa.mots_cles_deterministes(DOC)
        assert np.array_equal(wa.minhash_signature(DOC), wa.minhash_signature(DOC))


@pytest.mark.parametrize("texte", ["", "   ", "VLIW", "un mot."])
def test_doc_court_ou_vide_sans_exception(texte):
    assert isinstance(wa.taxonomie_deterministe(texte, ALIAS), list)
    assert isinstance(wa.lexrank_extractif(texte, n=4), list)
    assert isinstance(wa.mots_cles_deterministes(texte), list)
    sig = wa.minhash_signature(texte)
    assert sig.shape == (128,) and sig.dtype == np.uint32
    if not texte.strip():
        assert wa.lexrank_extractif(texte) == [] and wa.mots_cles_deterministes(texte) == []
