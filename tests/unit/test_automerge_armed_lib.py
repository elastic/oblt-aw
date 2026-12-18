"""Tests for scripts/obs/automerge_armed_lib.sh merge-error classifiers."""

from __future__ import annotations

import json
import os
import pathlib
import shlex
import subprocess
import textwrap

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "obs" / "automerge_armed_lib.sh"
ASSERT_SCRIPT = ROOT / "scripts" / "obs" / "assert_automerge_approved_review.sh"

_VALID_SHA = "0123456789abcdef0123456789abcdef01234567"
_OTHER_SHA_HEAD = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def _bash(function_call: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", f'source "{SCRIPT}" && {function_call}'],
        capture_output=True,
        text=True,
        check=False,
    )


def _bash_merge(
    function_call: str, *, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Source assert + armed helpers (squash merge needs require_pr_head_sha)."""
    return subprocess.run(
        [
            "bash",
            "-c",
            f'source "{ASSERT_SCRIPT}" && source "{SCRIPT}" && {function_call}',
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _install_fake_gh(tmp_path: pathlib.Path, script: str) -> dict[str, str]:
    gh_path = tmp_path / "gh"
    gh_path.write_text(textwrap.dedent(script), encoding="utf-8")
    gh_path.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    return env


def _call(function: str, *args: str) -> subprocess.CompletedProcess[str]:
    quoted = " ".join(shlex.quote(a) for a in args)
    return _bash(f"{function} {quoted}")


@pytest.mark.parametrize(
    "message",
    [
        (
            "Merge commits are not allowed on this repository. Required status check "
            '"ci / build" is pending.'
        ),
        "Pull Request is not mergeable: required status checks have not succeeded.",
        "GitHub Actions is awaiting status checks before merging.",
        "Required status checks are not yet complete.",
        "status checks have not passed yet",
        "Must be green before merging",
        "Blocked: something pending on the base branch",
    ],
)
def test_merge_error_is_pending_checks_matches_retryable(message: str) -> None:
    result = _call("automerge_merge_error_is_pending_checks", message)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "message",
    [
        "Pull Request is not mergeable",
        "Resource not accessible by integration",
        'Validation Failed: {"message":"Base branch was modified"}',
        "HTTP 405: Method Not Allowed",
        "Pull request is not open",
        "already been merged",
        "",
    ],
)
def test_merge_error_is_pending_checks_rejects_non_retryable(message: str) -> None:
    result = _call("automerge_merge_error_is_pending_checks", message)
    assert result.returncode == 1, result.stdout + result.stderr


@pytest.mark.parametrize(
    "message",
    [
        "Pull Request already been merged",
        "Error: This pull request has already been merged.",
    ],
)
def test_merge_error_is_already_merged_message_matches(message: str) -> None:
    result = _call("automerge_merge_error_is_already_merged_message", message)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "message",
    [
        "At least 1 approving review is required by reviewers with write access.",
        "Required reviewing from Code Owners is not satisfied.",
        "Waiting on code owner review from @elastic/team",
        "Pull request review required before merging",
        "Changes requested by a reviewer block merge",
    ],
)
def test_merge_error_is_review_required_matches(message: str) -> None:
    result = _call("automerge_merge_error_is_review_required", message)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "message",
    [
        "Required status checks have not succeeded.",
        "Resource not accessible by integration",
        "",
    ],
)
def test_merge_error_is_review_required_rejects_other(message: str) -> None:
    result = _call("automerge_merge_error_is_review_required", message)
    assert result.returncode == 1, result.stdout + result.stderr


@pytest.mark.parametrize(
    "message",
    [
        "Pull Request is not mergeable",
        "Pull request is closed",
        "required status check is pending",
        "",
    ],
)
def test_merge_error_is_already_merged_message_rejects_other(message: str) -> None:
    result = _call("automerge_merge_error_is_already_merged_message", message)
    assert result.returncode == 1, result.stdout + result.stderr


def test_armed_marker_line_accepts_40_hex_sha() -> None:
    result = _call("automerge_armed_marker_line", _VALID_SHA)
    assert result.returncode == 0
    assert result.stdout == f"<!-- obs-aw-automerge:armed sha={_VALID_SHA} -->"


@pytest.mark.parametrize(
    "sha",
    [
        "abc",
        "0123456789ABCDEF0123456789abcdef01234567",  # uppercase rejected
        "0123456789abcdef0123456789abcdef0123456",  # 39 hex
        "0123456789abcdef0123456789abcdef012345678",  # 41 hex
        "g123456789abcdef0123456789abcdef01234567",
    ],
)
def test_armed_marker_line_rejects_invalid_sha(sha: str) -> None:
    result = _call("automerge_armed_marker_line", sha)
    assert result.returncode == 1
    assert "expected 40-hex sha" in result.stderr


_OTHER_SHA = _OTHER_SHA_HEAD
_BOT = "github-actions[bot]"
_VAULT_BOT = "elastic-vault-github-plugin-prod[bot]"


def _armed_comments_json(
    *,
    first_sha: str,
    first_id: int,
    second_sha: str,
    second_id: int,
    first_login: str = _BOT,
    second_login: str = _BOT,
) -> str:
    """Two bot armed markers; first entry is intentionally a different head SHA."""
    return (
        "["
        f'{{"id":{first_id},"user":{{"login":"{first_login}"}},'
        f'"body":"<!-- obs-aw-automerge:armed sha={first_sha} -->\\n\\nold"}},'
        f'{{"id":{second_id},"user":{{"login":"{second_login}"}},'
        f'"body":"<!-- obs-aw-automerge:armed sha={second_sha} -->\\n\\ncurrent"}}'
        "]"
    )


def test_find_bot_armed_comment_id_matches_exact_sha_only() -> None:
    comments = _armed_comments_json(
        first_sha=_OTHER_SHA,
        first_id=101,
        second_sha=_VALID_SHA,
        second_id=202,
    )
    result = _call(
        "automerge_find_bot_armed_comment_id_from_json",
        comments,
        _VALID_SHA,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "202"


def test_find_bot_armed_comment_id_ignores_other_head_sha() -> None:
    """Must not return the first marker when selecting a newer head SHA."""
    comments = _armed_comments_json(
        first_sha=_OTHER_SHA,
        first_id=101,
        second_sha=_VALID_SHA,
        second_id=202,
    )
    result = _call(
        "automerge_find_bot_armed_comment_id_from_json",
        comments,
        _OTHER_SHA,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "101"


def test_find_bot_armed_comment_id_empty_when_sha_absent() -> None:
    missing = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    comments = _armed_comments_json(
        first_sha=_OTHER_SHA,
        first_id=101,
        second_sha=_VALID_SHA,
        second_id=202,
    )
    result = _call(
        "automerge_find_bot_armed_comment_id_from_json",
        comments,
        missing,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == ""


def test_find_bot_armed_comment_id_accepts_vault_author() -> None:
    comments = _armed_comments_json(
        first_sha=_OTHER_SHA,
        first_id=101,
        second_sha=_VALID_SHA,
        second_id=303,
        second_login=_VAULT_BOT,
    )
    result = _call(
        "automerge_find_bot_armed_comment_id_from_json",
        comments,
        _VALID_SHA,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "303"


def test_comments_armed_for_sha_accepts_vault_author() -> None:
    comments = (
        "["
        f'{{"id":303,"user":{{"login":"{_VAULT_BOT}"}},'
        f'"body":"<!-- obs-aw-automerge:armed sha={_VALID_SHA} -->\\n\\nfork arm"}}'
        "]"
    )
    result = _call("automerge_comments_armed_for_sha", comments, _VALID_SHA)
    assert result.returncode == 0


def test_find_bot_armed_comment_id_rejects_untrusted_author() -> None:
    comments = (
        "["
        f'{{"id":404,"user":{{"login":"random-user"}},'
        f'"body":"<!-- obs-aw-automerge:armed sha={_VALID_SHA} -->\\n\\nspoof"}}'
        "]"
    )
    result = _call(
        "automerge_find_bot_armed_comment_id_from_json",
        comments,
        _VALID_SHA,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == ""


_MERGE_READY_LABELS_JQ = '["oblt-aw/ai/merge-ready"]'
_EMPTY_LABELS_JQ = "[]"
_PR_AUTHOR = "github-actions[bot]"
_APPROVER = "elastic-vault-github-plugin-prod[bot]"


def _approved_reviews_json(*, head_sha: str = _VALID_SHA) -> str:
    return (
        "["
        f'{{"id":1,"state":"APPROVED","user":{{"login":"{_APPROVER}"}},'
        f'"commit_id":"{head_sha}"}}'
        "]"
    )


def _dismissed_after_approved_reviews_json(*, head_sha: str = _VALID_SHA) -> str:
    return (
        "["
        f'{{"id":1,"state":"APPROVED","user":{{"login":"{_APPROVER}"}},'
        f'"commit_id":"{head_sha}"}},'
        f'{{"id":2,"state":"DISMISSED","user":{{"login":"{_APPROVER}"}},'
        f'"commit_id":"{head_sha}"}}'
        "]"
    )


def _fake_gh_squash_script(
    *,
    head_sha: str,
    labels_json: str | None = _MERGE_READY_LABELS_JQ,
    labels_exit: int = 0,
    reviews_json: str | None = None,
    reviews_exit: int = 0,
    timeline_json: str | None = None,
    timeline_exit: int = 0,
    allow_merge: bool = True,
    merge_body: str = "",
    merge_exit: int = 0,
    auto_merge_json: str = "null",
    auto_merge_exit: int = 0,
) -> str:
    """Stub gh for head SHA, labels, reviews, timeline, and optional merge PUT."""
    if reviews_json is None:
        reviews_json = _approved_reviews_json(head_sha=head_sha)
    if timeline_json is None:
        timeline_json = (
            '[{"event":"labeled","label":{"name":"oblt-aw/ai/merge-ready"},'
            '"actor":{"login":"' + _APPROVER + '"}}]'
        )
    if allow_merge:
        merge_block = f"""\
        if [[ "$*" == *"pulls/"*"/merge"* ]]; then
          if [[ "$*" != *"sha={head_sha}"* ]]; then
            echo "merge must bind asserted sha; got: $*" >&2
            exit 2
          fi
          if [[ {merge_exit} -ne 0 ]]; then
            echo {shlex.quote(merge_body or "merge failed")} >&2
            exit {merge_exit}
          fi
          echo '{{"merged":true}}'
          exit 0
        fi
        """
    else:
        merge_block = """\
        if [[ "$*" == *"pulls/"*"/merge"* ]]; then
          echo "merge must not run: $*" >&2
          exit 99
        fi
        """
    labels_block = f"""\
        if [[ "$*" == *"--jq"* && "$*" == *".labels"* ]]; then
          if [[ {labels_exit} -ne 0 ]]; then
            echo "label api boom" >&2
            exit {labels_exit}
          fi
          printf '%s\\n' {shlex.quote(labels_json or "[]")}
          exit 0
        fi
        """
    reviews_block = f"""\
        if [[ "${{1:-}}" == "api" && "${{2:-}}" == *"/reviews"* ]]; then
          if [[ {reviews_exit} -ne 0 ]]; then
            echo "reviews api boom" >&2
            exit {reviews_exit}
          fi
          printf '%s\\n' {shlex.quote(reviews_json)}
          exit 0
        fi
        """
    timeline_block = f"""\
        if [[ "$*" == *"/timeline"* ]]; then
          if [[ {timeline_exit} -ne 0 ]]; then
            echo "timeline api boom" >&2
            exit {timeline_exit}
          fi
          printf '%s\\n' {shlex.quote(timeline_json)}
          exit 0
        fi
        """
    auto_merge_block = f"""\
        if [[ "$*" == *"--jq"* && "$*" == *".auto_merge"* ]]; then
          if [[ {auto_merge_exit} -ne 0 ]]; then
            echo "auto_merge api boom" >&2
            exit {auto_merge_exit}
          fi
          printf '%s\\n' {shlex.quote(auto_merge_json)}
          exit 0
        fi
        """
    pr_view_json = (
        "{"
        '"title":"Sync main into staging",'
        '"baseRefName":"staging",'
        '"headRefName":"sync/main-into-staging",'
        f'"author":{{"login":"{_PR_AUTHOR}"}},'
        '"labels":[{"name":"oblt-aw/ai/merge-ready"}]'
        "}"
    )
    return f"""\
        #!/usr/bin/env bash
        set -euo pipefail
        if [[ "$*" == *"--jq"* && "$*" == *".head.sha"* ]]; then
          printf '%s\\n' {head_sha}
          exit 0
        fi
        {auto_merge_block}
        if [[ "${{1:-}}" == "pr" && "${{2:-}}" == "view" && "$*" == *"--json"* ]]; then
          printf '%s\\n' {shlex.quote(pr_view_json)}
          exit 0
        fi
        {labels_block}
        {reviews_block}
        {timeline_block}
        {merge_block}
        echo "unexpected gh args: $*" >&2
        exit 99
        """


def _squash(sha: str = _VALID_SHA) -> str:
    return f"automerge_squash_merge_at_sha owner/repo 1 {sha} {shlex.quote(_PR_AUTHOR)}"


def test_squash_merge_at_sha_binds_expected_sha(tmp_path: pathlib.Path) -> None:
    """Merge PUT must include -f sha=<asserted>; head drift before merge fails closed."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(head_sha=_VALID_SHA, merge_body="", merge_exit=0),
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=merged" in result.stdout


def test_merge_at_sha_passes_configured_merge_method(tmp_path: pathlib.Path) -> None:
    """Optional 5th arg must reach gh api -f merge_method=."""
    seen = tmp_path / "merge-args.txt"
    reviews = _approved_reviews_json(head_sha=_VALID_SHA)
    timeline = (
        '[{"event":"labeled","label":{"name":"oblt-aw/ai/merge-ready"},'
        '"actor":{"login":"' + _APPROVER + '"}}]'
    )
    script = textwrap.dedent(
        """\
        #!/usr/bin/env bash
        set -euo pipefail
        if [[ "$*" == *"--jq"* && "$*" == *".head.sha"* ]]; then
          printf '%s\\n' __HEAD_SHA__
          exit 0
        fi
        if [[ "$*" == *"--jq"* && "$*" == *".labels"* ]]; then
          printf '%s\\n' __LABELS__
          exit 0
        fi
        if [[ "${1:-}" == "api" && "${2:-}" == *"/reviews"* ]]; then
          printf '%s\\n' __REVIEWS__
          exit 0
        fi
        if [[ "$*" == *"/timeline"* ]]; then
          printf '%s\\n' __TIMELINE__
          exit 0
        fi
        if [[ "$*" == *"pulls/"*"/merge"* ]]; then
          printf '%s\\n' "$*" > __SEEN__
          if [[ "$*" != *"merge_method=merge"* ]]; then
            echo "expected merge_method=merge; got: $*" >&2
            exit 2
          fi
          if [[ "$*" != *"sha=__HEAD_SHA__"* ]]; then
            echo "merge must bind asserted sha; got: $*" >&2
            exit 2
          fi
          echo '{"merged":true}'
          exit 0
        fi
        echo "unexpected gh args: $*" >&2
        exit 99
        """
    )
    script = (
        script.replace("__HEAD_SHA__", _VALID_SHA)
        .replace("__LABELS__", shlex.quote(_MERGE_READY_LABELS_JQ))
        .replace("__REVIEWS__", shlex.quote(reviews))
        .replace("__TIMELINE__", shlex.quote(timeline))
        .replace("__SEEN__", shlex.quote(str(seen)))
    )
    env = _install_fake_gh(tmp_path, script)
    result = _bash_merge(f"{_squash()} merge", env=env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "MERGE_RESULT=merged" in result.stdout
    assert "merge_method=merge" in seen.read_text(encoding="utf-8")


def test_merge_at_sha_rejects_invalid_merge_method(tmp_path: pathlib.Path) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(head_sha=_VALID_SHA, allow_merge=False),
    )
    result = _bash_merge(f"{_squash()} fast-forward", env=env)
    assert result.returncode == 1
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "Invalid merge method" in result.stderr


def test_merge_at_sha_reresolves_method_from_live_policy(
    tmp_path: pathlib.Path,
) -> None:
    """Unchanged head + label rule: live resolve must override verify squash hint."""
    import json

    seen = tmp_path / "merge-args.txt"
    policy = {
        "merge-method": {
            "default": "squash",
            "rules": [
                {
                    "when": {"trigger-labels": ["oblt-aw/ai/merge-ready"]},
                    "method": "merge",
                }
            ],
        }
    }
    reviews = _approved_reviews_json(head_sha=_VALID_SHA)
    timeline = (
        '[{"event":"labeled","label":{"name":"oblt-aw/ai/merge-ready"},'
        '"actor":{"login":"' + _APPROVER + '"}}]'
    )
    pr_view = json.dumps(
        {
            "title": "Bump left-pad",
            "baseRefName": "main",
            "headRefName": "dependabot/npm_and_yarn/left-pad-1.0.0",
            "author": {"login": _PR_AUTHOR},
            "labels": [{"name": "oblt-aw/ai/merge-ready"}],
        }
    )
    script = textwrap.dedent(
        """\
        #!/usr/bin/env bash
        set -euo pipefail
        if [[ "$*" == *"--jq"* && "$*" == *".head.sha"* ]]; then
          printf '%s\\n' __HEAD_SHA__
          exit 0
        fi
        if [[ "${1:-}" == "pr" && "${2:-}" == "view" && "$*" == *"--json"* ]]; then
          printf '%s\\n' __PR_VIEW__
          exit 0
        fi
        if [[ "$*" == *"--jq"* && "$*" == *".labels"* ]]; then
          printf '%s\\n' __LABELS__
          exit 0
        fi
        if [[ "${1:-}" == "api" && "${2:-}" == *"/reviews"* ]]; then
          printf '%s\\n' __REVIEWS__
          exit 0
        fi
        if [[ "$*" == *"/timeline"* ]]; then
          printf '%s\\n' __TIMELINE__
          exit 0
        fi
        if [[ "$*" == *"pulls/"*"/merge"* ]]; then
          printf '%s\\n' "$*" > __SEEN__
          if [[ "$*" != *"merge_method=merge"* ]]; then
            echo "expected live merge_method=merge; got: $*" >&2
            exit 2
          fi
          echo '{"merged":true}'
          exit 0
        fi
        echo "unexpected gh args: $*" >&2
        exit 99
        """
    )
    script = (
        script.replace("__HEAD_SHA__", _VALID_SHA)
        .replace("__PR_VIEW__", shlex.quote(pr_view))
        .replace("__LABELS__", shlex.quote(_MERGE_READY_LABELS_JQ))
        .replace("__REVIEWS__", shlex.quote(reviews))
        .replace("__TIMELINE__", shlex.quote(timeline))
        .replace("__SEEN__", shlex.quote(str(seen)))
    )
    env = _install_fake_gh(tmp_path, script)
    env["AUTOMERGE_POLICY_JSON"] = json.dumps(policy)
    env["AUTOMERGE_RESOLVE_MERGE_METHOD_CLI"] = str(
        ROOT / "scripts" / "resolve_merge_method_cli.py"
    )
    env["PYTHONPATH"] = str(ROOT / "scripts")
    # Verify-time hint was squash; live label rule must select merge.
    result = _bash_merge(f"{_squash()} squash", env=env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "MERGE_RESULT=merged" in result.stdout
    assert "merge_method=merge" in seen.read_text(encoding="utf-8")
    assert "Re-resolved merge method 'merge'" in result.stderr


def test_merge_at_sha_reresolves_normalizes_app_author_login(
    tmp_path: pathlib.Path,
) -> None:
    """GraphQL app/<slug> from gh pr view must match REST …[bot] author rules."""
    import json

    seen = tmp_path / "merge-args.txt"
    policy = {
        "merge-method": {
            "default": "squash",
            "rules": [
                {
                    "when": {"authors": ["github-actions[bot]"]},
                    "method": "merge",
                }
            ],
        }
    }
    reviews = _approved_reviews_json(head_sha=_VALID_SHA)
    timeline = (
        '[{"event":"labeled","label":{"name":"oblt-aw/ai/merge-ready"},'
        '"actor":{"login":"' + _APPROVER + '"}}]'
    )
    pr_view = json.dumps(
        {
            "title": "Sync main into staging",
            "baseRefName": "staging",
            "headRefName": "sync/main-into-staging",
            "author": {"login": "app/github-actions"},
            "labels": [{"name": "oblt-aw/ai/merge-ready"}],
        }
    )
    script = textwrap.dedent(
        """\
        #!/usr/bin/env bash
        set -euo pipefail
        if [[ "$*" == *"--jq"* && "$*" == *".head.sha"* ]]; then
          printf '%s\\n' __HEAD_SHA__
          exit 0
        fi
        if [[ "${1:-}" == "pr" && "${2:-}" == "view" && "$*" == *"--json"* ]]; then
          printf '%s\\n' __PR_VIEW__
          exit 0
        fi
        if [[ "$*" == *"--jq"* && "$*" == *".labels"* ]]; then
          printf '%s\\n' __LABELS__
          exit 0
        fi
        if [[ "${1:-}" == "api" && "${2:-}" == *"/reviews"* ]]; then
          printf '%s\\n' __REVIEWS__
          exit 0
        fi
        if [[ "$*" == *"/timeline"* ]]; then
          printf '%s\\n' __TIMELINE__
          exit 0
        fi
        if [[ "$*" == *"pulls/"*"/merge"* ]]; then
          printf '%s\\n' "$*" > __SEEN__
          if [[ "$*" != *"merge_method=merge"* ]]; then
            echo "expected merge_method=merge after app/ author norm; got: $*" >&2
            exit 2
          fi
          echo '{"merged":true}'
          exit 0
        fi
        echo "unexpected gh args: $*" >&2
        exit 99
        """
    )
    script = (
        script.replace("__HEAD_SHA__", _VALID_SHA)
        .replace("__PR_VIEW__", shlex.quote(pr_view))
        .replace("__LABELS__", shlex.quote(_MERGE_READY_LABELS_JQ))
        .replace("__REVIEWS__", shlex.quote(reviews))
        .replace("__TIMELINE__", shlex.quote(timeline))
        .replace("__SEEN__", shlex.quote(str(seen)))
    )
    env = _install_fake_gh(tmp_path, script)
    env["AUTOMERGE_POLICY_JSON"] = json.dumps(policy)
    env["AUTOMERGE_RESOLVE_MERGE_METHOD_CLI"] = str(
        ROOT / "scripts" / "resolve_merge_method_cli.py"
    )
    env["PYTHONPATH"] = str(ROOT / "scripts")
    result = _bash_merge(f"{_squash()} squash", env=env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "MERGE_RESULT=merged" in result.stdout
    assert "merge_method=merge" in seen.read_text(encoding="utf-8")


def test_squash_merge_at_sha_rejects_head_drift(tmp_path: pathlib.Path) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(head_sha=_OTHER_SHA_HEAD, allow_merge=False),
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "PR head moved" in result.stderr


def test_squash_merge_at_sha_pending_checks_is_not_ready(
    tmp_path: pathlib.Path,
) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            merge_body='required status check "ci" is pending',
            merge_exit=1,
        ),
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=not_ready" in result.stdout


def test_squash_merge_at_sha_skips_when_merge_ready_label_removed(
    tmp_path: pathlib.Path,
) -> None:
    """Unchanged head without merge-ready must not merge or arm."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            labels_json=_EMPTY_LABELS_JQ,
            allow_merge=False,
        ),
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=skipped" in result.stdout
    assert "Missing automerge trigger label" in result.stderr


def test_squash_merge_at_sha_skips_when_only_unrelated_labels_remain(
    tmp_path: pathlib.Path,
) -> None:
    """Non-trigger labels must not satisfy the live opt-in gate (jq index rebinding)."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            labels_json='["unrelated","also-not-a-trigger"]',
            allow_merge=False,
        ),
    )
    env["AUTOMERGE_TRIGGER_LABELS_JSON"] = (
        '["nightshift:risk-low","oblt-aw/ai/merge-ready"]'
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=skipped" in result.stdout
    assert "Missing automerge trigger label" in result.stderr


def test_squash_merge_at_sha_accepts_configured_trigger_label(
    tmp_path: pathlib.Path,
) -> None:
    """Policy extras in AUTOMERGE_TRIGGER_LABELS_JSON satisfy the live label gate."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            labels_json='["nightshift:risk-low"]',
            merge_body="",
            merge_exit=0,
        ),
    )
    env["AUTOMERGE_TRIGGER_LABELS_JSON"] = (
        '["nightshift:risk-low","oblt-aw/ai/merge-ready"]'
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=merged" in result.stdout


def test_squash_merge_at_sha_label_api_error_is_merge_failed(
    tmp_path: pathlib.Path,
) -> None:
    """Label lookup errors must not soft-skip as intentional opt-out."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            labels_exit=1,
            allow_merge=False,
        ),
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "Could not verify" in result.stderr


