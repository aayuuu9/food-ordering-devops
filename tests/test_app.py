import pytest

from app import create_app


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.test_client() as c:
        yield c


def register(client, name="admin", pw="pass123"):
    return client.post("/api/register", json={"username": name, "password": pw})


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
    register(client, "bob")  # second user is not admin
    assert client.post("/api/menu", json={"name": "X", "price": 1}).status_code == 403


def test_menu_validation(client):
    register(client)
    assert client.post("/api/menu", json={"name": "NoPrice"}).status_code == 400


def test_place_and_list_order(client):
    register(client)
    item = client.post("/api/menu", json={"name": "Burger", "price": 100}).json
    r = client.post("/api/orders", json={"items": [{"menu_item_id": item["id"], "quantity": 2}]})
    assert r.status_code == 201 and r.json["total"] == 200
    assert len(client.get("/api/orders").json) == 1


def test_empty_order_rejected(client):
    register(client)
    assert client.post("/api/orders", json={"items": []}).status_code == 400


def test_orders_require_login(client):
    assert client.get("/api/orders").status_code == 401


def test_404_json_for_api(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json["error"] == "Not found"


def test_web_pages_render(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/nowhere").status_code == 404
