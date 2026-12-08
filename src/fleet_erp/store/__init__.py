"""
Data store (track B): the user's saved database.

    FLEET_STORE=sqlite   (default) local SQLite file data/store/fleet_store.sqlite3
                         (FLEET_STORE_PATH overrides; ':memory:' for tests)
    FLEET_STORE=supabase Supabase PostgREST + Storage with the caller's own JWT

``get_store()`` returns the process-wide store; ``set_store()`` swaps it (tests).
"""
from __future__ import annotations

import os
import threading

from fleet_erp.store.base import (BadRequest, Conflict, Forbidden, Invalid, NoDatabase,  # noqa: F401
                                  NotFound, Principal, Store, StoreError)

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DEFAULT_SQLITE_PATH = os.path.join(_ROOT, "data", "store", "fleet_store.sqlite3")

_STORE: Store | None = None
_LOCK = threading.Lock()


def make_store(kind: str | None = None) -> Store:
    # Render sets RENDER=true: the hosted backend keeps each user's database in Supabase
    # (row-level security per workspace); locally the SQLite stand-in is the default.
    default = "supabase" if os.environ.get("RENDER") else "sqlite"
    kind = (kind or os.environ.get("FLEET_STORE") or default).strip().lower()
    if kind == "supabase":
        from fleet_erp.store.supabase_store import SupabaseStore
        return SupabaseStore()
    if kind == "sqlite":
        from fleet_erp.store.sqlite_store import SQLiteStore
        return SQLiteStore(os.environ.get("FLEET_STORE_PATH") or DEFAULT_SQLITE_PATH)
    raise ValueError(f"FLEET_STORE must be 'sqlite' or 'supabase', not '{kind}'.")


def get_store() -> Store:
    global _STORE
    with _LOCK:
        if _STORE is None:
            _STORE = make_store()
        return _STORE


def set_store(store: Store | None) -> None:
    global _STORE
    with _LOCK:
        _STORE = store
