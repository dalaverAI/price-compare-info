// Search over the finds listed on search.html. Runs in the browser; nothing typed is sent anywhere.
(function () {
  "use strict";
  var DAY = 864e5;

  function words(text) {
    var clean = text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/(\d+)\s*(gb|tb)\b/g, "$1$2").replace(/[^a-z0-9]+/g, " ").trim();
    return clean ? clean.split(" ") : [];
  }
  // "Fold8" is also findable as "fold 8".
  function index(text) {
    var out = [];
    words(text).forEach(function (w) {
      out.push(w);
      var m = /^([a-z]{2,})(\d+)$/.exec(w);
      if (m) out.push(m[1], m[2]);
    });
    return out;
  }
  function hit(token, list) {
    return list.some(function (w) {
      return /^\d{1,2}$/.test(token) || token.length < 2 ? w === token : w.indexOf(token) === 0;
    });
  }

  // An offer that hasn't been rechecked for two days is no longer called current.
  document.querySelectorAll(".status[data-checked]").forEach(function (el) {
    var old = Date.now() - Date.parse(el.dataset.checked + "T00:00:00Z") > 3 * DAY;
    if (old) { el.textContent = el.dataset.old; el.classList.remove("on"); }
  });

  var form = document.querySelector(".search"), input = form && form.querySelector("input");
  var list = document.getElementById("results");
  if (!form) return;
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var hash = "#" + encodeURIComponent(input.value.trim());
    if (list) { history.replaceState(null, "", hash); show(); input.blur(); }
    else location.href = form.getAttribute("action") + hash;
  });
  if (!list) return;

  var cards = Array.prototype.slice.call(list.children).map(function (el) {
    return { el: el, list: index(el.dataset.search) };
  });
  var message = document.getElementById("search-message");

  function show() {
    var q = input.value.trim(), tokens = words(q);
    var scored = cards.map(function (c) {
      return { el: c.el, n: tokens.filter(function (t) { return hit(t, c.list); }).length };
    });
    var full = scored.filter(function (c) { return c.n === tokens.length; });
    var best = Math.max.apply(null, scored.map(function (c) { return c.n; }).concat(0));
    var similar = full.length || !best ? [] : scored.filter(function (c) { return c.n === best || c.n >= 2; })
      .sort(function (a, b) { return b.n - a.n; });
    var shown = full.length ? full : similar;
    cards.forEach(function (c) { c.el.hidden = true; });
    shown.forEach(function (c) { c.el.hidden = false; list.appendChild(c.el); });
    message.textContent = !tokens.length ? message.dataset.all
      : (full.length ? message.dataset.found : shown.length ? message.dataset.similar : message.dataset.none)
        .replace("{n}", shown.length).replace("{q}", q);
  }
  function fromHash() {
    try { input.value = decodeURIComponent(location.hash.slice(1)); } catch (e) { input.value = ""; }
    show();
  }
  input.addEventListener("input", show);
  window.addEventListener("hashchange", fromHash);
  fromHash();
})();
