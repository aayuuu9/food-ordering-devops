(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var money = function (n) { return "₹" + Number(n).toFixed(2); };

  function toast(text) {
    var t = document.createElement("div");
    t.className = "toast"; t.textContent = text;
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 2200);
  }

  // ---- theme ----
  var root = document.documentElement;
  try { var saved = localStorage.getItem("theme"); if (saved) root.setAttribute("data-theme", saved); } catch (e) {}
  var themeBtn = $("#theme-btn");
  if (themeBtn) themeBtn.addEventListener("click", function () {
    var dark = root.getAttribute("data-theme") === "dark" ||
      (!root.getAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
    var next = dark ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch (e) {}
  });

  // ---- menu: search, filter, cart ----
  var grid = $("#menu-grid");
  if (grid) {
    var activeCat = "All";
    function applyFilter() {
      var q = ($("#search").value || "").toLowerCase();
      $$(".dish", grid).forEach(function (d) {
        var okCat = activeCat === "All" || d.dataset.cat === activeCat;
        var okQ = !q || d.dataset.name.toLowerCase().indexOf(q) !== -1;
        d.style.display = okCat && okQ ? "" : "none";
      });
    }
    $("#search").addEventListener("input", applyFilter);
    $$(".chip").forEach(function (c) {
      c.addEventListener("click", function () {
        $$(".chip").forEach(function (x) { x.classList.remove("active"); });
        c.classList.add("active"); activeCat = c.dataset.cat; applyFilter();
      });
    });

    var cart = {};
    try { cart = JSON.parse(localStorage.getItem("cart") || "{}"); } catch (e) { cart = {}; }
    var coupon = { code: null, discount: 0 };
    function save() { try { localStorage.setItem("cart", JSON.stringify(cart)); } catch (e) {} }
    function subtotal() {
      return Object.keys(cart).reduce(function (s, k) { return s + cart[k].price * cart[k].qty; }, 0);
    }
    function render() {
      var list = $("#cart-items"); list.innerHTML = "";
      var ids = Object.keys(cart), count = 0;
      ids.forEach(function (id) {
        var it = cart[id]; count += it.qty;
        var row = document.createElement("div"); row.className = "cart-line";
        var name = document.createElement("div"); name.className = "name"; name.textContent = it.name;
        var q = document.createElement("div"); q.className = "qty";
        var minus = document.createElement("button"); minus.textContent = "−";
        var n = document.createElement("span"); n.textContent = it.qty;
        var plus = document.createElement("button"); plus.textContent = "+";
        minus.onclick = function () { change(id, -1); }; plus.onclick = function () { change(id, 1); };
        q.append(minus, n, plus);
        var price = document.createElement("div"); price.textContent = money(it.price * it.qty);
        row.append(name, q, price); list.appendChild(row);
      });
      if (!ids.length) { var e = document.createElement("div"); e.className = "empty"; e.textContent = "Your cart is empty"; list.appendChild(e); }
      var sub = subtotal();
      if (coupon.code && coupon.discount > 0) { coupon.discount = Math.round(sub * (coupon.percent || 0)) / 100; }
      $("#sum-sub").textContent = money(sub);
      $("#sum-disc").textContent = "− " + money(coupon.discount);
      $("#sum-total").textContent = money(Math.max(sub - coupon.discount, 0));
      $("#cart-count").textContent = count;
      $("#checkout").disabled = !ids.length;
    }
    function change(id, d) {
      if (!cart[id]) return;
      cart[id].qty += d;
      if (cart[id].qty <= 0) delete cart[id];
      save(); render();
    }
    $$(".add").forEach(function (b) {
      b.addEventListener("click", function () {
        var d = b.closest(".dish");
        var id = d.dataset.id;
        if (cart[id]) cart[id].qty += 1;
        else cart[id] = { id: id, name: d.dataset.name, price: parseFloat(d.dataset.price), qty: 1 };
        save(); render(); toast(d.dataset.name + " added");
      });
    });
    var panel = $("#cart");
    $("#cart-fab").onclick = function () { panel.classList.add("open"); };
    $("#cart-close").onclick = function () { panel.classList.remove("open"); };

    $("#apply").onclick = function () {
      var msg = $("#coupon-msg"); msg.className = "msg";
      var code = $("#coupon").value.trim();
      fetch("/api/coupon", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code, subtotal: subtotal() }) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (!res.ok) { coupon = { code: null, discount: 0 }; msg.className = "msg err"; msg.textContent = res.j.error; }
          else {
            var s = subtotal();
            coupon = { code: res.j.code, discount: res.j.discount, percent: s ? res.j.discount * 100 / s : 0 };
            msg.className = "msg ok"; msg.textContent = res.j.code ? "Coupon " + res.j.code + " applied" : "";
          }
          render();
        });
    };

    $("#checkout").onclick = function () {
      if (!window.LOGGED_IN) { window.location = "/login"; return; }
      var msg = $("#coupon-msg"); msg.className = "msg";
      var items = Object.keys(cart).map(function (id) { return { menu_item_id: parseInt(id, 10), quantity: cart[id].qty }; });
      fetch("/api/orders", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ items: items, coupon: coupon.code }) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (!res.ok) { msg.className = "msg err"; msg.textContent = res.j.error || "Could not place order"; return; }
          cart = {}; save(); window.location = "/orders";
        });
    };
    render(); applyFilter();
  }

  // ---- live order tracking ----
  var tracker = $$(".order-card");
  if (tracker.length) {
    var flow = ["placed", "preparing", "out_for_delivery", "delivered"];
    var refresh = function () {
      fetch("/api/orders").then(function (r) { return r.ok ? r.json() : []; }).then(function (orders) {
        orders.forEach(function (o) {
          var card = $('.order-card[data-id="' + o.id + '"]'); if (!card) return;
          var badge = $(".badge", card); badge.textContent = o.status_label; badge.className = "badge " + o.status;
          var idx = flow.indexOf(o.status);
          $$(".step", card).forEach(function (s, i) { s.classList.toggle("done", idx >= 0 && i <= idx); });
        });
      }).catch(function () {});
    };
    setInterval(refresh, 8000);
  }

  // ---- admin: change order status ----
  $$(".status-select").forEach(function (sel) {
    sel.addEventListener("change", function () {
      fetch("/api/orders/" + sel.dataset.id + "/status", { method: "PUT",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: sel.value }) })
        .then(function (r) { toast(r.ok ? "Order #" + sel.dataset.id + " updated" : "Update failed"); });
    });
  });
})();
