"""Shared validation helpers for saved drafts and the conflict raised for an outdated revision."""

from .options.detail_locks import LOCKS


def text(value, name, limit=100000, optional=False):
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ValueError(f"{name} must be {'a' if optional else 'a nonempty'} string of at most {limit} characters.")
    return value


def locks(value):
    if not isinstance(value, list) or len(value) > len(LOCKS) or any(item not in LOCKS for item in value):
        raise ValueError("Invalid detail locks.")
    return list(dict.fromkeys(value))


class WorkspaceConflict(ValueError):
    """The caller is editing an outdated snapshot."""
