#!/usr/bin/env python3
# Copyright (C) 2019-2026 Boston Consulting Group

"""
Facet build script wrapping conda-build.

It exposes the matrix dependency definitions of pyproject.toml as environment variables.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import warnings
import xml.etree.ElementTree as ET
from abc import ABCMeta, abstractmethod
from collections.abc import Collection, Iterator, Mapping
from glob import glob
from http import HTTPStatus
from traceback import print_exc
from typing import Any, cast
from urllib import request
from urllib.error import HTTPError

import toml
from packaging.version import Version

SCRIPT_DIR = os.path.abspath(os.path.dirname(__file__))

sys.path.insert(
    0,
    os.path.normpath(os.path.join(SCRIPT_DIR, "sphinx", "base")),
)
# noinspection PyUnresolvedReferences
from make_util import get_package_version  # noqa: E402

FACET_PATH_ENV = "FACET_PATH"
FACET_PATH_URI_ENV = "FACET_PATH_URI"
FACET_BUILD_PKG_VERSION_ENV = "FACET_BUILD_{project}_VERSION"
FACET_DEPENDENCY_VERSION_ENV_PREFIX = "FACET_V_"
PATTERN_ENV_VERSION_REFERENCE = re.compile(
    r"{env:(" + FACET_DEPENDENCY_VERSION_ENV_PREFIX + r"\w+):?}"
)
CONDA_BUILD_PATH_ENV = "CONDA_BLD_PATH"
FACET_NO_BINARY_ENV = "FACET_NO_BINARY"

# pyproject.toml: elements of the hierarchy
TOML_BUILD = "build"
TOML_DIST_NAME = "dist-name"
TOML_FLIT = "flit"
TOML_MATRIX = "matrix"
TOML_NO_BINARY = "no-binary"
TOML_METADATA = "metadata"
TOML_REQUIRES = "requires"
TOML_REQUIRES_PYTHON = "requires-python"
TOML_TOOL = "tool"

B_CONDA = "conda"
B_TOX = "tox"
KNOWN_BUILD_SYSTEMS = {B_CONDA, B_TOX}

DEP_DEFAULT = "default"
DEP_MIN = "min"
DEP_MAX = "max"
KNOWN_DEPENDENCY_TYPES = {DEP_DEFAULT, DEP_MIN, DEP_MAX}

CONDA_BUILD_PATH_SUFFIX = os.path.join("dist", "conda")
TOX_BUILD_PATH_SUFFIX = os.path.join("dist", "tox")

PKG_PYTHON = "python"

RE_VERSION_DECLARATION = re.compile(r"\b__version__\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")
RE_VERSION = re.compile(
    r"(?:\s*"
    r"(?:[<>]=?|[!~=]=)\s*"
    r"\d+(?:\.\d+)*"
    r"(?:\.?(?:a|b|rc|dev)\d*|\.\*)?\s*,?"
    r")+(?<!,)"
)


class Builder(metaclass=ABCMeta):
    """
    Base class of the builders that package a project for a given build system.
    """

    def __init__(self, project: str, dependency_type: str) -> None:
        """
        :param project: the name of the project to build
        :param dependency_type: the type of dependencies to build against; one of
            :data:`DEP_DEFAULT`, :data:`DEP_MIN` or :data:`DEP_MAX`
        """  # noqa: D205
        self.project = project
        self.dependency_type = dependency_type

        if dependency_type not in KNOWN_DEPENDENCY_TYPES:
            msg = f"arg dependency_type must be one of {KNOWN_DEPENDENCY_TYPES}"
            raise ValueError(msg)

        # determine the projects root path containing the project working directories

        self.projects_root_path = projects_root_path = get_projects_root_path()

        # add the project roots path to the environment as a URI

        os.environ[FACET_PATH_URI_ENV] = (
            f"file://{request.pathname2url(projects_root_path)}"
        )

        # determine the package version of the project

        project_root_path = os.path.abspath(os.path.join(projects_root_path, project))
        src_root_path = os.path.join(project_root_path, "src", project)

        package_version = str(get_package_version(package_path=src_root_path))

        os.environ[FACET_BUILD_PKG_VERSION_ENV.format(project=project.upper())] = (
            package_version
        )

        self.package_version = package_version
        self.pyproject_toml = None

    @staticmethod
    def for_build_system(
        build_system: str, project: str, dependency_type: str
    ) -> Builder:
        """
        Create the builder for the given build system.

        :param build_system: the build system, one of :data:`B_CONDA` or :data:`B_TOX`
        :param project: the name of the project to build
        :param dependency_type: the type of dependencies to build against
        :return: the builder for the build system
        :raise ValueError: if the build system is unknown
        """
        if build_system == B_CONDA:
            return CondaBuilder(project=project, dependency_type=dependency_type)
        if build_system == B_TOX:
            return ToxBuilder(project=project, dependency_type=dependency_type)
        msg = f"Unknown build system: {build_system}"
        raise ValueError(msg)

    @property
    @abstractmethod
    def build_system(self) -> str:
        """
        The name of the build system implemented by this builder.
        """

    @property
    @abstractmethod
    def build_path_suffix(self) -> str:
        """
        The path of the build output folder, relative to the root folder of the project.
        """

    def make_build_path(self) -> str:
        """
        Return the target build path for Conda or Tox build.
        """
        return os.path.abspath(
            os.path.join(
                os.environ[FACET_PATH_ENV], self.project, self.build_path_suffix
            )
        )

    def make_local_pypi_index_path(self) -> str:
        """
        Return the path of the local PyPi index for the given project.
        """
        return os.path.join(self.make_build_path(), "simple")

    def get_pyproject_toml(self) -> Mapping[str, Any]:
        """
        Retrieve a parsed Dict for a given project's pyproject.toml.
        """
        if self.pyproject_toml is not None:
            return self.pyproject_toml

        pyproject_toml_path = os.path.join(
            os.environ[FACET_PATH_ENV], self.project, "pyproject.toml"
        )
        log(f"Reading build configuration from {pyproject_toml_path}")
        with open(pyproject_toml_path) as f:
            self.pyproject_toml = pyproject_toml = toml.load(f)

        return pyproject_toml

    def get_package_dist_name(self) -> str:
        """
        Get the dist-name of a project from its pyproject.toml.

        E.g. "gamma-pytools" for project "pytools".
        """
        return self.get_pyproject_toml()[TOML_TOOL][TOML_FLIT][TOML_METADATA][
            TOML_DIST_NAME
        ]

    def validate_release_version(self) -> None:
        """
        Validate the version id for the next release of the given package.
        """
        package: str = self.get_package_dist_name()
        new_version: Version = Version(self.package_version)

        log(f"Testing package version: {package} {new_version}")

        released_versions: list[Version] = self._get_existing_releases(package)

        if new_version in released_versions:
            msg = f"{package} {new_version} has already been released on PyPi"
            raise AssertionError(msg)

        if new_version.micro == 0 and not new_version.is_prerelease:
            # we have a major or minor release: need a release candidate
            pre_releases = [
                released_version
                for released_version in released_versions
                if (
                    released_version.is_prerelease
                    and released_version.major == new_version.major
                    and released_version.minor == new_version.minor
                )
            ]

            if not pre_releases:
                msg = (
                    f"Release of major or minor version {new_version} "
                    f"requires at least one release candidate, e.g., "
                    f"{new_version.release[0]}.{new_version.release[1]}rc0"
                )
                raise AssertionError(msg)

            log(
                f"Pre-releases {pre_releases} exist; "
                f"release of major/minor version {new_version} can go ahead"
            )

    def _get_existing_releases(self, package: str) -> list[Version]:
        releases_uri = f"https://pypi.org/rss/project/{package}/releases.xml"
        log(f"Getting existing releases from {releases_uri}")
        try:
            with request.urlopen(releases_uri) as response:
                http_response = response.getcode()
                if http_response != HTTPStatus.OK:
                    msg = f"Error getting releases from PyPi ({http_response})"
                    raise RuntimeError(msg)
                releases_xml = response.read()
        except HTTPError as e:
            if e.code == HTTPStatus.NOT_FOUND:
                log("Package does not yet exist.")
                return []

        # the feed comes from pypi.org over https, a trusted source
        tree = ET.fromstring(releases_xml)  # noqa: S314
        releases_nodes = tree.findall(path=".//channel//item//title")

        released_versions: list[Version] = sorted(
            Version(r) for r in [r.text for r in releases_nodes]
        )

        log(f"Releases found on PyPi: {', '.join(map(str, released_versions))}")

        return released_versions

    @abstractmethod
    def adapt_version_requirement_syntax(self, version: str) -> str:
        """
        Convert a version requirement to the syntax expected by the build system.

        :param version: the version requirement, in ``pyproject.toml`` syntax
        :return: the version requirement in the syntax of the build system
        """

    def expose_package_dependencies(self) -> Mapping[str, str]:
        """
        Export package dependencies for builds as environment variables.

        :return: package/version mapping of dependencies that were exposed
            as environment variables
        """
        requirements_to_expose = self._get_requirements_to_expose()

        environment_version_variables: dict[str, str] = {
            # replace non-word characters with '_' to make valid environment variable
            # names
            (
                FACET_DEPENDENCY_VERSION_ENV_PREFIX
                + re.sub(r"\W", "_", package.upper())
            ): version
            for package, version in requirements_to_expose.items()
        }

        for package, version in environment_version_variables.items():
            export_environment_variable(name=package, value=version)

        # get packages to be built from source
        build_no_binaries: list[str] = (
            self.get_pyproject_toml()[TOML_BUILD]
            .get(TOML_NO_BINARY, {})
            .get(self.dependency_type, [])
        )

        if not isinstance(build_no_binaries, list):
            msg = (
                f"option {TOML_BUILD}.{TOML_NO_BINARY}.{self.dependency_type} "
                f"expected to be a list of package names but got: {build_no_binaries!r}"
            )
            raise TypeError(msg)

        # check all no-binaries packages are required packages
        build_no_binaries_unknown = (
            set(build_no_binaries) - requirements_to_expose.keys()
        )
        if build_no_binaries_unknown:
            msg = (
                f"unknown packages stated in no-binaries option: "
                f"{build_no_binaries_unknown!r}"
            )
            raise ValueError(msg)

        export_environment_variable(
            name=FACET_NO_BINARY_ENV, value=",".join(build_no_binaries)
        )

        return environment_version_variables

    def _get_run_dependencies(self) -> Mapping[str, str]:
        # get the python version and run dependencies from the flit metadata
        flit_metadata = self.get_pyproject_toml()[TOML_TOOL][TOML_FLIT][TOML_METADATA]

        python_version = flit_metadata[TOML_REQUIRES_PYTHON]
        run_dependencies: dict[str, str] = {
            name: validate_pip_version_spec(
                dependency_type=DEP_DEFAULT, package=name, spec=version.lstrip()
            )
            for name, version in (
                (*package_spec.strip().split(" ", maxsplit=1), "")[:2]
                for package_spec in flit_metadata[TOML_REQUIRES]
            )
        }

        if PKG_PYTHON in run_dependencies:
            msg = (
                f"do not include '{PKG_PYTHON}' in flit 'requires' property; "
                "use dedicated 'requires-python' property instead"
            )
            raise ValueError(msg)
        run_dependencies[PKG_PYTHON] = python_version

        return run_dependencies

    def _get_requirements_to_expose(self) -> Mapping[str, str]:
        # get the run dependencies
        run_dependencies = self._get_run_dependencies()

        # get full project specification from the TOML file
        # get the matrix test dependencies (min and max)
        build_matrix_definition: dict[str, dict[str, str]] = self.get_pyproject_toml()[
            TOML_BUILD
        ][TOML_MATRIX]

        def get_matrix_dependencies(matrix_type: str) -> dict[str, str]:
            dependencies: dict[str, str] = build_matrix_definition.get(matrix_type, {})
            if not dependencies:
                return {}
            return {
                name: self.adapt_version_requirement_syntax(
                    validate_pip_version_spec(
                        dependency_type=matrix_type, package=name, spec=version
                    )
                )
                for name, version in dependencies.items()
            }

        min_dependencies: dict[str, str] = get_matrix_dependencies(DEP_MIN)
        max_dependencies: dict[str, str] = get_matrix_dependencies(DEP_MAX)

        # check that the min and max dependencies supersede all default dependencies
        dependencies_not_covered_in_matrix: set[str] = (
            run_dependencies.keys() - min_dependencies.keys()
        ) | (run_dependencies.keys() - max_dependencies.keys())

        if dependencies_not_covered_in_matrix:
            raise ValueError(
                "one or more run dependencies are not covered "
                "by the min and max matrix dependencies: "
                + ", ".join(dependencies_not_covered_in_matrix)
            )

        # expose requirements as environment variables

        if self.dependency_type == DEP_DEFAULT:
            return run_dependencies
        if self.dependency_type == DEP_MIN:
            return min_dependencies
        if self.dependency_type == DEP_MAX:
            return max_dependencies
        msg = (
            f"unknown dependency type: {self.dependency_type!r}; "
            f"expected one of: {DEP_DEFAULT}, {DEP_MIN}, {DEP_MAX}"
        )
        raise ValueError(msg)

    @abstractmethod
    def clean(self) -> None:
        """
        Clean the dist folder for the given project and build system.
        """

    def print_build_info(self, stage: str) -> None:
        """
        Log a banner that announces the given stage of the build.

        :param stage: the stage of the build, e.g., ``STARTING`` or ``COMPLETED``
        """
        message = (
            f"{stage} {self.build_system.upper()} BUILD FOR {self.project}, "
            f"VERSION {self.package_version}"
        )
        separator = "=" * len(message)
        log(f"{separator}\n{message}\n{separator}")

    @abstractmethod
    def build(self, exposed_package_dependencies: Mapping[str, str]) -> None:
        """
        Build the project.

        :param exposed_package_dependencies: package/version mapping of the
            dependencies that have been exposed as environment variables
        """

    def run(self) -> None:
        """
        Run the build.

        Validates the release version, cleans the build folder, exposes the package
        dependencies as environment variables, and builds the project.
        """
        self.print_build_info(stage="STARTING")
        self.validate_release_version()
        self.clean()
        self.build(exposed_package_dependencies=self.expose_package_dependencies())
        self.print_build_info(stage="COMPLETED")


def validate_pip_version_spec(dependency_type: str, package: str, spec: str) -> str:
    """
    Validate a pip version specifier.

    :param dependency_type: the type of dependencies the specifier belongs to,
        used in the error message
    :param package: the name of the package the specifier belongs to,
        used in the error message
    :param spec: the version specifier to validate
    :return: the version specifier, if it is valid
    :raise ValueError: if the version specifier is invalid
    """
    if re.fullmatch(RE_VERSION, spec):
        return spec
    msg = f"invalid version spec in {dependency_type} dependency {package}{spec}"
    raise ValueError(msg)


class CondaBuilder(Builder):
    """
    Builder that creates a conda package of a project using rattler-build.
    """

    def __init__(self, project: str, dependency_type: str) -> None:
        """
        :param project: the name of the project to build
        :param dependency_type: the type of dependencies to build against; one of
            :data:`DEP_DEFAULT`, :data:`DEP_MIN` or :data:`DEP_MAX`
        """  # noqa: D205
        super().__init__(project, dependency_type)

        if " " in self.projects_root_path:
            warnings.warn(
                f"The build base path '{self.projects_root_path}' contains spaces – "
                f"this causes issues with conda-build. "
                f"Consider to set a different path using the "
                f"environment variable {FACET_PATH_ENV} ahead of running make.py.",
                stacklevel=2,
            )

    @property
    def build_system(self) -> str:
        """
        The name of the build system implemented by this builder: conda.
        """
        return B_CONDA

    @property
    def build_path_suffix(self) -> str:
        """
        The path of the conda build output folder, relative to the project root.
        """
        return CONDA_BUILD_PATH_SUFFIX

    def adapt_version_requirement_syntax(self, version: str) -> str:
        """
        Convert a version requirement to conda syntax (``=`` instead of ``==``).

        :param version: the version requirement, in ``pyproject.toml`` syntax
        :return: the version requirement in conda syntax
        """
        # CONDA expects = instead of ==
        return version.replace("==", "=")

    def clean(self) -> None:
        """
        Remove obsolete conda-build folders and broken packages from the build path.
        """
        build_path = self.make_build_path()
        # purge pre-existing build directories
        package_dist_name = self.get_package_dist_name()
        for obsolete_folder in glob(os.path.join(build_path, f"{package_dist_name}_*")):
            log(f"Clean: Removing obsolete conda-build folder at: {obsolete_folder}")
            shutil.rmtree(obsolete_folder, ignore_errors=True)

        # remove broken packages
        shutil.rmtree(os.path.join(build_path, "broken"), ignore_errors=True)

    # overrides Builder.build(); conda-build reads the dependencies from the exposed
    # environment variables instead of the mapping; typing_extensions.override is not
    # used here since this build script must not depend on installed packages
    def build(self, exposed_package_dependencies: Mapping[str, str]) -> None:  # noqa: ARG002
        """
        Build a facet project using conda-build.

        :param exposed_package_dependencies: package/version mapping of the
            dependencies that have been exposed as environment variables
        """
        build_path = self.make_build_path()
        export_environment_variable(name=CONDA_BUILD_PATH_ENV, value=build_path)

        recipe_path = os.path.abspath(
            os.path.join(os.environ[FACET_PATH_ENV], self.project, "condabuild")
        )

        os.makedirs(build_path, exist_ok=True)

        # We load packages from the following channels:
        channels = [
            "bcg_gamma",
            "bcgx",
            "conda-forge",
        ]
        # Construct the build command, including the channels and the output directory
        build_cmd = [
            "rattler-build",
            "build",
            *(arg for channel in channels for arg in ("-c", channel)),
            "--output-dir",
            build_path,
            "--recipe",
            recipe_path,
        ]

        # Run the build command
        log(
            f"Building: {self.project}\n"
            f"Build path: {build_path}\n"
            f"Build Command: {shlex.join(build_cmd)}"
        )
        # the command and its arguments are composed from our own build configuration,
        # not from external input; the executable is looked up on the PATH of the
        # active conda environment
        subprocess.run(args=build_cmd, check=True)  # noqa: S603


class ToxBuilder(Builder):
    """
    Builder that creates a source distribution of a project using tox.
    """

    # the suffix of the tox build file
    SUFFIX_TOX_INI = ".ini"
    # the name of the tox build file
    FILE_TOX_INI = f"tox{SUFFIX_TOX_INI}"
    # the name of the tox build file
    FILE_TOX_INI_TMP = f"tox_tmp{SUFFIX_TOX_INI}"
    # string to use for indented console output
    INDENT = "  "

    @property
    def build_system(self) -> str:
        """
        The name of the build system implemented by this builder: tox.
        """
        return B_TOX

    @property
    def build_path_suffix(self) -> str:
        """
        The path of the tox build output folder, relative to the project root.
        """
        return TOX_BUILD_PATH_SUFFIX

    def adapt_version_requirement_syntax(self, version: str) -> str:
        """
        Return the version requirement unchanged.

        Tox accepts the syntax used by ``pyproject.toml``.

        :param version: the version requirement, in ``pyproject.toml`` syntax
        :return: the version requirement, unchanged
        """
        return version

    def clean(self) -> None:
        """
        Do nothing.

        A new ``.tar.gz`` of the same version replaces the existing one, and the
        ``.tox`` folder is worth keeping.
        """
        # nothing to do – .tar.gz of same version will simply be replaced and
        # .tox is useful to keep

    def build(self, exposed_package_dependencies: Mapping[str, str]) -> None:
        """
        Build a facet project using tox.

        :param exposed_package_dependencies: package/version mapping of the dependencies
            that have been exposed as environment variables
        """
        tox_env = "py3" if self.dependency_type == DEP_DEFAULT else "py3-custom-deps"

        original_dir = os.getcwd()

        try:
            build_path = self.make_build_path()
            os.makedirs(build_path, exist_ok=True)
            os.chdir(build_path)

            # create a copy of tox.ini, removing all lines that reference
            # dependencies that have not been exposed as environment variables
            path_tox_ini = self._patch_tox_ini(exposed_package_dependencies.keys())

            # Set FACET_PYTHON_EXECUTABLE based on FACET_V_PYTHON
            facet_v_python = os.environ.get("FACET_V_PYTHON", "")
            match = re.search(r"(\d)\.(\d+)", facet_v_python)
            if match:
                python_exec = f"python{match.group(1)}.{match.group(2)}"
            else:
                python_exec = "python3"
            export_environment_variable("FACET_PYTHON_EXECUTABLE", python_exec)

            # run tox
            build_cmd = ["tox", "-c", path_tox_ini, "-e", tox_env, "-v"]
            log(f"Build Command: {shlex.join(build_cmd)}")
            # the command and its arguments are composed from our own build
            # configuration, not from external input; the executable is looked up on
            # the PATH of the active environment
            subprocess.run(args=build_cmd, check=True)  # noqa: S603
            log("Tox build completed – creating local PyPi index")

            # Create/update a local PyPI PEP 503 (the simple repository API) compliant
            # folder structure, so that it can be used with PIP's --extra-index-url
            # setting.

            pypi_index_path = self.make_local_pypi_index_path()
            project_dist_name = self.get_package_dist_name()
            project_repo_path = os.path.join(pypi_index_path, project_dist_name)
            project_index_html_path = os.path.join(project_repo_path, "index.html")
            os.makedirs(project_repo_path, exist_ok=True)

            package_glob = f"{project_dist_name}-*.tar.gz"

            # copy all relevant packages into the index subfolder
            for package in glob(package_glob):
                shutil.copy(package, project_repo_path)

            # remove index.html, if exists already
            if os.path.exists(project_index_html_path):
                os.remove(project_index_html_path)

            # create an index.html with entries for all existing packages
            package_file_links = [
                f"<a href='{os.path.basename(package)}'>{os.path.basename(package)}</a>"
                f"<br/>"
                for package in glob(os.path.join(project_repo_path, package_glob))
            ]
            # store index.html
            with open(project_index_html_path, "w") as f:
                f.writelines(package_file_links)

            log(f"Local PyPi Index created at: {pypi_index_path}")

        finally:
            os.chdir(original_dir)

    def _patch_tox_ini(self, exposed_version_variables: Collection[str]) -> str:
        """
        Remove all lines from tox.ini that reference unexported environment variables.

        :param exposed_version_variables: package names of the dependencies that have
            been exposed as environment variables
        :return: the path to the resulting temporary tox.ini file
        """
        tox_ini_dir = os.path.join(os.environ[FACET_PATH_ENV], self.project)

        # get the path to tox.ini
        tox_ini_path = os.path.abspath(
            os.path.join(tox_ini_dir, ToxBuilder.FILE_TOX_INI)
        )

        # create a temporary copy of tox.ini, with the prefix "tmp_" in the filename
        tox_ini_tmp_path = os.path.abspath(
            os.path.join(tox_ini_dir, ToxBuilder.FILE_TOX_INI_TMP)
        )

        # get the list of all environment variables starting with the facet prefix
        print(
            "Exported version variables: "
            + ", ".join(sorted(exposed_version_variables))
        )

        # read all lines from the original tox.ini file and write them to the temporary
        # file, unless they reference a facet dependency environment variable which
        # has not been exported

        removed_lines: list[str] = []
        with open(tox_ini_path) as f_in, open(tox_ini_tmp_path, "w") as f_out:
            for line in f_in:
                # get all environment variables referenced in the line
                # these use the tox.ini `{env:` syntax and start with the
                # FACET_DEPENDENCY_VERSION_ENV_PREFIX
                referenced_env_vars = re.findall(
                    pattern=PATTERN_ENV_VERSION_REFERENCE, string=line
                )
                # if there are no such environment variables, or all of them have been
                # exported, write the line to the temporary file
                if not referenced_env_vars or all(
                    env_var in exposed_version_variables
                    for env_var in referenced_env_vars
                ):
                    f_out.write(line)
                else:
                    removed_lines.append(line.strip())

        # if there were any lines removed, print a warning

        if removed_lines:
            log(
                f"WARNING: The following lines were removed from {tox_ini_path} "
                f"because they referenced environment variables that have not been "
                f"exported: \n{self.INDENT}" + f"\n{self.INDENT}".join(removed_lines)
            )

        # log the path to the temporary tox.ini file
        log(f"Temporary tox.ini file created at: {tox_ini_tmp_path}")

        # return the path to the temporary tox.ini file
        return tox_ini_tmp_path


def get_projects_root_path() -> str:
    """
    Get the path of the folder that contains the working directories of the projects.

    Defaults to the parent folder of this script, and exports the path as
    environment variable :data:`FACET_PATH_ENV` unless it is already set.

    :return: the path of the projects root folder
    """
    if os.environ.get(FACET_PATH_ENV):
        facet_path = os.environ[FACET_PATH_ENV]
    else:
        facet_path = os.path.abspath(os.path.join(SCRIPT_DIR, os.pardir))
        export_environment_variable(name=FACET_PATH_ENV, value=facet_path)

    return facet_path


def get_known_projects() -> set[str]:
    """
    Get the names of all known projects.

    :return: the names of the folders in the projects root folder
    """
    dir_entries: Iterator[os.DirEntry] = cast(
        "Iterator[os.DirEntry]", os.scandir(get_projects_root_path())
    )
    return {dir_entry.name for dir_entry in dir_entries if dir_entry.is_dir()}


def print_usage() -> None:
    """
    Print a help string to explain the usage of this script.
    """
    print(f"""\
