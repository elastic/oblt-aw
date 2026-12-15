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
Shared utilities for workflow scripts.

Provides write_outputs and parse_repositories used by build_repos_matrix
and build_target_operations.

Multi-org control plane: org keys are directory names under ``config/<org-key>/``;
dashboard markers use ``<!-- oblt-aw:<org-key>:<workflow-id> -->``; ingress and
``enabled-workflows`` use compound ids ``org-key:workflow-id``.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

# Default org for legacy two-part markers ``<!-- oblt-aw:<workflow-id> -->``.
LEGACY_DEFAULT_ORG_KEY = "obs"

# Subdirectories of ``config/`` that are never org roots (JSON Schema, shared
# service catalog, etc.).
RESERVED_CONFIG_DIR_NAMES: frozenset[str] = frozenset({"common", "schema"})

CONTROL_PLANE_REPOSITORY = "elastic/oblt-aw"
PIN_CLASS_DEVELOPMENT = "development"
PIN_CLASS_PRODUCTION = "production"
ALLOWED_PIN_CLASSES: frozenset[str] = frozenset(
    {PIN_CLASS_DEVELOPMENT, PIN_CLASS_PRODUCTION}
)


def write_outputs(values: dict[str, str]) -> None:
    """Write key=value pairs to GITHUB_OUTPUT."""
    github_output = os.getenv("GITHUB_OUTPUT")
    if not github_output:
        raise SystemExit("GITHUB_OUTPUT is not set")

    with open(github_output, "a", encoding="utf-8") as output_file:
        output_file.writelines(f"{key}={value}\n" for key, value in values.items())


def append_multiline_github_output(name: str, value: str) -> None:
    """Write a multiline value to GITHUB_OUTPUT using a random delimiter."""
    github_output = os.getenv("GITHUB_OUTPUT")
    if not github_output:
        raise SystemExit("GITHUB_OUTPUT is not set")
    delimiter = secrets.token_urlsafe(24)
    with open(github_output, "a", encoding="utf-8") as output_file:
        output_file.write(f"{name}<<{delimiter}\n")
        output_file.write(value)
        if not value.endswith("\n"):
            output_file.write("\n")
        output_file.write(f"{delimiter}\n")


# Client path installed from the obs remote template; gated by per-repo allowlist.
PR_ACTIONS_DETECTIVE_TRIGGER_DST = ".github/workflows/trigger-obs-aw-workflow-run.yml"

# Replaced at distribute time with a JSON string array of workflow ``name:`` values.
PR_ACTIONS_DETECTIVE_WORKFLOWS_PLACEHOLDER = (
    '["__OBLT_AW_PR_ACTIONS_DETECTIVE_WORKFLOWS__"]'
)


@dataclass(frozen=True)
class ActiveRepositoryEntry:
    """One repository row from active-repositories.json."""

    repository: str
    workflow_token_policy: str
    ai_assets_token_policy: str
    pin_class: str
    pr_actions_detective_workflows: tuple[str, ...]


# Vault role id from catalog TokenPolicy ``spec.implementation.metadata.name``
# (sha256 of workflow ref base, first 12 hex chars). Not the Backstage Resource
# ``metadata.name`` slug (``token-policy-<repo>-oblt-aw``).
TOKEN_POLICY_ROLE_NAME = re.compile(r"^token-policy-[0-9a-f]{12}$")


def _optional_policy_string(item: dict[str, object], key: str, repo: str) -> str:
    value = item.get(key, "")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise SystemExit(
            f"Invalid {key} for {repo!r}: expected string, got {type(value).__name__}"
        )
    stripped = value.strip()
    if stripped and TOKEN_POLICY_ROLE_NAME.fullmatch(stripped) is None:
        raise SystemExit(
            f"Invalid {key} for {repo!r}: {stripped!r}. "
            "Expected empty string or token-policy-<12 lowercase hex chars> "
            "(Vault role from catalog spec.implementation.metadata.name), "
            "not the Backstage Resource metadata.name "
            "(for example token-policy-<repo>-oblt-aw)."
        )
    return stripped


