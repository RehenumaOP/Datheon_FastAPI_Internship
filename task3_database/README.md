# BookStore API: Database Persistence with SQLAlchemy and SQLite

The BookStore API from Tasks 1 and 2, now backed by a **real database**. Users, books, and notes are stored in SQLite through SQLAlchemy's async ORM, so **nothing is lost when the server restarts**. This is **Task 3** of the Datheon Python + FastAPI Backend Development Internship.

![Swagger UI with all endpoints](screenshots/01-swagger-overview.png)

---

## At a glance

| | |
|---|---|
| **What changed** | The in-memory dictionaries are replaced by three database tables |
| **Stack** | FastAPI, SQLAlchemy 2 (async ORM), SQLite (aiosqlite), PyJWT, pwdlib (Argon2), Pytest |
| **Tables** | `users`, `books`, `notes`, linked by a foreign key (`notes.owner_id` to `users.id`) |
| **Endpoints** | 15 (the Task 2 routes, plus notes and an admin join query) |
| **Tests** | 14 automated tests, all passing, including a restart test |
| **Database file** | `bookstore.db`, created automatically on first start |

---

## For the examiner: verify it in 5 minutes

1. Run the app (see [Run it locally](#run-it-locally)) and open **http://127.0.0.1:8000/docs**
2. Click **Authorize** and log in as `admin` / `admin12345` (development default)
3. `POST /books` to add a book. Expect **201**.
4. `POST /register` to create a user, **Authorize** as that user, then `POST /notes`. Expect **201**, and the response shows `owner_username`.
5. **Stop the server** (`Ctrl + C`) and start it again with `uvicorn main:app --reload`
6. Log in again and call `GET /books`. **The book is still there.** The new user can still log in too.
7. As admin, call `GET /admin/users`. It returns each user with a `note_count`, which comes from a SQL join.

Or run `pytest -v` and check for **14 passed**. The test `test_data_survives_restart` stops and restarts the app and checks that the data is still there.

---

## Task requirements and where they are met

| Requirement from the task | How it is met | Where |
|---|---|---|
| Replace in-memory state with SQLAlchemy ORM and SQLite | Three mapped tables stored in `bookstore.db` | `models.py`, `database.py` |
| Relational data models (Users to Notes) | One user has many notes, linked by a foreign key | `models.py` |
| Async DB sessions | `create_async_engine`, `async_sessionmaker`, `AsyncSession`, and the `aiosqlite` driver | `database.py` |
| `database.py` with a sessionmaker | Engine, session factory, `Base`, and the `get_db` dependency | `database.py` |
| `models.py` with declarative models | `User`, `Book`, `Note` | `models.py` |
| `schemas.py` response DTOs | Pydantic models that read straight from database objects | `schemas.py` |
| Dependency injection for DB sessions | `db: DB`, which is `Depends(get_db)` | `auth.py`, `main.py` |
| Persistent API across restarts | Data lives in a file, not in memory | `test_data_survives_restart` |
| Relational joins | `GET /admin/users` does a LEFT JOIN with a count, and notes load their owner through the relationship | `main.py` |

---

## How the project grew across the three tasks

| | Task 1 | Task 2 | Task 3 (this project) |
|---|---|---|---|
| **Goal** | CRUD API with validation | Authentication and roles | Persistent storage |
| **Storage** | Python dictionary | Python dictionaries | SQLite tables |
| **Who can call it** | Anyone | Logged-in users, admins for writes | Same as Task 2, plus per-user notes |
| **Data after restart** | Lost | Lost | **Kept** |
| **Filtering done by** | Python list loops | Python list loops | **SQL `WHERE` clauses** |
| **Files** | 1 | 3 | 5 (`database`, `models`, `schemas`, `auth`, `main`) |
| **Tests** | 5 | 10 | 14 |

---

## Data model

```mermaid
erDiagram
    USERS ||--o{ NOTES : owns
    USERS {
        int id PK
        string username UK
        string hashed_password
        string role
    }
    NOTES {
        int id PK
        string title
        text content
        int owner_id FK
    }
    BOOKS {
        int id PK
        string title
        string author
        float price
        int published_year
    }
```

- **One user has many notes** (one-to-many). Each note points to its owner through `owner_id`.
- **Deleting a user deletes their notes** (`cascade="all, delete-orphan"`), so no orphaned notes are left behind.
- `books` is a standalone table. Only admins write to it.

---

## How a request uses the database

```mermaid
sequenceDiagram
    participant C as Client
    participant F as FastAPI
    participant D as get_db
    participant S as SQLite file
    C->>F: POST /notes (Bearer token)
    F->>D: open one session for this request
    F->>S: get_current_user looks up the user
    F->>S: INSERT note, then COMMIT
    F->>D: request ends, session closes
    F-->>C: 201 note with owner_username
```

Each request gets **its own session**, and FastAPI closes it afterwards. The same session is reused inside one request, so the security check and the route work on the same data.

---

## Roles and ownership rules

| Action | Not logged in | `user` | `admin` |
|---|:---:|:---:|:---:|
| Register, log in | ✅ | ✅ | ✅ |
| Read books | `401` | ✅ | ✅ |
| Create, update, delete books | `401` | `403` | ✅ |
| Create and read **own** notes | `401` | ✅ | ✅ |
| Read or delete **someone else's** note | `401` | `404` | `404` |
| `GET /admin/users` | `401` | `403` | ✅ |

---

## API reference

| Method | Endpoint | Access | Success |
|---|---|---|:---:|
| `GET` | `/` | Public | `200` |
| `POST` | `/register` | Public | `201` |
| `POST` | `/login` | Public | `200` |
| `GET` | `/users/me` | Logged in | `200` |
| `GET` | `/books` | Logged in | `200` |
| `GET` | `/books/{id}` | Logged in | `200` |
| `POST` | `/books` | Admin | `201` |
| `PUT` | `/books/{id}` | Admin | `200` |
| `DELETE` | `/books/{id}` | Admin | `204` |
| `POST` | `/notes` | Logged in | `201` |
| `GET` | `/notes` | Logged in (own notes) | `200` |
| `GET` | `/notes/{id}` | Logged in (own note) | `200` |
| `PUT` | `/notes/{id}` | Logged in (own note) | `200` |
| `DELETE` | `/notes/{id}` | Logged in (own note) | `204` |
| `GET` | `/admin/users` | Admin | `200` |

**Book filters:** `author`, `min_price`, `max_price`, `published_year`, `skip`, `limit`. Each one becomes part of the SQL `WHERE` clause, so the database does the filtering instead of Python.

---

# Analysis

This section looks at how the system behaves, not only whether it works.

## 1. Query analysis

SQLAlchemy turns each route into SQL. These are the statements the main routes produce, and what SQLite's `EXPLAIN QUERY PLAN` reports for them (checked with SQLite 3.45).

| Query | SQL produced | How SQLite runs it |
|---|---|---|
| **User lookup** (every login and every protected request) | `SELECT ... FROM users WHERE users.username = ?` | `SEARCH users USING INDEX ix_users_username` (fast) |
| **A note by id and owner** | `SELECT ... FROM notes WHERE notes.id = ? AND notes.owner_id = ?` | `SEARCH notes USING INTEGER PRIMARY KEY` (fast) |
| **My notes** | `SELECT ... FROM notes WHERE notes.owner_id = ? ORDER BY notes.id` | `SEARCH notes USING INDEX ix_notes_owner_id` (fast) |
| **Admin join** | `SELECT users.username, users.role, count(notes.id) FROM users LEFT OUTER JOIN notes ON notes.owner_id = users.id GROUP BY users.id` | `SCAN users`, then `SEARCH notes USING COVERING INDEX ix_notes_owner_id` |
| **Book filter** | `SELECT ... FROM books WHERE lower(books.author) LIKE lower(?) AND price >= ? AND price <= ? ORDER BY id LIMIT ? OFFSET ?` | `SCAN books` (reads every row) |

**Two findings, and what I did about them:**

1. **The join first ran without an index.** With no index on `notes.owner_id`, SQLite reported `SEARCH notes USING AUTOMATIC COVERING INDEX`, which means it built a temporary index on every call. I added `index=True` to `Note.owner_id`. The plan now uses the permanent index `ix_notes_owner_id`, and "my notes" lookups use it too. **Foreign key columns usually deserve an index**, because joins and lookups use them constantly.
2. **The author filter scans the whole table.** A search like `%orwell%` has a wildcard at the start and is wrapped in `lower()`, so no normal index can help. The index on `books.author` is **not used** by this query. For a small bookstore this is fine. For a large one, the options are to match only the start of the name (`orwell%`), or use SQLite's full-text search (FTS5), or PostgreSQL's trigram indexes.

To reproduce the plans yourself, after running the app once:

```python
import sqlite3
db = sqlite3.connect("bookstore.db")
sql = ("SELECT users.username, count(notes.id) FROM users "
       "LEFT OUTER JOIN notes ON notes.owner_id = users.id GROUP BY users.id")
for row in db.execute("EXPLAIN QUERY PLAN " + sql):
    print(row[-1])
```

## 2. Data integrity analysis

| Rule | How it is enforced | Where |
|---|---|---|
| Every row has a unique id | Primary keys | All tables |
| Two users cannot share a name | `UNIQUE` on `users.username`, plus a friendly check that returns `409` | `models.py`, `register` |
| Required fields are never empty | `NOT NULL` columns, plus Pydantic length and range checks at the API edge | `models.py`, `schemas.py` |
| A note must belong to a user | `owner_id` is `NOT NULL` with a `ForeignKey` | `models.py` |
| Deleting a user removes their notes | `cascade="all, delete-orphan"` on the relationship | `models.py` |
| A user sees only their own notes | Every note query filters on `owner_id` | `main.py` |

**One honest caveat:** SQLite does **not** enforce foreign keys unless each connection runs `PRAGMA foreign_keys = ON`. This app always sets `owner` through the relationship, so it never writes a bad `owner_id`. But the database itself would accept a wrong one if someone wrote to it by hand. PostgreSQL enforces foreign keys by default.

## 3. Concurrency and performance analysis

| Topic | What happens | Impact |
|---|---|---|
| Sessions | One per request, closed afterwards | No shared state between users |
| Async driver | `aiosqlite` runs SQLite in a background thread, so a database call does not freeze the event loop | Many requests can wait at once |
| SQLite writes | Only one writer at a time | Fine here. Heavy write traffic would need PostgreSQL. |
| Password hashing | Argon2 is deliberately slow and runs on the event loop | Registration and login each pause the server for a moment. A worker thread would fix it under load. |
| Admin seeding | Runs once, only if no `admin` exists | A restart does not create duplicates |

## 4. Security analysis

Everything from Task 2 still applies. The database adds these points.

| Topic | Status |
|---|---|
| Passwords stored as Argon2 hashes | ✅ |
| Responses never include the hash (`UserOut`, `NoteOut`) | ✅ |
| **SQL injection** | ✅ SQLAlchemy sends values as bound parameters (`?`). No SQL is built from user text. |
| One user reading another user's notes | ✅ Blocked, and answered with `404` so the note's existence is not revealed |
| Database file contains user data | ⚠️ Protected only by file permissions. `*.db` is git-ignored so it is never published. |
| Token revocation and login rate limiting | ❌ Not implemented |

## 5. Test coverage analysis

| Area | Tests | What they prove |
|---|:---:|---|
| Authentication still works | 4 | `401` without a token, registration hides the password, duplicate users give `409`, wrong passwords give `401` |
| Books in the database | 3 | Roles are enforced (`403`), admins can create, update, and delete (then `404`), and filters work |
| **Persistence** | 1 | Books and users survive stopping and starting the app |
| Users to notes | 4 | A note knows its owner, users see only their own notes, others get `404`, update and delete work |
| Joins and admin access | 2 | `note_count` is correct, and normal users get `403` |

**What the tests do not cover** (so I would add them next): token expiry, pagination limits, deleting a user and checking the cascade, and two users writing at the same time.

## 6. Design decisions and trade-offs

| Decision | Reason | Trade-off |
|---|---|---|
| Async engine with `aiosqlite` | The task asks for async sessions, and the routes are `async def` | A little more setup than sync |
| `expire_on_commit=False` | After a commit, async code cannot quietly reload an expired object | An object may be slightly stale if another process edits the same row |
| `selectinload(Note.owner)` on note queries | Async sessions cannot lazy-load later, and this avoids a `MissingGreenlet` error | One extra query per request |
| Other users' notes return `404`, not `403` | A `403` would confirm the note exists | Less specific error |
| Filters run in SQL, not in Python | The database does the work, and it scales with the data | Query code is a bit longer |
| Separate `models.py` and `schemas.py` | Tables and API shapes change for different reasons, and the hash stays out of responses | Two classes per concept |
| `create_all` at startup | Simple, no extra tool | Does not change existing tables (see limitations) |
| Admin seeded at startup | Roles stay meaningful because nobody can register as admin | `ADMIN_PASSWORD` must be set properly outside development |
| `*.db` is git-ignored | A database file holds user data and must not be published | Each machine builds its own database |

---

## Run it locally

```bash
git clone https://github.com/RehenumaOP/Datheon_FastAPI_Internship.git
cd Datheon_FastAPI_Internship/task3_database

python -m venv venv
venv\Scripts\activate            # Windows (Git Bash: source venv/Scripts/activate)
# source venv/bin/activate       # macOS / Linux

pip install -r requirements.txt
uvicorn main:app --reload
```

Open **http://127.0.0.1:8000/docs**. The file `bookstore.db` appears in the folder on first start.

### Configuration

| Variable | Purpose | Development default |
|---|---|---|
| `DATABASE_URL` | Which database to use | `sqlite+aiosqlite:///./bookstore.db` |
| `SECRET_KEY` | Signs the JWT tokens | A built-in dev key |
| `ADMIN_PASSWORD` | Password for the seeded `admin` account | `admin12345` |

Set your own `SECRET_KEY` and `ADMIN_PASSWORD` before using the app anywhere except your own computer. To start fresh, stop the server and delete `bookstore.db`.

---

## Tests

```bash
pytest -v
```

The tests use their own file, `test_bookstore.db`, so your real data is never touched.

![All tests passing](screenshots/08-pytest-passing.png)

---

## Evidence from Swagger UI

| Admin adds a book (`201`) | Note linked to its owner |
|---|---|
| ![Admin create](screenshots/02-admin-create-book-201.png) | ![Note created](screenshots/03-note-create-201.png) |

| Another user's note gives `404` | Join: users with note counts |
|---|---|
| ![Isolation](screenshots/04-notes-isolation-404.png) | ![Join](screenshots/05-admin-users-join.png) |

### Persistence across a restart

| Before restart | After restart (same data) |
|---|---|
| ![Before](screenshots/06-before-restart.png) | ![After](screenshots/07-after-restart.png) |

| Screenshot | What it proves |
|---|---|
| `02-admin-create-book-201` | Books are written to the database by an admin |
| `03-note-create-201` | `owner_username` is read through the Users to Notes relationship |
| `04-notes-isolation-404` | A user cannot reach someone else's note |
| `05-admin-users-join` | A LEFT JOIN with a count works (`note_count`) |
| `06` and `07` | The same data is returned after stopping and restarting the server |
| `08-pytest-passing` | All 14 tests pass |

---

## Project structure

```
task3_database/
├── database.py        # Engine, session factory, Base, get_db
├── models.py          # Tables: User, Book, Note
├── schemas.py         # Pydantic shapes for requests and responses
├── auth.py            # Hashing, tokens, get_current_user, require_admin, admin seeding
├── main.py            # Routes and startup (creates the tables)
├── test_main.py       # 14 automated tests
├── requirements.txt
├── screenshots/
└── README.md
```

| File | Responsibility |
|---|---|
| `database.py` | How we connect, and how each request gets a session |
| `models.py` | What the tables look like and how they relate |
| `schemas.py` | What the API accepts and returns |
| `auth.py` | Who you are and what you may do, now looked up in the database |
| `main.py` | The endpoints |

---

## Tricky parts of async SQLAlchemy

- **No lazy loading.** In sync code, `note.owner` quietly runs a query the first time you touch it. In async code that raises an error, so relationships are loaded up front with `selectinload`.
- **`create_all` is not async.** It runs through `conn.run_sync(...)` inside `engine.begin()`.
- **Sessions are per request.** A session must not be shared between requests, so `get_db` opens a new one each time and closes it afterwards.
- **Tests must start the app properly.** `with TestClient(app)` runs the startup code that creates the tables and the admin.

---

## Known limitations and next steps

- **No migrations.** `create_all` only creates missing tables. If a model changes later, an existing database file does not change. A migration tool such as Alembic would handle this.
- **Foreign keys are not enforced by SQLite** unless `PRAGMA foreign_keys = ON` is set on each connection (see the integrity analysis)
- **The author search scans the table.** Fine at this size. See the query analysis for options.
- **SQLite allows one writer at a time.** Moving to PostgreSQL would need only a different `DATABASE_URL` and driver.
- Tokens cannot be revoked, and `/login` has no rate limit
- Only one admin, created at startup
- Notes have no pagination yet
- **Task 4** (background tasks and Docker) is the next step. It would also need a way to keep the database file on a volume.

## What I learned

- **An ORM maps classes to tables**, so queries become Python code instead of hand-written SQL strings
- **A foreign key is what makes data relational**, and `relationship()` lets me move between related rows in Python
- **Looking at the query plan finds real problems.** Checking the join showed it was building a temporary index on every call, and adding one `index=True` fixed it.
- **Async changes the rules.** Relationships must be loaded explicitly, and each request needs its own session.
- **Persistence needs its own test.** A restart test proves the data really lives in the file.
- **Separating tables from API shapes** (`models.py` vs `schemas.py`) keeps private fields like password hashes out of responses

