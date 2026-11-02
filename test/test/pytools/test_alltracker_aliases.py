# Copyright (C) 2019-2026 Boston Consulting Group

"""
Test how the AllTracker treats exported, private and recursive type aliases.
"""

import importlib
import sys
from types import ModuleType
from typing import ForwardRef, get_args, get_origin

import pytest

from pytools.api import get_public_alias_name, get_public_aliases

MODULE_NAME = "test.pytools.alias_public"


@pytest.fixture
def module() -> ModuleType:
    """Import the test module with the aliases."""
    # import the module afresh, so the warning for the recursive alias is issued
    sys.modules.pop(MODULE_NAME, None)
    with pytest.warns(UserWarning, match=r"_Recursive .* is recursive"):
        return importlib.import_module(MODULE_NAME)


def _forward_ref_name(annotation: object) -> str:
    assert isinstance(annotation, ForwardRef)
    return annotation.__forward_arg__


def test_exported_alias_is_not_substituted(module: ModuleType) -> None:
    """An exported alias is kept as a name in annotations."""
    holder_annotations = module.Holder.__annotations__
    assert _forward_ref_name(holder_annotations["public"]) == "JsonLike"

    func_annotations = module.func.__annotations__
    assert _forward_ref_name(func_annotations["x"]) == "JsonLike"
    assert _forward_ref_name(func_annotations["return"]) == "JsonLike"


def test_exported_recursive_alias_keeps_references(module: ModuleType) -> None:
    """An exported recursive alias refers to itself by name."""
    # the alias refers to itself by name, and is not expanded
    nested = {
        get_origin(arg): arg for arg in get_args(module.JsonLike) if get_args(arg)
    }
    assert [_forward_ref_name(arg) for arg in get_args(nested[list])] == ["JsonLike"]
    assert [_forward_ref_name(arg) for arg in get_args(nested[dict])[1:]] == [
        "JsonLike"
    ]


def test_private_alias_is_substituted(module: ModuleType) -> None:
    """A private alias is replaced by its definition in annotations."""
    assert module.Holder.__annotations__["private"] == int | str
    assert module.func.__annotations__["y"] == int | str


def test_private_recursive_alias_is_not_substituted(module: ModuleType) -> None:
    """A private recursive alias is kept as a name in annotations."""
    assert _forward_ref_name(module.Holder.__annotations__["recursive"]) == (
        "_Recursive"
    )


def test_imported_public_alias_is_not_substituted() -> None:
    """An imported public alias is kept as a name in annotations."""
    sys.modules.pop("test.pytools.alias_importer", None)
    importer = importlib.import_module("test.pytools.alias_importer")

    annotations = importer.Importer.__annotations__
    assert _forward_ref_name(annotations["imported"]) == "JsonLike"
    assert _forward_ref_name(get_args(annotations["optional"])[0]) == "JsonLike"

    # an alias defined in the importing module is still substituted
    assert annotations["local"] == int | str


def test_public_alias_names(module: ModuleType) -> None:
    """Exported aliases are known by their public names."""
    assert get_public_alias_name(module.JsonLike) == f"{MODULE_NAME}.JsonLike"
    assert get_public_aliases(MODULE_NAME)["JsonLike"] is module.JsonLike

    # other objects are not known as aliases, including equal ones
    assert get_public_alias_name(int | str) is None
    assert get_public_alias_name(module.Holder) is None
    assert get_public_alias_name(module.JsonLike | bytes) is None
    assert "_Plain" not in get_public_aliases(MODULE_NAME)
    assert get_public_aliases("test.pytools.unknown") == {}
