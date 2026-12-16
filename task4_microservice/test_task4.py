import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

import ratelimit
from main import app

BOOK = {"title": "Animal Farm", "author": "George Orwell", "price": 9.99, "published_year": 1945}
PASSWORD = "StrongPass123"


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def limits():
    """Let a test lower the limits, and put them back afterwards."""
    limiters = [ratelimit.global_limiter, ratelimit.login_limiter, ratelimit.register_limiter]
    saved = [(l.max_requests, l.window_seconds) for l in limiters]
    yield
    for limiter, (maximum, window) in zip(limiters, saved):
        limiter.max_requests, limiter.window_seconds = maximum, window
        limiter.reset()


def login_headers(client, username, password):
    res = client.post("/login", data={"username": username, "password": password})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def admin_headers(client):
    return login_headers(client, "admin", "admin12345")


def notifications(client):
    return client.get("/admin/notifications?limit=200", headers=admin_headers(client)).json()


# ---------- Background jobs ----------
def test_register_sends_welcome_in_background(client):
    client.post("/register", json={"username": "welcomed", "password": PASSWORD})
    welcome = [n for n in notifications(client) if n["kind"] == "welcome" and n["recipient"] == "welcomed"]
    assert len(welcome) == 1
    assert welcome[0]["status"] == "sent"


def test_new_book_notifies_every_user(client):
    for name in ("reader_a", "reader_b"):
        client.post("/register", json={"username": name, "password": PASSWORD})
    client.post("/books", json=BOOK, headers=admin_headers(client))
    sent_to = {n["recipient"] for n in notifications(client) if n["kind"] == "new_book"}
    assert {"reader_a", "reader_b"} <= sent_to
    assert "admin" not in sent_to


def test_normal_user_cannot_read_notifications(client):
    client.post("/register", json={"username": "nosy", "password": PASSWORD})
    headers = login_headers(client, "nosy", PASSWORD)
    assert client.get("/admin/notifications", headers=headers).status_code == 403


# ---------- Webhooks ----------
class _Receiver(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _Receiver.received.append(json.loads(body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):  # keep the test output quiet
        pass


def test_webhook_receives_the_book_event(client, monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _Receiver.received.clear()
    monkeypatch.setenv("WEBHOOK_URL", f"http://127.0.0.1:{server.server_port}/hook")
    try:
        client.post("/books", json={**BOOK, "title": "Webhook Book"}, headers=admin_headers(client))
    finally:
        server.shutdown()
    assert _Receiver.received[0]["event"] == "book.created"
    assert _Receiver.received[0]["data"]["title"] == "Webhook Book"
    assert any(n["kind"] == "webhook" and n["status"] == "sent" for n in notifications(client))


def test_failing_webhook_does_not_break_the_request(client, monkeypatch):
    monkeypatch.setenv("WEBHOOK_URL", "http://127.0.0.1:1/nothing-listens-here")
    res = client.post("/books", json={**BOOK, "title": "Still Created"}, headers=admin_headers(client))
    assert res.status_code == 201                       # the caller is not affected
    assert any(n["kind"] == "webhook" and n["status"] == "failed" for n in notifications(client))


# ---------- Rate limiting ----------
def test_login_is_rate_limited(client, limits):
    ratelimit.login_limiter.max_requests = 3
    ratelimit.login_limiter.reset()
    codes = [
        client.post("/login", data={"username": "admin", "password": "wrong-password"}).status_code
        for _ in range(4)
    ]
    assert codes == [401, 401, 401, 429]


def test_429_tells_the_client_when_to_retry(client, limits):
    ratelimit.login_limiter.max_requests = 1
    ratelimit.login_limiter.reset()
    client.post("/login", data={"username": "admin", "password": "wrong-password"})
    res = client.post("/login", data={"username": "admin", "password": "wrong-password"})
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) >= 1


def test_requests_are_allowed_again_after_the_window(client, limits):
    ratelimit.login_limiter.max_requests = 1
    ratelimit.login_limiter.window_seconds = 1
    ratelimit.login_limiter.reset()
    bad = {"username": "admin", "password": "wrong-password"}
    assert client.post("/login", data=bad).status_code == 401
    assert client.post("/login", data=bad).status_code == 429
    time.sleep(1.2)
    assert client.post("/login", data=bad).status_code == 401


def test_register_is_rate_limited(client, limits):
    ratelimit.register_limiter.max_requests = 2
    ratelimit.register_limiter.reset()
    codes = [
        client.post("/register", json={"username": f"spam_{i}", "password": PASSWORD}).status_code
        for i in range(3)
    ]
    assert codes == [201, 201, 429]


def test_global_limit_protects_every_route(client, limits):
    ratelimit.global_limiter.max_requests = 2
    ratelimit.global_limiter.reset()
    codes = [client.get("/").status_code for _ in range(3)]
    assert codes == [200, 200, 429]