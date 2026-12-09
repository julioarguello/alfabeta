"""The comment-author key in the keychain (spec 011 FR-001a, plan D3)."""

from __future__ import annotations

import pytest

from alfabeta.classroom.comment_key import PREFIX, comment_key
from alfabeta.google.keychain import KeychainError


class Store:
    def __init__(self, fail: bool = False) -> None:
        self.secrets: dict[str, str] = {}
        self.fail = fail

    def get(self, account: str) -> str | None:
        if self.fail:
            raise KeychainError("locked")
        return self.secrets.get(account)

    def set(self, account: str, secret: str) -> None:
        self.secrets[account] = secret

    def delete(self, account: str) -> None:
        self.secrets.pop(account, None)


def test_made_once_per_student_and_kept():
    store = Store()
    first, made = comment_key(store, "s1")
    again, made_again = comment_key(store, "s1")
    other, _ = comment_key(store, "s2")
    assert made and not made_again and first == again and other != first
    assert set(store.secrets) == {PREFIX + "s1", PREFIX + "s2"}
    assert len(first) == 64 and int(first, 16) >= 0


def test_a_keychain_that_refuses_is_the_store_s_error():
    with pytest.raises(KeychainError):
        comment_key(Store(fail=True), "s1")