def test_squash_merge_at_sha_fails_when_approval_dismissed(
    tmp_path: pathlib.Path,
) -> None:
    """Dismissal between assert and merge must fail closed before REST PUT."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            reviews_json=_dismissed_after_approved_reviews_json(),
            allow_merge=False,
        ),
    )
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "ASSERT_REASON=missing_approval" in result.stdout
    assert "Approval no longer present" in result.stderr


def test_effective_trigger_labels_defaults_under_nounset() -> None:
    """Empty AUTOMERGE_TRIGGER_LABELS_JSON must not abort under set -u."""
    env = os.environ.copy()
    env.pop("AUTOMERGE_TRIGGER_LABELS_JSON", None)
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'set -u; source "{SCRIPT}"; automerge_effective_trigger_labels_json',
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert "oblt-aw/ai/merge-ready" in result.stdout
    assert "unbound variable" not in result.stderr


def test_effective_label_actors_defaults_to_vault_under_nounset() -> None:
    env = os.environ.copy()
    env.pop("AUTOMERGE_LABEL_ACTORS_JSON", None)
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'set -u; source "{SCRIPT}"; automerge_effective_label_actors_json',
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '["elastic-vault-github-plugin-prod[bot]"]'


def test_utc_weekday_allowed_empty_is_unrestricted() -> None:
    env = os.environ.copy()
    env["AUTOMERGE_ALLOWED_DAYS_JSON"] = "[]"
    env["AUTOMERGE_DISCOVER_UTC_WEEKDAY"] = "friday"
    result = subprocess.run(
        ["bash", "-c", f'source "{SCRIPT}"; automerge_utc_weekday_allowed'],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode == 0, result.stderr


def test_effective_label_actors_always_includes_vault_bot() -> None:
    env = os.environ.copy()
    env["AUTOMERGE_LABEL_ACTORS_JSON"] = '["nightshift-bot[bot]"]'
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'source "{SCRIPT}"; automerge_effective_label_actors_json',
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert "elastic-vault-github-plugin-prod[bot]" in result.stdout
    assert "nightshift-bot[bot]" in result.stdout


def test_utc_weekday_allowed_rejects_disallowed_day() -> None:
    env = os.environ.copy()
    env["AUTOMERGE_ALLOWED_DAYS_JSON"] = '["monday","tuesday"]'
    env["AUTOMERGE_DISCOVER_UTC_WEEKDAY"] = "friday"
    result = subprocess.run(
        ["bash", "-c", f'source "{SCRIPT}"; automerge_utc_weekday_allowed'],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode == 2
    assert "friday" in result.stderr


def test_squash_merge_at_sha_skips_when_label_actor_untrusted(
    tmp_path: pathlib.Path,
) -> None:
    timeline = (
        '[{"event":"labeled","label":{"name":"oblt-aw/ai/merge-ready"},'
        '"actor":{"login":"random-triager"}}]'
    )
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            timeline_json=timeline,
            allow_merge=False,
        ),
    )
    env["AUTOMERGE_LABEL_ACTORS_JSON"] = '["nightshift-bot[bot]"]'
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=skipped" in result.stdout
    assert "trusted trigger-label applier" in result.stderr


@pytest.mark.parametrize(
    ("actors_env", "applier"),
    [
        (None, "human-reviewer"),
        (None, "github-actions[bot]"),
        ("[]", "human-reviewer"),
        ("[]", "github-actions[bot]"),
    ],
)
def test_squash_merge_at_sha_skips_untrusted_under_default_vault_actors(
    tmp_path: pathlib.Path,
    actors_env: str | None,
    applier: str,
) -> None:
    """Unset or [] label-actors must still reject human / Actions appliers."""
    timeline = json.dumps(
        [
            {
                "event": "labeled",
                "label": {"name": "oblt-aw/ai/merge-ready"},
                "actor": {"login": applier},
            }
        ]
    )
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            timeline_json=timeline,
            allow_merge=False,
        ),
    )
    if actors_env is None:
        env.pop("AUTOMERGE_LABEL_ACTORS_JSON", None)
    else:
        env["AUTOMERGE_LABEL_ACTORS_JSON"] = actors_env
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=skipped" in result.stdout
    assert "MERGE_RESULT=merged" not in result.stdout
    assert "trusted trigger-label applier" in result.stderr


def test_squash_merge_at_sha_accepts_vault_when_label_actors_unset(
    tmp_path: pathlib.Path,
) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(head_sha=_VALID_SHA, merge_body="", merge_exit=0),
    )
    env.pop("AUTOMERGE_LABEL_ACTORS_JSON", None)
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=merged" in result.stdout


def test_squash_merge_at_sha_weekday_policy_is_not_ready(
    tmp_path: pathlib.Path,
) -> None:
    """Disallowed UTC weekday must soft-defer merge (arm path), not fail closed."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            labels_json='["oblt-aw/ai/merge-ready"]',
            allow_merge=False,
        ),
    )
    env["AUTOMERGE_ALLOWED_DAYS_JSON"] = '["monday","tuesday"]'
    env["AUTOMERGE_DISCOVER_UTC_WEEKDAY"] = "friday"
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=not_ready" in result.stdout
    assert "weekday" in result.stderr.lower() or "allowed-days" in result.stderr


