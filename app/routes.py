from functools import wraps

from flask import (Blueprint, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from . import ORDERS_PLACED, db
from .models import MenuItem, Order, OrderItem, User

bp = Blueprint("main", __name__)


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
def inject_user():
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


def create_order(user, items):
    """items: list of (menu_item_id, quantity). Raises ValueError on bad input."""
    order = Order(user_id=user.id)
    total = 0
    for item_id, qty in items:
        qty = int(qty)
        if qty <= 0:
            continue
        menu_item = db.session.get(MenuItem, int(item_id))
        if not menu_item:
            raise ValueError(f"Menu item {item_id} not found")
        order.items.append(
            OrderItem(name=menu_item.name, quantity=qty, price=menu_item.price)
        )
        total += menu_item.price * qty
    if not order.items:
        raise ValueError("Order must contain at least one item")
    order.total = round(total, 2)
    db.session.add(order)
    db.session.commit()
    ORDERS_PLACED.inc()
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


# ---------- web pages ----------
@bp.route("/")
def index():
    return render_template("index.html", items=MenuItem.query.order_by(MenuItem.id).all())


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


@bp.route("/order", methods=["POST"])
@login_required
def place_order():
    items = [
        (key.split("_", 1)[1], value or 0)
        for key, value in request.form.items()
        if key.startswith("qty_")
    ]
    try:
        create_order(current_user(), items)
        flash("Order placed!")
        return redirect(url_for("main.my_orders"))
    except ValueError as e:
        flash(str(e))
        return redirect(url_for("main.index"))


@bp.route("/orders")
@login_required
def my_orders():
    orders = (
        Order.query.filter_by(user_id=current_user().id).order_by(Order.id.desc()).all()
    )
    return render_template("orders.html", orders=orders)


@bp.route("/admin/menu", methods=["POST"])
@admin_required
def admin_add_item():
    try:
        db.session.add(
            MenuItem(
                name=request.form["name"],
                description=request.form.get("description", ""),
                price=float(request.form["price"]),
            )
        )
        db.session.commit()
    except (KeyError, ValueError):
        flash("Invalid item")
    return redirect(url_for("main.index"))


@bp.route("/admin/menu/<int:item_id>/delete", methods=["POST"])
@admin_required
def admin_delete_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if item:
        db.session.delete(item)
        db.session.commit()
    return redirect(url_for("main.index"))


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
        order = create_order(current_user(), items)
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e) or "Invalid order"), 400
    return jsonify(order.to_dict()), 201
