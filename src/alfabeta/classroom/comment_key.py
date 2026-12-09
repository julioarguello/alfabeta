"""The key that turns a comment author's name into a hash inside the page (spec 011 FR-001a, plan D3).

One random key per student, in the keychain beside the school password, made the first time a read
needs it. It reaches the read on stdin, as the password does, and is never written to the data home,
so the Drive backup never holds it. A lost key only gives the same people new labels.
"""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from alfabeta.google.keychain import TokenStore

PREFIX = "comments-key-"


def comment_key(
    store: TokenStore, student: str, new: Callable[[], str] = lambda: secrets.token_hex(32)
) -> tuple[str, bool]:
    """The student's key and whether it was made now; raises `KeychainError` as the store does."""
    account = PREFIX + student
    key = store.get(account)
    if key:
        return key, False
    key = new()
    store.set(account, key)
    return key, True