def test_squash_merge_wait_for_enabled_automerge_off_is_not_ready(
    tmp_path: pathlib.Path,
) -> None:
    """GitHub auto_merge null soft-defers when wait-for-enabled-automerge is on."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            allow_merge=False,
            auto_merge_json="null",
        ),
    )
    env["AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE"] = "true"
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=not_ready" in result.stdout
    assert "auto-merge" in result.stderr.lower() or "wait-for-enabled" in result.stderr


def test_squash_merge_wait_for_enabled_automerge_on_merges(
    tmp_path: pathlib.Path,
) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            merge_body="",
            merge_exit=0,
            auto_merge_json='{"enabled_by":{"login":"human"}}',
        ),
    )
    env["AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE"] = "true"
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=merged" in result.stdout


def test_squash_merge_wait_for_enabled_automerge_unreadable_fails_closed(
    tmp_path: pathlib.Path,
) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            allow_merge=False,
            auto_merge_exit=1,
        ),
    )
    env["AUTOMERGE_WAIT_FOR_ENABLED_AUTOMERGE"] = "true"
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "MERGE_RESULT=merge_failed" in result.stdout


def test_squash_merge_at_sha_accepts_vault_label_actor(
    tmp_path: pathlib.Path,
) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(head_sha=_VALID_SHA, merge_body="", merge_exit=0),
    )
    env["AUTOMERGE_LABEL_ACTORS_JSON"] = '["nightshift-bot[bot]"]'
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=merged" in result.stdout


def test_squash_merge_at_sha_timeline_error_is_merge_failed(
    tmp_path: pathlib.Path,
) -> None:
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            timeline_exit=1,
            allow_merge=False,
        ),
    )
    env["AUTOMERGE_LABEL_ACTORS_JSON"] = '["nightshift-bot[bot]"]'
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "Could not verify" in result.stderr or "timeline" in result.stderr.lower()


def test_squash_merge_dismissed_approval_beats_blocked_weekday(
    tmp_path: pathlib.Path,
) -> None:
    """Dismissed review on a blocked day must fail closed, not soft-defer."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            labels_json='["oblt-aw/ai/merge-ready"]',
            reviews_json=_dismissed_after_approved_reviews_json(),
            allow_merge=False,
        ),
    )
    env["AUTOMERGE_ALLOWED_DAYS_JSON"] = '["monday","tuesday"]'
    env["AUTOMERGE_DISCOVER_UTC_WEEKDAY"] = "friday"
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "ASSERT_REASON=missing_approval" in result.stdout
    assert "MERGE_RESULT=not_ready" not in result.stdout


