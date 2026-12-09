# Copyright (C) 2019-2026 Boston Consulting Group

"""
Unit tests for class ``TextTemplate``.
"""

import pytest

from pytools.expression import freeze
from pytools.expression.atomic import Id
from pytools.text import TextTemplate


def test_text_template_strict() -> None:
    """
    Test the strict mode of text templates.

    Validation at construction, which catches mistakes of the author of a template
    (wrong type, missing or unexpected keys), is kept apart from validation at format
    time, which catches mistakes of the caller (missing or additional attributes).
    Strict means that both must match the required keys exactly.
    """
    with pytest.raises(
        TypeError,
        match=r"^Format string must be a string, but got: 42$",
    ):
        TextTemplate(format_string=42, required_keys=[])  # type: ignore[arg-type]

    with pytest.raises(
        ValueError,
        match=r"^Format string is missing required key: 'not_in_template'$",
    ):
        TextTemplate(
            format_string="Hello, {name}!",
            required_keys=["name", "not_in_template"],
        )
    with pytest.raises(
        ValueError,
        match=r"^Format string contains unexpected key: 'not_required'$",
    ):
        TextTemplate(
            format_string="Hello, {name}{not_required}!",
            required_keys=["name"],
        )

    template_strict = TextTemplate(
        format_string="Hello, {name}!",
        required_keys=["name"],
    )

    with pytest.raises(
        ValueError,
        match=(
            r"^Provided attributes must have the same keys as formatting keys "
            r"{'name'}, but got {'nickname': 'Jack'}$"
        ),
    ):
        template_strict.format_with_attributes(nickname="Jack")

    with pytest.raises(
        ValueError,
        match=(
            r"^Provided attributes must have the same keys as formatting keys "
            r"{'name'}, but got {'name': 'Jacob', 'nickname': 'Jack'}$"
        ),
    ):
        template_strict.format_with_attributes(name="Jacob", nickname="Jack")

    assert template_strict.format_with_attributes(name="Jacob") == "Hello, Jacob!"


def test_text_template_relaxed() -> None:
    """
    Test the relaxed options of text templates.

    Unmatched attributes may be ignored, and additional keys may be allowed. The test
    checks that the required keys are still enforced at construction, that additional
    keys need to be allowed explicitly, that unmatched attributes are dropped silently
    while missing values still raise an error, and that the expression representation of
    the template does not contain default arguments.
    """
    with pytest.raises(
        ValueError,
        match=r"^Format string is missing required key: 'not_in_template'$",
    ):
        TextTemplate(
            format_string="Hello, {name}!",
            required_keys=["name", "not_in_template"],
            ignore_unmatched_attributes=True,
        )

    with pytest.raises(
        ValueError,
        match=r"^Format string contains unexpected key: 'not_required'$",
    ):
        TextTemplate(
            format_string="Hello, {name}{not_required}!",
            required_keys=["name"],
            ignore_unmatched_attributes=True,
        )

    template = TextTemplate(
        format_string="Hello, {name}{not_required}!",
        required_keys=["name"],
        allow_additional_keys=True,
        ignore_unmatched_attributes=True,
    )

    with pytest.raises(
        ValueError,
        match=r"^No values provided for formatting key: 'not_required'$",
    ):
        template.format_with_attributes(name="Jacob")

    template = TextTemplate(
        format_string="Hello, {name}!",
        required_keys=["name"],
        ignore_unmatched_attributes=True,
    )

    with pytest.raises(
        ValueError,
        match=r"^No values provided for formatting key: 'name'$",
    ):
        template.format_with_attributes(nickname="Jack")

    assert (
        template.format_with_attributes(name="Jacob", nickname="Jack")
        == "Hello, Jacob!"
    )

    assert freeze(template.to_expression()) == freeze(
        Id(TextTemplate)(
            format_string="Hello, {name}!", ignore_unmatched_attributes=True
        )
    )
