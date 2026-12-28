"""Errors that several parts of RepoGuard share."""


class InputError(ValueError):
    """The input is wrong. The message is our own, so it is safe to show."""
