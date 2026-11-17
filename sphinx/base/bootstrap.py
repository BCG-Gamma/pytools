# Copyright (C) 2019-2026 Boston Consulting Group

"""
Bootstrap script that downloads the shared Sphinx build files from pytools.
"""

# PLC0415 (import-outside-top-level) is disabled for this module: the projects using
# pytools to build their documentation download this script and run it with exec() in
# the globals of their own make script, so it must be self-contained. Its imports are
# local to the code that uses them, and the import of make_base needs the pytools
# sphinx folder to be added to the python path first.
# ruff: noqa: PLC0415


def run_make(*, branch: str, working_directory: str) -> None:
    """
    Download the shared Sphinx build files from pytools, then run the make script.

    :param branch: the branch of the pytools repository to download the files from
    :param working_directory: the Sphinx folder of the project to build; the files
        are downloaded into its ``base`` subfolder
    """
    from typing import Final

    class Bootstrapper:
        # URI of pytools raw file storage on GitHub
        GITHUB_ROOT_URL = "https://raw.githubusercontent.com/BCG-X-Official/pytools"

        # paths relative to pytools/sphinx
        PATH_MAKE_BASE: Final = ["base"]
        PATH_STATIC_BASE: Final = [*PATH_MAKE_BASE, "_static"]
        PATH_CSS: Final = [*PATH_STATIC_BASE, "css"]
        PATH_JS: Final = [*PATH_STATIC_BASE, "js"]
        PATH_TEMPLATES_BASE: Final = [*PATH_MAKE_BASE, "_templates"]

        # path/filename pairs of files to load from the pytools repo
        FILES_TO_LOAD: Final[list[tuple[list[str], str]]] = [
            (PATH_MAKE_BASE, "conf_base.py"),
            (PATH_MAKE_BASE, "make_base.py"),
            (PATH_MAKE_BASE, "make_util.py"),
            (PATH_STATIC_BASE, "gamma_logo.png"),
            (PATH_CSS, "gamma.css"),
            (PATH_JS, "gamma.js"),
            (PATH_TEMPLATES_BASE, "custom-class-template.rst"),
            (PATH_TEMPLATES_BASE, "custom-module-template.rst"),
            (PATH_TEMPLATES_BASE, "getting-started-header.rst"),
        ]

        # we only re-download files if they are more than an hour old
        CACHE_LIFESPAN = 1 * 60 * 60

        def __init__(self, branch: str) -> None:
            super().__init__()
            self.branch = branch

        def run(self) -> None:
            import os
            import sys

            for file_location in self.FILES_TO_LOAD:
                self._load_file(*file_location)

            make_path = os.path.realpath(
                os.path.join(working_directory, *self.PATH_MAKE_BASE)
            )
            if make_path not in sys.path:
                sys.path.insert(0, make_path)

        def _load_file(self, path: list[str], filename: str) -> None:
            import os
            import time
            from urllib import request

            target_path = os.path.join(working_directory, *path)
            target_file = os.path.join(target_path, filename)
            if (
                os.path.exists(target_file)
                and os.path.getmtime(target_file) > time.time() - self.CACHE_LIFESPAN
            ):
                # no need to refresh the file
                return

            url = (
                f"{self.GITHUB_ROOT_URL}/{self.branch}/sphinx/"
                f"{'/'.join(path)}/{filename}?raw=true"
            )
            print(f"downloading {url} to {target_file}")
            # the URL is https, composed of a fixed GitHub root and the branch name
            with request.urlopen(url) as response:  # noqa: S310
                file_content = response.read()

            os.makedirs(target_path, exist_ok=True)
            with open(target_file, "wb") as f:
                f.write(file_content)

    Bootstrapper(branch).run()
    from make_base import make

    make()
