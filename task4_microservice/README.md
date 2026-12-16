# BookStore Microservice: Background Jobs, Rate Limiting, and Docker

The BookStore API from Tasks 1 to 3, turned into a **containerized microservice**. It now sends emails and webhooks **in the background** (so the caller never waits), **limits how often** a client can call it, and ships as a **production-style Docker image**. This is **Task 4** of the Datheon Python + FastAPI Backend Development Internship.

![Swagger UI with all endpoints](screenshots/01-swagger-overview.png)

---

## At a glance

| | |
|---|---|
| **What is new** | Background jobs (email and webhook), rate limiting, Dockerfile, Docker Compose |
| **Stack** | FastAPI, SQLAlchemy 2 (async), SQLite, httpx, PyJWT, Argon2, Uvicorn, Docker |
| **Background jobs** | Welcome email on sign-up, "new book" email to every user, webhook call to any URL |
| **Rate limits** | 120 requests per minute for every route, 5 per minute for `/login`, 5 per minute for `/register` |
| **Docker** | Multi-stage build, non-root user, health check, database on a volume |
| **Tests** | 24 automated tests (14 from Task 3, 10 new), all passing |

---

## For the examiner: verify it in 5 minutes

**Option A: with Docker** (the main deliverable)

```bash
docker compose up --build -d
docker compose ps                 # STATUS shows "healthy" after a few seconds
```

Open **http://127.0.0.1:8000/docs**, then:

1. **Authorize** as `admin` / `admin12345` (development default)
2. `POST /register` to create a user (this queues a welcome email)
3. `POST /books` to add a book. **The `201` comes back immediately.**
4. Wait about 3 seconds, then call `GET /admin/notifications`. The emails now appear as `sent`. They were sent **after** the response.
5. Call `POST /login` with a wrong password 6 times. The last attempts return **429** with a `Retry-After` header.
6. `docker compose down`, then `docker compose up -d`. Log in again: **the data is still there**, because it lives on a volume.

**Option B: without Docker**

```bash
pip install -r requirements-dev.txt
pytest -v                         # 24 passed
uvicorn main:app --reload
```

---

## Task requirements and where they are met

| Requirement from the task | How it is met | Where |
|---|---|---|
| FastAPI `BackgroundTasks` for async email notifications | `background_tasks.add_task(...)` after sign-up and after a book is created | `main.py`, `notifications.py` |
| ...or webhook dispatches | `POST` of a JSON event to `WEBHOOK_URL`, using async `httpx` | `notifications.py` |
| Add rate limiting | A sliding-window limiter, used as a dependency on the whole app and on `/login` and `/register` | `ratelimit.py`, `main.py` |
| Write a production Dockerfile | Multi-stage, non-root, health check, no dev tools in the image | `Dockerfile` |
| Run with Uvicorn | `CMD ["uvicorn", "main:app", ...]` | `Dockerfile` |
| Test with curl or Postman | curl examples below, plus 10 new automated tests | `test_task4.py` |
| Containerized microservice with working async background jobs | `docker compose up` runs it, and `/admin/notifications` shows the jobs | `docker-compose.yml` |

---

## How the project grew across the four tasks

| | Task 1 | Task 2 | Task 3 | Task 4 (this project) |
|---|---|---|---|---|
| **Goal** | CRUD API | Authentication and roles | Database | Run it like a real service |
| **Storage** | Memory | Memory | SQLite | SQLite on a Docker volume |
| **Runs on** | My laptop | My laptop | My laptop | **Any machine with Docker** |
| **Slow work** | None | None | None | **In the background** |
| **Abuse protection** | None | Passwords and roles | Passwords and roles | **Rate limiting** |
| **Tests** | 5 | 10 | 14 | 24 |

---

## Architecture

```mermaid
flowchart LR
    C[Client] --> RL{Rate limiter}
    RL -->|too many| R429[429 Too Many Requests]
    RL --> A{Auth check}
    A -->|no token| R401[401 Unauthorized]
    A --> RT[Route runs and saves to SQLite]
    RT --> RESP[Response sent to the client]
    RESP -.-> BG[Background job starts]
    BG --> EM[Email to each user]
    BG --> WH[Webhook POST]
    BG --> LOG[(notifications table)]
```