def _optional_string_list(
    item: dict[str, object], key: str, repo: str
) -> tuple[str, ...]:
    """Parse an optional list of non-empty strings (default empty).

    Values are trimmed, de-duplicated, and sorted so equal allowlists compare
    equal regardless of input order or duplicate entries.
    """
    if key not in item or item[key] is None:
        return ()
    value = item[key]
    if not isinstance(value, list):
        raise SystemExit(
            f"Invalid {key} for {repo!r}: expected list of strings, "
            f"got {type(value).__name__}"
        )
    names: list[str] = []
    for index, element in enumerate(value):
        if not isinstance(element, str) or not element.strip():
            raise SystemExit(
                f"Invalid {key} for {repo!r}: entry {index} must be a non-empty string"
            )
        names.append(element.strip())
    return tuple(sorted(set(names)))


def _parse_pin_class(item: dict[str, object], repo: str) -> str:
    raw = item.get("pin-class")
    if not isinstance(raw, str) or not raw.strip():
        raise SystemExit(
            f"Invalid pin-class for {repo!r}: object entries require "
            f"'pin-class' of {' or '.join(sorted(ALLOWED_PIN_CLASSES))}"
        )
    pin_class = raw.strip()
    if pin_class not in ALLOWED_PIN_CLASSES:
        raise SystemExit(
            f"Invalid pin-class for {repo!r}: {pin_class!r}. "
            f"Expected {' or '.join(sorted(ALLOWED_PIN_CLASSES))}"
        )
    _reject_non_development_control_plane(repo, pin_class)
    return pin_class


def _reject_non_development_control_plane(repo: str, pin_class: str) -> None:
    if repo == CONTROL_PLANE_REPOSITORY and pin_class != PIN_CLASS_DEVELOPMENT:
        raise SystemExit(
            f"{CONTROL_PLANE_REPOSITORY} must use pin-class "
            f"{PIN_CLASS_DEVELOPMENT!r}, got {pin_class!r}"
        )


def _repository_name_from_entry(item: object) -> str:
    """Return ``owner/repo`` from a string or object entry (no pin-class check)."""
    if isinstance(item, str):
        repo = item.strip()
        if "/" not in repo:
            raise SystemExit(
                f"Invalid repository entry: {item!r}. Expected 'owner/repo'"
            )
        return repo
    if isinstance(item, dict):
        raw_repo = item.get("repository")
        if not isinstance(raw_repo, str) or "/" not in raw_repo.strip():
            raise SystemExit(
                f"Invalid repository entry: {item!r}. "
                "Object entries require string 'repository' in 'owner/repo' form"
            )
        return raw_repo.strip()
    raise SystemExit(
        f"Invalid repository entry: {item!r}. "
        "Expected 'owner/repo' string or object with 'repository'"
    )


def _load_repositories_list(content: str) -> list[object]:
    data = json.loads(content) if content else {"repositories": []}
    if isinstance(data, dict):
        repositories = data.get("repositories", [])
    elif isinstance(data, list):
        repositories = data
    else:
        raise SystemExit(
            "active-repositories.json must be a list or object with 'repositories'"
        )
    if not isinstance(repositories, list):
        raise SystemExit("`repositories` must be a list")
    return repositories


def _parse_repository_entry(item: object) -> ActiveRepositoryEntry:
    repo = _repository_name_from_entry(item)
    if isinstance(item, str):
        if repo == CONTROL_PLANE_REPOSITORY:
            raise SystemExit(
                f"{CONTROL_PLANE_REPOSITORY} requires an object entry with "
                f"pin-class {PIN_CLASS_DEVELOPMENT!r}"
            )
        return ActiveRepositoryEntry(
            repository=repo,
            workflow_token_policy="",
            ai_assets_token_policy="",
            pin_class=PIN_CLASS_PRODUCTION,
            pr_actions_detective_workflows=(),
        )
    if not isinstance(item, dict):
        raise SystemExit(
            f"Invalid repository entry: {item!r}. "
            "Expected 'owner/repo' string or object with 'repository'"
        )
    return ActiveRepositoryEntry(
        repository=repo,
        workflow_token_policy=_optional_policy_string(
            item, "workflow-token-policy", repo
        ),
        ai_assets_token_policy=_optional_policy_string(
            item, "ai-assets-token-policy", repo
        ),
        pin_class=_parse_pin_class(item, repo),
        pr_actions_detective_workflows=_optional_string_list(
            item, "pr-actions-detective-workflows", repo
        ),
    )