def _timeline_event(
    event: str, *, actor: str, label: str = "oblt-aw/ai/merge-ready"
) -> str:
    return (
        f'{{"event":"{event}","label":{{"name":"{label}"}},'
        f'"actor":{{"login":"{actor}"}}}}'
    )


def _timeline_pages(*pages: list[str]) -> str:
    """Emit one JSON array per page (gh api --paginate --jq '.' shape)."""
    return "\n".join("[" + ",".join(page) + "]" for page in pages)


def test_squash_merge_at_sha_rejects_untrusted_reapply_across_timeline_pages(
    tmp_path: pathlib.Path,
) -> None:
    """Trusted apply then untrusted reapply must skip; never send merge PUT."""
    timeline = _timeline_pages(
        [_timeline_event("labeled", actor="nightshift-bot[bot]")],
        [
            _timeline_event("unlabeled", actor="nightshift-bot[bot]"),
            _timeline_event("labeled", actor="random-triager"),
        ],
    )
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            timeline_json=timeline,
            allow_merge=False,
        ),
    )
    env["AUTOMERGE_LABEL_ACTORS_JSON"] = '["nightshift-bot[bot]"]'
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=skipped" in result.stdout
    assert "trusted trigger-label applier" in result.stderr
    assert "merge must not run" not in result.stderr