Facet Build script
==================
Build a distribution package for given project.

Available arguments:
    project:    {" | ".join(get_known_projects())}

    build-system: {B_CONDA} | {B_TOX}

    dependencies:
        default: use dependencies and version ranges as defined in pyproject.toml
        min:     use a custom set of minimal dependencies from pyproject.toml
        max:     use a custom set of maximum dependencies from pyproject.toml


Example usage:
    ./make.py sklearndf conda default
    ./make.py sklearndf tox max

""")


def export_environment_variable(name: str, value: str) -> None:
    """
    Set an environment variable of this process, and log the assignment.

    :param name: the name of the environment variable
    :param value: the value to assign to the environment variable
    """
    log(f"Exporting {name}={value!r}")
    os.environ[name] = value


def log(message: object) -> None:
    """
    Write a message to `stderr`.

    :param message: the message to write
    """
    print(str(message), file=sys.stderr)


def run_make() -> None:
    """
    Run this build script with the given arguments.
    """
    # noinspection PyBroadException
    try:
        # the command line holds the script name, the project, and the build system
        if len(sys.argv) < 3:  # noqa: PLR2004
            print_usage()
            sys.exit(1)

        project = sys.argv[1]
        build_system = sys.argv[2]

        # the dependency type is an optional fourth element of the command line
        dependency_type = sys.argv[3] if len(sys.argv) > 3 else DEP_DEFAULT  # noqa: PLR2004

        # sanitize input
        for arg_name, arg_value, valid_values in (
            ("project", project, get_known_projects()),
            ("build system", build_system, KNOWN_BUILD_SYSTEMS),
            ("dependency type", dependency_type, KNOWN_DEPENDENCY_TYPES),
        ):
            if arg_value not in valid_values:
                log(
                    f"Wrong value for {arg_name} argument: "
                    f"got {arg_value} but expected one of {', '.join(valid_values)}"
                )
                sys.exit(1)

        Builder.for_build_system(
            build_system=build_system, project=project, dependency_type=dependency_type
        ).run()
    # catch everything, including KeyboardInterrupt, so that any failure is
    # reported on stderr and results in a non-zero exit code
    except BaseException:  # NOSONAR  # noqa: BLE001
        print_exc(file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    run_make()
