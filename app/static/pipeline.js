/* Live pipeline: polls a run (or one application) and refreshes the server-rendered markup.
   Without JavaScript the pages still show the state as of the last load. */
(function () {
  "use strict";
  var host = document.getElementById("run-host");
  var strip = document.getElementById("pl-strip");

  function poll(fn, ms) {
    var timer = setTimeout(function tick() { fn(function (again) { if (again) timer = setTimeout(tick, ms); }); }, ms);
  }

  if (host) {
    poll(function (next) {
      var body = document.getElementById("run-body");
      if (body && body.dataset.status !== "running") { next(false); return; }
      fetch(host.dataset.url, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) { host.innerHTML = html; next(true); })
        .catch(function () { next(true); });
    }, 1500);
  }

  if (strip) {
    poll(function (next) {
      fetch(strip.dataset.url, { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          var order = Array.prototype.slice.call(strip.querySelectorAll(".pl-stage"));
          var keys = strip.dataset.keys.split(",");
          order.forEach(function (li, i) {
            var s = d.stages[keys[i]];
            if (s) li.className = "pl-stage " + s.state;
          });
          if (d.finished) { window.location.reload(); next(false); } else { next(true); }
        })
        .catch(function () { next(true); });
    }, 1500);
  }
})();
