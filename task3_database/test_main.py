import os

# Use a separate database file for tests, so real data is never touched
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_bookstore.db"
if os.path.exists("test_bookstore.db"):
    os.remove("test_bookstore.db")

import pytest
from fastapi.testclient import TestClient

from main import app

BOOK = {"title": "1984", "author": "George Orwell", "price": 12.5, "published_year": 1949}
NOTE = {"title": "Read later", "content": "Finish chapter 3"}
PASSWORD = "StrongPass123"


@pytest.fixture
def client():
    # "with" runs the startup code, like starting the real server
    with TestClient(app) as c:
        yield c


def login_headers(client, username, password):
    res = client.post("/login", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def make_user(client, username):
    client.post("/register", json={"username": username, "password": PASSWORD})
    return login_headers(client, username, PASSWORD)


# ---------- Authentication (still works with the database) ----------
def test_no_token_returns_401(client):
    assert client.get("/books").status_code == 401


def test_register_hides_password(client):
    res = client.post("/register", json={"username": "newuser", "password": PASSWORD})
    assert res.status_code == 201
    assert res.json() == {"username": "newuser", "role": "user"}


def test_duplicate_username_returns_409(client):
    client.post("/register", json={"username": "dupe", "password": PASSWORD})
    res = client.post("/register", json={"username": "dupe", "password": PASSWORD})
    assert res.status_code == 409


def test_wrong_password_returns_401(client):
    res = client.post("/login", data={"username": "admin", "password": "wrong-password"})
    assert res.status_code == 401


# ---------- Books in the database ----------
def test_user_cannot_create_book(client):
    headers = make_user(client, "plainuser")
    assert client.post("/books", json=BOOK, headers=headers).status_code == 403


def test_admin_book_crud(client):
    admin = login_headers(client, "admin", "admin12345")
    book_id = client.post("/books", json=BOOK, headers=admin).json()["id"]
    updated = client.put(f"/books/{book_id}", json={**BOOK, "price": 20}, headers=admin)
    assert updated.json()["price"] == 20
    assert client.delete(f"/books/{book_id}", headers=admin).status_code == 204
    assert client.get(f"/books/{book_id}", headers=admin).status_code == 404


def test_book_filters(client):
    admin = login_headers(client, "admin", "admin12345")
    client.post("/books", json={**BOOK, "title": "Emma", "author": "Jane Austen", "price": 30}, headers=admin)
    res = client.get("/books?author=austen&min_price=25", headers=admin)
    assert res.status_code == 200
    assert all("austen" in b["author"].lower() for b in res.json())
    assert len(res.json()) >= 1


# ---------- Persistence: the main point of Task 3 ----------
def test_data_survives_restart():
    with TestClient(app) as first_run:
        admin = login_headers(first_run, "admin", "admin12345")
        first_run.post("/books", json={**BOOK, "title": "Persistent Book"}, headers=admin)
        first_run.post("/register", json={"username": "stayer", "password": PASSWORD})
    # The first "server" is now stopped. Start a new one.
    with TestClient(app) as second_run:
        admin = login_headers(second_run, "admin", "admin12345")
        titles = [b["title"] for b in second_run.get("/books?limit=100", headers=admin).json()]
        assert "Persistent Book" in titles
        # the user from before can still log in
        assert second_run.post("/login", data={"username": "stayer", "password": PASSWORD}).status_code == 200


# ---------- Relationship: users -> notes ----------
def test_note_belongs_to_owner(client):
    headers = make_user(client, "noter")
    res = client.post("/notes", json=NOTE, headers=headers)
    assert res.status_code == 201
    assert res.json()["owner_username"] == "noter"   # comes from the relationship


def test_user_sees_only_own_notes(client):
    alice = make_user(client, "alice")
    bob = make_user(client, "bob")
    client.post("/notes", json={**NOTE, "title": "Alice secret"}, headers=alice)
    titles = [n["title"] for n in client.get("/notes", headers=bob).json()]
    assert "Alice secret" not in titles


def test_other_users_note_is_404(client):
    carol = make_user(client, "carol")
    dave = make_user(client, "dave")
    note_id = client.post("/notes", json=NOTE, headers=carol).json()["id"]
    assert client.get(f"/notes/{note_id}", headers=dave).status_code == 404
    assert client.delete(f"/notes/{note_id}", headers=dave).status_code == 404
    assert client.get(f"/notes/{note_id}", headers=carol).status_code == 200


def test_note_update_and_delete(client):
    headers = make_user(client, "editor")
    note_id = client.post("/notes", json=NOTE, headers=headers).json()["id"]
    res = client.put(f"/notes/{note_id}", json={"title": "New", "content": "Changed"}, headers=headers)
    assert res.json()["title"] == "New"
    assert client.delete(f"/notes/{note_id}", headers=headers).status_code == 204
    assert client.get(f"/notes/{note_id}", headers=headers).status_code == 404


# ---------- Join across tables ----------
def test_admin_users_shows_note_counts(client):
    headers = make_user(client, "counter")
    client.post("/notes", json=NOTE, headers=headers)
    client.post("/notes", json={**NOTE, "title": "Second"}, headers=headers)
    admin = login_headers(client, "admin", "admin12345")
    rows = {u["username"]: u["note_count"] for u in client.get("/admin/users", headers=admin).json()}
    assert rows["counter"] == 2
    assert rows["admin"] == 0


def test_normal_user_cannot_list_users(client):
    headers = make_user(client, "snooper")
    assert client.get("/admin/users", headers=headers).status_code == 403