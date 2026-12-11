"""hub_shell_html.py — Coquille « Hub Nokido PC » (portail unifie :7400).

Port server-rendered (Alpine + nokido.css) de la maquette React
design_handoff_nokido/ui_kits/hub/. Phase 1 + C2-deep : utilise les PRIMITIVES
du design-system (laforge-components.css) — `.lf-module` (tuiles), `.lf-gauge`
(souverainete), `.lf-prov` (provenance), `.lf-power` (curseur) — au lieu de CSS
hand-rolled. N6 (23/11) : plus de sidebar propre -- un seul menu (nav_commune) ; le
chrome (bandeau console, vitaux, onglets) vient des classes .nk-* de nokido.css.

Accueil = grille de modules via render_modules. Section G (23/11) : Cap, Federation,
Persona et Souverainete lisent des sources MESUREES (app/web_hub/hub_vues.py) ; Maison
lit les memes API que /maison. NR execute : tests/nr/test_hub_vues_execute_nr.py.
Assets 100% locaux (souverain) : nokido.css + lucide + alpine.
"""
from __future__ import annotations

import html
from typing import Any

from app.web_hub.nav_commune import render_nav_tiles

# Vues de la coquille, adressables par `/hub?view=<vue>` (N6). Onglets, jamais une 2e colonne.
HUB_VIEWS = ("accueil", "cap", "federation", "maison", "persona", "souverainete")

_BOLT = (
    '<svg width="26" height="26" viewBox="0 0 64 64" fill="none" style="flex-shrink:0">'
    '<defs><linearGradient id="lfBolt" x1="26" y1="12" x2="40" y2="40" gradientUnits="userSpaceOnUse">'
    '<stop offset="0" stop-color="#FFE070"/><stop offset="1" stop-color="#FFC22D"/></linearGradient></defs>'
    '<g stroke="#15121F" stroke-width="2.4" stroke-linejoin="round">'
    '<path d="M6 35 L20 31 H48 q4 0 4 3.5 Q52 39 47 39 H39 q-3 0 -4 3 l-1.5 3 H27 q-1 -3 -4 -3 H15 Q6 42 6 35 Z" fill="#9A90BC"/>'
    '<path d="M28 45 h8 l-1.5 5 h-5 Z" fill="#6F6498"/>'
    '<path d="M17 50 H47 l3 6 H14 Z" fill="#9A90BC"/></g>'
    '<g><rect x="4" y="29" width="23" height="5" rx="2.5" fill="#C77D4A" stroke="#15121F" stroke-width="2.4" stroke-linejoin="round"/>'
    '<rect x="25" y="21" width="11" height="21" rx="3" fill="#B7BCD2" stroke="#15121F" stroke-width="2.4" stroke-linejoin="round"/>'
    '<rect x="27.5" y="24" width="5.5" height="6" rx="1.5" fill="#D9DCE8"/></g>'
    '<path d="M31 41 L40 26 H34 L42 11 L30 28 H36 Z" fill="url(#lfBolt)" stroke="#15121F" stroke-width="2" stroke-linejoin="round"/></svg>'
)

