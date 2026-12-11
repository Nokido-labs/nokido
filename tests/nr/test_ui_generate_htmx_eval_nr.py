# -*- coding: utf-8 -*-
"""NR : la sortie LLM de /ui/generate ne garde aucune porte d'evaluation HTMX.

Relecture du 2026-11-13 (audit externe v0.21.0, constat S2). L'assainisseur a liste blanche
conservait toute la famille hx-* sauf hx-on* ; or HTMX evalue du JavaScript par hx-vars, par
le prefixe js: de hx-vals / hx-headers / hx-request, et par le filtre entre crochets de
hx-trigger. Les attributs HTMX declaratifs restent admis.
"""
import pytest

from app.web_hub.ui_generate import _sanitize_html

_JS = "java" + "script:"

HOSTILES = [
    ('<div hx-vars="a:1" hx-get="/api/x">v</div>', "hx-vars"),
    ('<div hx-vals="js:{a:1}" hx-get="/api/x">v</div>', "hx-vals"),
    ('<div hx-vals=" JS : {a:1}" hx-get="/api/x">v</div>', "hx-vals"),
    ('<div hx-headers="%s{a:1}" hx-get="/api/x">v</div>' % _JS, "hx-headers"),
    ('<div hx-request="js: {timeout: 1}" hx-get="/api/x">v</div>', "hx-request"),
    ('<div hx-trigger="click[1==1]" hx-get="/api/x">v</div>', "hx-trigger"),
]


@pytest.mark.parametrize("charge, attribut", HOSTILES)
def test_porte_d_evaluation_htmx_retiree(charge, attribut):
    sortie = _sanitize_html(charge).lower()
    assert attribut not in sortie
    assert 'hx-get="/api/x"' in sortie, "l'attribut declaratif voisin doit rester"


def test_htmx_declaratif_conserve():
    sain = '<div hx-get="/api/x" hx-trigger="click delay:200ms" hx-vals=\'{"a": 1}\' hx-target="#r">ok</div>'
    sortie = _sanitize_html(sain)
    for attendu in ('hx-get="/api/x"', 'hx-trigger="click delay:200ms"', "hx-vals=", 'hx-target="#r"'):
        assert attendu in sortie
    assert ">ok</div>" in sortie


ALPINE = [
    '<div x-data="{a: 1}" class="c">v</div>',
    '<div x-init="f()" class="c">v</div>',
    '<button @click="f()" class="c">v</button>',
    '<a :href="u" class="c">v</a>',
    '<span x-text="t" class="c">v</span>',
    '<div x-on:click="f()" class="c">v</div>',
]


@pytest.mark.parametrize("charge", ALPINE)
def test_directive_alpine_retiree(charge):
    """Decision owner du 2026-11-13 : une directive Alpine evalue du JavaScript ecrit par le
    modele ; elle ne traverse plus l'assainisseur. Le reste de l'element est conserve."""
    sortie = _sanitize_html(charge)
    for marque in ("x-", "@click", ":href"):
        assert marque not in sortie, "directive Alpine conservee : %r" % sortie
    assert 'class="c"' in sortie and ">v<" in sortie