def parse_active_repository_entries(content: str) -> list[ActiveRepositoryEntry]:
    """
    Parse active-repositories.json into repository rows.

    Supports:

    - Object: ``{"repositories": [{"repository": "owner/repo", "pin-class": "production", "workflow-token-policy": "", "ai-assets-token-policy": "", "pr-actions-detective-workflows": []}, ...]}``
    - List: same object entry shapes at the top level (legacy migration)
    - String entries in ``repositories`` (legacy migration only; prefer objects in config files)
    """
    repositories = _load_repositories_list(content)
    entries = [_parse_repository_entry(item) for item in repositories]
    by_repo: dict[str, ActiveRepositoryEntry] = {}
    for entry in entries:
        previous = by_repo.get(entry.repository)
        if previous is not None:
            if previous.workflow_token_policy != entry.workflow_token_policy:
                raise SystemExit(
                    f"Duplicate repository {entry.repository!r} with conflicting "
                    f"workflow-token-policy values: {previous.workflow_token_policy!r} vs "
                    f"{entry.workflow_token_policy!r}"
                )
            if previous.ai_assets_token_policy != entry.ai_assets_token_policy:
                raise SystemExit(
                    f"Duplicate repository {entry.repository!r} with conflicting "
                    f"ai-assets-token-policy values: {previous.ai_assets_token_policy!r} vs "
                    f"{entry.ai_assets_token_policy!r}"
                )
            if previous.pin_class != entry.pin_class:
                raise SystemExit(
                    f"Duplicate repository {entry.repository!r} with conflicting "
                    f"pin-class values: {previous.pin_class!r} vs {entry.pin_class!r}"
                )
            if (
                previous.pr_actions_detective_workflows
                != entry.pr_actions_detective_workflows
            ):
                raise SystemExit(
                    f"Duplicate repository {entry.repository!r} with conflicting "
                    f"pr-actions-detective-workflows values: "
                    f"{list(previous.pr_actions_detective_workflows)!r} vs "
                    f"{list(entry.pr_actions_detective_workflows)!r}"
                )
            continue
        by_repo[entry.repository] = entry
    return sorted(by_repo.values(), key=lambda e: e.repository)


def parse_repositories(content: str) -> list[str]:
    """Parse current active-repositories.json into owner/repo strings (strict pin-class)."""
    return [entry.repository for entry in parse_active_repository_entries(content)]


def parse_historical_repository_names(content: str) -> list[str]:
    """
    Extract owner/repo names from a prior ``active-repositories.json``.

    Used only for BASE_REF / removal detection. Objects without ``pin-class``
    (pre-migration) are accepted. Current-config validation stays strict.
    """
    names: set[str] = set()
    for item in _load_repositories_list(content):
        names.add(_repository_name_from_entry(item))
    return sorted(names)