def test_squash_merge_at_sha_accepts_trusted_reapply_across_timeline_pages(
    tmp_path: pathlib.Path,
) -> None:
    """Untrusted history then trusted reapply must merge using concatenated pages."""
    timeline = _timeline_pages(
        [_timeline_event("labeled", actor="random-triager")],
        [
            _timeline_event("unlabeled", actor="random-triager"),
            _timeline_event("labeled", actor="nightshift-bot[bot]"),
        ],
    )
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            timeline_json=timeline,
            merge_body="",
            merge_exit=0,
        ),
    )
    env["AUTOMERGE_LABEL_ACTORS_JSON"] = '["nightshift-bot[bot]"]'
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr
    assert "MERGE_RESULT=merged" in result.stdout


_AUTHOR = "pr-author[bot]"
_APPROVER = "elastic-vault-github-plugin-prod[bot]"


def _ensure_approve_call(*, sha: str = _VALID_SHA) -> str:
    return (
        f"automerge_ensure_non_author_approve owner/repo 42 "
        f"{shlex.quote(_AUTHOR)} {sha}"
    )


def _ensure_review(
    *,
    state: str,
    login: str,
    commit_id: str = _VALID_SHA,
    review_id: int = 1,
) -> dict:
    return {
        "id": review_id,
        "state": state,
        "user": {"login": login},
        "commit_id": commit_id,
    }


