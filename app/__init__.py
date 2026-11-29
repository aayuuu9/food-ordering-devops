import os
import time

from flask import Flask, g, jsonify, render_template, request
from flask_sqlalchemy import SQLAlchemy
from prometheus_client import Counter, Histogram

db = SQLAlchemy()

REQUEST_COUNT = Counter(
    "http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds", "Request latency in seconds", ["endpoint"]
)
ORDERS_PLACED = Counter("orders_placed_total", "Total orders placed")


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-change-me"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///food.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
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

    @app.errorhandler(405)
    def not_allowed(_):
        return respond(405, "Method not allowed")

    @app.errorhandler(500)
    def server_error(_):
        db.session.rollback()
        return respond(500, "Internal server error")
