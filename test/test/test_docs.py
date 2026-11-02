# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test docstrings.
"""

from pytools.api import DocValidator


def test_docstrings() -> None:
    assert DocValidator(root_dir="src").validate_doc(), "docstrings are valid"
