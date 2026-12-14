"""
Integration checks for obs:mention-in-issue.

Proves wrapper ↔ aw-resolve-agentic-assets ↔ lock input wiring and the
obs-defaults failure-handling policy compiled into the in-repo lock.
Does not invoke a live model or mint tokens.
"""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts"))

import agentic_assets_resolver as resolver

WRAPPER_BASENAME = "obs-aw-mention-in-issue.yml"
LOCK_BASENAME = "gh-aw-mention-in-issue.lock.yml"
SOURCE_BASENAME = "gh-aw-mention-in-issue.md"
WORKFLOW_ID = "mention-in-issue"
ORG_KEY = "obs"
RESOLVE_JOB = "resolve-apm-assets"
AGENT_JOB = "mention-in-issue"

FIXTURE_ROOT = _root / "testdata" / "agentic" / "mention-in-issue"
CONSUMER_ROOT = FIXTURE_ROOT / "consumer"
EXPECTED_SETUP = FIXTURE_ROOT / "expected" / "setup-commands.json"
EXPECTED_LAYERS = FIXTURE_ROOT / "expected" / "instruction-layers.json"
WRAPPER_PATH = _root / ".github" / "workflows" / WRAPPER_BASENAME
LOCK_PATH = _root / ".github" / "workflows" / LOCK_BASENAME
SOURCE_PATH = _root / ".github" / "workflows" / SOURCE_BASENAME


def _load_yaml(path: pathlib.Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path}: expected mapping root"
    return data


def _workflow_on_block(workflow: dict[str, Any]) -> dict[str, Any]:
    """Return the ``on`` mapping; PyYAML 1.1 may parse the key ``on`` as ``True``."""
    on_block = workflow.get("on")
    if on_block is None:
        on_block = workflow.get(True)
    assert isinstance(on_block, dict), "workflow missing on: mapping"
    return on_block


def _lock_workflow_call_inputs(lock: dict[str, Any]) -> dict[str, Any]:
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
        if "GH_AW_SAFE_OUTPUTS_CONFIG:" not in line:
            continue
        _, _, rest = line.partition(":")
        rest = rest.strip()
        assert rest.startswith('"') and rest.endswith('"'), (
            f"{LOCK_BASENAME}: GH_AW_SAFE_OUTPUTS_CONFIG must be a double-quoted scalar"
        )
        raw = rest[1:-1].encode("utf-8").decode("unicode_escape")
        cfg = json.loads(raw)
        assert isinstance(cfg, dict)
        return cfg
    raise AssertionError(f"{LOCK_BASENAME}: missing GH_AW_SAFE_OUTPUTS_CONFIG")


def _truthy_issue_flag(value: Any) -> bool:
    """Return True when a compiled create-issue / report-as-issue flag is on."""
    if value is True:
        return True
    return bool(
        isinstance(value, str) and value.strip().lower() in {"true", "1", "yes"}
    )