_SHELL = """<!doctype html>
<html lang="fr" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hub Nokido PC</title>
<link rel="stylesheet" href="/static/nokido.css">
<script src="/static/lucide.min.js"></script>
<script src="/static/alpine.min.js" defer></script>
<script src="/static/hub_services_live.js" defer></script>
<style>
  /* N6 (23/11) : la coquille n'a PLUS de barre laterale propre -- le menu commun
     (#nokido-nav-aside, nav_commune.py) est le seul menu. Bandeau, barre des vitaux et
     onglets = classes PARTAGEES .nk-console-head / .nk-vitals-bar / .nk-tabs de
     /static/nokido.css (style console :8766). Ne reste ici que la mise en page propre. */
  html, body { height: 100%; }
  body { margin: 0; background: var(--bg-0); color: var(--text-primary); font-family: var(--font-sans); overflow: hidden; }
  [x-cloak] { display: none !important; }
  #hub { height: 100vh; display: flex; flex-direction: column; min-width: 0; }
  .hub-main { flex: 1; overflow-y: auto; padding: 20px 24px; }
  .hub-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }
  .hub-ondemand-zone { margin-top: 22px; padding: 16px 18px; border: 1px solid var(--border);
                       border-radius: var(--radius-md); background: var(--bg-1); }
  .hub-ondemand-zone h2 { margin: 0 0 6px; font-size: 14px; font-weight: 700; }
  .hub-ondemand-zone__sub { margin: 0 0 12px; font-size: 12px; color: var(--text-secondary); }
  .hub-ondemand-list { display: flex; flex-direction: column; gap: 8px; }
  .hub-od-item { display: flex; align-items: center; justify-content: space-between; gap: 12px;
                 padding: 10px 12px; border-radius: var(--radius-sm); background: var(--bg-2);
                 border: 1px solid var(--border-subtle); color: var(--text-primary); text-decoration: none; }
  .hub-od-item:hover { border-color: var(--purple); }
  .hub-od-item__info { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .hub-od-item__desc { font-size: 11.5px; color: var(--text-secondary); }
  .hub-od-badge { font-family: var(--font-mono); font-size: 11px; padding: 2px 8px; border-radius: 999px;
                  background: var(--bg-3); color: var(--text-secondary); white-space: nowrap; }
  .hub-od-badge.is-starting { color: var(--text-primary); border: 1px solid var(--purple); }
  .hub-ondemand-empty { margin: 0; font-size: 12px; color: var(--text-secondary); }
  .hub-scaffold { border: 1px dashed var(--border); border-radius: var(--radius-md); padding: 28px;
               color: var(--text-secondary); background: var(--bg-1); }
  .hub-scaffold h2 { margin: 0 0 6px; color: var(--text-primary); }
  .hub-vue { border-style: solid; padding: 18px 20px; min-width: 0; }
  .hub-vue h2 { margin: 0 0 8px; font-size: 15px; color: var(--text-primary); }
  .hub-vue h3 { margin: 16px 0 6px; font-size: 12.5px; color: var(--text-primary); }
  .hub-src { margin: 4px 0 8px; font-size: 11.5px; color: var(--text-secondary); overflow-wrap: anywhere; }
  .hub-kv { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; margin: 6px 0; font-size: 12.5px; }
  .hub-kv > div { display: contents; }
  .hub-kv dt { color: var(--text-dim); }
  .hub-kv dd { margin: 0; color: var(--text-primary); overflow-wrap: anywhere; }
  .hub-list { margin: 0; padding-left: 18px; font-size: 12.5px; }
  .hub-scroll { overflow-x: auto; max-width: 100%; }
  .hub-vue .nk-table-dense td { overflow-wrap: anywhere; }
</style>
</head>
<body>
<div id="hub" x-data="hub" data-view="__VIEW__" x-cloak>

    <header class="nk-console-head">
      <div class="nk-console-brand">__BOLT__ <b>Nokido</b> <span class="nk-live-dot laforge-pulse"></span></div>
      <div class="nk-console-title"><strong x-text="titleMain"></strong><span x-text="titleSub"></span></div>
      <div class="nk-hmetrics" data-testid="hub-metrics">
        <div class="nk-hm"><span class="nk-hm-val">v__VERSION__</span><span class="nk-hm-lbl">version</span></div>
        <div class="nk-hdiv"></div>
        <div class="nk-hm" :title="m.tip"><span class="nk-hm-val" x-text="m.calls"></span><span class="nk-hm-lbl">appels</span></div>
        <div class="nk-hdiv"></div>
        <div class="nk-hm" :title="m.tip"><span class="nk-hm-val err" x-text="m.errors"></span><span class="nk-hm-lbl">erreurs</span></div>
        <div class="nk-hdiv"></div>
        <div class="nk-hm" :title="m.tip"><span class="nk-hm-val" x-text="m.latency"></span><span class="nk-hm-lbl">latence</span></div>
        <div class="nk-hdiv"></div>
        <div class="nk-hm" title="Coût non mesuré par le portail : affiché « — », jamais 0 €"><span class="nk-hm-val cost" x-text="m.cost"></span><span class="nk-hm-lbl">coût</span></div>
        <div class="nk-hdiv"></div>
        <div class="nk-hm" :title="m.tip"><span class="nk-hm-val" x-text="m.local"></span><span class="nk-hm-lbl">local</span></div>
        <button data-testid="nav-theme" class="lf-btn lf-btn--ghost lf-btn--sm" @click="cycleTheme" :title="themeTitle"><i :data-lucide="themeIcon"></i></button>
      </div>
    </header>

    <div class="nk-vitals-bar" data-testid="hub-vitals" aria-label="Signes vitaux">
      <template x-for="v in vitals" :key="v.k">
        <span class="nk-vchip"><span class="nk-vdot" :class="v.cls"></span><span class="nk-vchip-l" x-text="v.k"></span><span class="nk-vchip-v" x-text="v.v"></span></span>
      </template>
      <span class="nk-vitals-status" x-text="vitalsNote"></span>
      <span class="nk-vitals-user">__USER__ · Ring __RING__</span>
    </div>

    <nav class="nk-tabs" aria-label="Vues du hub">
      <button class="nk-tab" data-testid="nav-accueil" data-view="accueil" :class="tabCls.accueil" @click="goTab"><i data-lucide="layout-grid"></i>Accueil</button>
      <button class="nk-tab" data-testid="nav-cap" data-view="cap" :class="tabCls.cap" @click="goTab"><i data-lucide="target"></i>Intention longue</button>
      <button class="nk-tab" data-testid="nav-federation" data-view="federation" :class="tabCls.federation" @click="goTab"><i data-lucide="share-2"></i>Fédération</button>
      <button class="nk-tab" data-testid="nav-maison" data-view="maison" :class="tabCls.maison" @click="goTab"><i data-lucide="house"></i>Maison</button>
      <button class="nk-tab" data-testid="nav-persona" data-view="persona" :class="tabCls.persona" @click="goTab"><i data-lucide="brain"></i>Mémoire persona</button>
      <button class="nk-tab" data-testid="nav-souverainete" data-view="souverainete" :class="tabCls.souverainete" @click="goTab"><i data-lucide="shield-check"></i>Souveraineté</button>
    </nav>

    <main class="hub-main">
      <section x-show="shown.accueil">
        <div id="hub-active-tiles" class="hub-grid">__MODULES__</div>
        <section id="hub-services-to-start" class="hub-ondemand-zone" aria-label="Services à démarrer">
          <h2>Services à démarrer</h2>
          <p class="hub-ondemand-zone__sub">Services à la demande : s'ouvrent par intention et s'endorment dès que leur page n'est plus affichée.</p>
          <div id="hub-services-to-start-list" class="hub-ondemand-list">__ONDEMAND_TO_START__</div>
        </section>
      </section>

      <!-- Section G (23/11) : chaque vue lit une source MESUREE (app/web_hub/hub_vues.py) et la cite ;
           absente = « — » + raison. Plus aucun scaffold ni curseur non mesure. -->
      <section x-show="shown.cap" class="hub-scaffold hub-vue" data-testid="view-cap">
        <h2>Intention longue (Cap)</h2>
        <p class="nk-console-err" x-show="cap.err" x-text="cap.err"></p>
        <p class="hub-src" x-show="cap.raison" x-text="cap.raison"></p>
        <dl class="hub-kv">
          <dt>Horizon (jalon courant)</dt><dd x-text="cap.horizon"></dd>
          <dt>Jalon suivant</dt><dd x-text="cap.suivant"></dd>
          <dt>États de la roadmap</dt><dd class="mono" x-text="cap.statuts"></dd>
        </dl>
        <h3>Bloqueurs ouverts</h3>
        <ul class="hub-list"><template x-for="(b, i) in cap.blockers" :key="i"><li x-text="b"></li></template></ul>
        <h3>Prochains pas</h3>
        <ul class="hub-list"><template x-for="(n, i) in cap.next_items" :key="i"><li x-text="n"></li></template></ul>
        <template x-for="p in cap.prios" :key="p.p">
          <div><h3 x-text="p.p"></h3>
            <ul class="hub-list"><template x-for="(it, j) in p.items" :key="j"><li x-text="it"></li></template></ul></div>
        </template>
        <p class="hub-src">Source : <span class="mono" x-text="cap.source"></span> · producteur <span class="mono" x-text="cap.producteur"></span> · généré <span x-text="cap.genere"></span></p>
      </section>

      <section x-show="shown.federation" class="hub-scaffold hub-vue" data-testid="view-federation">
        <h2>Fédération</h2>
        <p class="nk-console-err" x-show="fed.err" x-text="fed.err"></p>
        <h3>Clients gouvernés par ce hub</h3>
        <p class="hub-src" x-text="fed.resume_clients"></p>
        <div class="hub-scroll"><table class="nk-table-dense" aria-label="Clients gouvernés">
          <thead><tr><th>Identité</th><th>Acteur</th><th>Ring</th><th>Canal</th><th>Type</th><th>Surface</th><th>Machine</th><th>Membrane</th></tr></thead>
          <tbody><template x-for="c in fed.clients" :key="c.nom">
            <tr><td class="mono" x-text="c.nom"></td><td x-text="c.acteur"></td><td class="mono" x-text="c.ring"></td><td class="mono" x-text="c.canal"></td><td x-text="c.type"></td><td x-text="c.surface"></td><td x-text="c.machine"></td><td x-text="c.membrane"></td></tr>
          </template></tbody>
        </table></div>
        <p class="hub-src">Source : <span class="mono" x-text="fed.source_clients"></span></p>
        <h3>Serveurs MCP fédérés (joignables via le hub)</h3>
        <p class="hub-src" x-text="fed.resume_serveurs"></p>
        <table class="nk-table-dense" aria-label="Serveurs MCP fédérés">
          <thead><tr><th>Serveur</th><th>Transport</th><th>Cible (sans secret)</th></tr></thead>
          <tbody><template x-for="s in fed.serveurs" :key="s.nom">
            <tr><td class="mono" x-text="s.nom"></td><td class="mono" x-text="s.transport"></td><td class="mono" x-text="s.cible"></td></tr>
          </template></tbody>
        </table>
        <p class="hub-src">Source : <span class="mono" x-text="fed.source_serveurs"></span></p>
      </section>

      <section x-show="shown.maison" class="hub-scaffold hub-vue" data-testid="view-maison">
        <h2>Maison — flotte edge domotique</h2>
        <p class="hub-src">Mêmes données que <a href="/maison">/maison</a> (<span class="mono">/api/edge/stats</span>, <span class="mono">/api/edge/fleet</span>) ; pilotage ADB et OTA sur la page dédiée.</p>
        <p class="nk-console-err" x-show="maison.err" x-text="maison.err"></p>
        <div class="nk-vitals-bar"><template x-for="s in maison.stats" :key="s.k">
          <span class="nk-vchip"><span class="nk-vchip-l" x-text="s.k"></span><span class="nk-vchip-v" x-text="s.v"></span></span>
        </template></div>
        <p class="hub-src" x-show="maison.vide" x-text="maison.vide"></p>
        <div class="hub-scroll"><table class="nk-table-dense" aria-label="Appareils edge">
          <thead><tr><th>Appareil</th><th>Type</th><th>OS</th><th>Statut</th><th>Batterie</th><th>CPU</th><th>RAM</th><th>Temp.</th><th>Vu</th></tr></thead>
          <tbody><template x-for="d in maison.devices" :key="d.id">
            <tr><td x-text="d.name"></td><td x-text="d.type"></td><td x-text="d.os"></td><td class="mono" x-text="d.status"></td><td class="mono" x-text="d.batt"></td><td class="mono" x-text="d.cpu"></td><td class="mono" x-text="d.ram"></td><td class="mono" x-text="d.temp"></td><td x-text="d.vu"></td></tr>
          </template></tbody>
        </table></div>
      </section>

      <section x-show="shown.persona" class="hub-vue" data-testid="view-persona">
        <h2>Directives durables de l'owner</h2>
        <p class="nk-console-err" x-show="persona.err" x-text="persona.err"></p>
        <p class="hub-src" x-text="persona.resume"></p>
        <p class="hub-src" x-show="persona.loading">Chargement depuis /api/hub/persona/directives…</p>
        <div class="hub-scroll"><table class="nk-table-dense" aria-label="Directives durables de l'owner">
          <thead><tr><th>Directive</th><th>Date</th><th>Source</th><th>Statut</th><th>Révocation</th></tr></thead>
          <tbody><template x-for="(it, i) in persona.items" :key="i">
            <tr><td x-text="it.texte"></td><td class="mono" x-text="it.date"></td><td x-text="it.source"></td><td x-text="it.statut"></td><td x-text="it.revocation"></td></tr>
          </template></tbody>
        </table></div>
        <p class="hub-src">Source : <span class="mono" x-text="persona.source"></span> · producteur <span class="mono" x-text="persona.producteur"></span></p>
      </section>

      <section x-show="shown.souverainete" class="hub-scaffold hub-vue" data-testid="view-souverainete">
        <h2>Souveraineté — état mesuré</h2>
        <p class="nk-console-err" x-show="souv.err" x-text="souv.err"></p>
        <p class="hub-src" x-show="souv.raison" x-text="souv.raison"></p>
        <dl class="hub-kv"><dt>Part locale des appels</dt><dd class="mono" x-text="souv.local_pct_txt"></dd></dl>
        <div class="nk-vitals-bar"><template x-for="r in souv.repartition" :key="r.k">
          <span class="nk-vchip"><span class="nk-vchip-l" x-text="r.k"></span><span class="nk-vchip-v" x-text="r.v"></span></span>
        </template></div>
        <h3>Providers</h3>
        <table class="nk-table-dense" aria-label="Providers mesurés">
          <thead><tr><th>Provider</th><th>Lieu</th><th>Appels</th><th>Erreurs</th><th>Latence moy.</th></tr></thead>
          <tbody><template x-for="p in souv.providers" :key="p.provider">
            <tr><td class="mono" x-text="p.provider"></td><td x-text="p.lieu"></td><td class="mono" x-text="p.appels"></td><td class="mono" x-text="p.erreurs"></td><td class="mono" x-text="p.latence"></td></tr>
          </template></tbody>
        </table>
        <h3>Membrane souveraine</h3>
        <dl class="hub-kv"><template x-for="l in souv.membrane.lignes" :key="l.k"><div><dt x-text="l.k"></dt><dd x-text="l.v"></dd></div></template></dl>
        <p>Identités exposées à la membrane (sujets privés retenus) :</p>
        <ul class="hub-list"><template x-for="(e, i) in souv.membrane.exposes" :key="i"><li class="mono" x-text="e"></li></template></ul>
        <p class="hub-src">Source : <span class="mono" x-text="souv.source"></span> · app/forge_sovereign_membrane.py</p>
      </section>
    </main>
</div>

<script>
// N9 (23/11) : BUILD CSP d'Alpine (@alpinejs/csp, sans eval). Elle n'evalue que des CHEMINS de
// proprietes (`m.calls`, `tabCls.cap`) et appelle les fonctions par leur NOM (`@click="goTab"`) :
// aucune expression inline n'est permise dans le HTML ci-dessus. Toute logique vit ici, dans le
// composant enregistre par Alpine.data('hub'). Ne PAS reintroduire `x-model` (son ecriture passe
// par une expression `x = __placeholder`) ni d'appel avec arguments dans un attribut.
const HUB_VIEWS = ['accueil', 'cap', 'federation', 'maison', 'persona', 'souverainete'];
const HUB_TITLES = {
  accueil: ['Accueil', 'ton hub personnel · local par défaut'],
  cap: ['Intention longue', 'le cap → jalons → étapes'],
  federation: ['Fédération', "exposer son hub d'IA · garde-fous souverains"],
  maison: ['Maison', 'flotte edge domotique · local-first'],
  persona: ['Mémoire du persona', "directives durables de l'owner · source · date · révocation"],
  souverainete: ['Souveraineté', 'part locale/cloud · providers · membrane (mesurés)']
};
// Section G (23/11) : une route MESUREE par vue (app/web_hub/hub_vues.py) ; Maison lit les memes
// API que /maison. Etat initial non vide : jamais de dereference d'un null au premier rendu.
const HUB_SOURCES = {
  persona: '/api/hub/persona/directives',
  cap: '/api/hub/cap',
  federation: '/api/hub/federation/registre',
  souverainete: '/api/hub/souverainete'
};
const TIRET = '—';
function hubDepuis(ts){
  const t = Number(ts);
  if (!t) return TIRET;
  const s = Math.max(0, Math.round(Date.now() / 1000 - t));
  if (s < 60) return 'il y a ' + s + ' s';
  if (s < 3600) return 'il y a ' + Math.floor(s / 60) + ' min';
  if (s < 86400) return 'il y a ' + Math.floor(s / 3600) + ' h';
  return 'il y a ' + Math.floor(s / 86400) + ' j';
}
function hubPct(v){ return (v === null || v === undefined || v === '') ? TIRET : (Math.round(Number(v)) + '%'); }
function hubVal(v, unite){ return (v === null || v === undefined || v === '') ? TIRET : (String(v) + (unite || '')); }
function hubComponent(){
  // Vue adressable (N6) : le serveur rend data-view="<vue de ?view=>" ; le client relit
  // URLSearchParams (retour/avance navigateur) et reecrit ?view= a chaque onglet.
  const racine = document.getElementById('hub');
  const initial = racine ? racine.dataset.view : 'accueil';
  const q = new URLSearchParams(window.location.search).get('view');
  const start = HUB_VIEWS.includes(q) ? q : (HUB_VIEWS.includes(initial) ? initial : 'accueil');
  return {
    view: start,
    // `local` (bandeau) = part des appels classes `local` par /api/hub/provenance : MESURE, plus
    // le curseur localStorage (68 % par defaut) qui se presentait comme une mesure.
    m: { calls: '—', errors: '—', latency: '—', cost: '—', local: '—', tip: 'chargement…' },
    vitals: [],
    vitalsNote: 'vitaux : chargement…',
    loaded: {},
    persona: { items: [], loading: false, err: '', resume: 'chargement…', source: '—', producteur: '—' },
    cap: { err: '', raison: '', horizon: 'chargement…', suivant: '—', statuts: '—', blockers: [], next_items: [],
           prios: [], source: '—', producteur: '—', genere: '—' },
    fed: { err: '', clients: [], serveurs: [], resume_clients: 'chargement…', resume_serveurs: 'chargement…',
           source_clients: '—', source_serveurs: '—' },
    maison: { err: '', stats: [], devices: [], vide: '' },
    souv: { err: '', raison: '', local_pct_txt: 'chargement…', repartition: [], providers: [],
            membrane: { lignes: [], exposes: [] }, source: '—' },
    theme: localStorage.getItem('lf_theme') || 'dark',
    get titleMain(){ return (HUB_TITLES[this.view] || HUB_TITLES.accueil)[0]; },
    get titleSub(){ return (HUB_TITLES[this.view] || HUB_TITLES.accueil)[1]; },
    get themeTitle(){ return 'Thème : ' + this.theme; },
    get shown(){ const o = {}; for (const v of HUB_VIEWS) o[v] = this.view === v; return o; },
    get tabCls(){ const o = {}; for (const v of HUB_VIEWS) o[v] = this.view === v ? 'is-active' : ''; return o; },
    get themeIcon(){ return {dark:'moon', light:'sun', auto:'monitor'}[this.theme] || 'moon'; },
    goTab(e){
      const v = e && e.currentTarget ? e.currentTarget.dataset.view : '';
      if (HUB_VIEWS.includes(v)) this.go(v);
    },
    init(){
      document.documentElement.dataset.theme = this.theme;
      window.addEventListener('popstate', () => {
        const v = new URLSearchParams(window.location.search).get('view');
        this.show(HUB_VIEWS.includes(v) ? v : 'accueil');
      });
      this.show(this.view);
      this.loadMetrics(); this.loadVitals();
      setInterval(() => { this.loadMetrics(); this.loadVitals(); }, 15000);
    },
    show(v){
      this.view = v;
      this.loadVue(v);
      this.$nextTick(() => window.lucide && lucide.createIcons());
    },
    go(v){
      const p = new URLSearchParams(window.location.search);
      if (v === 'accueil') p.delete('view'); else p.set('view', v);
      const qs = p.toString();
      history.pushState(null, '', '/hub' + (qs ? '?' + qs : ''));
      this.show(v);
    },
    loadMetrics(){
      // Bandeau console (:8766) : appels / erreurs / latence lus du journal de provenance REEL.
      fetch('/api/hub/provenance', {cache: 'no-store', credentials: 'same-origin'})
        .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(rows => {
          rows = Array.isArray(rows) ? rows : [];
          if (!rows.length) {
            // UNKNOWN != 0 : journal vide = valeur inconnue, pas « 0 ».
            this.m.calls = '—'; this.m.errors = '—'; this.m.latency = '—'; this.m.local = '—';
            this.m.tip = 'journal de provenance vide : aucune valeur mesurable';
            return;
          }
          const errs = rows.filter(row => /err|fail|5\\d\\d|4\\d\\d/i.test(String(row.status || ''))).length;
          const lats = rows.map(row => parseFloat(row.lat)).filter(x => !isNaN(x));
          const locaux = rows.filter(row => row.prov === 'local').length;
          this.m.local = Math.round(100 * locaux / rows.length) + '%';
          this.m.calls = String(rows.length);
          this.m.errors = String(errs);
          this.m.latency = lats.length ? Math.round(lats.reduce((a, b) => a + b, 0) / lats.length) + 'ms' : '—';
          this.m.tip = lats.length ? 'dernières ' + rows.length + ' entrées du journal de provenance'
            : 'latence absente du journal (aucune entrée ne la porte)';
        })
        .catch(e => {
          this.m.calls = '—'; this.m.errors = '—'; this.m.latency = '—'; this.m.local = '—';
          this.m.tip = 'provenance illisible : ' + e.message;
        });
    },
    loadVitals(){
      fetch('/api/vitals', {cache: 'no-store', credentials: 'same-origin'})
        .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(d => {
          const out = [];
          for (const [k, val] of Object.entries(d || {})) {
            if (k === 'age_s' || k === 'error') continue;
            let v = val, cls = '';
            if (val && typeof val === 'object') {
              v = ('value' in val) ? val.value : ('status' in val) ? val.status : ('state' in val) ? val.state
                : Object.values(val).find(x => x !== null && typeof x !== 'object');
              if (val.error) { v = 'illisible'; cls = 'is-err'; }
            }
            if (typeof v === 'number') v = Math.round(v * 100) / 100;
            out.push({k: k, v: (v === undefined || v === null) ? '—' : String(v).slice(0, 18), cls: cls});
            if (out.length >= 8) break;
          }
          this.vitals = out;
          this.vitalsNote = d && d.error ? 'vitaux illisibles' : (d && d.age_s != null ? 'âge ' + d.age_s + ' s' : '');
        })
        .catch(e => { this.vitals = []; this.vitalsNote = 'vitaux illisibles (' + e.message + ')'; });
    },
    lire(url){
      return fetch(url, {cache: 'no-store', credentials: 'same-origin'})
        .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    },
    loadVue(v){
      // Une lecture par vue et par chargement de page ; l'erreur est DITE (illisible != vide).
      if (this.loaded[v]) return;
      if (v === 'maison') { this.loaded[v] = true; this.loadMaison(); return; }
      const url = HUB_SOURCES[v];
      if (!url) return;
      this.loaded[v] = true;
      if (v === 'persona') this.persona.loading = true;
      this.lire(url)
        .then(d => { this.appliquer(v, d || {}); })
        .catch(e => {
          const msg = TIRET + ' source illisible (' + url + ' : ' + e.message + ')';
          if (v === 'persona') { this.persona.err = msg; this.persona.resume = TIRET; }
          if (v === 'cap') { this.cap.err = msg; this.cap.horizon = TIRET; }
          if (v === 'federation') { this.fed.err = msg; this.fed.resume_clients = TIRET; this.fed.resume_serveurs = TIRET; }
          if (v === 'souverainete') { this.souv.err = msg; this.souv.local_pct_txt = TIRET; }
        })
        .finally(() => { this.persona.loading = false; });
    },
    appliquer(v, d){
      if (v === 'persona') {
        this.persona.items = Array.isArray(d.items) ? d.items : [];
        this.persona.resume = d.resume || (TIRET + ' ' + (d.raison || ''));
        this.persona.source = d.source || TIRET;
        this.persona.producteur = d.producteur || TIRET;
      } else if (v === 'cap') {
        Object.assign(this.cap, {
          raison: d.raison || '', horizon: d.horizon || TIRET, suivant: d.suivant || TIRET,
          statuts: d.statuts || TIRET, blockers: d.blockers || [], next_items: d.next_items || [],
          prios: d.prios || [], source: d.source || TIRET, producteur: d.producteur || TIRET,
          genere: d.genere || TIRET });
      } else if (v === 'federation') {
        Object.assign(this.fed, {
          clients: d.clients || [], serveurs: d.serveurs || [],
          resume_clients: d.resume_clients || TIRET, resume_serveurs: d.resume_serveurs || TIRET,
          source_clients: d.source_clients || TIRET, source_serveurs: d.source_serveurs || TIRET });
      } else if (v === 'souverainete') {
        Object.assign(this.souv, {
          raison: d.raison || '', local_pct_txt: d.local_pct_txt || TIRET,
          repartition: d.repartition || [], providers: d.providers || [],
          membrane: d.membrane || { lignes: [], exposes: [] }, source: d.source || TIRET });
      }
    },
    loadMaison(){
      // MEMES API que /maison (edge_maison.html renderStats / renderFleet).
      this.lire('/api/edge/stats')
        .then(s => {
          s = s || {};
          this.maison.stats = [
            {k: 'appareils', v: hubVal(s.total)}, {k: 'en ligne', v: hubVal(s.online)},
            {k: 'hors ligne', v: hubVal(s.offline)}, {k: 'batterie moy.', v: hubPct(s.avg_battery)},
            {k: 'CPU moy.', v: hubPct(s.avg_cpu)}, {k: 'RAM moy.', v: hubPct(s.avg_ram)}];
        })
        .catch(e => { this.maison.err = TIRET + ' statistiques illisibles (/api/edge/stats : ' + e.message + ')'; });
      this.lire('/api/edge/fleet')
        .then(list => {
          list = Array.isArray(list) ? list : [];
          this.maison.vide = list.length ? '' : TIRET + ' aucun appareil inscrit à la flotte (source /api/edge/fleet)';
          this.maison.devices = list.map((d, i) => ({
            id: String(d.id || i), name: d.name || d.id || TIRET, type: d.type || TIRET, os: d.os || TIRET,
            status: d.status || TIRET, batt: hubPct(d.battery), cpu: hubPct(d.cpu), ram: hubPct(d.ram),
            temp: hubVal(d.temp, '°'), vu: hubDepuis(d.last_seen) }));
        })
        .catch(e => { this.maison.err = TIRET + ' flotte illisible (/api/edge/fleet : ' + e.message + ')'; });
    },
    cycleTheme(){
      const o = ['dark','light','auto'];
      this.theme = o[(o.indexOf(this.theme)+1) % 3];
      document.documentElement.dataset.theme = this.theme;
      localStorage.setItem('lf_theme', this.theme);
      this.$nextTick(() => window.lucide && lucide.createIcons());
    }
  };
}
// Ce script inline s'execute AVANT alpine.min.js (charge en `defer`) : l'ecouteur est pose a temps.
document.addEventListener('alpine:init', () => { Alpine.data('hub', hubComponent); });
window.addEventListener('load', () => { if (window.lucide) lucide.createIcons(); });
</script>
</body></html>
"""