The dotted arrow is the important part: the background job starts only **after** the response has been sent.

```mermaid
sequenceDiagram
    participant C as Admin client
    participant API as FastAPI
    participant DB as SQLite
    participant BG as Background job
    participant H as Webhook URL
    C->>API: POST /books
    API->>DB: INSERT book, COMMIT
    API-->>C: 201 Created (already done)
    API->>BG: run notify_new_book
    BG->>DB: find all users
    BG->>BG: send emails at the same time (2 s each)
    BG->>DB: log each email in notifications
    BG->>H: POST book.created
    BG->>DB: log the webhook result
```

---

## New endpoint

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `GET` | `/admin/notifications` | Admin | Shows what the background jobs did, newest first. This is how you can see the jobs worked. |

All the Task 3 endpoints (register, login, books, notes, admin users) are unchanged. `/register`, `/login`, and `/books` (POST) gained the new behavior.

---

# Analysis

## 1. Background jobs

| Question | Answer |
|---|---|
| **Why background?** | Sending an email or calling a webhook can take seconds. The caller should not wait for it, so the job runs after the response is sent. |
| **What runs** | `notify_welcome` after `/register`, and `notify_new_book` after `POST /books` |
| **Email** | Simulated: it waits `NOTIFY_DELAY_SECONDS` (default 2) and logs the message. Replacing `send_email` with a real SMTP call is the only change needed. |
| **Who gets it** | The recipient is the username, because the app does not store email addresses yet |
| **Several emails** | Sent at the same time with `asyncio.gather`, so 10 users take about 2 seconds, not 20 |
| **Failures** | One failed email or webhook is caught and logged as `failed`. It never affects the caller or the other jobs. A test proves a dead webhook still returns `201`. |
| **Own database session** | The request's session closes when the request ends, so each job opens its own. It also receives a plain `dict`, not a database object. |

**Honest limits of `BackgroundTasks`:**
- Jobs live **inside the API process**. If the container stops while a job is waiting, the job is **lost**.
- There is **no retry** and no queue.
- Heavy work would compete with the API for the same process.

The FastAPI docs say the same: for heavy work, or work spread across several servers, use a job queue such as Celery with RabbitMQ or Redis. For small jobs like these, `BackgroundTasks` is the right, simple tool.

## 2. Rate limiting

**How it works:** the limiter remembers the time of each recent request per client address. On each request it forgets the old ones, counts the rest, and answers **429** if the count is already at the limit. This is a *sliding window*.

| Limit | Value | Reason |
|---|---|---|
| Every route | 120 per minute | A basic shield against floods |
| `POST /login` | 5 per minute | Slows down password guessing |
| `POST /register` | 5 per minute | Slows down fake-account spam |

A `429` response includes a `Retry-After` header (in seconds), so well-behaved clients know when to try again. All limits can be changed with `RATE_LIMIT_GLOBAL`, `RATE_LIMIT_LOGIN`, and `RATE_LIMIT_REGISTER`.

| Property | Analysis |
|---|---|
| **Accuracy** | A sliding window avoids the "double burst" at the edge of a fixed window |
| **Memory** | Only timestamps from the last minute are kept per client |
| **Several workers or containers** | **Each has its own counters**, so the real limit multiplies. Sharing state needs Redis. |
| **Restart** | Counters reset, which is fine for abuse control |
| **Which client?** | The connecting address. Behind a reverse proxy, or with Docker Desktop's port mapping, many callers may look like one address, so a real deployment must pass the real client address from the proxy. |
| **Login limit** | Per address, not per username. An attacker with many addresses is not stopped. |
| **Idle addresses** | Their empty entries stay in memory. A cleanup job would be needed for a very large public service. |

## 3. Docker image analysis

