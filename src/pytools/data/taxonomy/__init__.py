# Copyright (C) 2019-2026 Boston Consulting Group

# noinspection GrazieInspection
"""
Implements a :class:`Taxonomy` as a tree of categories.

Each category can have subcategories.

Categories are implemented as a composite pattern, where the base class
:class:`Category` is abstract and defines the interface for all categories.
"""

from ._category import *
from ._taxonomy import *
