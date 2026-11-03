# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test docstrings.
"""

from pytools.api import DocValidator


def test_docstrings() -> None:
    """
    Test that the docstrings of the source code are valid.

    It runs the project's own docstring validator over ``src``, which enforces the
    docstring conventions as part of the test suite.
    """
    assert DocValidator(root_dir="src").validate_doc(), "docstrings are valid"
