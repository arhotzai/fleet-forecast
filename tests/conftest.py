import os

# Tests never touch the developer's local database file (data/store/): any test that
# reaches the store without installing its own gets a throw-away in-memory SQLite store.
os.environ.setdefault("FLEET_STORE", "sqlite")
os.environ["FLEET_STORE_PATH"] = ":memory:"
