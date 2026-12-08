"""Keep all ORM calls within the explicit database selected for demo seeding."""
from contextlib import contextmanager
from contextvars import ContextVar

_selected_database = ContextVar("campuscare_database", default=None)


@contextmanager
def use_database(alias):
    token = _selected_database.set(alias)
    try:
        yield
    finally:
        _selected_database.reset(token)


class SelectedDatabaseRouter:
    def db_for_read(self, model, **hints):
        return _selected_database.get()

    db_for_write = db_for_read