def _render_ondemand_to_start(ondemand_states: dict[str, dict[str, Any]] | None) -> str:
    """Rend la liste groupée des services à la demande non prêts."""
    if not ondemand_states:
        return '<p class="hub-ondemand-empty">Chargement de l\'état en direct…</p>'
    items = [s for s in ondemand_states.values() if s.get("state") != "prêt"]
    if not items:
        return '<p class="hub-ondemand-empty">Tous les services à la demande sont actifs.</p>'
    out: list[str] = []
    for s in items:
        slug = html.escape(str(s.get("slug", "")))
        label = html.escape(str(s.get("label", slug)))
        desc = html.escape(str(s.get("desc", "")))
        state = html.escape(str(s.get("state", "éteint")))
        cls = "hub-od-badge is-starting" if state == "démarrage…" else "hub-od-badge is-off"
        out.append(
            f'<a class="hub-od-item" href="/service/{slug}" data-testid="ondemand-{slug}">'
            f'<div class="hub-od-item__info"><strong>{label}</strong>'
            f'<span class="hub-od-item__desc">{desc}</span></div>'
            f'<span class="{cls}">{state}</span>'
            f"</a>"
        )
    return "".join(out)


def render_hub_shell(
    services: dict,
    version: str,
    *,
    user: str = "user",
    ring: int = 0,
    ondemand_states: dict[str, dict[str, Any]] | None = None,
    view: str = "accueil",
) -> str:
    """Rend la coquille Hub Nokido PC. Accueil = tuiles actives + zone Services à démarrer.

    `view` (lu de `?view=`) choisit l'onglet ouvert au chargement ; valeur hors liste
    -> accueil (jamais injectee telle quelle dans le JS)."""
    initial = (user[:1] or "N").upper()
    view = view if view in HUB_VIEWS else "accueil"
    states = ondemand_states
    if states is None:
        from app.web_hub.service_intention import list_services_status

        states = {s["slug"]: s for s in list_services_status()}
    return (
        _SHELL.replace("__BOLT__", _BOLT)
        .replace("__MODULES__", render_nav_tiles(only_ready=True, ondemand_states=states))
        .replace("__ONDEMAND_TO_START__", _render_ondemand_to_start(states))
        .replace("__VERSION__", str(version))
        .replace("__VIEW__", view)
        .replace("__USERINITIAL__", initial)
        .replace("__USER__", user)
        .replace("__RING__", str(ring))
    )
