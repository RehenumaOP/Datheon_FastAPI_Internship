# BookStore REST API

A small, async REST API for managing a book collection, built with **FastAPI** and **Pydantic**.

I built this as **Task 1** of the Datheon Python + FastAPI Backend Development Internship. The goal was simple: write a clean CRUD API where bad input is rejected automatically and the documentation writes itself.

![Swagger UI overview](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/01-swagger-overview.png.png)

---

## What it does

- Create, read, update, and delete books
- Reject invalid data automatically (negative price, empty title, impossible year)
- Filter the book list by author, price range, or published year
- Paginate results with `skip` and `limit`
- Return the right HTTP status code for every situation
- Generate interactive Swagger docs at `/docs`, with no extra work
- Run on `async` endpoints
- Back it all up with automated tests

## Tech stack

| Tool | Why I used it |
|---|---|
| **Python 3** | Language |
| **FastAPI** | Web framework with built-in async and auto docs |
| **Pydantic** | Data validation and schemas |
| **Uvicorn** | Server that runs the app |
| **Pytest + HTTPX** | Automated testing |

---

## Run it locally

```bash
# 1. Clone the repo
git clone https://github.com/<your-username>/Datheon_FastAPI_Internship.git
cd Datheon_FastAPI_Internship/task1_bookstore_api

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # macOS / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server
uvicorn main:app --reload
```

Then open **http://127.0.0.1:8000/docs** and try every endpoint from the browser.

---

## API reference

| Method | Endpoint | What it does | Success code |
|---|---|---|---|
| `POST` | `/books` | Add a new book | `201` |
| `GET` | `/books` | List books, with optional filters | `200` |
| `GET` | `/books/{id}` | Get one book | `200` |
| `PUT` | `/books/{id}` | Update a book | `200` |
| `DELETE` | `/books/{id}` | Delete a book | `204` |

**Errors:** `404` when a book does not exist, `422` when the data is invalid.

### Filters for `GET /books`

| Parameter | Type | Example | Meaning |
|---|---|---|---|
| `author` | text | `?author=orwell` | Partial match, not case-sensitive |
| `min_price` | number | `?min_price=10` | Price is at least this |
| `max_price` | number | `?max_price=30` | Price is at most this |
| `published_year` | number | `?published_year=1949` | Exact year |
| `skip` | number | `?skip=2` | Skip the first N results (default 0) |
| `limit` | number | `?limit=5` | Max results to return (default 10, max 100) |

Filters can be combined: `/books?author=orwell&min_price=10&max_price=30`

---

## Examples

**Add a book**

```bash
curl -X POST http://127.0.0.1:8000/books \
  -H "Content-Type: application/json" \
  -d '{"title": "1984", "author": "George Orwell", "price": 12.5, "published_year": 1949}'
```

Response (`201 Created`):

```json
{
  "title": "1984",
  "author": "George Orwell",
  "price": 12.5,
  "published_year": 1949,
  "id": 1
}
```

**Send bad data**

```bash
curl -X POST http://127.0.0.1:8000/books \
  -H "Content-Type: application/json" \
  -d '{"title": "Bad Book", "author": "Nobody", "price": -5, "published_year": 2000}'
```

The API answers `422 Unprocessable Entity` and explains that the price must be greater than 0. I did not write that check by hand. Pydantic handles it from the model definition.

---

## Screenshots

Every endpoint tested in Swagger UI with real data.

### Create, read, and filter

| Create a book (201) | Filter by author |
|---|---|
| ![Create](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/02-post-201.png.png) | ![Filter](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/03-filter.png.png) |

| Get one book (200) | Update a book (200) |
|---|---|
| ![Get one](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/04-get-one.png.png) | ![Update](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/05-put-200.png%20(update).png) |

### Delete and error handling

| Delete a book (204) | Book not found (404) |
|---|---|
| ![Delete](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/06-delete-204.png.png) | ![Not found](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/07-404.png.png) |



---

## Tests

```bash
pytest -v
```

Five automated tests cover the behavior that matters most:

- creating a book
- updating and deleting a book
- filtering by author
- `404` for a missing book
- `422` for invalid data

![All tests passing](https://github.com/RehenumaOP/Datheon_FastAPI_Internship/blob/main/task1_bookstore_api/screenshots/08-pytest-passing.png.png)

---

## Project structure

```
task1_bookstore_api/
├── main.py              # App, models, and endpoints
├── test_main.py         # Automated tests
├── requirements.txt     # Dependencies
├── screenshots/         # Proof of every endpoint working
└── README.md
```

---

## Design decisions

- **Two models instead of one.** `BookCreate` is what the client sends. `Book` is what the server returns, with an added `id`. This way a client can never choose its own ID.
- **One helper for 404s.** `get_book_or_404()` is used by the get, update, and delete routes, so the not-found logic lives in one place.
- **In-memory storage on purpose.** Task 1 is about API design, so a plain dictionary keeps the focus there. The trade-off is that data resets when the server restarts. Task 3 fixes this with a real database.

## Known limitations

I would rather be upfront about these:

- Data is lost on restart (in-memory storage)
- The same book can be added twice, because there is no duplicate check yet
- There is no authentication, so anyone can edit or delete books

## What I learned

- How Pydantic turns a model into automatic validation and documentation
- The difference between path parameters (`/books/1`) and query parameters (`?author=orwell`)
- Why each situation needs a specific status code (`201`, `204`, `404`, `422`)
- How to test an API with `TestClient` instead of clicking through Swagger every time
- That small mistakes (a wrong comma, an indentation error, a field name mismatch) are caught fastest by running tests after every step

## What's next

This project grows with the rest of the internship:

- [ ] **Task 2:** JWT authentication and role-based access control (fixes the "anyone can delete" problem)
- [ ] **Task 3:** Persistent storage with SQLAlchemy and SQLite (fixes the "data lost on restart" problem)

---

## About me

**Rehenuma** is an 8th-semester CSE student at Premier University, Chattogram, and a full-stack developer working with React, TypeScript, and FastAPI. I am preparing for entry-level software development roles.

- GitHub: [@RehenumaOP](https://github.com/RehenumaOP)
- LinkedIn: [Rehenuma Tarin Tuhi](https://www.linkedin.com/in/rehenumatarintuhi/)