def _fake_gh_ensure_approve_script(
    *,
    reviews_json: str,
    post_log: pathlib.Path,
    list_exit: int = 0,
    post_exit: int = 0,
) -> str:
    """Stub gh for ensure_non_author_approve list + optional POST."""
    return f"""\
    #!/usr/bin/env bash
    set -euo pipefail
    args=("$@")
    joined="${{args[*]}}"
    if [[ "${{1:-}}" == "api" && "${{joined}}" == *"--paginate"* && "${{joined}}" == *"/reviews"* && "${{joined}}" != *"--method"* ]]; then
      if [[ {list_exit} -ne 0 ]]; then
        echo "list reviews failed" >&2
        exit {list_exit}
      fi
      printf '%s\\n' {shlex.quote(reviews_json)}
      exit 0
    fi
    if [[ "${{1:-}}" == "api" && "${{joined}}" == *"--method POST"* && "${{joined}}" == *"/reviews"* ]]; then
      printf '%s\\n' "${{joined}}" >> {shlex.quote(str(post_log))}
      if [[ {post_exit} -ne 0 ]]; then
        echo "post review failed" >&2
        exit {post_exit}
      fi
      echo '{{"id": 1, "state": "APPROVED"}}'
      exit 0
    fi
    echo "unexpected gh args: $*" >&2
    exit 99
    """


