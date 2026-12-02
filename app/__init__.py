import os
import time

from flask import Flask, g, jsonify, render_template, request
from flask_sqlalchemy import SQLAlchemy
from prometheus_client import Counter, Histogram
from sqlalchemy import inspect, text

db = SQLAlchemy()

REQUEST_COUNT = Counter(
    "http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds", "Request latency in seconds", ["endpoint"]
)
ORDERS_PLACED = Counter("orders_placed_total", "Total orders placed")
ORDER_REVENUE = Counter("order_revenue_total", "Total revenue of placed orders")
ORDER_STATUS_CHANGES = Counter(
    "order_status_changes_total", "Order status transitions", ["status"]
)
IMAGE_UPLOADS = Counter("menu_image_uploads_total", "Menu images uploaded")
REVIEWS_SUBMITTED = Counter("reviews_submitted_total", "Order reviews submitted")

# Lightweight migrations: add new columns to tables created by an older version.
MIGRATIONS = [
    ("menu_item", "category", "VARCHAR(40) DEFAULT 'Mains'"),
    ("menu_item", "emoji", "VARCHAR(16) DEFAULT ''"),
    ("menu_item", "available", "BOOLEAN DEFAULT TRUE"),
    ("order", "coupon", "VARCHAR(20)"),
    ("order", "discount", "FLOAT DEFAULT 0"),
    ("menu_item", "is_veg", "BOOLEAN DEFAULT TRUE"),
    ("order", "subtotal", "FLOAT DEFAULT 0"),
    ("order", "delivery_fee", "FLOAT DEFAULT 0"),
    ("order", "tax", "FLOAT DEFAULT 0"),
    ("order", "address", "VARCHAR(255)"),
    ("order", "phone", "VARCHAR(20)"),
    ("order", "note", "VARCHAR(255)"),
    ("order", "payment_method", "VARCHAR(20) DEFAULT 'cod'"),
    ("order", "eta_minutes", "INTEGER DEFAULT 35"),
    ("order", "rating", "INTEGER"),
    ("order", "review", "VARCHAR(300)"),
    ("order_item", "menu_item_id", "INTEGER"),
]


def ensure_columns():
    insp = inspect(db.engine)
    tables = insp.get_table_names()
    for table, column, ddl in MIGRATIONS:
        if table not in tables:
            continue
        if column in [c["name"] for c in insp.get_columns(table)]:
            continue
        try:
            db.session.execute(text(f'ALTER TABLE "{table}" ADD COLUMN {column} {ddl}'))
            db.session.commit()
        except Exception:
            db.session.rollback()


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-change-me"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///food.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    )
    if config:
        app.config.update(config)

    db.init_app(app)

    from .routes import bp

    app.register_blueprint(bp)
    register_metrics(app)
    register_errors(app)

    with app.app_context():
        db.create_all()
        ensure_columns()
    return app


def register_metrics(app):
    @app.before_request
    def start_timer():
        g.start = time.time()

    @app.after_request
    def record_metrics(response):
        endpoint = request.endpoint or "unknown"
        REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
        if hasattr(g, "start"):
            REQUEST_LATENCY.labels(endpoint).observe(time.time() - g.start)
        return response


def register_errors(app):
    def respond(code, message):
        if request.path.startswith("/api/"):
            return jsonify(error=message), code
        return render_template("error.html", code=code, message=message), code

    @app.errorhandler(404)
    def not_found(_):
        return respond(404, "Not found")

    @app.errorhandler(413)
    def too_large(_):
        return respond(413, "Upload too large (max 4 MB image)")

    @app.errorhandler(405)
    def not_allowed(_):
        return respond(405, "Method not allowed")

    @app.errorhandler(500)
    def server_error(_):
        db.session.rollback()
        return respond(500, "Internal server error")
