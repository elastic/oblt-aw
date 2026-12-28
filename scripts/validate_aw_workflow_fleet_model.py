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

- ``obs-defaults`` declares ``constants.model`` but top-level ``model:`` is not
  bare ``*fleet-model`` (onboarding / compiler-upgrade inherit that value)
- importing ``gh-aw-*.md`` agents hardcode a different ``inputs.model.default``
  literal instead of bare ``*fleet-model``
- ``*-aw-*.yml`` route wrappers use a ``|| '…'`` model fallback that disagrees
  with the fleet default (Actions cannot read the fragment at runtime)
"""

from __future__ import annotations

import pathlib
import re
import sys

WORKFLOWS_DIR = pathlib.Path(".github/workflows")
OBS_DEFAULTS = WORKFLOWS_DIR / "gh-aw-fragments" / "obs-defaults.md"
FLEET_MODEL_ALIAS = "*fleet-model"

# constants.model: &fleet-model <id>  OR  model: <id> / model: *fleet-model
_CONSTANTS_MODEL = re.compile(
    r"(?m)^constants:\n(?:[ \t]+.+\n)*?[ \t]+model:\s*&fleet-model\s+(\S+)\s*$"
)
_TOP_LEVEL_MODEL = re.compile(r"(?m)^model:\s*([^\s#]+)(?:\s+#.*)?\s*$")
_TOP_LEVEL_MODEL_LITERAL = re.compile(r"(?m)^model:\s+(?!&)(?!\*)(\S+)\s*$")

_WRAPPER_FALLBACK = re.compile(
    r"""\|\|\s*['"]([^'"]+)['"]""",
)
# Capture quoted or bare default tokens; allow trailing YAML comments.
_DEFAULT_LINE = re.compile(
    r"""^([ \t]+)default:\s*("""
    r""""(?:\\.|[^"])*"|'(?:\\.|[^'])*'|[^\s#]+)"""
    r"""(?:\s+#.*)?\s*$"""
)
_MODEL_KEY_LINE = re.compile(r"^([ \t]*)model:\s*(.*)$")
_MODEL_MAPPING_KEY = re.compile(r"^([ \t]+)model:\s*$")


def _frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    if end < 0:
        return ""
    return text[3:end]


def read_fleet_model(obs_defaults: pathlib.Path) -> str:
    """Return the fleet model id from obs-defaults frontmatter.

    When ``constants.model: &fleet-model <id>`` is present, top-level ``model:``
    must be the bare alias ``*fleet-model`` so inherited fragment consumers
    cannot diverge from the constant.
    """
    text = obs_defaults.read_text(encoding="utf-8")
    fm = _frontmatter(text)
    if not fm:
        raise ValueError(f"{obs_defaults}: missing YAML frontmatter")

    match = _CONSTANTS_MODEL.search(fm)
    if match:
        top = _TOP_LEVEL_MODEL.search(fm)
        if top is None:
            raise ValueError(
                f"{obs_defaults}: constants.model is set but top-level model: "
                f"is missing; use bare {FLEET_MODEL_ALIAS}"
            )
        raw_top = top.group(1)
        if raw_top != FLEET_MODEL_ALIAS:
            raise ValueError(
                f"{obs_defaults}: constants.model is set but top-level model: "
                f"is {raw_top!r}; use bare {FLEET_MODEL_ALIAS} so onboarding "
                "and compiler-upgrade stay aligned with the fleet constant"
            )
        return match.group(1)

    match = _TOP_LEVEL_MODEL_LITERAL.search(fm)
    if match:
        return match.group(1)

    raise ValueError(
        f"{obs_defaults}: expected constants.model: &fleet-model <id> "
        "or a literal top-level model:"
    )


def _unquote(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "'\"":
        return token[1:-1]
    return token


def _input_model_defaults(frontmatter: str) -> list[tuple[int, str]]:
    """Return (line_no_in_fm, raw_default_token) for workflow_call inputs.model."""
    if "workflow_call:" not in frontmatter:
        return []
    lines = frontmatter.splitlines()
    results: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        key = _MODEL_MAPPING_KEY.match(lines[i])
        if key is None:
            i += 1
            continue
        indent = len(key.group(1))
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
                default_token = default_match.group(2)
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
    """Return errors for agent sources that diverge from bare *fleet-model."""
    errors: list[str] = []
    fm = _frontmatter(text)
    if not fm:
        return errors

    for line_no, raw_default in _input_model_defaults(fm):
        file_line = line_no + 1
        if raw_default == FLEET_MODEL_ALIAS:
            continue
        # Quoted alias is a YAML string literal, not the compile-time anchor.
        if raw_default in (f"'{FLEET_MODEL_ALIAS}'", f'"{FLEET_MODEL_ALIAS}"'):
            errors.append(
                f"{path}:{file_line}: inputs.model.default {raw_default!r} is a "
                f"quoted string; use bare {FLEET_MODEL_ALIAS} so obs-defaults "
                "stays the single source"
            )
            continue
        unquoted = _unquote(raw_default)
        if unquoted == fleet_model:
            errors.append(
                f"{path}:{file_line}: inputs.model.default is literal "
                f"{raw_default!r}; use {FLEET_MODEL_ALIAS} so obs-defaults stays "
                "the single source"
            )
            continue
        errors.append(
            f"{path}:{file_line}: inputs.model.default {raw_default!r} disagrees "
            f"with fleet model {fleet_model!r} (use {FLEET_MODEL_ALIAS})"
        )
    return errors


def _model_value_blocks(text: str) -> list[tuple[int, str]]:
    """Return (start_line, joined_text) for each ``model:`` value (incl. folded)."""
    lines = text.splitlines()
    blocks: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        match = _MODEL_KEY_LINE.match(lines[i])
        if match is None:
            i += 1
            continue
        indent = len(match.group(1))
        inline = match.group(2).strip()
        start = i + 1
        parts: list[str] = []
        if inline:
            parts.append(inline)
        j = i + 1
        while j < len(lines):
            nxt = lines[j]
            if not nxt.strip():
                j += 1
                continue
            nxt_indent = len(nxt) - len(nxt.lstrip(" \t"))
            if nxt_indent <= indent:
                break
            parts.append(nxt.strip())
            j += 1
        if parts:
            blocks.append((start, " ".join(parts)))
        i = max(i + 1, j)
    return blocks


def validate_route_wrapper(
    path: pathlib.Path, fleet_model: str, text: str
) -> list[str]:
    """Return errors when || 'model' fallbacks disagree with the fleet default."""
    errors: list[str] = []
    for line_no, joined in _model_value_blocks(text):
        if "||" not in joined or ".model" not in joined:
            continue
        for fallback in _WRAPPER_FALLBACK.findall(joined):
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
