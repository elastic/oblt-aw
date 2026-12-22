#!/usr/bin/env python3
# Copyright 2026-2027 Elasticsearch B.V.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

"""Validate fleet default model stays single-source across fragments and callers.

Reads ``constants.model`` / ``model`` from ``gh-aw-fragments/obs-defaults.md`` and
fails when:

- importing ``gh-aw-*.md`` agents hardcode a different ``inputs.model.default``
  literal instead of ``*fleet-model``
- ``*-aw-*.yml`` route wrappers use a ``|| '…'`` model fallback that disagrees
  with the fleet default (Actions cannot read the fragment at runtime)
"""

from __future__ import annotations

import pathlib
import re
import sys

WORKFLOWS_DIR = pathlib.Path(".github/workflows")
OBS_DEFAULTS = WORKFLOWS_DIR / "gh-aw-fragments" / "obs-defaults.md"

# constants.model: &fleet-model <id>  OR  model: <id> / model: *fleet-model
_CONSTANTS_MODEL = re.compile(
    r"(?m)^constants:\n(?:[ \t]+.+\n)*?[ \t]+model:\s*&fleet-model\s+(\S+)\s*$"
)
_TOP_LEVEL_MODEL_LITERAL = re.compile(r"(?m)^model:\s+(?!&)(?!\*)(\S+)\s*$")

_WRAPPER_FALLBACK = re.compile(
    r"""\|\|\s*['"]([^'"]+)['"]""",
)
_DEFAULT_LINE = re.compile(r"^([ \t]+)default:\s*(\S+)\s*$")
_MODEL_KEY_LINE = re.compile(r"^([ \t]+)model:\s*$")


def _frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    if end < 0:
        return ""
    return text[3:end]


def read_fleet_model(obs_defaults: pathlib.Path) -> str:
    """Return the fleet model id from obs-defaults frontmatter."""
    text = obs_defaults.read_text(encoding="utf-8")
    fm = _frontmatter(text)
    if not fm:
        raise ValueError(f"{obs_defaults}: missing YAML frontmatter")

    match = _CONSTANTS_MODEL.search(fm)
    if match:
        return match.group(1)

    match = _TOP_LEVEL_MODEL_LITERAL.search(fm)
    if match:
        return match.group(1)

    raise ValueError(
        f"{obs_defaults}: expected constants.model: &fleet-model <id> "
        "or a literal top-level model:"
    )


def _input_model_defaults(frontmatter: str) -> list[tuple[int, str]]:
    """Return (line_no_in_fm, default_token) for workflow_call inputs.model."""
    if "workflow_call:" not in frontmatter:
        return []
    lines = frontmatter.splitlines()
    results: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        key = _MODEL_KEY_LINE.match(lines[i])
        if key is None:
            i += 1
            continue
        indent = len(key.group(1))
        # Scan children of this mapping for default: / type:
        j = i + 1
        default_token: str | None = None
        default_line = 0
        saw_type = False
        while j < len(lines):
            child = lines[j]
            if not child.strip():
                j += 1
                continue
            leading = len(child) - len(child.lstrip(" \t"))
            if leading <= indent:
                break
            default_match = _DEFAULT_LINE.match(child)
            if default_match is not None:
                default_token = default_match.group(2).strip().strip("\"'")
                default_line = j + 1
            if re.match(r"^[ \t]+type:\s*", child):
                saw_type = True
            j += 1
        # inputs.model entries declare type:; engine.model does not.
        if saw_type and default_token is not None:
            results.append((default_line, default_token))
        i = max(i + 1, j)
    return results


def validate_agent_source(path: pathlib.Path, fleet_model: str, text: str) -> list[str]:
    """Return errors for agent sources that diverge from *fleet-model."""
    errors: list[str] = []
    fm = _frontmatter(text)
    if not fm:
        return errors

    for line_no, default in _input_model_defaults(fm):
        # Frontmatter starts after opening --- (file line 1); values at fm line N
        # are file line N + 1.
        file_line = line_no + 1
        if default == "*fleet-model":
            continue
        if default == fleet_model:
            errors.append(
                f"{path}:{file_line}: inputs.model.default is literal "
                f"{default!r}; use *fleet-model so obs-defaults stays "
                "the single source"
            )
            continue
        errors.append(
            f"{path}:{file_line}: inputs.model.default {default!r} disagrees "
            f"with fleet model {fleet_model!r} (use *fleet-model)"
        )
    return errors


def validate_route_wrapper(
    path: pathlib.Path, fleet_model: str, text: str
) -> list[str]:
    """Return errors when || 'model' fallbacks disagree with the fleet default."""
    errors: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if "||" not in line or ".model" not in line:
            continue
        for fallback in _WRAPPER_FALLBACK.findall(line):
            if fallback != fleet_model:
                errors.append(
                    f"{path}:{line_no}: model fallback {fallback!r} disagrees "
                    f"with fleet model {fleet_model!r} from obs-defaults"
                )
    return errors


def list_agent_sources(workflows_dir: pathlib.Path) -> list[pathlib.Path]:
    return sorted(workflows_dir.glob("gh-aw-*.md"))


def list_route_wrappers(workflows_dir: pathlib.Path) -> list[pathlib.Path]:
    # Org route reusables: obs-aw-*.yml, docs-aw-*.yml, security-aw-*.yml, …
    return sorted(
        p
        for p in workflows_dir.glob("*-aw-*.yml")
        if not p.name.endswith(".lock.yml") and not p.name.startswith("gh-aw-")
    )


def validate_repo(
    workflows_dir: pathlib.Path | None = None,
    obs_defaults: pathlib.Path | None = None,
) -> tuple[str, list[str]]:
    root = workflows_dir if workflows_dir is not None else WORKFLOWS_DIR
    defaults = obs_defaults if obs_defaults is not None else OBS_DEFAULTS
    fleet_model = read_fleet_model(defaults)
    errors: list[str] = []
    for path in list_agent_sources(root):
        errors.extend(
            validate_agent_source(path, fleet_model, path.read_text(encoding="utf-8"))
        )
    for path in list_route_wrappers(root):
        errors.extend(
            validate_route_wrapper(path, fleet_model, path.read_text(encoding="utf-8"))
        )
    return fleet_model, errors


def main(argv: list[str] | None = None) -> int:
    _ = argv
    try:
        fleet_model, errors = validate_repo()
    except (OSError, ValueError) as exc:
        print(f"Fleet model validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Fleet model validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    agents = len(list_agent_sources(WORKFLOWS_DIR))
    routes = len(list_route_wrappers(WORKFLOWS_DIR))
    print(
        f"Validated fleet model {fleet_model!r} across {agents} agent source(s) "
        f"and {routes} route wrapper(s)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