| Choice | Why |
|---|---|
| **Multi-stage build** | Stage 1 installs packages. Stage 2 copies only the result, so build leftovers are not in the final image. |
| **`requirements.txt` copied before the code** | Docker caches layers. Changing a `.py` file does not re-download every package. |
| **`python:3.12-slim`** | A smaller base than the full Python image |
| **Non-root user (`appuser`)** | If the app were ever exploited, the attacker would not be root in the container |
| **Only the app files are copied** | Tests, screenshots, and tools stay out of the image |
| **Two requirements files** | `requirements.txt` is what runs. `requirements-dev.txt` adds pytest. The image never installs pytest. |
| **No secrets in the image** | `SECRET_KEY` and `ADMIN_PASSWORD` are given when the container starts, so the image can be shared safely |
| **`VOLUME /data` and `DATABASE_URL` pointing there** | The database file survives when the container is replaced |
| **`HEALTHCHECK`** | Docker reports `healthy` or `unhealthy`, and Compose can restart a broken service |
| **Exec-form `CMD`** | Uvicorn receives the stop signal directly and shuts down cleanly |
| **`.dockerignore`** | Keeps the virtual environment, `.git`, `.env`, and `*.db` files out of the build |

**Data and secrets:** `docker compose down` keeps the data volume. `docker compose down -v` deletes it. The real `.env` file is git-ignored, and `.env.example` shows what to fill in.

## 4. Test coverage

| Group | Tests | What it proves |
|---|:---:|---|
| Tasks 1 to 3 (unchanged) | 14 | Authentication, roles, books, notes, joins, persistence all still work |
| Background jobs | 3 | Welcome email on sign-up, "new book" email reaches every user (not the admin), normal users cannot read the log |
| Webhooks | 2 | A real local server receives the `book.created` event, and a dead webhook does **not** break the request |
| Rate limiting | 5 | `429` after the limit, `Retry-After` is sent, requests work again after the window, sign-up is limited, the global limit covers every route |

**Not covered by automated tests** (checked by hand with the screenshots below): the Docker image itself, the health check, the non-root user, and the volume. Also not covered: real SMTP delivery and load from many clients at once.

---

## Run it locally

### With Docker (recommended)

```bash
git clone https://github.com/RehenumaOP/Datheon_FastAPI_Internship.git
cd Datheon_FastAPI_Internship/task4_microservice

cp .env.example .env              # then edit .env and set SECRET_KEY and ADMIN_PASSWORD
docker compose up --build -d
```

| Command | What it does |
|---|---|
| `docker compose ps` | Shows the container and its health |
| `docker compose logs -f` | Follows the logs (you will see the `EMAIL to=...` lines) |
| `docker compose down` | Stops and removes the container (data is kept) |
| `docker compose down -v` | Also deletes the data volume |
| `docker exec bookstore-api whoami` | Prints `appuser`, which proves it is not root |

To generate a good secret key:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Without Docker

```bash
python -m venv venv
venv\Scripts\activate            # Windows (Git Bash: source venv/Scripts/activate)
pip install -r requirements-dev.txt
uvicorn main:app --reload
pytest -v
```

### Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Signs the JWT tokens | A dev key. **Change it.** |
| `ADMIN_PASSWORD` | Password of the seeded admin | `admin12345`. **Change it.** |
| `DATABASE_URL` | Database location | `sqlite+aiosqlite:///./bookstore.db` (the image uses `/data/bookstore.db`) |
| `WEBHOOK_URL` | Where to send `book.created` events | Empty (webhooks off) |
| `NOTIFY_DELAY_SECONDS` | Length of a simulated email | `2` |
| `RATE_LIMIT_GLOBAL`, `RATE_LIMIT_LOGIN`, `RATE_LIMIT_REGISTER` | Requests per minute | `120`, `5`, `5` |

---

## Testing with curl

