from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

BOOK = {"title": "1984", "author": "George Orwell", "price": 12.5, "published_year": 1949}
PASSWORD = "StrongPass123"


def login_headers(username, password):
    # Log in and return the Authorization header for later requests
    res = client.post("/login", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def make_user(username):
    client.post("/register", json={"username": username, "password": PASSWORD})
    return login_headers(username, PASSWORD)


def test_no_token_returns_401():
    assert client.get("/books").status_code == 401


def test_register_hides_password():
    res = client.post("/register", json={"username": "newuser", "password": PASSWORD})
    assert res.status_code == 201
    assert res.json() == {"username": "newuser", "role": "user"}


def test_duplicate_username_returns_409():
    client.post("/register", json={"username": "dupe", "password": PASSWORD})
    res = client.post("/register", json={"username": "dupe", "password": PASSWORD})
    assert res.status_code == 409


def test_login_returns_token():
    make_user("loginuser")
    res = client.post("/login", data={"username": "loginuser", "password": PASSWORD})
    assert res.status_code == 200
    assert res.json()["token_type"] == "bearer"


def test_wrong_password_returns_401():
    res = client.post("/login", data={"username": "admin", "password": "wrong-password"})
    assert res.status_code == 401


def test_fake_token_returns_401():
    res = client.get("/books", headers={"Authorization": "Bearer not.a.real.token"})
    assert res.status_code == 401


def test_user_cannot_create_book():
    headers = make_user("plainuser")
    assert client.post("/books", json=BOOK, headers=headers).status_code == 403


def test_admin_creates_and_user_reads():
    admin = login_headers("admin", "admin12345")
    assert client.post("/books", json=BOOK, headers=admin).status_code == 201
    reader = make_user("reader")
    res = client.get("/books", headers=reader)
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_admin_can_update_and_delete():
    admin = login_headers("admin", "admin12345")
    book_id = client.post("/books", json=BOOK, headers=admin).json()["id"]
    updated = client.put(f"/books/{book_id}", json={**BOOK, "price": 20}, headers=admin)
    assert updated.json()["price"] == 20
    assert client.delete(f"/books/{book_id}", headers=admin).status_code == 204
    assert client.get(f"/books/{book_id}", headers=admin).status_code == 404


def test_me_returns_current_user():
    admin = login_headers("admin", "admin12345")
    assert client.get("/users/me", headers=admin).json() == {"username": "admin", "role": "admin"}