def test_ensure_non_author_approve_posts_when_missing(
    tmp_path: pathlib.Path,
) -> None:
    post_log = tmp_path / "post.log"
    reviews = json.dumps([_ensure_review(state="COMMENTED", login=_APPROVER)])
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_ensure_approve_script(reviews_json=reviews, post_log=post_log),
    )
    result = _bash_merge(_ensure_approve_call(), env=env)
    assert result.returncode == 0, result.stderr
    assert "submitted APPROVE" in result.stdout
    logged = post_log.read_text(encoding="utf-8")
    assert "event=APPROVE" in logged
    assert f"commit_id={_VALID_SHA}" in logged


def test_ensure_non_author_approve_skips_post_when_present(
    tmp_path: pathlib.Path,
) -> None:
    post_log = tmp_path / "post.log"
    reviews = json.dumps([_ensure_review(state="APPROVED", login=_APPROVER)])
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_ensure_approve_script(reviews_json=reviews, post_log=post_log),
    )
    result = _bash_merge(_ensure_approve_call(), env=env)
    assert result.returncode == 0, result.stderr
    assert "already present" in result.stdout
    assert not post_log.exists()


def test_ensure_non_author_approve_fails_on_list_error(
    tmp_path: pathlib.Path,
) -> None:
    post_log = tmp_path / "post.log"
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_ensure_approve_script(
            reviews_json="[]", post_log=post_log, list_exit=1
        ),
    )
    result = _bash_merge(_ensure_approve_call(), env=env)
    assert result.returncode == 1, result.stdout
    assert "Failed to list reviews" in result.stderr
    assert not post_log.exists()


