import io
import re
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (Blueprint, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from PIL import Image
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, text

from . import (IMAGE_UPLOADS, ORDER_REVENUE, ORDER_STATUS_CHANGES, ORDERS_PLACED,
               REVIEWS_SUBMITTED, db)
from .models import (CATEGORIES, CATEGORY_ICONS, PAYMENT_METHODS, STATUS_LABELS,
                     STATUSES, Favorite, MenuImage, MenuItem, Order, OrderItem, User)

bp = Blueprint("main", __name__)

TAX_RATE = 0.05
DELIVERY_FEE = 40.0
FREE_DELIVERY_ABOVE = 499.0

COUPONS = {
    "FIRST10": {"percent": 10, "min": 0, "label": "10% off your order"},
    "FEAST20": {"percent": 20, "min": 500, "label": "20% off orders above 500"},
}

SAMPLE_MENU = [
    ("Garlic Bread", "Toasted with herb butter", 120, "Starters", "🥖", True),
    ("Paneer Tikka", "Smoky grilled cottage cheese", 220, "Starters", "🍢", True),
    ("Chicken Wings", "Spicy glazed wings", 249, "Starters", "🍗", False),
    ("Tomato Soup", "Creamy, served hot", 140, "Starters", "🍲", True),
    ("Margherita Pizza", "Basil, mozzarella, tomato", 299, "Mains", "🍕", True),
    ("Veg Burger", "Crispy patty, cheese, fresh veggies", 169, "Mains", "🍔", True),
    ("Butter Chicken", "Rich and creamy, with naan", 349, "Mains", "🍛", False),
    ("Pasta Alfredo", "Creamy white sauce pasta", 259, "Mains", "🍝", True),
    ("Chocolate Brownie", "Warm, with fudge", 149, "Desserts", "🍫", True),
    ("Ice Cream Sundae", "Three scoops, nuts and syrup", 179, "Desserts", "🍨", True),
    ("Cold Coffee", "Thick and chilled", 119, "Drinks", "☕", True),
    ("Fresh Lime Soda", "Sweet or salted", 79, "Drinks", "🍋", True),
    ("Mango Shake", "Made with real mangoes", 129, "Drinks", "🥭", True),
]


# ---------- helpers ----------
def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify(error="Login required"), 401
            return redirect(url_for("main.login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user().is_admin:
            if request.path.startswith("/api/"):
                return jsonify(error="Admin only"), 403
            flash("Admin only")
            return redirect(url_for("main.index"))
        return view(*args, **kwargs)

    return wrapped


@bp.app_context_processor
def inject_globals():
    return {"user": current_user(), "payment_methods": PAYMENT_METHODS}


def register_user(username, password):
    if not username or not password:
        raise ValueError("Username and password are required")
    if User.query.filter_by(username=username).first():
        raise ValueError("Username already taken")
    user = User(username=username, is_admin=(User.query.count() == 0))
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def process_image(file_storage):
    """Validate, resize and re-encode an uploaded photo as JPEG."""
    raw = file_storage.read()
    if not raw:
        raise ValueError("Empty file")
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("Image must be under 4 MB")
    try:
        Image.open(io.BytesIO(raw)).verify()
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        raise ValueError("File is not a valid image")
    img.thumbnail((900, 900))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=82, optimize=True)
    return out.getvalue()


def set_menu_image(item_id, file_storage):
    data = process_image(file_storage)
    row = MenuImage.query.filter_by(item_id=item_id).first()
    if row:
        row.data = data
        row.updated_at = datetime.now(timezone.utc)
    else:
        db.session.add(MenuImage(item_id=item_id, data=data, mime="image/jpeg"))
    db.session.commit()
    IMAGE_UPLOADS.inc()


def menu_dicts(user=None):
    items = MenuItem.query.order_by(MenuItem.id).all()
    stamps = {r[0]: r[1] for r in db.session.query(MenuImage.item_id, MenuImage.updated_at)}
    top = (
        db.session.query(OrderItem.name)
        .group_by(OrderItem.name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(3)
        .all()
    )
    popular = {n for (n,) in top}
    favs = set()
    if user:
        favs = {f.item_id for f in Favorite.query.filter_by(user_id=user.id).all()}
    result = []
    for i in items:
        d = i.to_dict(stamps.get(i.id))
        d["popular"] = d["name"] in popular
        d["fav"] = i.id in favs
        result.append(d)
    return result


def apply_coupon(subtotal, code):
    """Return (discount, normalised_code). Raises ValueError if invalid."""
    if not code:
        return 0.0, None
    code = code.strip().upper()
    coupon = COUPONS.get(code)
    if not coupon:
        raise ValueError("Invalid coupon code")
    if subtotal < coupon["min"]:
        raise ValueError(f"Coupon {code} needs an order of at least ₹{coupon['min']}")
    return round(subtotal * coupon["percent"] / 100, 2), code


def price_breakdown(subtotal, coupon_code=None):
    discount, code = apply_coupon(subtotal, coupon_code)
    taxable = subtotal - discount
    tax = round(taxable * TAX_RATE, 2)
    delivery = 0.0 if (subtotal <= 0 or subtotal >= FREE_DELIVERY_ABOVE) else DELIVERY_FEE
    return {
        "subtotal": round(subtotal, 2),
        "discount": discount,
        "coupon": code,
        "tax": tax,
        "delivery_fee": delivery,
        "total": round(taxable + tax + delivery, 2),
    }


def create_order(user, items, coupon_code=None, details=None):
    """items: list of (menu_item_id, quantity). Raises ValueError on bad input."""
    details = details or {}
    address = (details.get("address") or "").strip()
    phone = re.sub(r"[^\d+]", "", details.get("phone") or "")
    payment = (details.get("payment_method") or "cod").lower()
    if len(address) < 5:
        raise ValueError("Please enter a delivery address")
    if not 7 <= len(phone.replace("+", "")) <= 15:
        raise ValueError("Please enter a valid phone number")
    if payment not in PAYMENT_METHODS:
        raise ValueError("Invalid payment method")

    order = Order(user_id=user.id)
    subtotal, count = 0, 0
    for item_id, qty in items:
        qty = int(qty)
        if qty <= 0:
            continue
        menu_item = db.session.get(MenuItem, int(item_id))
        if not menu_item:
            raise ValueError(f"Menu item {item_id} not found")
        if menu_item.available is False:
            raise ValueError(f"{menu_item.name} is currently unavailable")
        order.items.append(
            OrderItem(menu_item_id=menu_item.id, name=menu_item.name, quantity=qty,
                      price=menu_item.price)
        )
        subtotal += menu_item.price * qty
        count += qty
    if not order.items:
        raise ValueError("Order must contain at least one item")

    p = price_breakdown(subtotal, coupon_code)
    order.subtotal, order.discount, order.coupon = p["subtotal"], p["discount"], p["coupon"]
    order.tax, order.delivery_fee, order.total = p["tax"], p["delivery_fee"], p["total"]
    order.address, order.phone = address[:255], phone[:20]
    order.note = (details.get("note") or "").strip()[:255]
    order.payment_method = payment
    order.eta_minutes = 25 + min(15, 2 * count)
    db.session.add(order)
    db.session.commit()
    ORDERS_PLACED.inc()
    ORDER_REVENUE.inc(order.total)
    return order


def set_status(order, status):
    if status not in STATUSES:
        raise ValueError("Invalid status")
    order.status = status
    db.session.commit()
    ORDER_STATUS_CHANGES.labels(status).inc()


def compute_stats():
    revenue = db.session.query(func.coalesce(func.sum(Order.total), 0)).filter(
        Order.status != "cancelled"
    ).scalar()
    top = (
        db.session.query(OrderItem.name, func.sum(OrderItem.quantity).label("qty"))
        .group_by(OrderItem.name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
        .all()
    )
    by_status = dict(
        db.session.query(Order.status, func.count(Order.id)).group_by(Order.status).all()
    )
    since = datetime.now(timezone.utc) - timedelta(days=6)
    daily = {}
    for i in range(7):
        day = (since + timedelta(days=i)).date()
        daily[day] = 0.0
    for o in Order.query.filter(Order.status != "cancelled").all():
        d = o.created_at.date()
        if d in daily:
            daily[d] += o.total or 0
    avg, cnt = db.session.query(func.avg(Order.rating), func.count(Order.rating)).one()
    return {
        "total_orders": Order.query.count(),
        "revenue": round(float(revenue), 2),
        "active_orders": sum(by_status.get(s, 0) for s in ("placed", "preparing", "out_for_delivery")),
        "delivered_orders": by_status.get("delivered", 0),
        "customers": User.query.count(),
        "menu_items": MenuItem.query.count(),
        "avg_rating": round(float(avg), 1) if avg else None,
        "rating_count": int(cnt or 0),
        "by_status": by_status,
        "daily": [{"day": d.strftime("%a"), "revenue": round(v, 2)} for d, v in daily.items()],
        "top_items": [{"name": n, "quantity": int(q)} for n, q in top],
    }


def owned_order(order_id):
    order = db.session.get(Order, order_id)
    if not order or order.user_id != current_user().id:
        return None
    return order


# ---------- ops endpoints ----------
@bp.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok"), 200
    except Exception:
        return jsonify(status="db_unavailable"), 503


@bp.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


@bp.route("/media/menu/<int:item_id>")
def menu_image(item_id):
    row = MenuImage.query.filter_by(item_id=item_id).first()
    if not row:
        return jsonify(error="Not found"), 404
    resp = Response(row.data, mimetype=row.mime or "image/jpeg")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


# ---------- web pages ----------
@bp.route("/")
def index():
    user = current_user()
    items = menu_dicts(user)
    cats = [c for c in CATEGORIES if any(i["category"] == c for i in items)]
    cats += sorted({i["category"] for i in items} - set(CATEGORIES))
    stats = compute_stats()
    return render_template(
        "index.html", items=items, categories=cats, icons=CATEGORY_ICONS,
        avg_rating=stats["avg_rating"], rating_count=stats["rating_count"],
        coupons=COUPONS, free_above=FREE_DELIVERY_ABOVE, delivery_fee=DELIVERY_FEE,
    )


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            user = register_user(
                request.form.get("username", "").strip(), request.form.get("password", "")
            )
            session["user_id"] = user.id
            return redirect(url_for("main.index"))
        except ValueError as e:
            flash(str(e))
    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "")).first()
        if user and user.check_password(request.form.get("password", "")):
            session["user_id"] = user.id
            return redirect(url_for("main.index"))
        flash("Invalid credentials")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.index"))


@bp.route("/orders")
@login_required
def my_orders():
    orders = (
        Order.query.filter_by(user_id=current_user().id).order_by(Order.id.desc()).all()
    )
    return render_template(
        "orders.html", orders=[o.to_dict() for o in orders], labels=STATUS_LABELS
    )


@bp.route("/favorites")
@login_required
def favorites_page():
    items = [i for i in menu_dicts(current_user()) if i["fav"]]
    return render_template("favorites.html", items=items)


@bp.route("/admin")
@admin_required
def admin_dashboard():
    orders = Order.query.order_by(Order.id.desc()).limit(50).all()
    stats = compute_stats()
    peak = max([d["revenue"] for d in stats["daily"]] + [1])
    return render_template(
        "admin.html",
        stats=stats,
        peak=peak,
        orders=[o.to_dict() for o in orders],
        items=menu_dicts(),
        statuses=STATUSES,
        labels=STATUS_LABELS,
        categories=CATEGORIES,
    )


@bp.route("/admin/menu", methods=["POST"])
@admin_required
def admin_add_item():
    try:
        item = MenuItem(
            name=request.form["name"],
            description=request.form.get("description", ""),
            price=float(request.form["price"]),
            category=request.form.get("category") or "Mains",
            emoji=request.form.get("emoji", "").strip(),
            is_veg=request.form.get("is_veg", "1") == "1",
            available=True,
        )
        db.session.add(item)
        db.session.commit()
    except (KeyError, ValueError):
        flash("Invalid item")
        return redirect(url_for("main.admin_dashboard"))
    photo = request.files.get("image")
    if photo and photo.filename:
        try:
            set_menu_image(item.id, photo)
        except ValueError as e:
            flash(f"Item added, but image rejected: {e}")
    return redirect(url_for("main.admin_dashboard"))


@bp.route("/admin/menu/<int:item_id>/image", methods=["POST"])
@admin_required
def admin_upload_image(item_id):
    if not db.session.get(MenuItem, item_id):
        flash("Item not found")
    else:
        photo = request.files.get("image")
        try:
            if not photo or not photo.filename:
                raise ValueError("Choose an image first")
            set_menu_image(item_id, photo)
            flash("Photo updated")
        except ValueError as e:
            flash(str(e))
    return redirect(url_for("main.admin_dashboard"))


def delete_item_and_related(item):
    MenuImage.query.filter_by(item_id=item.id).delete()
    Favorite.query.filter_by(item_id=item.id).delete()
    db.session.delete(item)
    db.session.commit()


@bp.route("/admin/menu/<int:item_id>/delete", methods=["POST"])
@admin_required
def admin_delete_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if item:
        delete_item_and_related(item)
    return redirect(url_for("main.admin_dashboard"))


@bp.route("/admin/menu/<int:item_id>/toggle", methods=["POST"])
@admin_required
def admin_toggle_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if item:
        item.available = not (item.available is not False)
        db.session.commit()
    return redirect(url_for("main.admin_dashboard"))


@bp.route("/admin/seed", methods=["POST"])
@admin_required
def admin_seed():
    existing = {i.name for i in MenuItem.query.all()}
    for name, desc, price, cat, emoji, veg in SAMPLE_MENU:
        if name not in existing:
            db.session.add(
                MenuItem(name=name, description=desc, price=price, category=cat,
                         emoji=emoji, is_veg=veg, available=True)
            )
    db.session.commit()
    flash("Sample menu loaded")
    return redirect(url_for("main.admin_dashboard"))


# ---------- REST API ----------
@bp.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    try:
        user = register_user(data.get("username", "").strip(), data.get("password", ""))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    session["user_id"] = user.id
    return jsonify(id=user.id, username=user.username, is_admin=user.is_admin), 201


@bp.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    user = User.query.filter_by(username=data.get("username", "")).first()
    if user and user.check_password(data.get("password", "")):
        session["user_id"] = user.id
        return jsonify(message="logged in")
    return jsonify(error="Invalid credentials"), 401


@bp.route("/api/menu", methods=["GET"])
def api_menu_list():
    return jsonify(menu_dicts(current_user()))


@bp.route("/api/menu", methods=["POST"])
@admin_required
def api_menu_create():
    data = request.get_json(silent=True) or {}
    try:
        item = MenuItem(
            name=data["name"],
            description=data.get("description", ""),
            price=float(data["price"]),
            category=data.get("category") or "Mains",
            emoji=data.get("emoji", ""),
            is_veg=bool(data.get("is_veg", True)),
            available=True,
        )
    except (KeyError, ValueError, TypeError):
        return jsonify(error="name and numeric price are required"), 400
    db.session.add(item)
    db.session.commit()
    return jsonify(item.to_dict()), 201


@bp.route("/api/menu/<int:item_id>", methods=["PUT"])
@admin_required
def api_menu_update(item_id):
    item = db.session.get(MenuItem, item_id)
    if not item:
        return jsonify(error="Not found"), 404
    data = request.get_json(silent=True) or {}
    try:
        item.name = data.get("name", item.name)
        item.description = data.get("description", item.description)
        item.price = float(data.get("price", item.price))
        item.category = data.get("category", item.category)
        item.emoji = data.get("emoji", item.emoji)
        if "available" in data:
            item.available = bool(data["available"])
        if "is_veg" in data:
            item.is_veg = bool(data["is_veg"])
    except (ValueError, TypeError):
        return jsonify(error="price must be numeric"), 400
    db.session.commit()
    return jsonify(item.to_dict())


@bp.route("/api/menu/<int:item_id>", methods=["DELETE"])
@admin_required
def api_menu_delete(item_id):
    item = db.session.get(MenuItem, item_id)
    if not item:
        return jsonify(error="Not found"), 404
    delete_item_and_related(item)
    return "", 204


@bp.route("/api/menu/<int:item_id>/image", methods=["POST"])
@admin_required
def api_menu_image(item_id):
    if not db.session.get(MenuItem, item_id):
        return jsonify(error="Not found"), 404
    photo = request.files.get("image")
    try:
        if not photo:
            raise ValueError("Send the file in the 'image' field")
        set_menu_image(item_id, photo)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(image_url=f"/media/menu/{item_id}"), 201


@bp.route("/api/menu/<int:item_id>/image", methods=["DELETE"])
@admin_required
def api_menu_image_delete(item_id):
    MenuImage.query.filter_by(item_id=item_id).delete()
    db.session.commit()
    return "", 204


@bp.route("/api/coupon", methods=["POST"])
def api_coupon():
    data = request.get_json(silent=True) or {}
    try:
        discount, code = apply_coupon(float(data.get("subtotal", 0)), data.get("code"))
    except (ValueError, TypeError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(code=code, discount=discount)


@bp.route("/api/quote", methods=["POST"])
def api_quote():
    """Price a cart on the server so the UI always shows the real total."""
    data = request.get_json(silent=True) or {}
    subtotal = 0.0
    for entry in data.get("items", []):
        try:
            item = db.session.get(MenuItem, int(entry["menu_item_id"]))
            qty = int(entry["quantity"])
        except (KeyError, ValueError, TypeError):
            continue
        if item and qty > 0:
            subtotal += item.price * qty
    coupon_error = None
    try:
        quote = price_breakdown(subtotal, data.get("coupon"))
    except ValueError as e:
        coupon_error = str(e)
        quote = price_breakdown(subtotal, None)
    quote["coupon_error"] = coupon_error
    return jsonify(quote)


@bp.route("/api/favorites", methods=["GET"])
@login_required
def api_favorites():
    ids = [f.item_id for f in Favorite.query.filter_by(user_id=current_user().id).all()]
    return jsonify(ids)


@bp.route("/api/favorites/<int:item_id>", methods=["POST"])
@login_required
def api_favorite_toggle(item_id):
    if not db.session.get(MenuItem, item_id):
        return jsonify(error="Not found"), 404
    uid = current_user().id
    fav = Favorite.query.filter_by(user_id=uid, item_id=item_id).first()
    if fav:
        db.session.delete(fav)
        state = False
    else:
        db.session.add(Favorite(user_id=uid, item_id=item_id))
        state = True
    db.session.commit()
    return jsonify(favorite=state)


@bp.route("/api/orders", methods=["GET"])
@login_required
def api_orders_list():
    orders = (
        Order.query.filter_by(user_id=current_user().id).order_by(Order.id.desc()).all()
    )
    return jsonify([o.to_dict() for o in orders])


@bp.route("/api/orders", methods=["POST"])
@login_required
def api_orders_create():
    data = request.get_json(silent=True) or {}
    try:
        items = [(i["menu_item_id"], i["quantity"]) for i in data.get("items", [])]
        order = create_order(current_user(), items, data.get("coupon"), data)
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e) or "Invalid order"), 400
    return jsonify(order.to_dict()), 201


@bp.route("/api/orders/<int:order_id>/cancel", methods=["POST"])
@login_required
def api_order_cancel(order_id):
    order = owned_order(order_id)
    if not order:
        return jsonify(error="Not found"), 404
    if order.status != "placed":
        return jsonify(error="Only orders that are still 'placed' can be cancelled"), 400
    set_status(order, "cancelled")
    return jsonify(order.to_dict())


@bp.route("/api/orders/<int:order_id>/review", methods=["POST"])
@login_required
def api_order_review(order_id):
    order = owned_order(order_id)
    if not order:
        return jsonify(error="Not found"), 404
    if order.status != "delivered":
        return jsonify(error="You can review an order after it is delivered"), 400
    data = request.get_json(silent=True) or {}
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        return jsonify(error="Rating must be 1 to 5"), 400
    if not 1 <= rating <= 5:
        return jsonify(error="Rating must be 1 to 5"), 400
    order.rating = rating
    order.review = (data.get("review") or "").strip()[:300]
    db.session.commit()
    REVIEWS_SUBMITTED.inc()
    return jsonify(order.to_dict())


@bp.route("/api/orders/<int:order_id>/reorder", methods=["GET"])
@login_required
def api_order_reorder(order_id):
    order = owned_order(order_id)
    if not order:
        return jsonify(error="Not found"), 404
    lines = []
    for oi in order.items:
        item = db.session.get(MenuItem, oi.menu_item_id) if oi.menu_item_id else \
            MenuItem.query.filter_by(name=oi.name).first()
        if item and item.available is not False:
            lines.append({"id": item.id, "name": item.name, "price": item.price,
                          "qty": oi.quantity})
    return jsonify(lines)


@bp.route("/api/admin/orders", methods=["GET"])
@admin_required
def api_admin_orders():
    orders = Order.query.order_by(Order.id.desc()).limit(100).all()
    return jsonify([o.to_dict() for o in orders])


@bp.route("/api/orders/<int:order_id>/status", methods=["PUT"])
@admin_required
def api_order_status(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify(error="Not found"), 404
    data = request.get_json(silent=True) or {}
    try:
        set_status(order, data.get("status"))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(order.to_dict())


@bp.route("/api/stats", methods=["GET"])
@admin_required
def api_stats():
    return jsonify(compute_stats())
