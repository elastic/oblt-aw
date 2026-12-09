"""
Integration checks for obs:security-fixer.

Proves the wrapper calls the in-repo gh-aw-issue-fixer-unrestricted lock with
the expected inputs, and that the compiled lock keeps `.github/` edits allowed.
Does not invoke a live model or mint tokens.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]

WRAPPER_BASENAME = "obs-aw-security-fixer.yml"
LOCK_BASENAME = "gh-aw-issue-fixer-unrestricted.lock.yml"
SOURCE_BASENAME = "gh-aw-issue-fixer-unrestricted.md"
RESOLVE_JOB = "resolve-apm-assets"
AGENT_JOB = "security-issue-fixer"

WORKFLOWS = _root / ".github" / "workflows"
WRAPPER_PATH = WORKFLOWS / WRAPPER_BASENAME
LOCK_PATH = WORKFLOWS / LOCK_BASENAME
SOURCE_PATH = WORKFLOWS / SOURCE_BASENAME


def _load_yaml(path: pathlib.Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path}: expected mapping root"
    return data


def _workflow_on_block(workflow: dict) -> dict:
    """Return the ``on`` mapping; PyYAML 1.1 may parse the key ``on`` as ``True``."""
    on_block = workflow.get("on")
    if on_block is None:
        on_block = workflow.get(True)
    assert isinstance(on_block, dict), "workflow missing on: mapping"
    return on_block


def _lock_workflow_call_inputs(lock: dict) -> dict:
    workflow_call = _workflow_on_block(lock).get("workflow_call") or {}
    inputs = workflow_call.get("inputs") or {}
    assert isinstance(inputs, dict), f"{LOCK_BASENAME}: missing workflow_call.inputs"
    return inputs


def _find_env_values(node: Any, key: str, found: list[str]) -> None:
    if isinstance(node, dict):
        value = node.get(key)
        if isinstance(value, str):
            found.append(value)
        for child in node.values():
            _find_env_values(child, key, found)
    elif isinstance(node, list):
        for child in node:
            _find_env_values(child, key, found)


def _create_pull_request_config() -> dict:
    found: list[str] = []
    _find_env_values(_load_yaml(LOCK_PATH), "GH_AW_SAFE_OUTPUTS_HANDLER_CONFIG", found)
    assert found, f"{LOCK_BASENAME}: missing safe-outputs handler config"
    config = json.loads(found[0])
    create_pr = config.get("create_pull_request")
    assert isinstance(create_pr, dict), "create_pull_request safe output missing"
    return create_pr


class TestSecurityFixerWrapperLockWiring:
    """Static contract: wrapper maps resolve outputs onto lock inputs."""

    def test_agent_job_calls_in_repo_lock(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        agent = wrapper["jobs"][AGENT_JOB]
        assert agent["uses"] == f"./.github/workflows/{LOCK_BASENAME}", (
            f"{AGENT_JOB} must call the in-repo lock via a relative ./ path "
            f"(got {agent['uses']!r})"
        )
        needs = agent.get("needs") or []
        if isinstance(needs, str):
            needs = [needs]
        assert RESOLVE_JOB in needs

    def test_agent_job_passes_expected_inputs(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(LOCK_PATH)
        with_block = wrapper["jobs"][AGENT_JOB].get("with") or {}

        assert with_block.get("allowed-bot-users") == (
            "${{ inputs.shared-allowed-issue-authors-csv }}"
        )
        assert with_block.get("additional-instructions") == (
            "${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}"
        )
        assert with_block.get("model") == (
            "${{ fromJSON(needs.resolve-apm-assets.outputs.resolved-inputs-json)."
            "model || 'gpt-5.3-codex' }}"
        )
        assert with_block.get("github-token-policy") == (
            "${{ inputs.shared-token-policy }}"
        )
        assert "report-failure-as-issue" not in with_block

        lock_inputs = _lock_workflow_call_inputs(lock)
        for key in with_block:
            assert key in lock_inputs, (
                f"{WRAPPER_BASENAME} passes {key!r} but {LOCK_BASENAME} "
                "does not declare it"
            )
        for dropped in ("draft-prs", "messages-footer", "report-failure-as-issue"):
            assert dropped not in lock_inputs, (
                f"{LOCK_BASENAME} must not expose simplified-away input {dropped!r}"
            )

    def test_agent_job_keeps_write_and_oidc_permissions(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        permissions = wrapper["jobs"][AGENT_JOB]["permissions"]
        assert permissions.get("id-token") == "write"
        assert permissions.get("contents") == "write"
        assert permissions.get("pull-requests") == "write"


class TestIssueFixerUnrestrictedLock:
    """Compiled lock keeps the unrestricted `.github/` edit contract."""

    def test_create_pull_request_allows_dot_github_edits(self) -> None:
        create_pr = _create_pull_request_config()
        assert create_pr.get("draft") is True
        assert create_pr.get("protect_top_level_dot_folders") is True
        assert create_pr.get("protected_dot_folder_excludes") == [".github/"]

    def test_source_imports_workflow_edit_allowed_and_obs_defaults(self) -> None:
        source = SOURCE_PATH.read_text(encoding="utf-8")
        assert "gh-aw-fragments/workflow-edit-allowed.md" in source
        assert "gh-aw-fragments/workflow-edit-guardrails.md" not in source
        assert "gh-aw-fragments/obs-defaults.md" in source
        assert "WORKFLOW_TOKEN_POLICY: ${{ inputs.github-token-policy }}" in source

    def test_lock_mints_token_in_write_jobs(self) -> None:
        lock = _load_yaml(LOCK_PATH)
        for job_id in ("activation", "agent", "safe_outputs"):
            steps = lock["jobs"][job_id].get("steps") or []
            ids = {step.get("id") for step in steps if isinstance(step, dict)}
            assert "create-token" in ids, f"{job_id} must mint the ephemeral token"