def parse_historical_repository_pin_classes(content: str) -> dict[str, str]:
    """
    Extract owner/repo → pin-class from a prior ``active-repositories.json``.

    Legacy string entries match ``_parse_repository_entry`` (``production``).
    Objects without ``pin-class`` default to ``development`` (pre-migration tip
    inventory). Invalid values fail closed.
    """
    classes: dict[str, str] = {}
    for item in _load_repositories_list(content):
        repo = _repository_name_from_entry(item)
        if isinstance(item, str):
            pin_class = PIN_CLASS_PRODUCTION
        elif isinstance(item, dict):
            raw = item.get("pin-class")
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                pin_class = PIN_CLASS_DEVELOPMENT
            elif isinstance(raw, str) and raw.strip() in ALLOWED_PIN_CLASSES:
                pin_class = raw.strip()
            else:
                raise SystemExit(
                    f"Invalid historical pin-class for {repo!r}: {raw!r}. "
                    f"Expected {' or '.join(sorted(ALLOWED_PIN_CLASSES))}"
                )
        else:
            raise SystemExit(
                f"Invalid repository entry: {item!r}. "
                "Expected 'owner/repo' string or object with 'repository'"
            )
        previous = classes.get(repo)
        if previous is not None and previous != pin_class:
            raise SystemExit(
                f"Duplicate repository {repo!r} with conflicting "
                f"pin-class values: {previous!r} vs {pin_class!r}"
            )
        classes[repo] = pin_class
    return classes


def _merge_repository_policy_field_from_org_trees(
    config_dir: Path,
    *,
    field_name: str,
    policy_attr: str,
) -> dict[str, str]:
    """
    Map repository to a non-empty policy value from org ``active-repositories.json`` files.

    When the same repository appears in multiple org trees with different non-empty
    policies, exits with an error.
    """
    policies: dict[str, str] = {}
    for org_dir in discover_org_config_dirs(config_dir):
        path = org_dir / "active-repositories.json"
        for entry in parse_active_repository_entries(path.read_text(encoding="utf-8")):
            value = getattr(entry, policy_attr)
            if not value:
                continue
            previous = policies.get(entry.repository)
            if previous is not None and previous != value:
                raise SystemExit(
                    f"Conflicting {field_name} for {entry.repository!r} across org "
                    f"config: {previous!r} vs {value!r} "
                    f"(org {org_dir.name!r})"
                )
            policies[entry.repository] = value
    return policies


def merge_repository_workflow_token_policies_from_org_trees(
    config_dir: Path,
) -> dict[str, str]:
    """Map repository to a non-empty workflow-token-policy."""
    return _merge_repository_policy_field_from_org_trees(
        config_dir,
        field_name="workflow-token-policy",
        policy_attr="workflow_token_policy",
    )


def merge_repository_ai_assets_token_policies_from_org_trees(
    config_dir: Path,
) -> dict[str, str]:
    """Map repository to a non-empty ai-assets-token-policy."""
    return _merge_repository_policy_field_from_org_trees(
        config_dir,
        field_name="ai-assets-token-policy",
        policy_attr="ai_assets_token_policy",
    )


def merge_repository_pr_actions_detective_workflows_from_org_trees(
    config_dir: Path,
) -> dict[str, tuple[str, ...]]:
    """
    Map repository to a non-empty ``pr-actions-detective-workflows`` allowlist.

    When the same repository appears in multiple org trees with different non-empty
    lists, exits with an error. Empty lists are ignored (same as empty token policies).
    """
    allowlists: dict[str, tuple[str, ...]] = {}
    for org_dir in discover_org_config_dirs(config_dir):
        path = org_dir / "active-repositories.json"
        for entry in parse_active_repository_entries(path.read_text(encoding="utf-8")):
            value = entry.pr_actions_detective_workflows
            if not value:
                continue
            previous = allowlists.get(entry.repository)
            if previous is not None and previous != value:
                raise SystemExit(
                    f"Conflicting pr-actions-detective-workflows for "
                    f"{entry.repository!r} across org config: "
                    f"{list(previous)!r} vs {list(value)!r} "
                    f"(org {org_dir.name!r})"
                )
            allowlists[entry.repository] = value
    return allowlists


def merge_repository_token_policies_from_org_trees(config_dir: Path) -> dict[str, str]:
    """Backward-compatible alias for workflow token policies."""
    return merge_repository_workflow_token_policies_from_org_trees(config_dir)


