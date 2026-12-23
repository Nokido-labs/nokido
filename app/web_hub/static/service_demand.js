(function () {
  "use strict";

  var HEARTBEAT_MS = 4000;
  var POLL_MS = 1200;
  var LEASE_TTL_S = 15;
  var REDIRECT_COOLDOWN_MS = 10000;
  var REDIRECT_STORAGE_PREFIX = "nk_od_redirect:";

  function makeHolderId(slug) {
    var rnd = Math.random().toString(36).slice(2, 10);
    return "page:" + slug + ":" + rnd;
  }

  function normPath(pathname) {
    var p = String(pathname || "/");
    if (p.length > 1) p = p.replace(/\/+$/, "");
    return p || "/";
  }

  function isSameCurrentPath(target) {
    if (!target) return false;
    try {
      var u = new URL(target, window.location.origin);
      if (u.origin !== window.location.origin) return false;
      return normPath(u.pathname) === normPath(window.location.pathname)
        && (u.search || "") === (window.location.search || "");
    } catch (e) {
      return normPath(target) === normPath(window.location.pathname);
    }
  }

  function checkAndRecordRedirect(slug) {
    var now = Date.now();
    var key = REDIRECT_STORAGE_PREFIX + slug;
    try {
      var raw = window.sessionStorage.getItem(key);
      if (raw) {
        var lastTs = 0;
        var count = 0;
        if (raw.charAt(0) === "{") {
          var parsed = JSON.parse(raw);
          lastTs = Number(parsed && parsed.ts) || 0;
          count = Number(parsed && parsed.count) || 0;
        } else {
          lastTs = Number(raw) || 0;
          count = 1;
        }
        if (lastTs > 0 && (now - lastTs) < REDIRECT_COOLDOWN_MS) {
          return { allowed: false, count: count };
        }
        window.sessionStorage.setItem(key, JSON.stringify({ ts: now, count: count + 1 }));
        return { allowed: true, count: count + 1 };
      }
      window.sessionStorage.setItem(key, JSON.stringify({ ts: now, count: 1 }));
      return { allowed: true, count: 1 };
    } catch (e) {
      return { allowed: true, count: 1 };
    }
  }

  function postIntention(endpoint, payload, useBeacon) {
    var body = JSON.stringify(payload);
    if (useBeacon && navigator.sendBeacon) {
      try {
        var blob = new Blob([body], { type: "application/json" });
        if (navigator.sendBeacon(endpoint, blob)) return Promise.resolve({ ok: true, status: 200, data: null });
      } catch (e) {}
    }
    return fetch(endpoint, {
      method: "POST",
      credentials: "same-origin",
      keepalive: !!useBeacon,
      headers: { "Content-Type": "application/json" },
      body: body
    }).then(function (r) {
      var status = r.status;
      return r.json().then(function (d) {
        return { ok: r.ok, status: status, data: d };
      }).catch(function () {
        return { ok: r.ok, status: status, data: null };
      });
    }).catch(function () {
      return { ok: false, status: 0, data: null };
    });
  }

  function startLeaseController(opts) {
    var slug = opts.slug;
    var porteur = opts.porteur || makeHolderId(slug);
    var onState = typeof opts.onState === "function" ? opts.onState : function () {};
    var hbTimer = null;
    var pollTimer = null;
    var closed = false;
    var redirecting = false;

    function stopHeartbeat() {
      if (hbTimer !== null) {
        clearInterval(hbTimer);
        hbTimer = null;
      }
    }

    function stopPolling() {
      if (pollTimer !== null) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    }

    function stopAll() {
      closed = true;
      stopHeartbeat();
      stopPolling();
    }

    function handleIntentionResponse(res) {
      if (!res) return null;
      if (!res.ok && (res.status === 400 || res.status === 403 || res.status === 404)) {
        // Refus permanent (opt_in_required, disabled_by_owner, unknown_service) :
        // stopper heartbeat et polling pour eviter une boucle de 400.
        stopAll();
        return res.data;
      }
      var data = res.data;
      if (data && data.state) onState(data);
      return data;
    }

    function sendOpen() {
      if (closed || document.visibilityState !== "visible") return Promise.resolve(null);
      return postIntention("/api/services/intention/open", {
        service_id: slug,
        porteur: porteur,
        ttl_s: LEASE_TTL_S
      }, false).then(handleIntentionResponse);
    }

    function sendHeartbeat() {
      if (closed || document.visibilityState !== "visible") return;
      postIntention("/api/services/intention/heartbeat", {
        service_id: slug,
        porteur: porteur,
        ttl_s: LEASE_TTL_S
      }, false).then(handleIntentionResponse);
    }

    function startHeartbeat() {
      if (hbTimer !== null || closed || document.visibilityState !== "visible") return;
      hbTimer = setInterval(sendHeartbeat, HEARTBEAT_MS);
    }

    function pollOnce() {
      if (closed) return;
      fetch("/api/services/etat", { cache: "no-store", credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (closed || !d || !Array.isArray(d.services)) return;
          var item = d.services.find(function (s) { return s.slug === slug; });
          if (item) onState(item);
        })
        .catch(function () {});
    }

    function onVisibilityChange() {
      if (closed) return;
      if (document.visibilityState === "visible") {
        sendOpen().then(function () {
          if (!closed) startHeartbeat();
        });
        pollOnce();
      } else {
        stopHeartbeat();
      }
    }

    function onPageHide() {
      stopAll();
      if (!redirecting) {
        postIntention("/api/services/intention/close", {
          service_id: slug,
          porteur: porteur
        }, true);
      }
    }

    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("pagehide", onPageHide);

    if (opts.poll) {
      pollTimer = setInterval(pollOnce, POLL_MS);
    }
    if (document.visibilityState === "visible") {
      sendOpen().then(function () {
        if (!closed) startHeartbeat();
      });
    }

    return {
      markRedirecting: function () { redirecting = true; },
      closeNow: onPageHide
    };
  }

  window.NokidoServiceLease = {
    start: startLeaseController
  };

  function cibleSure(brut) {
    if (!brut) return "";
    try {
      var u = new URL(brut, window.location.href);
      return (u.protocol === "http:" || u.protocol === "https:") ? u.href : "";
    } catch (e) {
      return "";
    }
  }

  function initServiceWaitPage() {
    var root = document.getElementById("nk-service-demand");
    if (!root) return;
    if (root.getAttribute("data-lease-init") === "1") return;
    root.setAttribute("data-lease-init", "1");

    var slug = root.getAttribute("data-slug") || "";
    // CodeQL js/xss-through-dom (19/12) : la cible part dans href et location.replace ; seuls les schemas http(s)
    // passent (tout autre schema d'URL pourrait executer du code). Cible refusee = "".
    var target = cibleSure(root.getAttribute("data-target") || "");
    var proxied = root.getAttribute("data-proxied") === "true";
    var available = root.getAttribute("data-available") !== "false";
    if (!slug || !available) return;

    var badge = document.getElementById("nk-svc-state");
    var msg = document.getElementById("nk-svc-msg");
    var openLink = document.getElementById("nk-svc-open");
    var ctrl = null;

    function showOpenLink(messageText) {
      if (msg && messageText) msg.textContent = messageText;
      if (openLink && target) {
        openLink.setAttribute("href", target);
        openLink.hidden = false;
      }
    }

    function updateUi(info) {
      var st = (info && info.state) || "démarrage…";
      if (badge) {
        badge.textContent = st;
        badge.setAttribute("data-state", st);
      }
      if (st === "prêt") {
        if (proxied && target) {
          if (isSameCurrentPath(target)) {
            showOpenLink("Service prêt — redirection automatique ignorée (cible identique à l'URL courante).");
            return;
          }
          var gate = checkAndRecordRedirect(slug);
          if (!gate.allowed) {
            showOpenLink("Service prêt — redirection suspendue (protection anti-boucle : max 1 redirection / 10 s).");
            return;
          }
          if (ctrl) ctrl.markRedirecting();
          window.location.replace(target);
          return;
        }
        showOpenLink("Service prêt.");
      } else {
        if (msg) {
          msg.textContent = "Intention déclarée — démarrage du service en cours, affichage automatique dès qu'il répond.";
        }
        if (openLink) openLink.hidden = true;
      }
    }

    ctrl = startLeaseController({
      slug: slug,
      poll: true,
      onState: updateUi
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initServiceWaitPage);
  } else {
    initServiceWaitPage();
  }
})();
