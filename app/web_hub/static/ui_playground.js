/* /ui/playground -- creation d'UI dans le style :8766 (section L, 23/11).
 *
 * Catalogue lu dans <script id="pg-catalogue"> (rendu par app/web_hub/ui_playground.py :
 * uniquement des classes qui existent dans /static/nokido.css).
 * SURETE : l'apercu et l'export sont construits en DOM (textContent / setAttribute), jamais
 * par innerHTML d'une saisie ; l'export HTML est l'outerHTML de ces noeuds -> texte echappe.
 * CSP : script same-origin, aucun eval, aucune expression Alpine.
 */
(function () {
  "use strict";

  var CLE = "nokido.ui_playground.v1";
  var racine = document.getElementById("pg-catalogue");
  if (!racine) return;
  var catalogue = [];
  try { catalogue = JSON.parse(racine.textContent || "[]"); } catch (e) { catalogue = []; }
  var parType = {};
  catalogue.forEach(function (c) { parType[c.type] = c; });

  var q = function (id) { return document.querySelector('[data-testid="' + id + '"]'); };
  var palette = q("pg-palette"), canvas = q("pg-canvas"), vide = q("pg-vide");
  var inspecteur = q("pg-inspector"), apercu = q("pg-preview");
  var zone = q("pg-export"), statut = q("pg-status");

  var etat = { items: [], sel: null };
  var compteur = 0;

  function el(tag, cls, texte) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (texte !== undefined && texte !== null) n.textContent = String(texte);
    return n;
  }
  function dire(msg) { if (statut) statut.textContent = msg; }

  function defauts(type) {
    var p = {};
    (parType[type].props || []).forEach(function (d) { p[d.nom] = d.defaut == null ? "" : String(d.defaut); });
    return p;
  }
  function optionSure(type, nom, valeur) {
    var d = (parType[type].props || []).filter(function (x) { return x.nom === nom; })[0];
    if (!d) return null;
    if (d.genre === "select") return d.options.indexOf(valeur) >= 0 ? valeur : String(d.defaut);
    return String(valeur == null ? "" : valeur);
  }
  function cellules(ligne) {
    return String(ligne).split(",").map(function (s) { return s.trim(); });
  }

  /* ---------- construction d'un composant (apercu ET export) ---------- */
  function construire(it) {
    var p = it.props, n;
    switch (it.type) {
      case "titre":
        return el("h2", "laforge-card-title", p.texte);
      case "texte":
        return el("p", p.attenue === "non" ? "" : "nk-muted", p.texte);
      case "kpi":
        n = el("div", "nk-kpi nk-kpi--" + p.ton);
        n.appendChild(el("div", "nk-kpi__val", p.valeur));
        n.appendChild(el("div", "nk-kpi__lbl", p.label));
        return n;
      case "table":
        n = el("table", "nk-table-dense");
        var th = el("thead"), tr = el("tr");
        var cols = cellules(p.colonnes).filter(function (c) { return c !== ""; });
        cols.forEach(function (c) { tr.appendChild(el("th", "", c)); });
        th.appendChild(tr); n.appendChild(th);
        var tb = el("tbody");
        String(p.lignes).split("\n").forEach(function (l) {
          if (!l.trim()) return;
          var r = el("tr"), cs = cellules(l);
          for (var i = 0; i < Math.max(cols.length, 1); i++) r.appendChild(el("td", "", cs[i] == null ? "" : cs[i]));
          tb.appendChild(r);
        });
        n.appendChild(tb);
        return n;
      case "alerte":
        return el("div", "nk-alert nk-alert--" + p.ton, p.texte);
      case "bouton":
        var v = { primaire: "", ghost: " laforge-btn-ghost", success: " laforge-btn-success", danger: " laforge-btn-danger" };
        n = el("button", "laforge-btn" + (v[p.variante] || ""), p.texte);
        n.setAttribute("type", "button");
        return n;
      case "champ":
        n = el("div", "lf-field");
        var lab = el("label", "lf-field__label", p.label);
        var inp = el("input", "lf-input");
        inp.setAttribute("type", p.type);
        if (p.placeholder) inp.setAttribute("placeholder", p.placeholder);
        n.appendChild(lab); n.appendChild(inp);
        return n;
      case "carte":
        n = el("div", "laforge-card");
        n.appendChild(el("h3", "laforge-card-title", p.titre));
        n.appendChild(el("p", "", p.texte));
        return n;
      case "etat":
        return el("span", "nk-state nk-state--" + p.ton, p.texte);
      case "puce":
        return el("span", "lf-chip lf-chip--new", p.texte);
    }
    return el("div", "nk-muted", "composant inconnu");
  }

  function resume(it) {
    var p = it.props;
    var r = p.texte || p.label || p.titre || p.colonnes || "";
    return String(r).replace(/\s+/g, " ").slice(0, 60);
  }

  /* ---------- rendu ---------- */
  function rendreCanvas() {
    Array.prototype.slice.call(canvas.querySelectorAll("[data-pg-item]")).forEach(function (x) { x.remove(); });
    vide.hidden = etat.items.length > 0;
    etat.items.forEach(function (it, i) {
      var ligne = el("div", "nk-pg-item" + (it.id === etat.sel ? " is-active" : ""));
      ligne.setAttribute("data-pg-item", it.id);
      ligne.setAttribute("data-pg-type", it.type);
      var sel = el("button", "nk-pg-item__sel", parType[it.type].label);
      sel.type = "button"; sel.setAttribute("data-pg-select", "");
      sel.appendChild(el("small", "", resume(it)));
      sel.addEventListener("click", function () { etat.sel = it.id; rendreTout(true); });
      ligne.appendChild(sel);
      [["data-pg-up", "↑", "Monter", -1], ["data-pg-down", "↓", "Descendre", 1]].forEach(function (b) {
        var bt = el("button", "laforge-btn laforge-btn-ghost nk-pg-mini", b[1]);
        bt.type = "button"; bt.setAttribute(b[0], ""); bt.setAttribute("aria-label", b[2]);
        bt.disabled = (b[3] < 0 && i === 0) || (b[3] > 0 && i === etat.items.length - 1);
        bt.addEventListener("click", function () { deplacer(i, b[3]); });
        ligne.appendChild(bt);
      });
      var rm = el("button", "laforge-btn laforge-btn-ghost nk-pg-mini", "✕");
      rm.type = "button"; rm.setAttribute("data-pg-remove", ""); rm.setAttribute("aria-label", "Supprimer");
      rm.addEventListener("click", function () { supprimer(i); });
      ligne.appendChild(rm);
      canvas.appendChild(ligne);
    });
  }

  function rendreApercu() {
    while (apercu.firstChild) apercu.removeChild(apercu.firstChild);
    if (!etat.items.length) { apercu.appendChild(el("p", "nk-muted", "L'aperçu apparaîtra ici.")); return; }
    etat.items.forEach(function (it) { apercu.appendChild(construire(it)); });
  }

  function rendreInspecteur() {
    while (inspecteur.firstChild) inspecteur.removeChild(inspecteur.firstChild);
    var it = etat.items.filter(function (x) { return x.id === etat.sel; })[0];
    if (!it) { inspecteur.appendChild(el("p", "nk-muted", "Sélectionne un composant pour éditer ses propriétés.")); return; }
    inspecteur.appendChild(el("h3", "laforge-card-title", parType[it.type].label));
    var form = el("div", "lf-form");
    (parType[it.type].props || []).forEach(function (d) {
      var f = el("div", "lf-field");
      var idc = "pg-prop-" + it.id + "-" + d.nom;
      var lab = el("label", "lf-field__label", d.label); lab.htmlFor = idc;
      var champ;
      if (d.genre === "select") {
        champ = el("select", "lf-input");
        d.options.forEach(function (o) { var op = el("option", "", o); op.value = o; champ.appendChild(op); });
      } else if (d.genre === "textarea") {
        champ = el("textarea", "lf-input"); champ.rows = 3;
      } else {
        champ = el("input", "lf-input"); champ.type = "text";
      }
      champ.id = idc;
      champ.setAttribute("data-pg-prop", d.nom);
      champ.value = it.props[d.nom] == null ? "" : it.props[d.nom];
      // `change` part aussi au BLUR : reconstruire la liste a ce moment detacherait le bouton
      // que l'utilisateur est en train de cliquer (clic perdu). Valeur inchangee = rien a faire.
      var maj = function () {
        var v = optionSure(it.type, d.nom, champ.value);
        if (v === it.props[d.nom]) return;
        it.props[d.nom] = v;
        rendreCanvas(); rendreApercu(); sauver();
      };
      champ.addEventListener("input", maj);
      champ.addEventListener("change", maj);
      f.appendChild(lab); f.appendChild(champ); form.appendChild(f);
    });
    inspecteur.appendChild(form);
  }

  function rendreTout(avecInspecteur) {
    rendreCanvas(); rendreApercu();
    if (avecInspecteur) rendreInspecteur();
    sauver();
  }

  /* ---------- actions ---------- */
  function ajouter(type, props) {
    var it = { id: "c" + (++compteur), type: type, props: defauts(type) };
    if (props) Object.keys(props).forEach(function (k) {
      var v = optionSure(type, k, props[k]);
      if (v !== null) it.props[k] = v;
    });
    etat.items.push(it);
    return it;
  }
  function deplacer(i, d) {
    var j = i + d;
    if (j < 0 || j >= etat.items.length) return;
    var t = etat.items[i]; etat.items[i] = etat.items[j]; etat.items[j] = t;
    rendreTout(false);
  }
  function supprimer(i) {
    var it = etat.items.splice(i, 1)[0];
    if (it && it.id === etat.sel) etat.sel = null;
    rendreTout(true);
  }

  /* ---------- export / import ---------- */
  function specJson() {
    return JSON.stringify({ format: "nokido.ui_playground", version: 1,
      composants: etat.items.map(function (it) { return { type: it.type, props: it.props }; }) }, null, 2);
  }
  function exportHtml() {
    var corps = etat.items.map(function (it) { return construire(it).outerHTML; }).join("\n");
    return [
      "<!DOCTYPE html>",
      '<html lang="fr" data-theme="dark">',
      "<head>",
      '<meta charset="utf-8">',
      '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
      "<title>Interface Nokido</title>",
      '<link rel="stylesheet" href="/static/nokido.css">',
      "</head>",
      '<body class="nk-body">',
      '<main class="nk-console-main"><div class="nk-wrap">',
      corps,
      "</div></main>",
      "</body>",
      "</html>",
      ""
    ].join("\n");
  }
  function charger(spec) {
    if (!spec || !Array.isArray(spec.composants)) throw new Error("champ « composants » absent");
    var inconnus = 0;
    etat.items = []; etat.sel = null;
    spec.composants.forEach(function (c) {
      if (!c || !parType[c.type]) { inconnus++; return; }
      ajouter(c.type, c.props && typeof c.props === "object" ? c.props : null);
    });
    return inconnus;
  }
  function sauver() {
    try { localStorage.setItem(CLE, specJson()); } catch (e) { /* stockage indisponible : etat en memoire seulement */ }
  }

  q("pg-export-html").addEventListener("click", function () { zone.value = exportHtml(); dire("HTML exporté (" + etat.items.length + " composant(s))."); });
  q("pg-export-json").addEventListener("click", function () { zone.value = specJson(); dire("JSON exporté : réimportable via « Importer le JSON »."); });
  q("pg-copy").addEventListener("click", function () {
    if (!zone.value) zone.value = exportHtml();
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(zone.value).then(function () { dire("Copié."); },
        function () { zone.select(); dire("Copie refusée par le navigateur : texte sélectionné, Ctrl+C."); });
    } else { zone.select(); dire("Presse-papiers indisponible : texte sélectionné, Ctrl+C."); }
  });
  q("pg-download").addEventListener("click", function () {
    var html = exportHtml();
    zone.value = html;
    var url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
    var a = el("a"); a.href = url; a.download = "interface_nokido.html";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
    dire("Téléchargement : interface_nokido.html");
  });
  q("pg-import").addEventListener("click", function () {
    var spec;
    try { spec = JSON.parse(zone.value); } catch (e) { dire("JSON invalide : " + e.message); return; }
    var avant = etat.items.slice();
    try {
      var inconnus = charger(spec);
      rendreTout(true);
      dire("Importé : " + etat.items.length + " composant(s)" + (inconnus ? ", " + inconnus + " type(s) inconnu(s) ignoré(s)." : "."));
    } catch (e) {
      etat.items = avant; rendreTout(true);
      dire("JSON invalide : " + e.message);
    }
  });
  q("pg-clear").addEventListener("click", function () {
    var precedent = specJson();
    etat.items = []; etat.sel = null; rendreTout(true);
    zone.value = precedent;
    dire("Effacé. Le JSON précédent est dans la zone d'export (« Importer le JSON » pour annuler).");
  });

  /* ---------- palette ---------- */
  catalogue.forEach(function (c) {
    var b = el("button", "laforge-btn laforge-btn-ghost", "+ " + c.label);
    b.type = "button"; b.setAttribute("data-pg-add", c.type);
    b.title = "Classes : ." + c.classes.join(", .");
    b.addEventListener("click", function () {
      var it = ajouter(c.type); etat.sel = it.id; rendreTout(true);
    });
    palette.appendChild(b);
  });
  if (!catalogue.length) palette.appendChild(el("p", "nk-muted", "— catalogue vide : /static/nokido.css illisible."));

  /* ---------- reprise de la session precedente ---------- */
  try {
    var garde = localStorage.getItem(CLE);
    if (garde) { charger(JSON.parse(garde)); if (etat.items.length) dire("Composition précédente restaurée."); }
  } catch (e) { etat.items = []; }
  rendreTout(true);
})();
