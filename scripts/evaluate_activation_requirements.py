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

"""
Evaluate Control Plane activation requirements (MVP: required repo secrets).

Used when a dashboard checkbox is newly checked. Missing requirements fail
closed: the checkbox is unchecked and a comment explains why.

Secret presence is detected from the process environment: the audit workflow
maps each candidate secret into an env var of the same name (empty when the
repository does not define it). ``GITHUB_TOKEN`` cannot list Actions secrets.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from common import (
    LEGACY_DEFAULT_ORG_KEY,
    compound_subfeature_key,
    compound_workflow_key,
)

logger = logging.getLogger(__name__)

_OBLT_AW_CHECKBOX_LINE = re.compile(
    r"^(\s*-\s*\[)(x| )(\] <!-- oblt-aw:([a-z0-9-]+)"
    r"(?::([a-z0-9-]+))?(?::([a-z0-9-]+))?\s*-->.*)$"
)


@dataclass(frozen=True)
class ActivationRequirementResult:
    """Outcome of checking one workflow's activation requirements."""

    compound_id: str
    required_secrets: tuple[str, ...]
    missing_secrets: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.missing_secrets


def missing_required_secrets(
    required: tuple[str, ...] | list[str],
    present: set[str] | frozenset[str],
) -> tuple[str, ...]:
    """Return required secret names that are absent from ``present`` (stable order)."""
    return tuple(name for name in required if name not in present)


def present_secrets_from_environ(
    required: tuple[str, ...] | list[str],
    environ: Mapping[str, str] | None = None,
) -> set[str]:
    """
    Return required secret names whose env vars are non-empty.

    The audit job must export each candidate secret as an env var with the same
    name (for example ``BUILDKITE_LOGS_API_TOKEN``). Unset or blank means absent.
    """
    env = os.environ if environ is None else environ
    present: set[str] = set()
    for name in required:
        value = env.get(name)
        if value is not None and value.strip() != "":
            present.add(name)
    return present


def evaluate_required_secrets(
    *,
    compound_id: str,
    required_secrets: tuple[str, ...],
    present_secrets: set[str] | frozenset[str],
) -> ActivationRequirementResult:
    """Evaluate repo-secret presence for one compound id."""
    missing = missing_required_secrets(required_secrets, present_secrets)
    return ActivationRequirementResult(
        compound_id=compound_id,
        required_secrets=tuple(required_secrets),
        missing_secrets=missing,
    )


def _compound_id_from_checkbox_groups(
    org: str, segment2: str | None, segment3: str | None
) -> str:
    if segment2 is None:
        return compound_workflow_key(LEGACY_DEFAULT_ORG_KEY, org)
    if segment3 is not None:
        return compound_subfeature_key(org, segment2, segment3)
    return compound_workflow_key(org, segment2)


def uncheck_compound_id_in_body(body: str, compound_id: str) -> str:
    """
    Uncheck the task-list line for ``compound_id`` when it is checked.

    Returns the body unchanged when the marker is missing or already unchecked.
    """
    lines_out: list[str] = []
    changed = False
    for line in body.splitlines(keepends=True):
        has_nl = line.endswith("\n")
        core = line[:-1] if has_nl else line
        match = _OBLT_AW_CHECKBOX_LINE.match(core)
        if match and match.group(2) == "x":
            key = _compound_id_from_checkbox_groups(
                match.group(4), match.group(5), match.group(6)
            )
            if key == compound_id:
                core = f"{match.group(1)} {match.group(3)}"
                changed = True
        lines_out.append(core + ("\n" if has_nl else ""))
    if not changed:
        logger.info("No checked checkbox found for %s; body unchanged", compound_id)
    return "".join(lines_out)


def format_requirements_failure_comment(
    *,
    when: str,
    who: str,
    compound_id: str,
    missing_secrets: tuple[str, ...] | list[str],
    entry_id: str,
) -> str:
    """
    Build a complete audit comment for auto-deactivation due to unmet requirements.
    """
    missing_fmt = ", ".join(f"`{name}`" for name in missing_secrets)
    reason = (
        f"Activation blocked: repository secret(s) missing: {missing_fmt}. "
        "Provision the secret(s) at repository level, then check the box again."
    )
    marker = (
        f"<!-- aw:dashboard-audit:status=complete entry-id={entry_id} "
        f"compound-id={compound_id} source=requirements -->"
    )
    return "\n".join(
        [
            marker,
            "## Control Plane Dashboard audit",
            "",
            "| Field | Value |",
            "|-------|-------|",
            f"| **When** | {when} |",
            f"| **What** | `{compound_id}` — disabled (requirements) |",
            f"| **Who** | @{who.lstrip('@')} |",
            f"| **Reason** | {reason} |",
            "",
            (
                "The workflow checkbox was unchecked automatically because activation "
                "requirements were not met."
            ),
            "",
        ]
    )
