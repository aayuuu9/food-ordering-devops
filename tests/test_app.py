import io

import pytest
from PIL import Image

from app import create_app

DETAILS = {"address": "12 MG Road, Gurugram", "phone": "9876543210"}


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.test_client() as c:
        yield c


def register(client, name="admin", pw="pass123"):
    return client.post("/api/register", json={"username": name, "password": pw})


def make_item(client, name="Burger", price=100, **extra):
    return client.post("/api/menu", json={"name": name, "price": price, **extra}).json


def place(client, item_id, qty=1, **extra):
    body = {"items": [{"menu_item_id": item_id, "quantity": qty}], **DETAILS, **extra}
    return client.post("/api/orders", json=body)


def png_bytes(size=(1200, 900), color=(200, 60, 40)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    buf.seek(0)
    return buf


# ---------- basics ----------
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json["status"] == "ok"


def test_metrics_endpoint(client):
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert b"http_requests_total" in r.data


def test_register_login_and_duplicate(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 400
    assert client.post("/api/login", json={"username": "admin", "password": "bad"}).status_code == 401
    assert client.post("/api/login", json={"username": "admin", "password": "pass123"}).status_code == 200


def test_menu_crud_as_admin(client):
    register(client)  # first user is admin
    r = client.post("/api/menu", json={"name": "Pizza", "price": 250})
    assert r.status_code == 201
    item_id = r.json["id"]
    assert client.get("/api/menu").json[0]["name"] == "Pizza"
    assert client.put(f"/api/menu/{item_id}", json={"price": 300}).json["price"] == 300
    assert client.delete(f"/api/menu/{item_id}").status_code == 204
    assert client.get("/api/menu").json == []


def test_menu_requires_admin(client):
    register(client)
    client.get("/logout")
    register(client, "bob")
    assert client.post("/api/menu", json={"name": "X", "price": 1}).status_code == 403


def test_menu_validation(client):
    register(client)
    assert client.post("/api/menu", json={"name": "NoPrice"}).status_code == 400


def test_orders_require_login(client):
    assert client.get("/api/orders").status_code == 401


def test_404_json_for_api(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json["error"] == "Not found"


def test_web_pages_render(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/nowhere").status_code == 404


# ---------- ordering, pricing, coupons ----------
def test_price_breakdown_with_fees_and_tax(client):
    register(client)
    item = make_item(client, price=100)
    r = place(client, item["id"], 2)
    assert r.status_code == 201
    # subtotal 200 + 5% GST (10) + delivery 40
    assert r.json["subtotal"] == 200 and r.json["tax"] == 10
    assert r.json["delivery_fee"] == 40 and r.json["total"] == 250


def test_free_delivery_and_coupon(client):
    register(client)
    item = make_item(client, price=300)
    r = place(client, item["id"], 2, coupon="feast20")
    assert r.status_code == 201
    # 600 - 120 discount = 480, GST 24, free delivery above 499
    assert r.json["discount"] == 120 and r.json["tax"] == 24
    assert r.json["delivery_fee"] == 0 and r.json["total"] == 504
    assert r.json["coupon"] == "FEAST20"


def test_delivery_details_required(client):
    register(client)
    item = make_item(client)
    body = {"items": [{"menu_item_id": item["id"], "quantity": 1}]}
    assert client.post("/api/orders", json=body).status_code == 400
    bad = {**body, "address": "12 MG Road", "phone": "12"}
    assert client.post("/api/orders", json=bad).status_code == 400
    bad_pay = {**body, **DETAILS, "payment_method": "bitcoin"}
    assert client.post("/api/orders", json=bad_pay).status_code == 400


def test_payment_method_and_note_saved(client):
    register(client)
    item = make_item(client)
    r = place(client, item["id"], 1, payment_method="upi", note="No onions")
    assert r.json["payment_method"] == "upi" and r.json["note"] == "No onions"
    assert r.json["eta_minutes"] >= 25


def test_empty_order_rejected(client):
    register(client)
    r = client.post("/api/orders", json={"items": [], **DETAILS})
    assert r.status_code == 400


def test_unavailable_item_cannot_be_ordered(client):
    register(client)
    item = make_item(client)
    client.put(f"/api/menu/{item['id']}", json={"available": False})
    assert place(client, item["id"]).status_code == 400


def test_quote_endpoint(client):
    register(client)
    item = make_item(client, price=100)
    body = {"items": [{"menu_item_id": item["id"], "quantity": 2}], "coupon": "FIRST10"}
    q = client.post("/api/quote", json=body).json
    assert q["subtotal"] == 200 and q["discount"] == 20 and q["coupon_error"] is None
    bad = client.post("/api/quote", json={**body, "coupon": "NOPE"}).json
    assert bad["coupon_error"] and bad["discount"] == 0


def test_invalid_and_minimum_coupon(client):
    register(client)
    assert client.post("/api/coupon", json={"code": "NOPE", "subtotal": 500}).status_code == 400
    assert client.post("/api/coupon", json={"code": "FEAST20", "subtotal": 100}).status_code == 400
    assert client.post("/api/coupon", json={"code": "FIRST10", "subtotal": 200}).json["discount"] == 20


# ---------- order lifecycle ----------
def test_admin_updates_order_status(client):
    register(client)
    item = make_item(client)
    order = place(client, item["id"]).json
    r = client.put(f"/api/orders/{order['id']}/status", json={"status": "preparing"})
    assert r.status_code == 200 and r.json["status"] == "preparing"
    assert client.put(f"/api/orders/{order['id']}/status", json={"status": "bogus"}).status_code == 400


def test_status_update_requires_admin(client):
    register(client)
    client.get("/logout")
    register(client, "bob")
    assert client.put("/api/orders/1/status", json={"status": "delivered"}).status_code == 403


def test_customer_can_cancel_only_placed_orders(client):
    register(client)
    item = make_item(client)
    o1 = place(client, item["id"]).json
    assert client.post(f"/api/orders/{o1['id']}/cancel").json["status"] == "cancelled"
    o2 = place(client, item["id"]).json
    client.put(f"/api/orders/{o2['id']}/status", json={"status": "preparing"})
    assert client.post(f"/api/orders/{o2['id']}/cancel").status_code == 400


def test_review_after_delivery(client):
    register(client)
    item = make_item(client)
    order = place(client, item["id"]).json
    assert client.post(f"/api/orders/{order['id']}/review", json={"rating": 5}).status_code == 400
    client.put(f"/api/orders/{order['id']}/status", json={"status": "delivered"})
    assert client.post(f"/api/orders/{order['id']}/review", json={"rating": 9}).status_code == 400
    r = client.post(f"/api/orders/{order['id']}/review", json={"rating": 4, "review": "Tasty"})
    assert r.status_code == 200 and r.json["rating"] == 4
    stats = client.get("/api/stats").json
    assert stats["avg_rating"] == 4.0 and stats["rating_count"] == 1


def test_reorder_returns_items(client):
    register(client)
    item = make_item(client, "Fries", 90)
    order = place(client, item["id"], 3).json
    lines = client.get(f"/api/orders/{order['id']}/reorder").json
    assert lines == [{"id": item["id"], "name": "Fries", "price": 90, "qty": 3}]


def test_cannot_touch_other_users_orders(client):
    register(client)
    item = make_item(client)
    order = place(client, item["id"]).json
    client.get("/logout")
    register(client, "bob")
    assert client.post(f"/api/orders/{order['id']}/cancel").status_code == 404
    assert client.get(f"/api/orders/{order['id']}/reorder").status_code == 404


# ---------- favourites, stats, seed ----------
def test_favorites_toggle(client):
    register(client)
    item = make_item(client)
    assert client.post(f"/api/favorites/{item['id']}").json["favorite"] is True
    assert client.get("/api/favorites").json == [item["id"]]
    assert client.get("/api/menu").json[0]["fav"] is True
    assert client.get("/favorites").status_code == 200
    assert client.post(f"/api/favorites/{item['id']}").json["favorite"] is False


def test_stats_and_admin_dashboard(client):
    register(client)
    item = make_item(client, "Fries", 100)
    place(client, item["id"], 3)
    stats = client.get("/api/stats").json
    assert stats["total_orders"] == 1 and stats["revenue"] == 300 + 15 + 40
    assert stats["top_items"][0] == {"name": "Fries", "quantity": 3}
    assert len(stats["daily"]) == 7
    assert client.get("/admin").status_code == 200


def test_seed_sample_menu_and_pages(client):
    register(client)
    assert client.post("/admin/seed").status_code == 302
    menu = client.get("/api/menu").json
    assert len(menu) == 13
    assert any(not m["is_veg"] for m in menu)
    client.post("/admin/seed")  # idempotent
    assert len(client.get("/api/menu").json) == 13
    assert client.get("/").status_code == 200
    place(client, menu[0]["id"])
    assert client.get("/orders").status_code == 200


# ---------- image upload ----------
def test_image_upload_resize_and_serve(client):
    register(client)
    item = make_item(client)
    r = client.post(f"/api/menu/{item['id']}/image",
                    data={"image": (png_bytes(), "dish.png")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    img = client.get(f"/media/menu/{item['id']}")
    assert img.status_code == 200 and img.mimetype == "image/jpeg"
    assert max(Image.open(io.BytesIO(img.data)).size) <= 900
    assert client.get("/api/menu").json[0]["image_url"].startswith(f"/media/menu/{item['id']}")


def test_invalid_image_rejected(client):
    register(client)
    item = make_item(client)
    r = client.post(f"/api/menu/{item['id']}/image",
                    data={"image": (io.BytesIO(b"not an image"), "x.png")},
                    content_type="multipart/form-data")
    assert r.status_code == 400


def test_image_upload_requires_admin(client):
    register(client)
    item = make_item(client)
    client.get("/logout")
    register(client, "bob")
    r = client.post(f"/api/menu/{item['id']}/image",
                    data={"image": (png_bytes(), "d.png")},
                    content_type="multipart/form-data")
    assert r.status_code == 403


def test_admin_form_upload_and_delete_cascade(client):
    register(client)
    r = client.post("/admin/menu",
                    data={"name": "Photo Dish", "price": "150", "category": "Mains",
                          "image": (png_bytes((300, 300)), "p.png")},
                    content_type="multipart/form-data")
    assert r.status_code == 302
    item = client.get("/api/menu").json[0]
    assert item["image_url"]
    client.post(f"/admin/menu/{item['id']}/delete")
    assert client.get(f"/media/menu/{item['id']}").status_code == 404


def test_new_metrics_exposed(client):
    register(client)
    item = make_item(client)
    place(client, item["id"])
    body = client.get("/metrics").data
    for name in (b"order_revenue_total", b"orders_placed_total"):
        assert name in body