def merge_repository_pin_classes_from_org_trees(config_dir: Path) -> dict[str, str]:
    """Map repository to pin-class from org ``active-repositories.json`` files."""
    classes: dict[str, str] = {}
    for org_dir in discover_org_config_dirs(config_dir):
        path = org_dir / "active-repositories.json"
        for entry in parse_active_repository_entries(path.read_text(encoding="utf-8")):
            previous = classes.get(entry.repository)
            if previous is not None and previous != entry.pin_class:
                raise SystemExit(
                    f"Conflicting pin-class for {entry.repository!r} across org "
                    f"config: {previous!r} vs {entry.pin_class!r} "
                    f"(org {org_dir.name!r})"
                )
            classes[entry.repository] = entry.pin_class
    return classes


def validate_committed_control_plane_pin_class(config_dir: Path) -> None:
    """Fail closed unless ``elastic/oblt-aw`` is listed as development."""
    classes = merge_repository_pin_classes_from_org_trees(config_dir)
    pin_class = classes.get(CONTROL_PLANE_REPOSITORY)
    if pin_class is None:
        raise SystemExit(
            f"{CONTROL_PLANE_REPOSITORY} must be listed with pin-class "
            f"{PIN_CLASS_DEVELOPMENT!r}"
        )
    _reject_non_development_control_plane(CONTROL_PLANE_REPOSITORY, pin_class)


def lookup_repository_workflow_token_policy(config_dir: Path, repository: str) -> str:
    """Return configured workflow-token-policy for ``repository``, or ``""`` when unset."""
    return merge_repository_workflow_token_policies_from_org_trees(config_dir).get(
        repository.strip(), ""
    )


def lookup_repository_ai_assets_token_policy(config_dir: Path, repository: str) -> str:
    """Return configured ai-assets-token-policy for ``repository``, or ``""`` when unset."""
    return merge_repository_ai_assets_token_policies_from_org_trees(config_dir).get(
        repository.strip(), ""
    )


def lookup_repository_token_policy(config_dir: Path, repository: str) -> str:
    """Backward-compatible alias for workflow token policy lookup."""
    return lookup_repository_workflow_token_policy(config_dir, repository)


# Temporary: fold these config org-keys into the named control-plane entrypoint until
# each has its own TokenPolicy + workflow path (Backstage org label must match).
# ``docs`` → ``obs`` because ``elastic/opentelemetry`` is still Backstage ``org: obs``.
CONTROL_PLANE_ORG_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "obs": ("docs",),
}


def discover_org_config_dirs(config_dir: Path) -> list[Path]:
    """
    Return sorted org root directories under ``config_dir`` (direct children only).

    An org root contains both ``workflow-registry.json`` and
    ``active-repositories.json``. Names in :data:`RESERVED_CONFIG_DIR_NAMES` are
    skipped.
    """
    if not config_dir.is_dir():
        return []
    roots: list[Path] = []
    for child in sorted(config_dir.iterdir()):
        if child.name in RESERVED_CONFIG_DIR_NAMES:
            continue
        if not child.is_dir():
            continue
        if (child / "workflow-registry.json").is_file() and (
            child / "active-repositories.json"
        ).is_file():
            roots.append(child)
    return roots


def discover_org_keys_sorted(config_dir: Path) -> list[str]:
    """Sorted org keys (directory names) under ``config_dir``."""
    return [p.name for p in discover_org_config_dirs(config_dir)]


def format_oblt_aw_marker(org_key: str, workflow_id: str) -> str:
    """HTML comment marker for a task-list checkbox line (no surrounding whitespace)."""
    return f"<!-- oblt-aw:{org_key}:{workflow_id} -->"


def format_oblt_aw_subfeature_marker(
    org_key: str, workflow_id: str, sub_feature_id: str
) -> str:
    """HTML comment marker for an indented sub-feature task-list checkbox line."""
    return f"<!-- oblt-aw:{org_key}:{workflow_id}:{sub_feature_id} -->"


def compound_workflow_key(org_key: str, workflow_id: str) -> str:
    """Canonical ``org:workflow-id`` string for ingress and ``enabled-workflows``."""
    return f"{org_key}:{workflow_id}"