def test_ensure_non_author_approve_fails_on_post_error(
    tmp_path: pathlib.Path,
) -> None:
    post_log = tmp_path / "post.log"
    reviews = json.dumps([])
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_ensure_approve_script(
            reviews_json=reviews, post_log=post_log, post_exit=1
        ),
    )
    result = _bash_merge(_ensure_approve_call(), env=env)
    assert result.returncode == 1, result.stdout
    assert "failed to submit APPROVE" in result.stderr
    logged = post_log.read_text(encoding="utf-8")
    assert "event=APPROVE" in logged
    assert f"commit_id={_VALID_SHA}" in logged


def test_ensure_non_author_approve_rejects_invalid_sha(
    tmp_path: pathlib.Path,
) -> None:
    post_log = tmp_path / "post.log"
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_ensure_approve_script(reviews_json="[]", post_log=post_log),
    )
    result = _bash_merge(_ensure_approve_call(sha="not-a-sha"), env=env)
    assert result.returncode == 1
    assert "40-hex" in result.stderr
    assert not post_log.exists()


_REQUIRED_LOGIN = "release-manager"


def _install_required_login_merge_gh(
    tmp_path: pathlib.Path, *, reviews: list[dict], allow_merge: bool
) -> dict[str, str]:
    """Fake gh for squash merge with required logins set and no weekday gate."""
    env = _install_fake_gh(
        tmp_path,
        _fake_gh_squash_script(
            head_sha=_VALID_SHA,
            reviews_json=json.dumps(reviews),
            allow_merge=allow_merge,
        ),
    )
    env["AUTOMERGE_REQUIRED_APPROVAL_LOGINS_JSON"] = json.dumps([_REQUIRED_LOGIN])
    env["AUTOMERGE_ALLOWED_DAYS_JSON"] = "[]"
    env.pop("AUTOMERGE_POLICY_JSON", None)
    return env


@pytest.mark.parametrize(
    "required_reviews",
    [
        pytest.param([], id="no-review"),
        pytest.param(
            [_ensure_review(state="COMMENTED", login=_REQUIRED_LOGIN, review_id=2)],
            id="comment-only",
        ),
        pytest.param(
            [
                _ensure_review(
                    state="APPROVED",
                    login=_REQUIRED_LOGIN,
                    commit_id=_OTHER_SHA_HEAD,
                    review_id=2,
                )
            ],
            id="approved-stale-head",
        ),
    ],
)
def test_squash_merge_required_login_missing_is_not_ready(
    tmp_path: pathlib.Path, required_reviews: list[dict]
) -> None:
    """Missing required approval on the head must soft-defer without merge PUT."""
    reviews = [
        _ensure_review(state="APPROVED", login=_APPROVER, review_id=1),
        *required_reviews,
    ]
    env = _install_required_login_merge_gh(tmp_path, reviews=reviews, allow_merge=False)
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "MERGE_RESULT=not_ready" in result.stdout
    assert "ASSERT_REASON=missing_required_approval" in result.stdout
    assert "MERGE_RESULT=merged" not in result.stdout
    assert "merge must not run" not in result.stderr


@pytest.mark.parametrize(
    "required_reviews",
    [
        pytest.param(
            [
                _ensure_review(
                    state="CHANGES_REQUESTED", login=_REQUIRED_LOGIN, review_id=2
                )
            ],
            id="changes-requested",
        ),
        pytest.param(
            [
                _ensure_review(state="APPROVED", login=_REQUIRED_LOGIN, review_id=2),
                _ensure_review(state="DISMISSED", login=_REQUIRED_LOGIN, review_id=3),
            ],
            id="approved-then-dismissed",
        ),
    ],
)
def test_squash_merge_required_login_rejected_fails_closed(
    tmp_path: pathlib.Path, required_reviews: list[dict]
) -> None:
    """Rejected or dismissed required approval must fail closed without merge PUT."""
    reviews = [
        _ensure_review(state="APPROVED", login=_APPROVER, review_id=1),
        *required_reviews,
    ]
    env = _install_required_login_merge_gh(tmp_path, reviews=reviews, allow_merge=False)
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 1, result.stderr + result.stdout
    assert "MERGE_RESULT=merge_failed" in result.stdout
    assert "ASSERT_REASON=rejected_required_approval" in result.stdout
    assert "MERGE_RESULT=not_ready" not in result.stdout
    assert "merge must not run" not in result.stderr


def test_squash_merge_required_login_approved_merges_at_sha(
    tmp_path: pathlib.Path,
) -> None:
    """Required login APPROVED on the head allows the SHA-bound merge PUT."""
    reviews = [
        _ensure_review(state="APPROVED", login=_APPROVER, review_id=1),
        _ensure_review(state="APPROVED", login=_REQUIRED_LOGIN, review_id=2),
    ]
    env = _install_required_login_merge_gh(tmp_path, reviews=reviews, allow_merge=True)
    result = _bash_merge(_squash(), env=env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "ASSERT_REASON=ok" in result.stdout
    assert "All required approval logins APPROVED" in result.stdout
    assert "MERGE_RESULT=merged" in result.stdout
