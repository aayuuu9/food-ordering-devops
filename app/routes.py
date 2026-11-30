from functools import wraps

from flask import (Blueprint, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, text

from . import ORDER_REVENUE, ORDER_STATUS_CHANGES, ORDERS_PLACED, db
from .models import (CATEGORIES, STATUS_LABELS, STATUSES, MenuItem, Order,
                     OrderItem, User)

bp = Blueprint("main", __name__)

COUPONS = {
    "FIRST10": {"percent": 10, "min": 0, "label": "10% off your order"},
    "FEAST20": {"percent": 20, "min": 500, "label": "20% off orders above 500"},
}

SAMPLE_MENU = [
    ("Garlic Bread", "Toasted with herb butter", 120, "Starters", "🥖"),
    ("Paneer Tikka", "Smoky grilled cottage cheese", 220, "Starters", "🍢"),
    ("Tomato Soup", "Creamy, served hot", 140, "Starters", "🍲"),
    ("Margherita Pizza", "Basil, mozzarella, tomato", 299, "Mains", "🍕"),
    ("Veg Burger", "Crispy patty, cheese, fresh veggies", 169, "Mains", "🍔"),
    ("Butter Chicken", "Rich and creamy, with naan", 349, "Mains", "🍛"),
    ("Pasta Alfredo", "Creamy white sauce pasta", 259, "Mains", "🍝"),
    ("Chocolate Brownie", "Warm, with fudge", 149, "Desserts", "🍫"),
    ("Ice Cream Sundae", "Three scoops, nuts and syrup", 179, "Desserts", "🍨"),
    ("Cold Coffee", "Thick and chilled", 119, "Drinks", "☕"),
    ("Fresh Lime Soda", "Sweet or salted", 79, "Drinks", "🍋"),
    ("Mango Shake", "Made with real mangoes", 129, "Drinks", "🥭"),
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
    return {"user": current_user()}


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


def apply_coupon(subtotal, code):
    """Return (discount, normalised_code). Raises ValueError if invalid."""
    if not code:
        return 0.0, None
    code = code.strip().upper()
    coupon = COUPONS.get(code)
    if not coupon:
        raise ValueError("Invalid coupon code")
    if subtotal < coupon["min"]:
        raise ValueError(f"Coupon {code} needs an order of at least {coupon['min']}")
    return round(subtotal * coupon["percent"] / 100, 2), code


def create_order(user, items, coupon_code=None):
    """items: list of (menu_item_id, quantity). Raises ValueError on bad input."""
    order = Order(user_id=user.id)
    subtotal = 0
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
            OrderItem(name=menu_item.name, quantity=qty, price=menu_item.price)
        )
        subtotal += menu_item.price * qty
    if not order.items:
        raise ValueError("Order must contain at least one item")
    discount, code = apply_coupon(subtotal, coupon_code)
    order.discount = discount
    order.coupon = code
    order.total = round(subtotal - discount, 2)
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
    live = Order.query.filter(Order.status != "cancelled")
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
    return {
        "total_orders": Order.query.count(),
        "revenue": round(float(revenue), 2),
        "active_orders": Order.query.filter(
            Order.status.in_(["placed", "preparing", "out_for_delivery"])
        ).count(),
        "delivered_orders": live.filter(Order.status == "delivered").count(),
        "customers": User.query.count(),
        "menu_items": MenuItem.query.count(),
        "top_items": [{"name": n, "quantity": int(q)} for n, q in top],
    }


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


# ---------- web pages ----------
@bp.route("/")
def index():
    items = [i.to_dict() for i in MenuItem.query.order_by(MenuItem.id).all()]
    cats = [c for c in CATEGORIES if any(i["category"] == c for i in items)]
    cats += sorted({i["category"] for i in items} - set(CATEGORIES))
    return render_template("index.html", items=items, categories=cats)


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


@bp.route("/admin")
@admin_required
def admin_dashboard():
    orders = Order.query.order_by(Order.id.desc()).limit(50).all()
    items = MenuItem.query.order_by(MenuItem.id).all()
    return render_template(
        "admin.html",
        stats=compute_stats(),
        orders=[o.to_dict() for o in orders],
        items=[i.to_dict() for i in items],
        statuses=STATUSES,
        labels=STATUS_LABELS,
        categories=CATEGORIES,
    )


@bp.route("/admin/menu", methods=["POST"])
@admin_required
def admin_add_item():
    try:
        db.session.add(
            MenuItem(
                name=request.form["name"],
                description=request.form.get("description", ""),
                price=float(request.form["price"]),
                category=request.form.get("category") or "Mains",
                emoji=request.form.get("emoji", "").strip(),
                available=True,
            )
        )
        db.session.commit()
    except (KeyError, ValueError):
        flash("Invalid item")
    return redirect(url_for("main.admin_dashboard"))


@bp.route("/admin/menu/<int:item_id>/delete", methods=["POST"])
@admin_required
def admin_delete_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if item:
        db.session.delete(item)
        db.session.commit()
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
    for name, desc, price, cat, emoji in SAMPLE_MENU:
        if name not in existing:
            db.session.add(
                MenuItem(name=name, description=desc, price=price, category=cat,
                         emoji=emoji, available=True)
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
    return jsonify([i.to_dict() for i in MenuItem.query.order_by(MenuItem.id).all()])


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
    db.session.delete(item)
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
        order = create_order(current_user(), items, data.get("coupon"))
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e) or "Invalid order"), 400
    return jsonify(order.to_dict()), 201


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