class TestMentionInIssueWrapperLockWiring:
    """Static contract: wrapper maps resolve outputs onto lock inputs."""

    def test_resolve_job_targets_wrapper_basename(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        resolve_job = wrapper["jobs"][RESOLVE_JOB]
        assert resolve_job["uses"].endswith("aw-resolve-agentic-assets.yml"), (
            f"unexpected resolve uses: {resolve_job['uses']!r}"
        )
        assert resolve_job["with"]["workflow-basename"] == WRAPPER_BASENAME

    def test_agent_job_passes_resolve_outputs_to_lock_inputs(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(LOCK_PATH)
        agent = wrapper["jobs"][AGENT_JOB]
        with_block = agent.get("with") or {}

        uses = agent["uses"]
        assert isinstance(uses, str)
        assert uses.startswith(
            ("elastic/oblt-aw/.github/workflows/", "./.github/workflows/")
        ), (
            f"{AGENT_JOB} must call in-repo lock via absolute elastic/oblt-aw or "
            f"relative ./ path (got {uses!r}; rollback to elastic/ai-github-actions "
            "must fail)"
        )
        assert LOCK_BASENAME in uses, f"{AGENT_JOB} must call in-repo {LOCK_BASENAME}"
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
        assert (
            with_block.get("setup-commands")
            == "${{ join(fromJSON(needs.resolve-apm-assets.outputs."
            "resolved-setup-commands-json), fromJSON('\"\\n\"')) }}"
        ), (
            "setup-commands must join with fromJSON('\"\\n\"') so consumers get "
            "real newlines (a literal '\\n' string breaks multi-command setup)"
        )
        assert "report-failure-as-issue" not in with_block, (
            "failure-issue policy belongs in obs-defaults / lock source, "
            "not as a wrapper lock input"
        )
        assert with_block.get("model") == (
            "${{ fromJSON(needs.resolve-apm-assets.outputs.resolved-inputs-json)."
            "model || 'gpt-5.3-codex' }}"
        )
        assert "allowed-bot-users" not in with_block
        assert "messages-footer" not in with_block
        assert "draft-prs" not in with_block

        lock_inputs = _lock_workflow_call_inputs(lock)
        for key in ("additional-instructions", "model", "setup-commands"):
            assert key in lock_inputs, (
                f"{LOCK_BASENAME} must declare workflow_call input {key!r}"
            )
            assert key in with_block, (
                f"{WRAPPER_BASENAME} agent job must pass lock input {key!r}"
            )
        for dropped in (
            "allowed-bot-users",
            "draft-prs",
            "messages-footer",
            "report-failure-as-issue",
        ):
            assert dropped not in lock_inputs, (
                f"{LOCK_BASENAME} must not expose simplified-away input {dropped!r}"
            )

    def test_wrapper_does_not_invoke_agent_engine_inline(self) -> None:
        """Regression guard: wrapper must call the lock, not embed an agent job."""
        wrapper = _load_yaml(WRAPPER_PATH)
        agent = wrapper["jobs"][AGENT_JOB]
        assert "uses" in agent
        assert "steps" not in agent


class TestMentionInIssueFailurePolicy:
    """obs-defaults failure gate must survive compile into the lock."""

    def test_source_imports_obs_defaults_without_bare_noop_override(self) -> None:
        source = SOURCE_PATH.read_text(encoding="utf-8")
        frontmatter = _frontmatter(source)
        imports = frontmatter.get("imports") or []
        assert "gh-aw-fragments/obs-defaults.md" in imports, (
            f"{SOURCE_BASENAME} must import obs-defaults for failure policy"
        )
        safe_outputs = frontmatter.get("safe-outputs") or {}
        assert isinstance(safe_outputs, dict)
        assert "noop" not in safe_outputs, (
            "bare safe-outputs.noop on the main workflow overrides obs-defaults "
            "and restores report-as-issue: true"
        )
        assert safe_outputs.get("report-failure-as-issue") is not True
        assert safe_outputs.get("require-agent-success") is not False

    def test_compiled_lock_blocks_failed_agent_publication(self) -> None:
        lock = _load_yaml(LOCK_PATH)
        safe_outputs = lock["jobs"]["safe_outputs"]
        condition = safe_outputs.get("if") or ""
        assert isinstance(condition, str)
        assert "needs.agent.result == 'success'" in condition.replace("\n", " "), (
            "require-agent-success must gate safe_outputs so a failed agent "
            f"cannot publish (got if={condition!r})"
        )

    def test_compiled_lock_suppresses_failure_tracking_issues(self) -> None:
        lock_text = LOCK_PATH.read_text(encoding="utf-8")
        cfg = _first_safe_outputs_config(lock_text)

        noop = cfg.get("noop") or {}
        assert isinstance(noop, dict)
        assert not _truthy_issue_flag(noop.get("report-as-issue")), (
            f"noop must not open tracking issues (got {noop!r})"
        )

        for key in (
            "report_incomplete",
            "report_missing_data",
            "report_missing_tool",
        ):
            block = cfg.get(key)
            assert isinstance(block, dict), (
                f"{key} must be present in SAFE_OUTPUTS_CONFIG (got {block!r})"
            )
            assert not _truthy_issue_flag(block.get("create-issue")), (
                f"{key} must not create tracking issues (got {block!r})"
            )
            assert not _truthy_issue_flag(block.get("report-as-issue")), (
                f"{key} must not report as issue (got {block!r})"
            )


class TestMentionInIssueResolveFixtures:
    """Resolve against frozen consumer fixtures (no live model / tokens)."""

    def test_resolve_maps_model_and_newline_joined_setup(self) -> None:
        expected_setup = json.loads(EXPECTED_SETUP.read_text(encoding="utf-8"))
        expected_layers = json.loads(EXPECTED_LAYERS.read_text(encoding="utf-8"))

        resolved = resolver.resolve_agentic_assets(
            repo_root=CONSUMER_ROOT,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["asset_source"] == "workflow"
        assert resolved["setup_commands"] == expected_setup
        assert len(resolved["setup_commands"]) == 2
        assert "\n".join(resolved["setup_commands"]) == "\n".join(expected_setup)
        assert resolved["inputs"]["model"] == "gpt-test-mention"
        assert "MENTION_CONSUMER_INLINE_MARKER" in resolved["additional_instructions"]
        assert (
            "MENTION_COMMON_INLINE_SHOULD_NOT_APPLY"
            not in resolved["additional_instructions"]
        )

        layers = resolved["instruction_layers"]
        assert layers["org-key"] == expected_layers["org-key"]
        assert layers["workflow-id"] == expected_layers["workflow-id"]
        assert layers["workflow-basename"] == expected_layers["workflow-basename"]
        assert layers["layers"] == expected_layers["layers"]

    def test_resolve_without_apm_keeps_empty_defaults(
        self, tmp_path: pathlib.Path
    ) -> None:
        resolved = resolver.resolve_agentic_assets(
            repo_root=tmp_path,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["apm_manifest_present"] is False
        assert resolved["asset_source"] == "none"
        assert resolved["setup_commands"] == []
        assert resolved["inputs"] == {}
        assert resolved["additional_instructions"].strip() == ""
        by_name = {
            layer["layer"]: layer for layer in resolved["instruction_layers"]["layers"]
        }
        assert by_name["platform-inline"]["present"] is False
        assert by_name["consumer-inline"]["present"] is False
        assert by_name["consumer-fragments"]["present"] is False


def test_fixture_tree_is_present() -> None:
    assert (CONSUMER_ROOT / "apm.yml").is_file()
    assert EXPECTED_SETUP.is_file()
    assert EXPECTED_LAYERS.is_file()
    assert LOCK_PATH.is_file()
    assert SOURCE_PATH.is_file()