def compound_subfeature_key(org_key: str, workflow_id: str, sub_feature_id: str) -> str:
    """Canonical ``org:workflow-id:sub-feature-id`` for sub-feature gating."""
    return f"{org_key}:{workflow_id}:{sub_feature_id}"


_OBLT_AW_CHECKBOX_LINE = re.compile(
    r"^\s*- \[(x| )\] <!-- oblt-aw:([a-z0-9-]+)(?::([a-z0-9-]+))?(?::([a-z0-9-]+))?\s*-->"
)


def _compound_id_from_marker_groups(
    org: str, segment2: str, segment3: str | None
) -> str:
    """Map HTML comment segments to a compound id (two- or three-segment)."""
    if segment3 is not None:
        return compound_subfeature_key(org, segment2, segment3)
    return compound_workflow_key(org, segment2)


def enabled_compound_ids_from_dashboard_body(body: str) -> list[str]:
    """
    Collect enabled workflow compound ids from dashboard issue body.

    Parses checked ``- [x]`` lines with sub-feature markers
    ``<!-- oblt-aw:<org>:<workflow-id>:<sub-feature-id> -->``, parent markers
    ``<!-- oblt-aw:<org>:<workflow-id> -->``, or legacy
    ``<!-- oblt-aw:<workflow-id> -->`` (treated as ``obs:<workflow-id>``).
    Order is first-seen; duplicates are skipped.
    """
    seen: set[str] = set()
    ordered: list[str] = []
    for line in body.splitlines():
        match = _OBLT_AW_CHECKBOX_LINE.match(line)
        if not match or match.group(1) != "x":
            continue
        org = match.group(2)
        segment2 = match.group(3)
        segment3 = match.group(4)
        if segment2 is None:
            key = compound_workflow_key(LEGACY_DEFAULT_ORG_KEY, org)
        else:
            key = _compound_id_from_marker_groups(org, segment2, segment3)
        if key not in seen:
            seen.add(key)
            ordered.append(key)
    return ordered


def parse_checkbox_states_from_dashboard_body(body: str) -> dict[str, bool]:
    """
    Extract compound id -> enabled from parent and sub-feature task-list lines.

    Legacy two-part markers map to ``obs:<workflow-id>``.
    """
    state: dict[str, bool] = {}
    if not body:
        return state
    for line in body.splitlines():
        match = _OBLT_AW_CHECKBOX_LINE.match(line)
        if not match:
            continue
        org = match.group(2)
        segment2 = match.group(3)
        segment3 = match.group(4)
        if segment2 is None:
            key = compound_workflow_key(LEGACY_DEFAULT_ORG_KEY, org)
        else:
            key = _compound_id_from_marker_groups(org, segment2, segment3)
        state[key] = match.group(1) == "x"
    return state


def merge_active_repositories_from_org_trees(config_dir: Path) -> list[str]:
    """
    Union of repositories listed in each org's ``active-repositories.json`` under
    ``config_dir`` (see :func:`discover_org_config_dirs`).
    """
    merged: set[str] = set()
    for org_dir in discover_org_config_dirs(config_dir):
        path = org_dir / "active-repositories.json"
        merged.update(parse_repositories(path.read_text(encoding="utf-8")))
    return sorted(merged)


def discover_repo_org_assignments(config_dir: Path) -> dict[str, list[str]]:
    """
    Map each repository to the sorted list of org keys that include it.

    Walks every org root under ``config_dir`` (see :func:`discover_org_config_dirs`)
    and groups by repository. A repository may belong to multiple orgs.
    """
    assignments: dict[str, set[str]] = {}
    for org_dir in discover_org_config_dirs(config_dir):
        org_key = org_dir.name
        path = org_dir / "active-repositories.json"
        for repo in parse_repositories(path.read_text(encoding="utf-8")):
            assignments.setdefault(repo, set()).add(org_key)
    return {repo: sorted(orgs) for repo, orgs in assignments.items()}
