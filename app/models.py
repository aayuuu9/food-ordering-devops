from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from . import db

STATUSES = ["placed", "preparing", "out_for_delivery", "delivered", "cancelled"]
STATUS_LABELS = {
    "placed": "Order placed",
    "preparing": "Preparing",
    "out_for_delivery": "Out for delivery",
    "delivered": "Delivered",
    "cancelled": "Cancelled",
}
CATEGORIES = ["Starters", "Mains", "Desserts", "Drinks"]


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255), default="")
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(40), default="Mains")
    emoji = db.Column(db.String(16), default="")
    available = db.Column(db.Boolean, default=True)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "price": self.price,
            "category": self.category or "Mains",
            "emoji": self.emoji or "🍽️",
            "available": True if self.available is None else self.available,
        }


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default="placed")
    coupon = db.Column(db.String(20))
    discount = db.Column(db.Float, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan")
    user = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "customer": self.user.username if self.user else None,
            "total": self.total,
            "discount": self.discount or 0,
            "coupon": self.coupon,
            "status": self.status,
            "status_label": STATUS_LABELS.get(self.status, self.status),
            "created_at": self.created_at.isoformat(),
            "items": [
                {"name": i.name, "quantity": i.quantity, "price": i.price}
                for i in self.items
            ],
        }


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
