(function () {
  "use strict";

  var POLL_INTERVAL_MS = 3000;

  function esc(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderToStartList(items) {
    if (!items.length) {
      return '<p class="hub-ondemand-empty">Tous les services à la demande sont actifs.</p>';
    }
    return items.map(function (s) {
      var href = "/service/" + encodeURIComponent(s.slug);
      var cls = s.state === "démarrage…" ? "hub-od-badge is-starting" : "hub-od-badge is-off";
      return (
        '<a class="hub-od-item" href="' + href + '" data-testid="ondemand-' + esc(s.slug) + '">' +
          '<div class="hub-od-item__info">' +
            '<strong>' + esc(s.label) + '</strong>' +
            '<span class="hub-od-item__desc">' + esc(s.desc || "") + '</span>' +
          '</div>' +
          '<span class="' + cls + '">' + esc(s.state) + '</span>' +
        '</a>'
      );
    }).join("");
  }

  function syncActiveTiles(services) {
    var grid = document.getElementById("hub-active-tiles");
    if (!grid) return;

    services.forEach(function (s) {
      var selector = '[data-testid="tile-' + s.slug + '"]';
      var existing = grid.querySelector(selector);
      if (s.state === "prêt") {
        if (!existing) {
          var a = document.createElement("a");
          a.className = "lf-module";
          a.setAttribute("href", s.proxied ? s.target : ("/service/" + encodeURIComponent(s.slug)));
          a.setAttribute("data-testid", "tile-" + s.slug);
          a.setAttribute("data-dynamic-ondemand", "1");
          a.innerHTML =
            '<div class="lf-module__head"><strong>' + esc(s.label) + '</strong>' +
            '<span class="lf-badge">prêt</span></div>' +
            '<p class="lf-module__desc">' + esc(s.desc || "") + '</p>' +
            '<div class="lf-module__foot"><code>' + esc(s.target) + '</code></div>';
          grid.appendChild(a);
        }
      } else if (existing) {
        existing.remove();
      }
    });
  }

  function refreshServicesZone() {
    var listEl = document.getElementById("hub-services-to-start-list");
    if (!listEl) return;
    fetch("/api/services/etat", { cache: "no-store", credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !Array.isArray(data.services)) return;
        var toStart = data.services.filter(function (s) { return s.state !== "prêt"; });
        listEl.innerHTML = renderToStartList(toStart);
        syncActiveTiles(data.services);
      })
      .catch(function () {});
  }

  function initHubServicesLive() {
    if (!document.getElementById("hub-services-to-start-list")) return;
    refreshServicesZone();
    setInterval(refreshServicesZone, POLL_INTERVAL_MS);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initHubServicesLive);
  } else {
    initHubServicesLive();
  }
})();
