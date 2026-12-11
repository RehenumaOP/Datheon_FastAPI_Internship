# BookStore API: JWT Authentication and Role-Based Access Control

A REST API where users register, log in, and receive a signed token. What they can do afterwards depends on their **role**. It is built with FastAPI and covers **Task 2** of the Datheon Python + FastAPI Backend Development Internship.

This project extends my Task 1 BookStore API. In Task 1 anyone could add or delete books. Here, anonymous callers are rejected, normal users can only read, and only admins can change data.

![Swagger UI with all endpoints](screenshots/01-swagger-overview.png)

---

## At a glance

| | |
|---|---|
| **What it does** | Registration, login, JWT-protected routes, admin and user roles |
| **Stack** | Python 3, FastAPI, PyJWT, pwdlib (Argon2), Pydantic, Pytest |
| **Endpoints** | 9 (3 public, 3 for any logged-in user, 3 admin-only) |
| **Roles** | `user` and `admin` |
| **Token lifetime** | 30 minutes |
| **Tests** | 10 automated tests, all passing |
| **Storage** | In memory (a database is added in Task 3) |

---

## For the examiner: verify it in 5 minutes

1. Run the app (see [Run it locally](#run-it-locally)) and open **http://127.0.0.1:8000/docs**
2. `GET /books` with no login. Expect **401**.
3. `POST /register` with a username and an 8+ character password. Expect **201**, and no password in the response.
4. Click **Authorize** (top right of the page), enter the same username and password, then **Close**. The padlocks close.
5. `GET /books`. Expect **200**.
6. `POST /books`. Expect **403 "Admin access required"**. You are logged in, but you are not allowed.
7. Click **Authorize**, **Logout**, then log in as `admin` / `admin12345` (development default).
8. `POST /books` again with the same body. Expect **201**.
9. `GET /users/me`. Expect `{"username": "admin", "role": "admin"}`.

Or run `pytest -v` and check for **10 passed**.

Steps 6 and 8 send the same request and get different answers. That difference is the core of this task.

---

## Task requirements and where they are met

| Requirement from the task | How it is met | Where |
|---|---|---|
| Registration and login endpoints | `POST /register` and `POST /login` | `main.py` |
| Issue signed JWT tokens | HS256-signed token with `sub` and `exp` claims | `auth.py` → `create_access_token` |
| Hash passwords | Argon2 through pwdlib. Plain passwords are never stored. | `auth.py`, `main.py` |
| Protect routes with `Depends(get_current_user)` | Reusable dependency that verifies the token and loads the user | `auth.py` → `get_current_user` |
| Use `OAuth2PasswordBearer` | Configured with `tokenUrl="login"`, which also enables Swagger's Authorize button | `auth.py` |
| Reject unauthorized calls | `401` for missing, invalid, or expired tokens | `auth.py` |
| Return protected data to authenticated users | `/books` and `/users/me` for logged-in users | `main.py` |
| Role-based access (bonus) | `require_admin` returns `403` for non-admins | `auth.py` |

**Note on libraries.** The task page lists `python-jose` and `passlib[bcrypt]`. I used **PyJWT** and **pwdlib (Argon2)** instead, because the current official FastAPI security tutorial uses them. They do the same jobs, and passlib can run into version errors with newer `bcrypt` releases. The behavior asked for is unchanged: hashed passwords, signed tokens, and protected routes.

---

## How it works

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    C->>A: POST /register (username, password)
    A-->>C: 201 {username, role: user}
    C->>A: POST /login (username, password)
    A->>A: Verify password against the Argon2 hash
    A-->>C: 200 {access_token, token_type: bearer}
    C->>A: GET /books (Authorization: Bearer token)
    A->>A: get_current_user decodes and verifies the token
    A-->>C: 200 book list
    C->>A: POST /books (user token)
    A->>A: require_admin checks the role
    A-->>C: 403 Admin access required
```

### The two security checks

Every protected route runs through one or both of these, **before** the route code executes:

| Check | Question it answers | Fails with |
|---|---|---|
| `get_current_user` | "Who are you?" Reads the token, verifies its signature and expiry, finds the user. | **401** |
| `require_admin` | "Are you allowed?" Runs `get_current_user` first, then checks `role == "admin"`. | **403** |

Because `require_admin` builds on `get_current_user`, an anonymous caller hitting an admin route gets `401`, not `403`.

### What is inside the token

```json
{ "sub": "admin", "exp": 1796997331 }
```

`sub` is the username and `exp` is the expiry time. The token is **signed**, so nobody can change it without the secret key. It is **not encrypted**, so anyone can read it. That is why no password or other private data goes inside. See the decoded example below.

![Decoded JWT on jwt.io](screenshots/08-jwt-decoded.png)

---

## Roles and permissions

| Action | Not logged in | `user` | `admin` |
|---|:---:|:---:|:---:|
| Register, log in, health check | ✅ | ✅ | ✅ |
| `GET /users/me` | `401` | ✅ | ✅ |
| `GET /books`, `GET /books/{id}` | `401` | ✅ | ✅ |
| `POST /books` | `401` | `403` | ✅ |
| `PUT /books/{id}` | `401` | `403` | ✅ |
| `DELETE /books/{id}` | `401` | `403` | ✅ |

Everyone who registers becomes a `user`. A single `admin` account is created when the app starts.

---

## API reference

| Method | Endpoint | Access | Success | Possible errors |
|---|---|---|:---:|---|
| `GET` | `/` | Public | `200` | none |
| `POST` | `/register` | Public | `201` | `409` username taken, `422` invalid input |
| `POST` | `/login` | Public | `200` | `401` wrong credentials, `422` |
| `GET` | `/users/me` | Logged in | `200` | `401` |
| `GET` | `/books` | Logged in | `200` | `401`, `422` |
| `GET` | `/books/{id}` | Logged in | `200` | `401`, `404` |
| `POST` | `/books` | Admin | `201` | `401`, `403`, `422` |
| `PUT` | `/books/{id}` | Admin | `200` | `401`, `403`, `404`, `422` |
| `DELETE` | `/books/{id}` | Admin | `204` | `401`, `403`, `404` |

**Filters for `GET /books`:** `author`, `min_price`, `max_price`, `published_year`, `skip`, `limit`.

**Input rules:** username 3 to 30 characters. Password 8 to 64 characters. Book price above 0. Published year between 1000 and 2100.

---

## Security analysis

I tried to think about what could go wrong, not only what works.

| Risk | How it is handled | Status |
|---|---|:---:|
| Stolen database reveals passwords | Passwords are hashed with Argon2, a slow algorithm built for this | ✅ Handled |
| Password leaks in an API response | Responses use `UserOut`, which has no password field | ✅ Handled |
| Forged or edited token | Tokens are signed with `SECRET_KEY`, and signature checks fail on any change | ✅ Handled |
| Stolen token used forever | Tokens expire after 30 minutes | ⚠️ Reduced |
| User gives themselves admin rights | `/register` always creates role `user`. The role cannot be sent by the client. | ✅ Handled |
| Login reveals which usernames exist | Wrong username and wrong password give the same message | ✅ Handled |
| Missing or broken token | Returns `401` with a `WWW-Authenticate: Bearer` header | ✅ Handled |
| Hard-coded secrets in the repo | `SECRET_KEY` and `ADMIN_PASSWORD` are read from environment variables | ⚠️ Dev defaults exist |
| Password guessing (brute force) | No rate limiting yet | ❌ Not handled |
| Token stolen before expiry | No logout or revocation list | ❌ Not handled |
| Traffic sniffing | The app runs over HTTP locally. A real deployment needs HTTPS. | ❌ Out of scope |

**One trade-off I noticed:** `/register` returns `409 Username already taken`, which tells an outsider that a username exists. For a public app this is a common, accepted trade-off, because users need to know the name is taken. A stricter system would use email verification instead.

---

## Design decisions

| Decision | Reason |
|---|---|
| Security code lives in `auth.py` | Routes stay short and readable, and Task 3 can reuse it |
| Two small dependencies instead of checks inside each route | One place to fix or improve security, and it cannot be forgotten on a new route |
| `UserOut` separate from the stored user | The stored user contains the password hash. The response model cannot expose it by accident. |
| Admin is seeded, not registered | If anyone could pick a role, roles would be meaningless |
| Secrets from environment variables | Keeps secrets out of Git. The fallback values are for local development only. |
| Argon2 for hashing | A slow, memory-hard algorithm, which is the current recommendation from the FastAPI docs |
| Short 30-minute token | Limits the damage of a leaked token |
| In-memory storage | Keeps Task 2 focused on security. Persistence is Task 3. |

---

## Run it locally

```bash
git clone https://github.com/RehenumaOP/Datheon_FastAPI_Internship.git
cd Datheon_FastAPI_Internship/task2_auth_rbac

python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # macOS / Linux

pip install -r requirements.txt
uvicorn main:app --reload
```

Open **http://127.0.0.1:8000/docs**.

### Configuration

| Variable | Purpose | Development default |
|---|---|---|
| `SECRET_KEY` | Signs and verifies tokens | A built-in dev key |
| `ADMIN_PASSWORD` | Password of the seeded `admin` account | `admin12345` |

For anything beyond local testing, set your own values first:

```bash
export SECRET_KEY="a-long-random-string-of-at-least-32-characters"
export ADMIN_PASSWORD="a-strong-password"
```

The app forgets all users and books when it restarts. After a restart, register again.

---

## Tests

```bash
pytest -v
```

| Test | What it proves | Expected |
|---|---|:---:|
| `test_no_token_returns_401` | Protected routes reject anonymous calls | `401` |
| `test_register_hides_password` | Registration works and leaks nothing | `201` |
| `test_duplicate_username_returns_409` | Usernames are unique | `409` |
| `test_login_returns_token` | Correct credentials return a bearer token | `200` |
| `test_wrong_password_returns_401` | Wrong password is refused | `401` |
| `test_fake_token_returns_401` | A made-up token is refused | `401` |
| `test_user_cannot_create_book` | Role check blocks normal users | `403` |
| `test_admin_creates_and_user_reads` | Admin can write, user can read | `201`, `200` |
| `test_admin_can_update_and_delete` | Full admin workflow, including `404` afterwards | `200`, `204`, `404` |
| `test_me_returns_current_user` | The token identifies the right user | `200` |

**Coverage by behavior:** authentication failures (3 tests), registration rules (2), role enforcement (2), the admin workflow (2), and identity from the token (1).

![All 10 tests passing](screenshots/09-pytest-passing.png)

---

## Evidence from Swagger UI

Each screenshot was taken from the running app, and each one proves a specific claim.

### Public side: register and log in

| Registration (`201`, no password in response) | Login returns a bearer token |
|---|---|
| ![Register](screenshots/02-register-201.png) | ![Login](screenshots/03-login-token.png) |

### Protection and roles

| No token gives `401` | Normal user gives `403` |
|---|---|
| ![401](screenshots/04-no-token-401.png) | ![403](screenshots/05-user-forbidden-403.png) |

| Admin creates a book (`201`) | Token identifies the user |
|---|---|
| ![Admin create](screenshots/06-admin-create-201.png) | ![Users me](screenshots/07-users-me.png) |

| Screenshot | What it proves |
|---|---|
| `02-register-201` | Registration works, the role is `user`, and the password is not returned |
| `03-login-token` | Login issues a JWT of type `bearer` |
| `04-no-token-401` | Without a token the server answers `401 Not authenticated` |
| `05-user-forbidden-403` | With a valid user token, admin actions are refused |
| `06-admin-create-201` | The same request succeeds for an admin. The curl box shows the `Authorization: Bearer` header. |
| `07-users-me` | The server identifies the caller from the token alone |
| `08-jwt-decoded` | The token carries only `sub` and `exp` |
| `09-pytest-passing` | All 10 automated tests pass |

---

## Project structure

```
task2_auth_rbac/
├── main.py            # Routes: public, logged-in, and admin-only
├── auth.py            # Hashing, token creation, and the two security checks
├── schemas.py         # Pydantic models for books, users, and tokens
├── test_main.py       # 10 automated tests
├── requirements.txt   # Pinned dependencies
├── screenshots/       # Evidence from Swagger UI and pytest
└── README.md
```

| File | Responsibility |
|---|---|
| `schemas.py` | The shape of all data going in and out |
| `auth.py` | Everything about identity: settings, hashing, tokens, `get_current_user`, `require_admin` |
| `main.py` | The endpoints, with the right dependency on each route |
| `test_main.py` | Proof that every rule above holds |

---

## Problems I ran into

**Swagger kept returning 401 even after I logged in.**
I was using the "Try it out" box under `POST /login`. That box only shows a token. It does not give it to Swagger. The `curl` output made the problem visible: there was no `Authorization` header. Using the green **Authorize** button at the top of the page fixed it, and the padlocks closed. This made the bearer-token flow much clearer to me, because I saw exactly what the browser sends.

**Understanding `401` versus `403`.**
At first they looked the same. Seeing both in Swagger helped: `401` meant the server did not know who I was, and `403` meant it knew me but refused. The two dependencies map to these two answers.

---

## Known limitations

- Users and books are stored in memory, so a restart clears them. **Task 3** moves them to SQLite with SQLAlchemy.
- Tokens cannot be revoked before they expire
- There is no rate limiting on `/login`
- The development defaults for `SECRET_KEY` and `ADMIN_PASSWORD` must be replaced outside local use
- Only one admin exists, created at startup

## What I learned

- **Authentication and authorization are separate questions.** One asks who you are, the other asks what you may do.
- **Why hashing differs from encryption.** A hash cannot be reversed, so a leaked database does not leak passwords.
- **A JWT is signed, not secret.** Its signature stops tampering, but anyone can read it, so it must never hold sensitive data.
- **`Depends()` turns a rule into something reusable.** One check protects any number of routes.
- **Good error codes are part of the design.** `401`, `403`, `404`, `409`, and `422` each tell the client something different.