```bash
# 1. Log in as admin and keep the token
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/login \
  -d "username=admin&password=admin12345" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# 2. Add a book. The answer comes back at once.
curl -s -X POST http://127.0.0.1:8000/books \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"title":"Animal Farm","author":"George Orwell","price":9.99,"published_year":1945}'

# 3. A few seconds later, see what the background jobs did
curl -s http://127.0.0.1:8000/admin/notifications -H "Authorization: Bearer $TOKEN"

# 4. Trigger the rate limit
for i in 1 2 3 4 5 6 7; do
  curl -s -o /dev/null -w "%{http_code} " -X POST http://127.0.0.1:8000/login -d "username=admin&password=wrong"
done
```

### Trying the webhook

1. Start the demo receiver: `python tools/webhook_receiver.py`
2. Put `WEBHOOK_URL=http://host.docker.internal:9000/hook` in `.env` (inside Docker Desktop, `host.docker.internal` means "my computer"). Without Docker, use `http://127.0.0.1:9000/hook`.
3. Restart the service, add a book, and watch the receiver print the event.

---

## Evidence

| Background job: fast response and notifications | Rate limit: `429` |
|---|---|
| ![Notifications](screenshots/02-background-notifications.jpeg) | ![429](screenshots/03-rate-limit-429.jpeg) |

| Webhook received | Docker build |
|---|---|
| ![Webhook](screenshots/04-webhook-received.jpeg) | ![Build](screenshots/05-docker-build.jpeg) |

| Container is healthy | Data survives a new container |
|---|---|
| ![Healthy](screenshots/06-docker-ps-healthy.jpeg) | ![Persistence](screenshots/07-persistence-new-container.jpeg) |

| Runs as a non-root user | All tests pass |
|---|---|
| ![Non-root](screenshots/08-non-root-user.jpeg) | ![Tests](screenshots/09-pytest-passing.png) |

| Screenshot | What it proves |
|---|---|
| `02-background-notifications` | `POST /books` returned `201`, and the emails appear afterwards as `sent` |
| `03-rate-limit-429` | Too many requests are refused, with a `Retry-After` header |
| `04-webhook-received` | The webhook receiver got the `book.created` event |
| `05-docker-build` | The multi-stage image builds successfully |
| `06-docker-ps-healthy` | The container passes its health check |
| `07-persistence-new-container` | After deleting and recreating the container, the data is still there |
| `08-non-root-user` | `whoami` prints `appuser` |
| `09-pytest-passing` | All 24 tests pass |

---

## Project structure

```
task4_microservice/
├── main.py                 # Routes
├── auth.py                 # Hashing, tokens, role checks
├── database.py             # Engine and sessions
├── models.py               # Tables (now with notifications)
├── schemas.py              # Request and response shapes
├── notifications.py        # Background jobs: email and webhook
├── ratelimit.py            # The rate limiter
├── conftest.py             # Test settings (loaded first by pytest)
├── test_main.py            # 14 tests from Task 3
├── test_task4.py           # 10 new tests
├── tools/
│   └── webhook_receiver.py # Demo server that prints webhooks
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── requirements.txt        # What the service needs
├── requirements-dev.txt    # Adds pytest
├── screenshots/
└── README.md
```

---

## Known limitations and next steps

- **Jobs are not durable.** A job in progress is lost if the container stops. A queue (Celery or RQ with Redis) would add retries and survive restarts.
- **Emails are simulated**, and recipients are usernames. A real version needs an email column and an SMTP service.
- **Rate limits live in memory**, so they are per process. Several replicas would need Redis.
- **SQLite suits one container.** Several replicas would need PostgreSQL, which also removes the need for the volume.
- No migrations tool yet (Alembic), and tokens still cannot be revoked
- The image is built for one platform and has not been scanned for vulnerabilities
- Next step: a CI pipeline (for example GitHub Actions) that runs the tests and builds the image on every push

## What I learned

- **A background task runs after the response**, so slow work no longer slows the caller. It needs its own database session.
- **Rate limiting is a trade-off**: simple per-address counters are easy, but they do not work across several servers or behind a proxy without extra care.
- **Docker layers are cached.** Order matters: dependencies first, code last.
- **Multi-stage builds and a non-root user** make an image smaller and safer
- **A container is disposable, data is not.** A volume keeps the database when the container is replaced.
- **Secrets belong outside the image**, in environment variables

