from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

NEW_BOOK = {"title": "1984", "author": "George Orwell",
            "price": 12.5, "published_year": 1949}

def test_create_book():
    res = client.post("/books", json=NEW_BOOK)
    assert res.status_code == 201
    assert res.json()["title"] == "1984"

def test_get_missing_book_returns_404():
    assert client.get("/books/9999").status_code == 404

def test_invalid_price_returns_422():
    bad = {**NEW_BOOK, "price": -1}
    assert client.post("/books", json=bad).status_code == 422

def test_filter_by_author():
    client.post("/books", json=NEW_BOOK)
    res = client.get("/books?author=orwell")
    assert res.status_code == 200
    assert len(res.json()) >= 1

def test_update_and_delete():
    book_id = client.post("/books", json=NEW_BOOK).json()["id"]
    res = client.put(f"/books/{book_id}", json={**NEW_BOOK, "price": 20})
    assert res.json()["price"] == 20
    assert client.delete(f"/books/{book_id}").status_code == 204