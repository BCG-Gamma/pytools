# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test module importing a type alias.

It imports a public type alias from another module, and is used in
test_alltracker_aliases.py.
"""

from __future__ import annotations

from typing import TypeAlias

from pytools.api import AllTracker
from test.pytools.alias_public import JsonLike  # noqa: TC001 (needed at runtime)

__tracker = AllTracker(globals())

_Local: TypeAlias = int | str


class Importer:
    """A class with annotations referring to imported and local type aliases."""

    imported: JsonLike
    optional: JsonLike | None
    local: _Local


__all__ = ["Importer"]

__tracker.validate()
