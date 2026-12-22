"""Shared exceptions for TallyLock's public interfaces."""

from __future__ import annotations


class TallyLockError(Exception):
    """An expected validation failure from a TallyLock primitive; kind names it where the protocol does."""

    kind: str | None = None

    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class Exists(TallyLockError):
    """A new file has the name of something that is there already. The message holds that name and nothing else."""
