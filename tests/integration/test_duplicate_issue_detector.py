"""
Integration checks for obs:duplicate-issue-detector.

Proves wrapper ↔ aw-resolve-agentic-assets ↔ lock input wiring, including the
APM model override mapping and default fallback. Does not invoke a live model.
"""

from __future__ import annotations

import pathlib

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]
_WORKFLOWS = _root / ".github" / "workflows"

WRAPPER_BASENAME = "obs-aw-duplicate-issue-detector.yml"
LOCK_BASENAME = "gh-aw-duplicate-issue-detector.lock.yml"
WRAPPER_PATH = _WORKFLOWS / WRAPPER_BASENAME
LOCK_PATH = _WORKFLOWS / LOCK_BASENAME
RESOLVE_JOB = "resolve-apm-assets"
AGENT_JOB = "duplicate-issue-detector"

_EXPECTED_MODEL = (
    "${{ fromJSON(needs.resolve-apm-assets.outputs.resolved-inputs-json)."
    "model || 'gpt-5.3-codex' }}"
)

_DROPPED_WRAPPER_INPUTS = (
    "allowed-bot-users",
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


def _lock_workflow_call_inputs(lock: dict) -> dict:
    workflow_call = _workflow_on_block(lock).get("workflow_call") or {}
    inputs = workflow_call.get("inputs") or {}
    assert isinstance(inputs, dict), f"{LOCK_BASENAME}: missing workflow_call.inputs"
    return inputs


def test_resolve_job_targets_wrapper_basename() -> None:
    wrapper = _load_yaml(WRAPPER_PATH)
    resolve_job = wrapper["jobs"][RESOLVE_JOB]
    assert resolve_job["uses"].endswith("aw-resolve-agentic-assets.yml"), (
        f"unexpected resolve uses: {resolve_job['uses']!r}"
    )
    with_block = resolve_job.get("with") or {}
    assert with_block["workflow-basename"] == WRAPPER_BASENAME


def test_agent_job_passes_resolve_outputs_to_lock_inputs() -> None:
    wrapper = _load_yaml(WRAPPER_PATH)
    lock = _load_yaml(LOCK_PATH)
    agent = wrapper["jobs"][AGENT_JOB]
    with_block = agent.get("with") or {}

    uses = agent["uses"]
    assert uses == f"./.github/workflows/{LOCK_BASENAME}", (
        f"{AGENT_JOB} must call the relative in-repo lock "
        f"(got {uses!r}; rollback to elastic/ai-github-actions must fail)"
    )
    needs = agent.get("needs") or []
    if isinstance(needs, str):
        needs = [needs]
    assert RESOLVE_JOB in needs, (
        f"{AGENT_JOB} must need {RESOLVE_JOB} so needs.*.outputs resolve at runtime"
    )

    assert (
        with_block.get("additional-instructions")
        == "${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}"
    )
    assert with_block.get("model") == _EXPECTED_MODEL, (
        f"{WRAPPER_BASENAME} must forward APM model with gpt-5.3-codex fallback"
    )

    for dropped in _DROPPED_WRAPPER_INPUTS:
        assert dropped not in with_block, (
            f"{WRAPPER_BASENAME} must not pass simplified-away input {dropped!r}"
        )

    lock_inputs = _lock_workflow_call_inputs(lock)
    for key in ("additional-instructions", "model"):
        assert key in lock_inputs, (
            f"{LOCK_BASENAME} must declare workflow_call input {key!r}"
        )
        assert key in with_block, (
            f"{WRAPPER_BASENAME} agent job must pass lock input {key!r}"
        )
    assert lock_inputs["model"].get("default") == "gpt-5.3-codex"

    permissions = agent.get("permissions") or {}
    assert permissions.get("id-token") == "write", (
        f"{AGENT_JOB} must grant id-token: write for create-token / OIDC"
    )
