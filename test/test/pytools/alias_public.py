# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test module defining type aliases.

It defines public, private and recursive type aliases, and is used in
test_alltracker_aliases.py.
"""

from __future__ import annotations

from typing import TypeAlias

from pytools.api import AllTracker

__tracker = AllTracker(globals())

JsonLike: TypeAlias = (
    str | int | float | bool | list["JsonLike"] | dict[str, "JsonLike"] | None
)
_Plain: TypeAlias = int | str
_Recursive: TypeAlias = int | list["_Recursive"]


class Holder:
    """A class with annotations referring to type aliases."""

    public: JsonLike
    private: _Plain
    recursive: _Recursive


def func(x: JsonLike, y: _Plain) -> JsonLike:
    """Return the argument if the second argument is truthy, else None."""
    return x if y else None


__all__ = ["Holder", "JsonLike", "func"]

__tracker.validate()
