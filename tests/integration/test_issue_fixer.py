"""
Integration checks for the in-repo gh-aw-issue-fixer lock and its wrappers.

Proves obs-aw-issue-fixer and obs-aw-resource-not-accessible-by-integration-fixer
call the relative in-repo lock, pass only inputs the lock declares, and that the
compiled lock keeps the restricted fixer contract (draft PRs, protected files,
approved integrity). Does not invoke a live model or mint tokens.
"""

from __future__ import annotations

import json
import pathlib

import pytest
import yaml

_root = pathlib.Path(__file__).resolve().parents[2]
_WORKFLOWS = _root / ".github" / "workflows"

LOCK_BASENAME = "gh-aw-issue-fixer.lock.yml"
LOCK_PATH = _WORKFLOWS / LOCK_BASENAME
SOURCE_PATH = _WORKFLOWS / "gh-aw-issue-fixer.md"
RESOLVE_JOB = "resolve-apm-assets"

_EXPECTED_MODEL = (
    "${{ fromJSON(needs.resolve-apm-assets.outputs.resolved-inputs-json)."
    "model || 'gpt-5.3-codex' }}"
)

# (wrapper basename, agent job id, passes allowed-bot-users)
_WRAPPERS = (
    ("obs-aw-issue-fixer.yml", "run", False),
    (
        "obs-aw-resource-not-accessible-by-integration-fixer.yml",
        "res-not-accessible-integration-fixer",
        True,
    ),
)

_DROPPED_LOCK_INPUTS = (
    "draft-prs",
    "messages-footer",
    "report-failure-as-issue",
)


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


def _lock_workflow_call(lock: dict) -> dict:
    workflow_call = _workflow_on_block(lock).get("workflow_call") or {}
    assert isinstance(workflow_call, dict), f"{LOCK_BASENAME}: missing workflow_call"
    return workflow_call


def _safe_outputs_config(lock_text: str) -> dict:
    """Parse the first GH_AW_SAFE_OUTPUTS_CONFIG double-quoted JSON scalar."""
    for line in lock_text.splitlines():
        if "GH_AW_SAFE_OUTPUTS_CONFIG:" not in line:
            continue
        _, _, rest = line.partition(":")
        rest = rest.strip()
        assert rest.startswith('"') and rest.endswith('"'), (
            f"{LOCK_BASENAME}: GH_AW_SAFE_OUTPUTS_CONFIG must be a double-quoted scalar"
        )
        cfg = json.loads(rest[1:-1].encode("utf-8").decode("unicode_escape"))
        assert isinstance(cfg, dict)
        return cfg
    raise AssertionError(f"{LOCK_BASENAME}: missing GH_AW_SAFE_OUTPUTS_CONFIG")


@pytest.mark.parametrize(("wrapper_basename", "agent_job", "passes_bots"), _WRAPPERS)
def test_wrapper_calls_in_repo_lock_with_declared_inputs(
    wrapper_basename: str, agent_job: str, passes_bots: bool
) -> None:
    wrapper = _load_yaml(_WORKFLOWS / wrapper_basename)
    lock_inputs = _lock_workflow_call(_load_yaml(LOCK_PATH)).get("inputs") or {}
    agent = wrapper["jobs"][agent_job]

    uses = agent["uses"]
    assert uses == f"./.github/workflows/{LOCK_BASENAME}", (
        f"{wrapper_basename} {agent_job} must call the relative in-repo lock "
        f"(got {uses!r}; rollback to elastic/ai-github-actions must fail)"
    )
    needs = agent.get("needs") or []
    if isinstance(needs, str):
        needs = [needs]
    assert RESOLVE_JOB in needs

    resolve_with = wrapper["jobs"][RESOLVE_JOB].get("with") or {}
    assert resolve_with.get("workflow-basename") == wrapper_basename

    with_block = agent.get("with") or {}
    assert (
        with_block.get("additional-instructions")
        == "${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}"
    )
    assert with_block.get("github-token-policy") == "${{ inputs.shared-token-policy }}"
    assert with_block.get("model") == _EXPECTED_MODEL
    if passes_bots:
        assert (
            with_block.get("allowed-bot-users")
            == "${{ inputs.shared-allowed-issue-authors-csv }}"
        )
    else:
        assert "allowed-bot-users" not in with_block

    for key in with_block:
        assert key in lock_inputs, (
            f"{wrapper_basename} passes {key!r}, which {LOCK_BASENAME} does not declare"
        )
    for dropped in _DROPPED_LOCK_INPUTS:
        assert dropped not in with_block

    permissions = agent.get("permissions") or {}
    assert permissions.get("id-token") == "write", (
        f"{wrapper_basename} {agent_job} must grant id-token: write for create-token"
    )


def test_lock_interface_matches_wrapper_contract() -> None:
    workflow_call = _lock_workflow_call(_load_yaml(LOCK_PATH))
    inputs = workflow_call.get("inputs") or {}
    for key in (
        "additional-instructions",
        "allowed-bot-users",
        "github-token-policy",
        "model",
        "setup-commands",
    ):
        assert key in inputs, f"{LOCK_BASENAME} must declare input {key!r}"
    assert inputs["allowed-bot-users"].get("default") == "github-actions[bot]"
    for dropped in _DROPPED_LOCK_INPUTS:
        assert dropped not in inputs, (
            f"{LOCK_BASENAME} must not expose simplified-away input {dropped!r}"
        )
    outputs = workflow_call.get("outputs") or {}
    assert "created_pr_number" in outputs, (
        "wrappers gate request-reviewers / notify-no-pr on created_pr_number"
    )


def test_lock_keeps_restricted_fixer_contract() -> None:
    lock_text = LOCK_PATH.read_text(encoding="utf-8")
    assert "GH_AW_GITHUB_MIN_INTEGRITY: 'approved'" in lock_text, (
        "issue-fixer must keep min-integrity: approved (upstream parity)"
    )
    cfg = _safe_outputs_config(lock_text)
    create_pr = cfg.get("create_pull_request") or {}
    assert create_pr.get("draft") is True
    assert create_pr.get("max_patch_size") == 10240
    assert create_pr.get("protected_files_policy") == "request-review"
    protected = create_pr.get("protected_files") or []
    for path in ("CODEOWNERS", "README.md", "AGENTS.md"):
        assert path in protected, f"protected_files must include {path!r}"
    assert "allowed_files" not in create_pr
    noop = cfg.get("noop") or {}
    assert str(noop.get("report-as-issue")).lower() == "false"


def test_source_imports_obs_defaults_and_guardrails() -> None:
    source = SOURCE_PATH.read_text(encoding="utf-8")
    for fragment in (
        "gh-aw-fragments/ephemeral-github-token.md",
        "gh-aw-fragments/obs-defaults.md",
        "gh-aw-fragments/safe-output-create-pr.md",
        "gh-aw-fragments/workflow-edit-guardrails.md",
    ):
        assert f"  - {fragment}" in source, f"missing import {fragment}"
    assert "WORKFLOW_TOKEN_POLICY: ${{ inputs.github-token-policy }}" in source
