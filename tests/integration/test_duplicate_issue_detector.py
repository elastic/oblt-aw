"""
Integration checks for obs:duplicate-issue-detector.

Proves wrapper ↔ aw-resolve-agentic-assets ↔ lock input wiring, including the
APM model override mapping and default fallback, and that obs-defaults failure
suppression is baked into the compiled lock. Does not invoke a live model.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]
_WORKFLOWS = _root / ".github" / "workflows"

WRAPPER_BASENAME = "obs-aw-duplicate-issue-detector.yml"
LOCK_BASENAME = "gh-aw-duplicate-issue-detector.lock.yml"
SOURCE_BASENAME = "gh-aw-duplicate-issue-detector.md"
WRAPPER_PATH = _WORKFLOWS / WRAPPER_BASENAME
LOCK_PATH = _WORKFLOWS / LOCK_BASENAME
SOURCE_PATH = _WORKFLOWS / SOURCE_BASENAME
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


def _frontmatter(md_text: str) -> dict[str, Any]:
    parts = md_text.split("---", 2)
    assert len(parts) >= 3, "workflow markdown missing YAML frontmatter"
    data = yaml.safe_load(parts[1])
    assert isinstance(data, dict), "frontmatter must be a mapping"
    return data


def _first_safe_outputs_config(lock_text: str) -> dict[str, Any]:
    """Parse the first GH_AW_SAFE_OUTPUTS_CONFIG double-quoted JSON scalar."""
    for line in lock_text.splitlines():
        if not line.strip().startswith("GH_AW_SAFE_OUTPUTS_CONFIG:"):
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


def test_source_imports_obs_defaults_without_bare_noop_override() -> None:
    frontmatter = _frontmatter(SOURCE_PATH.read_text(encoding="utf-8"))
    imports = frontmatter.get("imports") or []
    assert "gh-aw-fragments/obs-defaults.md" in imports, (
        f"{SOURCE_BASENAME} must import obs-defaults for failure suppression"
    )
    safe_outputs = frontmatter.get("safe-outputs") or {}
    assert "noop" not in safe_outputs, (
        f"{SOURCE_BASENAME} must not declare bare noop: "
        "(that overrides obs-defaults and restores report-as-issue: true)"
    )


def test_lock_bakes_obs_defaults_failure_and_agent_success_policy() -> None:
    lock_text = LOCK_PATH.read_text(encoding="utf-8")
    cfg = _first_safe_outputs_config(lock_text)

    assert "create_issue" not in cfg, (
        f"{LOCK_BASENAME}: must not open tracking issues via create_issue"
    )
    noop = cfg.get("noop") or {}
    assert noop.get("report-as-issue") == "false", (
        f"{LOCK_BASENAME}: noop must not report as issue (obs-defaults)"
    )
    for key in ("report_incomplete", "report_missing_data", "report_missing_tool"):
        assert key in cfg, f"{LOCK_BASENAME}: missing failure signal tool {key!r}"
        tool = cfg[key]
        assert isinstance(tool, dict)
        assert tool.get("create-issue") not in {True, "true", "1"}, (
            f"{LOCK_BASENAME}: {key} must not create issues"
        )
        assert tool.get("report-as-issue") not in {True, "true", "1"}, (
            f"{LOCK_BASENAME}: {key} must not report as issue"
        )

    lock = _load_yaml(LOCK_PATH)
    safe_outputs_if = (lock.get("jobs") or {}).get("safe_outputs", {}).get("if")
    assert isinstance(safe_outputs_if, str), (
        f"{LOCK_BASENAME}: missing jobs.safe_outputs.if publication gate"
    )
    assert "needs.agent.result == 'success'" in safe_outputs_if, (
        f"{LOCK_BASENAME}: jobs.safe_outputs.if must require agent success "
        f"(got {safe_outputs_if!r})"
    )
    assert "needs.agent.result != 'skipped'" in safe_outputs_if, (
        f"{LOCK_BASENAME}: jobs.safe_outputs.if must skip when agent is skipped "
        f"(got {safe_outputs_if!r})"
    )
