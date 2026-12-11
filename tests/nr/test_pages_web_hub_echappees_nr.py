# -*- coding: utf-8 -*-
"""NR -- les pages postal.html et rag_dashboard.html echappent les champs qu'elles ne produisent pas (revue du
2026-11-13, durcissement apres instruction).

L'instruction de la revue n'a PAS prouve d'injection depuis la publication publique : `/api/events/publish`
n'accepte l'anonyme qu'en boucle locale, et postal.html echappe deja tout champ venu des evenements. Mais trois
champs du registre `/api/agents` (role, ring, canal) et le nom de domaine du tableau RAG partaient dans innerHTML
sans echappement : leur innocuite tenait a la provenance du jour (registre des fournisseurs, instantane health),
pas a la page. Une page qui insere du HTML n'a pas a croire sa source.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POSTAL = (ROOT / "app" / "web_hub" / "postal.html").read_text(encoding="utf-8")
RAG = (ROOT / "app" / "web_hub" / "rag_dashboard.html").read_text(encoding="utf-8")


def _interpolations(src):
    return re.findall(r"\$\{([^{}]*)\}", src)


def test_postal_echappe_role_ring_et_canal_du_registre():
    brutes = [e for e in _interpolations(POSTAL)
              if re.search(r"\.(role|ring|ch)\b", e) and not e.strip().startswith("esc(")]
    assert not brutes, brutes


def test_rag_dashboard_echappe_les_noms_de_domaine_et_la_source():
    assert re.search(r"function esc\(", RAG), "rag_dashboard.html n'a pas de fonction d'echappement"
    brutes = [e for e in _interpolations(RAG)
              if re.search(r"\bx\.name\b", e) and not e.strip().startswith("esc(")]
    assert not brutes, brutes
    assert "'Age · '+d.source" not in RAG, "la source de l'instantane entre sans echappement"
