"""
Integration checks for obs:agent-suggestions → gh-aw-agent-suggestions.

Proves wrapper ↔ aw-resolve-agentic-assets ↔ lock input wiring and the
Observability prompt rules baked into the in-repo source. Does not invoke a
live model or mint tokens.
"""

from __future__ import annotations

import pathlib
import re

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]

WRAPPER_BASENAME = "obs-aw-agent-suggestions.yml"
LOCK_BASENAME = "gh-aw-agent-suggestions.lock.yml"
SOURCE_BASENAME = "gh-aw-agent-suggestions.md"
RESOLVE_JOB = "resolve-apm-assets"
AGENT_JOB = "agent-suggestions"
TITLE_PREFIX = "[oblt-aw][agent-suggestions]"

WRAPPER_PATH = _root / ".github" / "workflows" / WRAPPER_BASENAME
LOCK_PATH = _root / ".github" / "workflows" / LOCK_BASENAME
SOURCE_PATH = _root / ".github" / "workflows" / SOURCE_BASENAME

_PERMISSION_RANK = {"none": 0, "read": 1, "write": 2}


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


def _source_frontmatter() -> dict:
    parts = SOURCE_PATH.read_text(encoding="utf-8").split("---", 2)
    assert len(parts) >= 3, f"{SOURCE_BASENAME}: missing YAML frontmatter"
    data = yaml.safe_load(parts[1])
    assert isinstance(data, dict), f"{SOURCE_BASENAME}: frontmatter must be a mapping"
    return data


class TestAgentSuggestionsWrapperLockWiring:
    """Static contract: wrapper maps resolve outputs onto the in-repo lock."""

    def test_resolve_job_targets_wrapper_basename(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        resolve_job = wrapper["jobs"][RESOLVE_JOB]
        assert resolve_job["uses"].endswith("aw-resolve-agentic-assets.yml"), (
            f"unexpected resolve uses: {resolve_job['uses']!r}"
        )
        with_block = resolve_job.get("with") or {}
        assert with_block["workflow-basename"] == WRAPPER_BASENAME
        assert "platform-additional-instructions" not in with_block, (
            "agent-suggestions prompt rules live in the in-repo source"
        )

    def test_agent_job_calls_in_repo_lock_with_slim_inputs(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(LOCK_PATH)
        agent = wrapper["jobs"][AGENT_JOB]

        uses = agent["uses"]
        assert isinstance(uses, str)
        assert uses == f"./.github/workflows/{LOCK_BASENAME}", (
            f"{AGENT_JOB} must call the relative in-repo lock (got {uses!r}; "
            "rollback to elastic/ai-github-actions must fail)"
        )
        needs = agent.get("needs") or []
        if isinstance(needs, str):
            needs = [needs]
        assert RESOLVE_JOB in needs

        with_block = agent.get("with") or {}
        assert with_block == {
            "additional-instructions": (
                "${{ needs.resolve-apm-assets.outputs."
                "resolved-additional-instructions }}"
            ),
            "model": (
                "${{ fromJSON(needs.resolve-apm-assets.outputs.resolved-inputs-json)."
                "model || 'gpt-5.3-codex' }}"
            ),
        }

        lock_inputs = _lock_workflow_call_inputs(lock)
        for key in with_block:
            assert key in lock_inputs, (
                f"{LOCK_BASENAME} must declare workflow_call input {key!r}"
            )
        for dropped in (
            "allowed-bot-users",
            "messages-footer",
            "report-failure-as-issue",
            "setup-commands",
            "title-prefix",
        ):
            assert dropped not in lock_inputs, (
                f"{LOCK_BASENAME} must not expose simplified-away input {dropped!r}"
            )

    def test_agent_job_permissions_cover_lock_jobs(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(LOCK_PATH)
        granted = wrapper["jobs"][AGENT_JOB].get("permissions") or {}

        required: dict[str, str] = {}
        for job in (lock.get("jobs") or {}).values():
            for scope, level in (job.get("permissions") or {}).items():
                if _PERMISSION_RANK[level] > _PERMISSION_RANK.get(
                    required.get(scope, "none"), 0
                ):
                    required[scope] = level

        assert required, f"{LOCK_BASENAME}: expected job-level permissions"
        for scope, level in required.items():
            have = granted.get(scope, "none")
            assert _PERMISSION_RANK[have] >= _PERMISSION_RANK[level], (
                f"{WRAPPER_BASENAME} job `{AGENT_JOB}` grants {scope}: {have}; "
                f"{LOCK_BASENAME} needs {level}"
            )

    def test_wrapper_does_not_invoke_agent_engine_inline(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        agent = wrapper["jobs"][AGENT_JOB]
        assert "uses" in agent
        assert "steps" not in agent


class TestAgentSuggestionsSource:
    """The in-repo source bakes Observability defaults and prompt rules."""

    def test_imports_obs_defaults_and_footer(self) -> None:
        imports = _source_frontmatter().get("imports") or []
        assert "gh-aw-fragments/obs-defaults.md" in imports
        assert "gh-aw-fragments/messages-footer.md" in imports
        assert "gh-aw-fragments/previous-findings.md" not in imports, (
            "shared previous-findings fragment pins the autodoc title prefix"
        )

    def test_title_prefix_is_consistent(self) -> None:
        frontmatter = _source_frontmatter()
        create_issue = frontmatter["safe-outputs"]["create-issue"]
        assert create_issue["title-prefix"] == f"{TITLE_PREFIX} "
        assert create_issue["close-older-key"] == TITLE_PREFIX
        assert create_issue["expires"] == "7d"

        steps = frontmatter.get("steps") or []
        lookup = next(
            (s for s in steps if s.get("name") == "List previous findings"), None
        )
        assert lookup is not None, "missing previous-findings lookup step"
        assert lookup["env"]["TITLE_PREFIX"] == TITLE_PREFIX
        assert "/tmp/previous-findings.json" in lookup["run"]

    def test_lock_safe_outputs_bake_title_prefix(self) -> None:
        lock_text = LOCK_PATH.read_text(encoding="utf-8")
        assert re.search(
            r'\\"title_prefix\\":\\"\[oblt-aw\]\[agent-suggestions\] \\"', lock_text
        ), f"{LOCK_BASENAME}: safe-outputs title_prefix not baked"
        assert '\\"report-as-issue\\":\\"false\\"' in lock_text, (
            f"{LOCK_BASENAME}: noop must not report as issue (obs-defaults)"
        )

    def test_prompt_keeps_former_platform_rules(self) -> None:
        body = SOURCE_PATH.read_text(encoding="utf-8").split("---", 2)[2]
        assert "no net-new recommendations" in body
        assert "already in use in this repository" in body
        assert "include `agentic-workflow` in `labels`" in body
        assert "Do not pass `expires` or other custom issue `fields`" in body
        for field in (
            "Current pain points",
            "Why it is not already covered",
            "Expected benefits",
            "Trade-offs and rollout",
        ):
            assert field in body, f"prompt must require {field!r} per suggestion"
        assert "${{ inputs.title-prefix }}" not in body
        assert body.rstrip().endswith("${{ inputs.additional-instructions }}")
