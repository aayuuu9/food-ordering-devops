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
CATEGORY_ICONS = {"Starters": "🥗", "Mains": "🍛", "Desserts": "🍰", "Drinks": "🥤"}
PAYMENT_METHODS = {"cod": "Cash on delivery", "upi": "UPI", "card": "Card"}


def _now():
    return datetime.now(timezone.utc)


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
    is_veg = db.Column(db.Boolean, default=True)

    def to_dict(self, image_ts=None):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "price": self.price,
            "category": self.category or "Mains",
            "emoji": self.emoji or "🍽️",
            "available": True if self.available is None else self.available,
            "is_veg": True if self.is_veg is None else self.is_veg,
            "image_url": (
                f"/media/menu/{self.id}?v={int(image_ts.timestamp())}" if image_ts else None
            ),
        }


class MenuImage(db.Model):
    """Dish photos live in the database so every replica / Blue-Green version sees them."""

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("menu_item.id"), unique=True, nullable=False)
    mime = db.Column(db.String(40), default="image/jpeg")
    data = db.Column(db.LargeBinary, nullable=False)
    updated_at = db.Column(db.DateTime, default=_now)


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("menu_item.id"), nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "item_id", name="uq_fav"),)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    subtotal = db.Column(db.Float, default=0)
    discount = db.Column(db.Float, default=0)
    tax = db.Column(db.Float, default=0)
    delivery_fee = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    coupon = db.Column(db.String(20))
    status = db.Column(db.String(20), default="placed")
    address = db.Column(db.String(255))
    phone = db.Column(db.String(20))
    note = db.Column(db.String(255))
    payment_method = db.Column(db.String(20), default="cod")
    eta_minutes = db.Column(db.Integer, default=35)
    rating = db.Column(db.Integer)
    review = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=_now)
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan")
    user = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "customer": self.user.username if self.user else None,
            "subtotal": self.subtotal or 0,
            "discount": self.discount or 0,
            "tax": self.tax or 0,
            "delivery_fee": self.delivery_fee or 0,
            "total": self.total,
            "coupon": self.coupon,
            "status": self.status,
            "status_label": STATUS_LABELS.get(self.status, self.status),
            "address": self.address,
            "phone": self.phone,
            "note": self.note,
            "payment_method": self.payment_method or "cod",
            "payment_label": PAYMENT_METHODS.get(self.payment_method or "cod", "Cash on delivery"),
            "eta_minutes": self.eta_minutes or 35,
            "rating": self.rating,
            "review": self.review,
            "created_at": self.created_at.isoformat(),
            "items": [
                {"name": i.name, "quantity": i.quantity, "price": i.price}
                for i in self.items
            ],
        }


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    menu_item_id = db.Column(db.Integer)
    name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
