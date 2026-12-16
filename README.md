# Datheon FastAPI Internship

My work for the **Datheon Python + FastAPI Backend Development Internship**. Each task is its own project, and each one builds on the one before it: a plain API, then security, then a real database, then a containerized service.

## Projects

| Task | Project | What it adds | Tests |
|---|---|---|:---:|
| 1 | [`task1_bookstore_api`](task1_bookstore_api) | Async CRUD REST API with Pydantic validation, filtering, and pagination | 5 |
| 2 | [`task2_auth_rbac`](task2_auth_rbac) | Registration, login, JWT tokens, Argon2 password hashing, and admin/user roles | 10 |
| 3 | [`task3_database`](task3_database) | SQLAlchemy async ORM with SQLite, relational tables, joins, and data that survives restarts | 14 |
| 4 | [`task4_microservice`](task4_microservice) | Background jobs (email and webhook), rate limiting, and a production Dockerfile with Docker Compose | 24 |

Each folder has its own README with setup steps, an API reference, screenshots, and analysis.

## Tech stack

Python 3, FastAPI, Pydantic, SQLAlchemy 2 (async), SQLite, PyJWT, pwdlib (Argon2), httpx, Pytest, Docker

## How the tasks connect

```
Task 1             Task 2                Task 3                  Task 4
CRUD + validation  + login, JWT, roles   + SQLite, relations     + background jobs, rate limits,
(memory)           (memory)              (data survives)           Docker image
```

## How to run any task

```bash
cd task4_microservice            # or task1_bookstore_api, task2_auth_rbac, task3_database

python -m venv venv
venv\Scripts\activate            # Windows (Git Bash: source venv/Scripts/activate)
# source venv/bin/activate       # macOS / Linux

pip install -r requirements.txt  # Task 4: use requirements-dev.txt to also run the tests
uvicorn main:app --reload
pytest -v
```

Task 4 can also run in Docker: `docker compose up --build -d`.

Then open **http://127.0.0.1:8000/docs** to try the API in Swagger UI.

