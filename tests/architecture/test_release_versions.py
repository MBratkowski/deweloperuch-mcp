"""One version everywhere a release names it: the package, the extension's manifest, the
MCP Registry's ``server.json`` and the README's example that installs from GitHub.

Offline: only files of the repository are read.
"""

import json
import re
import tomllib
from typing import Any

import pytest

from support.paths import PACKAGING, REPO

VERSION = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
README_PIN = re.compile(r"@v(\d+\.\d+\.\d+)")


def manifest(path: str) -> Any:
    return json.loads((PACKAGING / path).read_text(encoding="utf-8"))


def test_the_readme_installs_the_current_release_from_github() -> None:
    pins = README_PIN.findall((REPO / "README.md").read_text(encoding="utf-8"))

    assert pins, "no `@v<version>` example found in README.md"
    assert set(pins) == {VERSION}


def test_the_extension_has_the_version_of_the_package() -> None:
    assert manifest("mcpb/manifest.json")["version"] == VERSION


@pytest.mark.parametrize("field", ["version", "package version", "extension address"])
def test_the_registry_entry_has_the_version_of_the_package(field: str) -> None:
    server = manifest("registry/server.json")
    pypi, extension = server["packages"]
    expected, found = {
        "version": (VERSION, server["version"]),
        "package version": (VERSION, pypi["version"]),
        "extension address": (
            f"/releases/download/v{VERSION}/deweloperuch-mcp-{VERSION}.mcpb",
            extension["identifier"].removeprefix(server["repository"]["url"]),
        ),
    }[field]

    assert found == expected
