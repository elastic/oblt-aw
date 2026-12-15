"""
Integration checks for obs-aw-autodoc fix → gh-aw-create-pr-from-issue.

Proves wrapper ↔ aw-resolve-agentic-assets ↔ lock input wiring, that the
compiled lock excludes top-level docs from protected-files, opens ready-for-review
PRs, and enforces a docs-only allowed-files allowlist. Does not invoke a live model.
"""

from __future__ import annotations

import json
import pathlib
import sys

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts"))

WRAPPER_BASENAME = "obs-aw-autodoc.yml"
LOCK_BASENAME = "gh-aw-create-pr-from-issue.lock.yml"
RESOLVE_JOB = "resolve-apm-assets-fix"
FIX_JOB = "fix"

WRAPPER_PATH = _root / ".github" / "workflows" / WRAPPER_BASENAME
LOCK_PATH = _root / ".github" / "workflows" / LOCK_BASENAME
SOURCE_PATH = _root / ".github" / "workflows" / "gh-aw-create-pr-from-issue.md"

_DOCS_EXCLUDES = (
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
)
_ALLOWED_FILE_PATTERNS = (
    "*.md",
    "**/*.md",
    "*.adoc",
    "**/*.adoc",
    "*.asciidoc",
    "**/*.asciidoc",
    "*.rst",
    "**/*.rst",
)
_MINIMAL_LOCK_INPUTS = frozenset(
    {"additional-instructions", "model", "target-issue-number"}
)
_EXPECTED_FIX_MODEL = (
    "${{ fromJSON(needs.resolve-apm-assets-fix.outputs.resolved-inputs-json)."
    "model || 'gpt-5.3-codex' }}"
)
_EXPECTED_AUDIT_MODEL = (
    "${{ fromJSON(needs.resolve-apm-assets-audit.outputs.resolved-inputs-json)."
    "model || 'gpt-5.3-codex' }}"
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


def _first_safe_outputs_config(lock_text: str) -> dict:
    """Parse the first GH_AW_SAFE_OUTPUTS_CONFIG double-quoted JSON scalar.

    Avoid non-greedy ``{.*?}`` regexes: values can contain ``}`` (for example
    ``${GH_AW_INPUT_TARGET_ISSUE_NUMBER}``). Take the YAML line's quoted
    scalar and unicode-unescape it instead.
    """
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


class TestAutodocCreatePrWrapperLockWiring:
    """Static contract: autodoc fix maps resolve outputs onto the in-repo lock."""

    def test_resolve_job_targets_wrapper_basename(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        resolve_job = wrapper["jobs"][RESOLVE_JOB]
        assert resolve_job["uses"].endswith("aw-resolve-agentic-assets.yml"), (
            f"unexpected resolve uses: {resolve_job['uses']!r}"
        )
        assert resolve_job["with"]["workflow-basename"] == WRAPPER_BASENAME
        assert "platform-additional-instructions" not in (resolve_job.get("with") or {})

    def test_audit_resolve_gates_e2e_platform_text_on_mode_flag(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        audit_resolve = wrapper["jobs"]["resolve-apm-assets-audit"]
        platform = (audit_resolve.get("with") or {}).get(
            "platform-additional-instructions"
        )
        assert isinstance(platform, str)
        assert "inputs.e2e-autodoc-mode" in platform
        assert "E2E_AUTODOC_MODE=true" in platform
        assert "docs/testing/fixtures/e2e-autodoc-bait.md" in platform
        assert "After one successful create_issue, stop" in platform
        assert "report_incomplete" in platform
        assert "e2e-additional-instructions" not in wrapper.get("on", {}).get(
            "workflow_call", {}
        ).get("inputs", {})

    def test_fix_path_runs_when_audit_created_issue_despite_audit_failure(
        self,
    ) -> None:
        """Issue handoff must not require audit job success.

        When docs-patrol conclusion fails after a successful create_issue
        (for example report_incomplete on quota), fix must still run.
        """
        wrapper = _load_yaml(WRAPPER_PATH)
        for job_id in (RESOLVE_JOB, FIX_JOB, "finalize-pr"):
            if_expr = " ".join(str(wrapper["jobs"][job_id].get("if") or "").split())
            assert "always()" in if_expr, f"{job_id} must use always()"
            assert "!cancelled()" in if_expr, f"{job_id} must use !cancelled()"
        for job_id in (RESOLVE_JOB, FIX_JOB):
            if_expr = " ".join(str(wrapper["jobs"][job_id].get("if") or "").split())
            assert "needs.audit.outputs.created_issue_number" in if_expr
            assert "needs.audit.result" not in if_expr, (
                f"{job_id} must not require needs.audit.result == success"
            )
        for job_id in ("notify-fix-failure", "notify-no-pr"):
            if_expr = " ".join(str(wrapper["jobs"][job_id].get("if") or "").split())
            assert "always()" in if_expr
            assert "!cancelled()" in if_expr
            assert "needs.audit.result" not in if_expr, (
                f"{job_id} must notify from created_issue_number, not audit success"
            )

    def test_fix_job_passes_minimal_inputs_to_in_repo_lock(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(LOCK_PATH)
        fix = wrapper["jobs"][FIX_JOB]
        with_block = fix.get("with") or {}

        uses = fix["uses"]
        assert isinstance(uses, str)
        assert uses.startswith(
            ("elastic/oblt-aw/.github/workflows/", "./.github/workflows/")
        ), (
            f"{FIX_JOB} must call in-repo lock via absolute elastic/oblt-aw or "
            f"relative ./ path (got {uses!r}; rollback to elastic/ai-github-actions "
            "must fail)"
        )
        assert LOCK_BASENAME in uses, f"{FIX_JOB} must call in-repo {LOCK_BASENAME}"
        needs = fix.get("needs") or []
        if isinstance(needs, str):
            needs = [needs]
        assert RESOLVE_JOB in needs, (
            f"{FIX_JOB} must need {RESOLVE_JOB} so needs.*.outputs resolve at runtime"
        )
        assert "prepare-fix-instructions" not in wrapper["jobs"], (
            "create-pr must read the audit issue via MCP; do not inject issue "
            "bodies through prepare-fix-instructions / additional-instructions"
        )
        assert (
            with_block.get("additional-instructions")
            == "${{ needs.resolve-apm-assets-fix.outputs.resolved-additional-instructions }}"
        )
        assert (
            with_block.get("target-issue-number")
            == "${{ needs.audit.outputs.created_issue_number }}"
        )
        assert "draft-prs" not in with_block
        assert "report-failure-as-issue" not in with_block
        assert with_block.get("model") == _EXPECTED_FIX_MODEL

        lock_inputs = set(_lock_workflow_call_inputs(lock))
        # Compiler may inject aw_context; require the preserved autodoc inputs and
        # reject the simplified-away surface.
        assert _MINIMAL_LOCK_INPUTS <= lock_inputs, (
            f"lock inputs missing {_MINIMAL_LOCK_INPUTS - lock_inputs}"
        )
        for dropped in (
            "draft-prs",
            "messages-footer",
            "prompt",
            "report-failure-as-issue",
            "setup-commands",
        ):
            assert dropped not in lock_inputs, (
                f"lock must not expose simplified-away input {dropped!r}"
            )


class TestCreatePrSafeOutputPolicy:
    def test_source_overrides_min_integrity_none_for_bot_audit_issues(self) -> None:
        source = SOURCE_PATH.read_text(encoding="utf-8")
        assert "min-integrity: none" in source, (
            "create-pr-from-issue must set tools.github.min-integrity: none so "
            "github-actions[bot] audit issues are readable (DIFC tags them "
            "none:public despite trusted-users; temporary until DIFC honors "
            "trusted-users for bot-authored issues)"
        )
        assert "Trusted autodoc audit issue handoff" not in source
        assert "prepare-fix-instructions" not in source

    def test_compiled_lock_ready_for_review_docs_allowlist_and_excludes(self) -> None:
        assert LOCK_PATH.is_file(), f"missing compiled lock {LOCK_PATH}"
        assert SOURCE_PATH.is_file(), f"missing source {SOURCE_PATH}"
        lock_text = LOCK_PATH.read_text(encoding="utf-8")
        assert "GH_AW_GITHUB_MIN_INTEGRITY: 'none'" in lock_text, (
            "compiled lock must set GH_AW_GITHUB_MIN_INTEGRITY to none "
            "(create-pr must read github-actions[bot] audit issues via MCP)"
        )
        assert "Trusted autodoc audit issue handoff" not in lock_text
        cfg = _first_safe_outputs_config(lock_text)
        create_pr = cfg.get("create_pull_request") or {}
        assert isinstance(create_pr, dict)
        assert create_pr.get("draft") is False, (
            "create_pull_request.draft must be false in compiled lock "
            f"(got {create_pr.get('draft')!r}; autodoc opens PRs ready for review)"
        )
        patch_format = create_pr.get("patch_format") or create_pr.get("patch-format")
        assert patch_format == "bundle", (
            "create_pull_request.patch_format must be bundle in compiled lock "
            f"(got {patch_format!r})"
        )
        # Compiler maps github-token-for-extra-empty-commit onto the handler
        # env GH_AW_CI_TRIGGER_TOKEN (not into SAFE_OUTPUTS_CONFIG JSON).
        lock_text = LOCK_PATH.read_text(encoding="utf-8")
        assert (
            "GH_AW_CI_TRIGGER_TOKEN: ${{ secrets.EXTRA_COMMIT_GITHUB_TOKEN }}"
            in lock_text
        ), (
            "handler must map GH_AW_CI_TRIGGER_TOKEN from EXTRA_COMMIT_GITHUB_TOKEN "
            "(top-level create-pull-request shadows the fragment; field must be "
            "re-declared on the source mapping)"
        )
        allowed = create_pr.get("allowed_files") or create_pr.get("allowed-files") or []
        assert isinstance(allowed, list), (
            f"create_pull_request.allowed_files must be a list (got {type(allowed)!r})"
        )
        assert set(allowed) == set(_ALLOWED_FILE_PATTERNS), (
            "allowed_files must match the docs-only exclusive allowlist "
            f"(got {sorted(allowed)!r})"
        )
        policy = create_pr.get("protected_files_policy")
        assert policy in ("request_review", "request-review"), (
            f"unexpected protected_files_policy: {policy!r}"
        )
        protected = set(create_pr.get("protected_files") or [])
        for name in _DOCS_EXCLUDES:
            assert name not in protected, (
                f"{name} must be excluded from protected_files (got it listed)"
            )
        # Remaining protected paths stay gated (do not unlock everything).
        assert protected, "protected_files list must remain non-empty after excludes"


class TestAutodocInvocationConcurrencyWiring:
    """Static contract: schedule E2E invocation id reaches docs-patrol concurrency."""

    def test_schedule_and_autodoc_forward_invocation_id_to_docs_patrol(self) -> None:
        trigger = _load_yaml(
            _root / ".github" / "workflows" / "e2e-trigger-obs-aw-schedule.yml"
        )
        schedule = _load_yaml(
            _root / ".github" / "workflows" / "obs-aw-event-schedule.yml"
        )
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(
            _root / ".github" / "workflows" / "gh-aw-docs-patrol.lock.yml"
        )

        trigger_inputs = (
            _workflow_on_block(trigger).get("workflow_dispatch") or {}
        ).get("inputs") or {}
        assert "e2e-invocation-id" in trigger_inputs
        trigger_with = trigger["jobs"]["run-obs-aw-schedule"].get("with") or {}
        assert (
            trigger_with.get("e2e-invocation-id")
            == "${{ github.event.inputs.e2e-invocation-id }}"
        )

        schedule_inputs = (_workflow_on_block(schedule).get("workflow_call") or {}).get(
            "inputs"
        ) or {}
        assert "e2e-invocation-id" in schedule_inputs
        autodoc_call = schedule["jobs"]["autodoc"].get("with") or {}
        assert (
            autodoc_call.get("e2e-invocation-id") == "${{ inputs.e2e-invocation-id }}"
        )

        wrapper_inputs = (_workflow_on_block(wrapper).get("workflow_call") or {}).get(
            "inputs"
        ) or {}
        assert "e2e-invocation-id" in wrapper_inputs
        audit_with = wrapper["jobs"]["audit"].get("with") or {}
        assert audit_with.get("e2e-invocation-id") == "${{ inputs.e2e-invocation-id }}"
        assert audit_with.get("model") == _EXPECTED_AUDIT_MODEL
        assert "gh-aw-docs-patrol.lock.yml" in str(wrapper["jobs"]["audit"]["uses"])

        lock_call_inputs = (_workflow_on_block(lock).get("workflow_call") or {}).get(
            "inputs"
        ) or {}
        assert "e2e-invocation-id" in lock_call_inputs
        assert "model" in lock_call_inputs
        concurrency = lock.get("concurrency") or {}
        group = str(concurrency.get("group") or "")
        assert "inputs.e2e-invocation-id || 'prod'" in group, (
            "docs-patrol must isolate concurrency by invocation id with prod fallback "
            f"(got {group!r})"
        )
        assert concurrency.get("cancel-in-progress") is True

    def test_distinct_invocation_ids_imply_distinct_concurrency_groups(self) -> None:
        """Document the expression shape used for parallel E2E isolation."""
        lock = _load_yaml(
            _root / ".github" / "workflows" / "gh-aw-docs-patrol.lock.yml"
        )
        group = str((lock.get("concurrency") or {}).get("group") or "")
        # Empty id → prod (shared cancel). Non-empty ids → distinct groups.
        assert "|| 'prod'" in group
        assert "e2e-invocation-id" in group


class TestAutodocNotifyNoPr:
    def test_wrapper_notifies_on_success_without_pr(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        jobs = wrapper["jobs"]
        assert "notify-no-pr" in jobs, (
            "obs-aw-autodoc must notify when fix succeeds with empty created_pr_number "
            "(parity with issue/security/RNAI fixers)"
        )
        notify = jobs["notify-no-pr"]
        assert notify.get("needs") == ["audit", "fix"] or set(
            notify.get("needs") or []
        ) >= {
            "audit",
            "fix",
        }
        condition = str(notify.get("if") or "")
        assert "needs.fix.result == 'success'" in condition
        assert "created_pr_number == ''" in condition
        assert "notify-fix-failure" in jobs
        failure_if = str(jobs["notify-fix-failure"].get("if") or "")
        assert "needs.fix.result == 'failure'" in failure_if
