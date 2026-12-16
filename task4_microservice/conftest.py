import os

# pytest loads this file first. Set the test settings BEFORE the app is imported.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_bookstore.db"
os.environ["NOTIFY_DELAY_SECONDS"] = "0"        # no waiting in tests
os.environ["RATE_LIMIT_GLOBAL"] = "100000"      # tests make many requests, so no limits...
os.environ["RATE_LIMIT_LOGIN"] = "100000"       # ...except in the rate-limit tests, which
os.environ["RATE_LIMIT_REGISTER"] = "100000"    # lower the limits themselves
os.environ.pop("WEBHOOK_URL", None)

if os.path.exists("test_bookstore.db"):
    os.remove("test_bookstore.db")