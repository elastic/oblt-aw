"""Drift checks for gh-aw runtime-bootstrap vs runtime-install imports."""

from __future__ import annotations

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"

# Read-only / analysis routes: bootstrap only (no language installs).
BOOTSTRAP_ONLY_SOURCES = (
    "gh-aw-autoapprove.md",
    "gh-aw-dependency-review.md",
    "gh-aw-docs-patrol.md",
    "gh-aw-estc-pr-buildkite-detective.md",
    "gh-aw-onboard-repository-docs.md",
    "gh-aw-onboard-repository-obs.md",
    "gh-aw-onboard-repository-security.md",
    "gh-aw-pr-actions-detective.md",
    "gh-aw-pr-risk-classifier.md",
)

# Routes that still need a local toolchain.
INSTALL_SOURCES = (
    "gh-aw-agent-suggestions.md",
    "gh-aw-create-pr-from-issue.md",
    "gh-aw-issue-fixer-unrestricted.md",
    "gh-aw-issue-fixer.md",
    "gh-aw-issue-triage.md",
    "gh-aw-log-searching-agent.md",
    "gh-aw-mention-in-issue.md",
    "gh-aw-repo-scheduled.md",
)

# Markers that come from runtime-install.md (not threat-detection Setup Node.js).
_INSTALL_MARKERS = (
    "ruby/setup-ruby@",
    "name: Setup Go",
    "name: Setup Ruby",
    "name: Setup uv",
    "name: Expose uv in workspace",
    "astral-sh/setup-uv@",
)

_BOOTSTRAP_MARKERS = (
    "name: Configure Copilot CLI settings",
    "name: Fetch repository conventions",
)

_IMPORT_BOOTSTRAP = "gh-aw-fragments/runtime-bootstrap.md"
_IMPORT_INSTALL = "gh-aw-fragments/runtime-install.md"
_IMPORT_RETIRED = "gh-aw-fragments/runtime-setup.md"


def _imports_block(source: pathlib.Path) -> str:
    text = source.read_text(encoding="utf-8")
    match = re.search(r"(?ms)^imports:\n(.*?)(?=^[a-zA-Z0-9_-]+:|\Z)", text)
    assert match is not None, f"{source.name}: missing imports block"
    return match.group(1)


@pytest.mark.parametrize("basename", BOOTSTRAP_ONLY_SOURCES)
def test_bootstrap_only_source_imports(basename: str) -> None:
    source = WORKFLOWS / basename
    block = _imports_block(source)
    assert _IMPORT_BOOTSTRAP in block, f"{basename}: missing {_IMPORT_BOOTSTRAP}"
    assert _IMPORT_INSTALL not in block, f"{basename}: must not import install"
    assert _IMPORT_RETIRED not in block, f"{basename}: retired runtime-setup import"


@pytest.mark.parametrize("basename", INSTALL_SOURCES)
def test_install_source_imports(basename: str) -> None:
    source = WORKFLOWS / basename
    block = _imports_block(source)
    assert _IMPORT_BOOTSTRAP in block, f"{basename}: missing {_IMPORT_BOOTSTRAP}"
    assert _IMPORT_INSTALL in block, f"{basename}: missing {_IMPORT_INSTALL}"
    assert _IMPORT_RETIRED not in block, f"{basename}: retired runtime-setup import"


@pytest.mark.parametrize("basename", BOOTSTRAP_ONLY_SOURCES)
def test_bootstrap_only_lock_has_no_runtime_install_steps(basename: str) -> None:
    lock = WORKFLOWS / basename.replace(".md", ".lock.yml")
    text = lock.read_text(encoding="utf-8")
    for marker in _INSTALL_MARKERS:
        assert marker not in text, f"{lock.name}: unexpected install marker {marker!r}"
    for marker in _BOOTSTRAP_MARKERS:
        assert marker in text, f"{lock.name}: missing bootstrap marker {marker!r}"


@pytest.mark.parametrize("basename", INSTALL_SOURCES)
def test_install_lock_keeps_runtime_install_steps(basename: str) -> None:
    lock = WORKFLOWS / basename.replace(".md", ".lock.yml")
    text = lock.read_text(encoding="utf-8")
    assert "ruby/setup-ruby@" in text, (
        f"{lock.name}: expected ruby/setup-ruby from install"
    )
    assert "name: Setup Go" in text, f"{lock.name}: expected Setup Go from install"
    for marker in _BOOTSTRAP_MARKERS:
        assert marker in text, f"{lock.name}: missing bootstrap marker {marker!r}"


def test_no_source_imports_retired_runtime_setup() -> None:
    offenders: list[str] = []
    for path in sorted(WORKFLOWS.glob("gh-aw-*.md")):
        if _IMPORT_RETIRED in path.read_text(encoding="utf-8"):
            offenders.append(path.name)
    assert offenders == [], f"retired runtime-setup still imported by: {offenders}"
