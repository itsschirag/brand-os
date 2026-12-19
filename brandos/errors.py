"""Errors shared by every core module. Kept apart from store.py so modules the store imports can raise them too.

brandos.store re-exports BrandError, so `from brandos.store import BrandError` keeps working for library users.
"""


class BrandError(ValueError):
    """A problem the caller can fix; the message is safe to show."""
