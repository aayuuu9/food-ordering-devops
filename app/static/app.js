(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var money = function (n) { return "₹" + Number(n).toFixed(2); };
  var JSON_H = { "Content-Type": "application/json" };

  function toast(text) {
    var t = document.createElement("div");
    t.className = "toast"; t.textContent = text;
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 2200);
  }
  function api(url, method, body) {
    return fetch(url, { method: method || "GET", headers: JSON_H, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); });
  }
  function store(key, val) { try { if (val === undefined) { return JSON.parse(localStorage.getItem(key) || "null"); } localStorage.setItem(key, JSON.stringify(val)); } catch (e) { return null; } }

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

  // ---- menu page ----
  var grid = $("#menu-grid");
  if (grid) {
    var f = { cat: "All", q: "", veg: false, fav: false, sort: "rec" };
    var cards = $$(".dish", grid);
    cards.forEach(function (c, i) { c.dataset.index = i; });

    function applyFilter() {
      var ranked = cards.slice();
      if (f.sort === "low") ranked.sort(function (a, b) { return a.dataset.price - b.dataset.price; });
      if (f.sort === "high") ranked.sort(function (a, b) { return b.dataset.price - a.dataset.price; });
      if (f.sort === "pop") ranked.sort(function (a, b) { return b.dataset.pop - a.dataset.pop; });
      ranked.forEach(function (c, i) { c.style.order = f.sort === "rec" ? c.dataset.index : i; });
      var shown = 0;
      cards.forEach(function (d) {
        var ok = (f.cat === "All" || d.dataset.cat === f.cat) &&
          (!f.q || d.dataset.name.toLowerCase().indexOf(f.q) !== -1) &&
          (!f.veg || d.dataset.veg === "1") &&
          (!f.fav || d.dataset.fav === "1");
        d.style.display = ok ? "" : "none"; if (ok) shown++;
      });
      var none = $("#no-results"); if (none) none.style.display = shown ? "none" : "";
    }
    $("#search").addEventListener("input", function (e) { f.q = e.target.value.toLowerCase(); applyFilter(); });
    $("#veg-only").addEventListener("change", function (e) { f.veg = e.target.checked; applyFilter(); });
    $("#sort").addEventListener("change", function (e) { f.sort = e.target.value; applyFilter(); });
    $$(".chip").forEach(function (c) {
      c.addEventListener("click", function () {
        $$(".chip").forEach(function (x) { x.classList.remove("active"); });
        c.classList.add("active");
        if (c.dataset.fav) { f.fav = true; f.cat = "All"; } else { f.fav = false; f.cat = c.dataset.cat; }
        applyFilter();
      });
    });

    // ---- cart ----
    var cart = store("cart_v2") || {};
    var coupon = null, quote = null, qTimer = null;
    var saveCart = function () { store("cart_v2", cart); };
    function lines() { return Object.keys(cart).map(function (k) { return cart[k]; }); }
    function localSubtotal() { return lines().reduce(function (s, l) { return s + l.price * l.qty; }, 0); }

    function updateCards() {
      cards.forEach(function (d) {
        var l = cart[d.dataset.id];
        d.classList.toggle("incart", !!l);
        var n = $(".stepper span", d); if (n) n.textContent = l ? l.qty : 0;
      });
    }
    function renderLines() {
      var list = $("#cart-items"); list.innerHTML = "";
      var ls = lines();
      ls.forEach(function (l) {
        var row = document.createElement("div"); row.className = "cart-line";
        var name = document.createElement("div"); name.className = "name"; name.textContent = l.name;
        var q = document.createElement("div"); q.className = "qty";
        var minus = document.createElement("button"); minus.textContent = "−";
        var n = document.createElement("span"); n.textContent = l.qty;
        var plus = document.createElement("button"); plus.textContent = "+";
        minus.onclick = function () { change(l.id, -1); }; plus.onclick = function () { change(l.id, 1); };
        q.append(minus, n, plus);
        var price = document.createElement("div"); price.textContent = money(l.price * l.qty);
        row.append(name, q, price); list.appendChild(row);
      });
      if (!ls.length) { var e = document.createElement("div"); e.className = "empty"; e.textContent = "Your cart is empty"; list.appendChild(e); }
    }
    function renderBill() {
      var ls = lines(), count = ls.reduce(function (s, l) { return s + l.qty; }, 0);
      var q = quote || { subtotal: localSubtotal(), discount: 0, tax: 0, delivery_fee: 0, total: localSubtotal() };
      $("#b-sub").textContent = money(q.subtotal);
      $("#b-disc-row").style.display = q.discount > 0 ? "" : "none";
      $("#b-disc").textContent = "− " + money(q.discount);
      $("#b-tax").textContent = money(q.tax);
      var del = $("#b-del");
      if (q.delivery_fee > 0) { del.textContent = money(q.delivery_fee); del.className = ""; }
      else { del.textContent = ls.length ? "FREE" : money(0); del.className = ls.length ? "free" : ""; }
      $("#b-total").textContent = money(q.total);
      var bar = $("#cartbar");
      bar.classList.toggle("show", count > 0);
      $("#cb-count").textContent = count + (count === 1 ? " item" : " items");
      $("#cb-total").textContent = money(q.total);
      $("#checkout").disabled = !count;
    }
    function doQuote() {
      var items = lines().map(function (l) { return { menu_item_id: parseInt(l.id, 10), quantity: l.qty }; });
      if (!items.length) { quote = null; renderBill(); return; }
      api("/api/quote", "POST", { items: items, coupon: coupon }).then(function (res) {
        quote = res.j;
        var msg = $("#coupon-msg");
        if (coupon) {
          if (quote.coupon_error) { msg.className = "msg err"; msg.textContent = quote.coupon_error; coupon = null; }
          else { msg.className = "msg ok"; msg.textContent = "Coupon " + quote.coupon + " applied"; }
        } else { msg.textContent = ""; }
        renderBill();
      });
    }
    function requote() { renderBill(); clearTimeout(qTimer); qTimer = setTimeout(doQuote, 120); }
    function refresh() { saveCart(); updateCards(); renderLines(); requote(); }
    function change(id, d) {
      var l = cart[id]; if (!l) return;
      l.qty += d; if (l.qty <= 0) delete cart[id];
      refresh();
    }
    function addItem(card) {
      var id = card.dataset.id;
      if (cart[id]) cart[id].qty += 1;
      else cart[id] = { id: id, name: card.dataset.name, price: parseFloat(card.dataset.price), qty: 1 };
      refresh();
    }

    grid.addEventListener("click", function (e) {
      var card = e.target.closest(".dish"); if (!card) return;
      if (e.target.closest(".add")) { addItem(card); toast(card.dataset.name + " added"); }
      else if (e.target.closest(".plus")) { addItem(card); }
      else if (e.target.closest(".minus")) { change(card.dataset.id, -1); }
      else if (e.target.closest(".fav")) {
        if (!window.LOGGED_IN) { window.location = "/login"; return; }
        api("/api/favorites/" + card.dataset.id, "POST").then(function (res) {
          if (!res.ok) return;
          card.dataset.fav = res.j.favorite ? "1" : "0";
          $(".fav", card).classList.toggle("on", res.j.favorite);
          toast(res.j.favorite ? "Saved to favourites" : "Removed from favourites");
          applyFilter();
        });
      }
    });

    var panel = $("#cart"), overlay = $("#overlay");
    function openCart() { panel.classList.add("open"); overlay.classList.add("show"); }
    function closeCart() { panel.classList.remove("open"); overlay.classList.remove("show"); }
    $("#cartbar").onclick = openCart; $("#cart-close").onclick = closeCart; overlay.onclick = closeCart;

    $("#apply").onclick = function () { coupon = $("#coupon").value.trim().toUpperCase() || null; doQuote(); };
    $$(".offer").forEach(function (o) {
      o.onclick = function () {
        $("#coupon").value = o.dataset.code; coupon = o.dataset.code;
        toast("Code " + o.dataset.code + " ready: add items and open your cart");
        if (lines().length) doQuote();
      };
    });

    // saved delivery details
    var saved = store("details") || {};
    if (saved.address) $("#d-address").value = saved.address;
    if (saved.phone) $("#d-phone").value = saved.phone;
    if (saved.payment) { var r = $('input[name="pay"][value="' + saved.payment + '"]'); if (r) r.checked = true; }

    $("#checkout").onclick = function () {
      if (!window.LOGGED_IN) { window.location = "/login"; return; }
      var msg = $("#checkout-msg"); msg.className = "msg"; msg.textContent = "";
      var body = {
        items: lines().map(function (l) { return { menu_item_id: parseInt(l.id, 10), quantity: l.qty }; }),
        coupon: coupon,
        address: $("#d-address").value.trim(),
        phone: $("#d-phone").value.trim(),
        note: $("#d-note").value.trim(),
        payment_method: ($('input[name="pay"]:checked') || {}).value || "cod"
      };
      var btn = $("#checkout"); btn.disabled = true;
      api("/api/orders", "POST", body).then(function (res) {
        btn.disabled = false;
        if (!res.ok) { msg.className = "msg err"; msg.textContent = res.j.error || "Could not place order"; return; }
        store("details", { address: body.address, phone: body.phone, payment: body.payment_method });
        cart = {}; saveCart(); window.location = "/orders";
      });
    };

    updateCards(); renderLines(); renderBill(); if (lines().length) doQuote(); applyFilter();
  }

  // ---- orders page: live tracking, reorder, cancel, rate ----
  var orderCards = $$(".order-card");
  if (orderCards.length) {
    var flow = ["placed", "preparing", "out_for_delivery", "delivered"];
    setInterval(function () {
      api("/api/orders").then(function (res) {
        if (!res.ok) return;
        res.j.forEach(function (o) {
          var card = $('.order-card[data-id="' + o.id + '"]'); if (!card) return;
          if (card.dataset.status !== o.status) {
            if (o.status === "delivered" || o.status === "cancelled" || card.dataset.status === "placed") { window.location.reload(); return; }
            card.dataset.status = o.status;
          }
          var badge = $(".badge", card); badge.textContent = o.status_label; badge.className = "badge " + o.status;
          var idx = flow.indexOf(o.status);
          $$(".step", card).forEach(function (s, i) { s.classList.toggle("done", idx >= 0 && i <= idx); });
        });
      });
    }, 8000);

    orderCards.forEach(function (card) {
      var id = card.dataset.id;
      var re = $(".reorder", card);
      if (re) re.onclick = function () {
        api("/api/orders/" + id + "/reorder").then(function (res) {
          if (!res.ok || !res.j.length) { toast("Those items are no longer available"); return; }
          var cart = {}; res.j.forEach(function (l) { cart[l.id] = { id: String(l.id), name: l.name, price: l.price, qty: l.qty }; });
          store("cart_v2", cart); window.location = "/";
        });
      };
      var cancel = $(".cancel", card);
      if (cancel) cancel.onclick = function () {
        if (!confirm("Cancel this order?")) return;
        api("/api/orders/" + id + "/cancel", "POST").then(function (res) { if (res.ok) window.location.reload(); else toast(res.j.error || "Could not cancel"); });
      };
      var rate = $(".rate", card);
      if (rate) {
        var val = 0, stars = $$(".pick button", rate);
        stars.forEach(function (b) {
          b.onclick = function () { val = parseInt(b.dataset.v, 10); stars.forEach(function (s) { s.classList.toggle("on", parseInt(s.dataset.v, 10) <= val); }); };
        });
        $(".send-review", rate).onclick = function () {
          if (!val) { toast("Pick a star rating"); return; }
          api("/api/orders/" + id + "/review", "POST", { rating: val, review: $("textarea", rate).value }).then(function (res) {
            if (res.ok) window.location.reload(); else toast(res.j.error || "Could not save review");
          });
        };
      }
    });
  }

  // ---- admin ----
  $$(".status-select").forEach(function (sel) {
    sel.addEventListener("change", function () {
      api("/api/orders/" + sel.dataset.id + "/status", "PUT", { status: sel.value })
        .then(function (res) { toast(res.ok ? "Order #" + sel.dataset.id + " updated" : "Update failed"); });
    });
  });
  $$(".auto-submit").forEach(function (inp) { inp.addEventListener("change", function () { if (inp.files.length) inp.form.submit(); }); });
})();
