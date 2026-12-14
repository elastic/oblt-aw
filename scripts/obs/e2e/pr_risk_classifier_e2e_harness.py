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

"""Live E2E harness for obs:pr-risk-classifier (fail-closed empty-definitions path).

Creates an ephemeral same-repo draft PR authored as the Vault app, with no
consumer risk-level Markdown on the default branch. Waits for the
``highest-risk-comment`` leaf (and ``reconcile-labels``) on the
``trigger-obs-aw-pull-request.yml`` caller run, then records the highest-risk
verdict comment, the model job being skipped, and that no Automerge trigger
label was applied. Always closes the fixture PR and deletes its branch.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parents[2]
_E2E_DIR = Path(__file__).resolve().parent
for _path in (_E2E_DIR, _SCRIPTS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import automerge_vm_images_e2e_harness as automerge
import dependency_review_e2e_harness as dr
import e2e_fixture_pr
import estc_pr_buildkite_detective_e2e_harness as estc

WORKFLOW_ID = "obs:pr-risk-classifier"
DEFAULT_CONFIG = Path("config/obs/e2e-pr-risk-classifier.json")
FIXTURE_LABEL = "e2e:pr-risk-classifier"
# Must equal the event-orchestrator skip ``startsWith`` (including trailing ``/``).
FIXTURE_BRANCH_PREFIX = "e2e/pr-risk-classifier/"
FIXTURE_FILE_DIR = "testdata/e2e-fixtures/pr-risk-classifier"
ALLOWED_AUTHOR = "elastic-vault-github-plugin-prod[bot]"
MERGE_READY_LABEL = "oblt-aw/ai/merge-ready"
# Labels that would arm Automerge; none may be present on the fail-closed path.
FORBIDDEN_TRIGGER_LABELS = (MERGE_READY_LABEL,)

HIGHEST_DEFAULT_MARKER = "<!-- obs-aw-pr-risk-classifier:highest-default -->"
VERDICT_MARKER = "---pr-risk-classifier:verdict---"
VERDICT_END_MARKER = "---/pr-risk-classifier:verdict---"
COMMENT_MARKERS = (HIGHEST_DEFAULT_MARKER, VERDICT_MARKER, VERDICT_END_MARKER)
# Publishers of the wrapper ``highest-risk-comment`` job (not every [bot]).
TRUSTED_VERDICT_COMMENT_ACTORS = frozenset(
    {
        "elastic-vault-github-plugin-prod[bot]",
        "github-actions[bot]",
    }
)

# Leaf jobs under the nested wrapper call on the caller run
# (``run-obs-aw-pull-request / pr-risk-classifier / <job>``). With no risk
# definitions the model reusable call is skipped before expanding
# ``/ conclusion``; executed runs still match the conclusion leaf.
HIGHEST_RISK_LEAF_SUFFIX = " / pr-risk-classifier / highest-risk-comment"
RECONCILE_LABELS_LEAF_SUFFIX = " / pr-risk-classifier / reconcile-labels"
MODEL_CALL_SUFFIX = " / pr-risk-classifier / pr-risk-classifier"
MODEL_LEAF_SUFFIX = " / pr-risk-classifier / pr-risk-classifier / conclusion"

# Every one of these must be true in case.json; reject before any mutation.
REQUIRED_TRUE_TRIGGER_KEYS = (
    "require_open_pr",
    "force_empty_risk_defs",
    "require_allowed_pr_author",
    "wait_pr_risk_classifier",
)

# Re-export shared helpers for unit tests / callers.
_trigger_bool = dr._trigger_bool
load_e2e_config = dr.load_e2e_config
_load_json = dr._load_json
_utc_now = dr._utc_now
delete_fixture_branch = dr.delete_fixture_branch
fixture_branch_exists = dr.fixture_branch_exists
rest_pr_author_login = automerge.rest_pr_author_login
dashboard_enables_all = automerge.dashboard_enables_all
list_pr_trigger_runs = automerge.list_pr_trigger_runs


def _leaf_match(
    run_detail: dict[str, Any] | None, suffix: str
) -> tuple[str, str] | None:
    return automerge._job_match_by_exact_or_suffix(
        run_detail, endswith_suffixes=(suffix,)
    )


def _leaf_match_including_skipped(
    run_detail: dict[str, Any] | None, suffix: str
) -> tuple[str, str] | None:
    """Return ``(job_name, conclusion)`` including an explicit ``skipped`` leaf.

    Empty conclusions stay unknown (``None``). Prefer a non-skipped match when
    both a skipped parent/rename and a later executed leaf exist.
    """
    if not run_detail:
        return None
    needle = suffix.lower()
    skipped: tuple[str, str] | None = None
    for job in run_detail.get("jobs") or []:
        raw_name = str(job.get("name") or "")
        if not raw_name.lower().endswith(needle):
            continue
        conclusion = (job.get("conclusion") or "").lower()
        if conclusion == "":
            continue
        if conclusion == "skipped":
            if skipped is None:
                skipped = (raw_name, "skipped")
            continue
        return (raw_name, conclusion)
    return skipped


def highest_risk_job_conclusion(run_detail: dict[str, Any] | None) -> str | None:
    match = _leaf_match(run_detail, HIGHEST_RISK_LEAF_SUFFIX)
    return match[1] if match else None


def highest_risk_matched_job_name(run_detail: dict[str, Any] | None) -> str | None:
    match = _leaf_match(run_detail, HIGHEST_RISK_LEAF_SUFFIX)
    return match[0] if match else None


def highest_risk_job_executed(run_detail: dict[str, Any] | None) -> bool:
    return highest_risk_job_conclusion(run_detail) == "success"


def reconcile_labels_job_conclusion(run_detail: dict[str, Any] | None) -> str | None:
    match = _leaf_match(run_detail, RECONCILE_LABELS_LEAF_SUFFIX)
    return match[1] if match else None


def reconcile_labels_matched_job_name(run_detail: dict[str, Any] | None) -> str | None:
    match = _leaf_match(run_detail, RECONCILE_LABELS_LEAF_SUFFIX)
    return match[0] if match else None


def model_job_match(
    run_detail: dict[str, Any] | None,
) -> tuple[str, str] | None:
    """Identity + conclusion for the model lock (executed leaf or skipped call).

    Prefer a non-skipped ``… / conclusion`` leaf. When the reusable call is
    skipped before expansion, GitHub reports the caller job (no ``/ conclusion``
    child) — match that exact skipped call name.
    """
    if not run_detail:
        return None
    call_needle = MODEL_CALL_SUFFIX.lower()
    leaf_needle = MODEL_LEAF_SUFFIX.lower()
    skipped_leaf: tuple[str, str] | None = None
    skipped_call: tuple[str, str] | None = None
    for job in run_detail.get("jobs") or []:
        raw_name = str(job.get("name") or "")
        name = raw_name.lower()
        conclusion = (job.get("conclusion") or "").lower()
        if conclusion == "":
            continue
        if name.endswith(leaf_needle):
            if conclusion == "skipped":
                if skipped_leaf is None:
                    skipped_leaf = (raw_name, "skipped")
                continue
            return (raw_name, conclusion)
        if name.endswith(call_needle) and not name.endswith(leaf_needle):
            if conclusion == "skipped":
                if skipped_call is None:
                    skipped_call = (raw_name, "skipped")
                continue
            if skipped_call is None:
                skipped_call = (raw_name, conclusion)
    return skipped_call or skipped_leaf


def model_job_matched_name(run_detail: dict[str, Any] | None) -> str | None:
    """Display name of the model lock leaf (executed or explicitly skipped)."""
    match = model_job_match(run_detail)
    return match[0] if match else None


def model_job_conclusion(run_detail: dict[str, Any] | None) -> str | None:
    """Conclusion of the model lock leaf; ``None`` when the leaf is absent."""
    match = model_job_match(run_detail)
    return match[1] if match else None


def model_job_executed(run_detail: dict[str, Any] | None) -> bool:
    """True only when the model leaf ran to a non-skipped conclusion."""
    conclusion = model_job_conclusion(run_detail)
    return conclusion is not None and conclusion != "skipped"


def route_ready(run_detail: dict[str, Any] | None) -> bool:
    """Both named leaves finished successfully (not skipped, not substituted)."""
    return (
        highest_risk_job_executed(run_detail)
        and reconcile_labels_job_conclusion(run_detail) == "success"
    )


def required_dashboard_ids(cfg: dict[str, Any]) -> list[str]:
    raw = cfg.get("required_dashboard_ids") or [WORKFLOW_ID]
    if not isinstance(raw, list) or not raw:
        raise RuntimeError("required_dashboard_ids must be a non-empty list")
    ids = [str(item).strip() for item in raw if str(item).strip()]
    if WORKFLOW_ID not in ids:
        raise RuntimeError(f"required_dashboard_ids must include {WORKFLOW_ID!r}")
    return ids


def normalize_fixture_branch_prefix(raw: str | None) -> str:
    """Return the exact event-guard prefix (``startsWith`` incl. trailing ``/``)."""
    branch_prefix = str(raw or FIXTURE_BRANCH_PREFIX).strip() or FIXTURE_BRANCH_PREFIX
    if not branch_prefix.endswith("/"):
        branch_prefix = f"{branch_prefix}/"
    if branch_prefix != FIXTURE_BRANCH_PREFIX:
        raise RuntimeError(
            f"e2e_pr.branch_prefix {branch_prefix!r} must equal "
            f"{FIXTURE_BRANCH_PREFIX!r} (exact event-guard prefix, including '/')"
        )
    return branch_prefix


def validate_e2e_pr_config(cfg: dict[str, Any]) -> tuple[str, str]:
    """Validate fixture label/prefix and author before any remote mutation."""
    e2e = cfg.get("e2e_pr") or {}
    label = str(e2e.get("label") or FIXTURE_LABEL).strip() or FIXTURE_LABEL
    if label != FIXTURE_LABEL:
        raise RuntimeError(
            f"e2e_pr.label {label!r} must be {FIXTURE_LABEL!r} "
            "(event skip guards require the canonical fixture label)."
        )
    prefix = normalize_fixture_branch_prefix(str(e2e.get("branch_prefix") or ""))
    author = str(cfg.get("allowed_pr_author") or ALLOWED_AUTHOR)
    if author != ALLOWED_AUTHOR:
        raise RuntimeError(
            f"allowed_pr_author {author!r} must be {ALLOWED_AUTHOR!r} "
            "(canonical Vault bot identity)."
        )
    return label, prefix


def ensure_label(repo: str, label: str) -> None:
    """Create the label if missing; fail closed on unexpected errors."""
    proc = subprocess.run(
        [
            "gh",
            "label",
            "create",
            label,
            "--repo",
            repo,
            "--description",
            "E2E fixture for obs:pr-risk-classifier",
            "--color",
            "D93F0B",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        return
    combined = f"{proc.stderr or ''}{proc.stdout or ''}".lower()
    if "already exists" in combined:
        return
    raise RuntimeError(
        f"Failed to ensure label {label!r} on {repo}: "
        f"{(proc.stderr or proc.stdout or '').strip() or f'exit {proc.returncode}'}"
    )


def assert_no_consumer_risk_defs(repo: str, default_branch: str) -> None:
    """Fail closed unless the default branch has no consumer risk-level config.

    The live case needs the empty-definitions path. A consumer ``apm.yml`` that
    mentions ``pr-risk-classifier`` could resolve instruction layers and route
    to the model job instead of the highest-risk comment job.
    """
    proc = subprocess.run(
        ["gh", "api", f"repos/{repo}/contents/apm.yml?ref={default_branch}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        combined = f"{proc.stderr or ''}{proc.stdout or ''}".lower()
        if "404" in combined or "not found" in combined:
            return
        raise RuntimeError(
            f"Failed to read apm.yml on {default_branch}: "
            f"{(proc.stderr or proc.stdout or '').strip() or f'exit {proc.returncode}'}"
        )
    payload = json.loads(proc.stdout)
    text = base64.b64decode(str(payload.get("content") or "")).decode(
        "utf-8", errors="replace"
    )
    if "pr-risk-classifier" in text:
        raise RuntimeError(
            f"apm.yml on {default_branch} configures pr-risk-classifier; the "
            "empty-risk-definitions E2E requires no consumer risk-level Markdown."
        )


def cleanup_fixture_pr(repo: str, pr_number: int, branch: str | None) -> dict[str, Any]:
    """Close the fixture PR, delete its branch, and return absence evidence."""
    close = subprocess.run(
        [
            "gh",
            "pr",
            "close",
            str(pr_number),
            "--repo",
            repo,
            "--delete-branch",
            "--comment",
            "Closing ephemeral obs:pr-risk-classifier E2E fixture PR.",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if close.returncode != 0:
        combined = f"{close.stderr or ''}{close.stdout or ''}".lower()
        if "already closed" not in combined and "not open" not in combined:
            raise RuntimeError(
                f"Failed to close fixture PR #{pr_number}: "
                f"{(close.stderr or close.stdout or '').strip() or f'exit {close.returncode}'}"
            )
        if branch:
            delete_fixture_branch(repo, branch)
    state = (
        str(
            estc.gh_json(
                ["pr", "view", str(pr_number), "--repo", repo, "--json", "state"]
            ).get("state")
            or ""
        )
        .strip()
        .upper()
    )
    if state != "CLOSED":
        raise RuntimeError(f"Fixture PR #{pr_number} state is {state!r}, not CLOSED")
    branch_absent = True
    if branch:
        if fixture_branch_exists(repo, branch):
            raise RuntimeError(
                f"Fixture branch {branch!r} still exists after closing PR #{pr_number}"
            )
    else:
        branch_absent = False
    return {"pr_closed": True, "branch_absent": branch_absent}


def create_fixture_pr(
    repo: str,
    cfg: dict[str, Any],
    *,
    run_id: str,
    on_progress: Callable[[str, Any], None] | None = None,
) -> dict[str, Any]:
    """Create a same-repo draft PR that adds one fixture file (no risk defs)."""
    label, branch_prefix = validate_e2e_pr_config(cfg)
    e2e = cfg.get("e2e_pr") or {}
    branch = f"{branch_prefix}{run_id}"
    ensure_label(repo, label)
    default_branch = estc.gh_text(
        [
            "repo",
            "view",
            repo,
            "--json",
            "defaultBranchRef",
            "-q",
            ".defaultBranchRef.name",
        ]
    ).strip()
    assert_no_consumer_risk_defs(repo, default_branch)
    base_sha = estc.gh_text(
        ["api", f"repos/{repo}/git/ref/heads/{default_branch}", "--jq", ".object.sha"]
    ).strip()

    created_branch: str | None = None
    created_pr: int | None = None
    try:
        estc.gh_json(
            [
                "api",
                "--method",
                "POST",
                f"repos/{repo}/git/refs",
                "-f",
                f"ref=refs/heads/{branch}",
                "-f",
                f"sha={base_sha}",
            ]
        )
        created_branch = branch
        if on_progress:
            on_progress("branch", branch)
        fixture_path = f"{FIXTURE_FILE_DIR}/{run_id}.md"
        commit_sha = estc.put_branch_file(
            repo,
            branch=branch,
            path=fixture_path,
            content=(
                "# E2E fixture for obs:pr-risk-classifier\n\n"
                f"Run: {run_id}\n\nEphemeral file; the fixture PR is closed after the run.\n"
            ),
            message="chore(e2e): add pr-risk-classifier fixture file",
        )
        if not commit_sha:
            raise RuntimeError("Fixture file commit produced no commit sha.")
        title = str(
            e2e.get("title_template")
            or "[e2e] PR risk classifier empty risk definitions"
        )
        body = str(e2e.get("body") or "").strip() or (
            "Ephemeral E2E fixture PR for obs:pr-risk-classifier."
        )
        repo_owner = repo.partition("/")[0]
        head_ref = f"{repo_owner}:{branch}" if repo_owner else branch
        # Draft avoids CODEOWNERS review requests; the route does not skip drafts.
        create = subprocess.run(
            [
                "gh",
                "pr",
                "create",
                "--repo",
                repo,
                "--base",
                default_branch,
                "--head",
                head_ref,
                "--title",
                title,
                "--body",
                body,
                "--label",
                label,
                "--draft",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        create_out = f"{create.stderr or ''}{create.stdout or ''}"
        if create.returncode != 0:
            raise RuntimeError(
                f"gh pr create failed: {(create.stderr or create.stdout or '').strip()}"
            )
        pr_number = estc._pr_number_from_gh_output(create.stdout or create_out)
        if pr_number is None:
            raise RuntimeError(f"Could not parse PR number from: {create_out}")
        created_pr = pr_number
        if on_progress:
            on_progress("pr_number", pr_number)
        e2e_fixture_pr.ensure_pr_is_draft(repo, pr_number)
        pr = estc.gh_json(
            [
                "pr",
                "view",
                str(pr_number),
                "--repo",
                repo,
                "--json",
                "number,url,headRefName,headRefOid,baseRefName,labels,state",
            ]
        )
        return {
            "number": int(pr["number"]),
            "url": pr.get("url"),
            "headRefName": pr.get("headRefName"),
            "headRefOid": pr.get("headRefOid") or commit_sha,
            "baseRefName": pr.get("baseRefName") or default_branch,
            "author_login": rest_pr_author_login(repo, pr_number),
            "labels": [
                lbl.get("name") for lbl in (pr.get("labels") or []) if lbl.get("name")
            ],
            "branch": branch,
            "commit_sha": commit_sha,
            "risk_defs_absent": True,
        }
    except (RuntimeError, OSError, TypeError, ValueError):
        if created_pr is not None:
            try:
                cleanup_fixture_pr(repo, created_pr, created_branch)
            except (RuntimeError, OSError, TypeError, ValueError) as rollback_exc:
                estc.log_error(
                    f"Rollback cleanup failed for partial fixture PR "
                    f"#{created_pr}: {rollback_exc}"
                )
        elif created_branch is not None:
            try:
                delete_fixture_branch(repo, created_branch)
            except (RuntimeError, OSError, TypeError, ValueError) as rollback_exc:
                estc.log_error(
                    f"Rollback delete failed for partial fixture branch "
                    f"{created_branch!r}: {rollback_exc}"
                )
        raise


def wait_for_route_run(
    repo: str,
    workflow_file: str,
    *,
    since: datetime,
    timeout_seconds: int,
    interval_seconds: int,
    exclude_run_ids: set[int],
    head_branch: str,
) -> dict[str, Any] | None:
    """Wait for a completed caller ``pull_request`` run where :func:`route_ready`.

    Polls the **caller** ``trigger-obs-aw-pull-request.yml`` (nested jobs are
    listed there), never ``obs-aw-event-pull-request.yml``.
    """
    excluded = set(exclude_run_ids)
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        for run in list_pr_trigger_runs(repo, workflow_file):
            run_id = int(run["databaseId"])
            if run_id in excluded:
                continue
            if estc._parse_gh_time(run["createdAt"]) < since:
                continue
            if (run.get("event") or "").lower() != "pull_request":
                continue
            if head_branch and (run.get("headBranch") or "") != head_branch:
                continue
            while time.time() < deadline:
                detail = estc.gh_json(
                    [
                        "run",
                        "view",
                        str(run_id),
                        "--repo",
                        repo,
                        "--json",
                        "databaseId,status,conclusion,url,jobs,createdAt,headSha,event,headBranch",
                    ]
                )
                if detail.get("status") != "completed":
                    time.sleep(interval_seconds)
                    continue
                if route_ready(detail):
                    return detail  # type: ignore[no-any-return]
                excluded.add(run_id)
                break
        time.sleep(interval_seconds)
    return None


def parse_verdict_comment(body: str) -> dict[str, Any] | None:
    """Return markers + fields from exactly one complete bounded verdict block."""
    markers_present = {marker: marker in body for marker in COMMENT_MARKERS}
    if not all(markers_present.values()):
        return None
    blocks: list[str] = []
    pos = 0
    while True:
        start = body.find(VERDICT_MARKER, pos)
        if start < 0:
            break
        end = body.find(VERDICT_END_MARKER, start + len(VERDICT_MARKER))
        if end < 0:
            break
        blocks.append(body[start + len(VERDICT_MARKER) : end])
        pos = end + len(VERDICT_END_MARKER)
    if len(blocks) != 1:
        return None
    block = blocks[0]
    # Full line values (not first token only) so annotated trails fail closed.
    risks = re.findall(r"(?im)^risk:\s*(.+)\s*$", block)
    eligibles = re.findall(r"(?im)^label_eligible:\s*(.+)\s*$", block)
    if len(risks) != 1 or len(eligibles) != 1:
        return None
    risk = risks[0].strip().lower()
    eligible = eligibles[0].strip().lower()
    if risk not in ("low", "medium", "high") or eligible not in ("true", "false"):
        return None
    return {
        "markers_present": markers_present,
        "verdict_risk": risk,
        "label_eligible": eligible == "true",
    }


def find_verdict_comment(
    repo: str, pr_number: int, *, since: datetime
) -> dict[str, Any] | None:
    trusted = {actor.lower() for actor in TRUSTED_VERDICT_COMMENT_ACTORS}
    for comment in estc._list_issue_comments(repo, pr_number):
        created_raw = comment.get("created_at") or comment.get("createdAt") or ""
        if not created_raw or estc._parse_gh_time(created_raw) < since:
            continue
        login_raw = (comment.get("user") or {}).get("login")
        login = login_raw.strip() if isinstance(login_raw, str) else ""
        if not login or login.lower() not in trusted:
            continue
        parsed = parse_verdict_comment(str(comment.get("body") or ""))
        if parsed is None:
            continue
        return {
            "id": comment.get("id"),
            "url": comment.get("html_url"),
            "user": login,
            "created_at": comment.get("created_at"),
            **parsed,
        }
    return None


def observed_labels(repo: str, pr_number: int) -> list[str]:
    pr = estc.gh_json(
        ["pr", "view", str(pr_number), "--repo", repo, "--json", "labels"]
    )
    return [
        str(item.get("name") or "")
        for item in ((pr or {}).get("labels") or [])
        if isinstance(item, dict) and item.get("name")
    ]


def _blocked(
    case: dict[str, Any],
    case_dir: Path,
    workflow_id: str,
    reason: str,
    *,
    run_url: str | None,
    **extra: Any,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {
        "workflow_id": workflow_id,
        "case_id": case.get("id", case_dir.name),
        "layer": "e2e",
        "mode": "live",
        "agent_invoked": False,
        "blocked": True,
        "block_reason": reason,
        "path_gates": {"dashboard_enabled": False},
        "run_url": run_url,
    }
    outcome.update(extra)
    return outcome


def validate_live_inputs(
    trigger: dict[str, Any], cfg: dict[str, Any]
) -> tuple[str | None, int, int]:
    """Validate every live precondition before any remote mutation.

    Returns ``(block_reason, timeout, interval)``; ``block_reason`` is ``None``
    when all required-true flags, polling values, and fixture config are valid.
    """
    for key in REQUIRED_TRUE_TRIGGER_KEYS:
        try:
            value = _trigger_bool(trigger, key, default=False)
        except TypeError as exc:
            return str(exc), 0, 0
        if not value:
            message = (
                f"Live E2E requires trigger.{key} to be true "
                "(rejected before any remote mutation)."
            )
            return message, 0, 0
    try:
        raw_timeout = cfg.get("poll_timeout_seconds")
        timeout = int(1800 if raw_timeout is None else raw_timeout)
        raw_interval = cfg.get("poll_interval_seconds")
        interval = int(20 if raw_interval is None else raw_interval)
    except (TypeError, ValueError) as exc:
        return f"poll_timeout_seconds / poll_interval_seconds invalid: {exc}", 0, 0
    if timeout <= 0:
        return "Live E2E requires config.poll_timeout_seconds > 0.", 0, 0
    if interval <= 0:
        return "Live E2E requires config.poll_interval_seconds > 0.", 0, 0
    try:
        validate_e2e_pr_config(cfg)
        required_dashboard_ids(cfg)
    except RuntimeError as exc:
        return str(exc), 0, 0
    return None, timeout, interval


def run_live_case(
    case_dir: Path,
    cfg: dict[str, Any],
    *,
    run_url: str | None = None,
) -> dict[str, Any]:
    case = _load_json(case_dir / "case.json")
    estc.require_case_mode(case, "live", case_id=str(case.get("id", case_dir.name)))
    trigger = case.get("trigger") or {}
    expectations = case.get("expectations") or {}
    repo = str(cfg.get("consumer_repo") or "elastic/oblt-aw")
    workflow_id = str(case.get("workflow_id") or cfg.get("workflow_id") or WORKFLOW_ID)
    workflow_file = str(
        cfg.get("pull_request_trigger_workflow_file")
        or "trigger-obs-aw-pull-request.yml"
    )

    # Fail closed: type-check and require-true every live flag (and polling /
    # fixture config) before the first remote call.
    reason, timeout, interval = validate_live_inputs(trigger, cfg)
    if reason is not None:
        return _blocked(
            case,
            case_dir,
            workflow_id,
            reason,
            run_url=run_url,
            expectations=expectations,
            trigger=trigger,
        )

    dash_ids = required_dashboard_ids(cfg)
    fixture_meta: dict[str, Any] = {
        "label": FIXTURE_LABEL,
        "branch_prefix": FIXTURE_BRANCH_PREFIX,
    }
    dashboard_ok = False
    pr_info: dict[str, Any] | None = None
    partial: dict[str, Any] = {}
    outcome: dict[str, Any] | None = None

    try:
        dashboard_ok, missing = dashboard_enables_all(repo, dash_ids)
        if expectations.get("dashboard_enabled") and not dashboard_ok:
            return _blocked(
                case,
                case_dir,
                workflow_id,
                (
                    f"Dashboard missing required ids on {repo}: {missing}. "
                    "Enable obs:pr-risk-classifier on the Control Plane "
                    "Dashboard, then re-run."
                ),
                run_url=run_url,
                path_gates={
                    "dashboard_enabled": False,
                    "missing_dashboard_ids": missing,
                },
                expectations=expectations,
            )

        run_id = os.environ.get("GITHUB_RUN_ID") or str(int(time.time()))
        since = _utc_now().replace(microsecond=0)
        known_run_ids = {
            int(run["databaseId"]) for run in list_pr_trigger_runs(repo, workflow_file)
        }

        pr_info = create_fixture_pr(
            repo, cfg, run_id=run_id, on_progress=partial.__setitem__
        )
        fixture_meta.update(
            {
                "pr_number": pr_info["number"],
                "pr_url": pr_info.get("url"),
                "branch": pr_info.get("branch"),
                "risk_defs_absent": pr_info.get("risk_defs_absent") is True,
            }
        )
        author = str(pr_info.get("author_login") or "")
        if author != ALLOWED_AUTHOR:
            raise RuntimeError(
                f"Fixture PR author is {author!r}, expected {ALLOWED_AUTHOR!r} "
                "(REST user.login). Run under GitHub Actions with Vault "
                "create-token using workflow-token-policy from config/e2e.json."
            )

        head_branch = str(pr_info.get("headRefName") or pr_info.get("branch") or "")
        estc.log_info(
            f"Waiting for pr-risk-classifier leaves on {workflow_file} "
            f"(PR #{pr_info['number']}, branch {head_branch})…"
        )
        route_run = wait_for_route_run(
            repo,
            workflow_file,
            since=since,
            timeout_seconds=timeout,
            interval_seconds=interval,
            exclude_run_ids=known_run_ids,
            head_branch=head_branch,
        )
        if route_run is None:
            raise TimeoutError(
                f"No successful highest-risk-comment + reconcile-labels leaves on "
                f"{workflow_file} within {timeout}s for PR #{pr_info['number']}."
            )

        comment = None
        deadline = time.time() + min(900, timeout)
        while comment is None:
            comment = find_verdict_comment(repo, int(pr_info["number"]), since=since)
            if comment is not None or time.time() >= deadline:
                break
            time.sleep(min(interval, max(0.0, deadline - time.time())))
        if comment is None:
            raise TimeoutError(
                f"No highest-risk verdict comment with markers {list(COMMENT_MARKERS)!r} "
                f"on PR #{pr_info['number']} within timeout."
            )

        labels = observed_labels(repo, int(pr_info["number"]))
        outcome = {
            "workflow_id": workflow_id,
            "case_id": case.get("id", case_dir.name),
            "layer": "e2e",
            "mode": "live",
            "agent_invoked": model_job_executed(route_run),
            "blocked": False,
            "consumer_repo": repo,
            "commit_sha": pr_info.get("commit_sha"),
            "pr_number": pr_info["number"],
            "pr_url": pr_info.get("url"),
            "pr_head_branch": head_branch,
            "pr_base_branch": pr_info.get("baseRefName"),
            "pr_author": author,
            "fixture": fixture_meta,
            "trigger": trigger,
            "pr_risk_classifier": {
                "run_seen": True,
                "job_executed": highest_risk_job_executed(route_run),
                "job_conclusion": highest_risk_job_conclusion(route_run),
                "matched_job_name": highest_risk_matched_job_name(route_run),
                "reconcile_job_conclusion": reconcile_labels_job_conclusion(route_run),
                "reconcile_matched_job_name": reconcile_labels_matched_job_name(
                    route_run
                ),
                "model_job_executed": model_job_executed(route_run),
                "model_job_conclusion": model_job_conclusion(route_run),
                "model_matched_job_name": model_job_matched_name(route_run),
                "run_id": route_run.get("databaseId"),
                "url": route_run.get("url"),
            },
            "pr_risk_classifier_comment": comment,
            "labels": {
                "observed": labels,
                "trigger_labels_applied": [
                    name for name in labels if name in FORBIDDEN_TRIGGER_LABELS
                ],
            },
            "path_gates": {
                "dashboard_enabled": dashboard_ok,
                "author_matches_allowed": author == ALLOWED_AUTHOR,
            },
            "expectations": expectations,
            "run_url": run_url,
            "harness_notes": [
                (
                    "Fail-closed path: no consumer risk-level Markdown → "
                    "highest-risk-comment leaf → high verdict comment, model "
                    "job skipped, reconcile-labels leaf, no Automerge trigger "
                    "label."
                ),
            ],
        }
    except (RuntimeError, TimeoutError, TypeError, ValueError, OSError) as exc:
        number = pr_info.get("number") if pr_info else partial.get("pr_number")
        if number is not None and "pr_number" not in fixture_meta:
            fixture_meta["pr_number"] = number
        if "branch" not in fixture_meta and partial.get("branch"):
            fixture_meta["branch"] = partial["branch"]
        outcome = _blocked(
            case,
            case_dir,
            workflow_id,
            str(exc),
            run_url=run_url,
            fixture=fixture_meta,
            expectations=expectations,
            trigger=trigger,
        )
        outcome["path_gates"] = {"dashboard_enabled": dashboard_ok}
        if pr_info is not None:
            outcome["pr_number"] = pr_info.get("number")
            outcome["commit_sha"] = pr_info.get("commit_sha")
            outcome["pr_url"] = pr_info.get("url")
    finally:
        if pr_info is not None:
            try:
                evidence = cleanup_fixture_pr(
                    repo,
                    int(pr_info["number"]),
                    str(pr_info.get("branch") or pr_info.get("headRefName") or "")
                    or None,
                )
                fixture_meta.update(evidence)
                fixture_meta["cleaned_up"] = (
                    evidence["pr_closed"] is True and evidence["branch_absent"] is True
                )
            except (RuntimeError, OSError, TypeError, ValueError) as cleanup_exc:
                estc.log_error(
                    f"Fixture PR cleanup failed for #{pr_info.get('number')}: "
                    f"{cleanup_exc}"
                )
                fixture_meta["cleanup_error"] = str(cleanup_exc)
                fixture_meta["cleaned_up"] = False

    if outcome is None:
        raise RuntimeError("Live E2E harness produced no outcome")
    outcome["fixture"] = fixture_meta
    # Fail closed: cleanup leaks must not leave a green live outcome.
    if fixture_meta.get("cleanup_error"):
        if not outcome.get("blocked"):
            outcome["blocked"] = True
            outcome["block_reason"] = (
                "Fixture PR cleanup failed after the live run: "
                f"{fixture_meta['cleanup_error']}"
            )
        elif "cleanup" not in str(outcome.get("block_reason") or "").lower():
            outcome["block_reason"] = (
                f"{outcome.get('block_reason')}; "
                f"cleanup also failed: {fixture_meta['cleanup_error']}"
            )
    return outcome


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run obs:pr-risk-classifier live E2E harness."
    )
    parser.add_argument("--case-id", default="empty-risk-defs-live")
    parser.add_argument(
        "--testdata-root",
        type=Path,
        default=Path("testdata/agentic/pr-risk-classifier"),
    )
    parser.add_argument("--config-path", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--outcome-path", type=Path, required=True)
    parser.add_argument("--run-url", default=os.environ.get("RUN_URL") or "")
    args = parser.parse_args(argv)

    cfg = load_e2e_config(args.config_path)
    case_dir = args.testdata_root / "cases" / args.case_id
    if not (case_dir / "case.json").is_file():
        raise SystemExit(f"Missing case.json under {case_dir}")

    args.outcome_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        outcome = run_live_case(case_dir, cfg, run_url=args.run_url or None)
    except (RuntimeError, TimeoutError, TypeError, ValueError, OSError) as exc:
        estc.log_error(str(exc))
        outcome = {
            "workflow_id": WORKFLOW_ID,
            "case_id": args.case_id,
            "layer": "e2e",
            "mode": "live",
            "agent_invoked": False,
            "blocked": True,
            "block_reason": str(exc),
            "path_gates": {"dashboard_enabled": False},
            "run_url": args.run_url or None,
        }

    args.outcome_path.write_text(
        json.dumps(outcome, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if outcome.get("blocked"):
        estc.log_error(str(outcome.get("block_reason") or "blocked"))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
