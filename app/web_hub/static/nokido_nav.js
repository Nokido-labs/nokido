(function () {
  "use strict";
  function detectOnDemandSlug(path) {
    if (path === "/graph" || path.indexOf("/graph/") === 0) return "graph";
    if (path === "/tui" || path.indexOf("/tui/") === 0) return "tui";
    if (path === "/recon" || path.indexOf("/recon/") === 0) return "recon";
    return null;
  }

  function initNokidoNav() {
    if (document.body && document.getElementById("nokido-nav-aside")) {
      document.body.classList.add("nk-has-nav");
    }
    var path = window.location.pathname || "/";
    var links = document.querySelectorAll("#nokido-nav-aside .nk-nav-link");
    links.forEach(function (link) {
      var canonical = link.getAttribute("data-canonical");
      if (canonical && path === canonical) {
        link.classList.add("is-active");
      }
    });
    var odSlug = detectOnDemandSlug(path);
    if (odSlug && window.NokidoServiceLease && !document.getElementById("nk-service-demand")) {
      window.NokidoServiceLease.start({ slug: odSlug, poll: false });
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initNokidoNav);
  } else {
    initNokidoNav();
  }
})();
