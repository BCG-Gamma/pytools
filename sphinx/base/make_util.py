# Copyright (C) 2019-2026 Boston Consulting Group

"""
Utility functions for sphinx and package builds.
"""

import os
import re
import sys

from packaging import version as pkg_version

RE_VERSION_DECLARATION = re.compile(r"\b__version__\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")


def get_package_version(package_path: str) -> pkg_version.Version:
    """
    Retrieve the package version for the project from ``__init__.py``.

    :param package_path: the root directory of the package
    """
    init_path = os.path.abspath(os.path.join(package_path, "__init__.py"))

    print(f"Retrieving package version from {init_path}", file=sys.stderr)

    with open(init_path) as init_file:
        init_lines = init_file.readlines()

    matches = {
        match[1] or match[2]
        for match in (RE_VERSION_DECLARATION.match(line) for line in init_lines)
        if match
    }

    if len(matches) == 0:
        msg = f"No valid __version__ declaration found in {init_path}"
        raise RuntimeError(msg)

    if len(matches) > 1:
        msg = (
            f"Multiple conflicting __version__ declarations found in {init_path}: "
            f"{matches}"
        )
        raise RuntimeError(msg)

    package_version = next(iter(matches))

    return pkg_version.parse(package_version)
