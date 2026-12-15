"""Regression tests for scripts/obs/discover_armed_automerge_prs.sh."""

from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import subprocess
import textwrap

ROOT = pathlib.Path(__file__).resolve().parents[2]
DISCOVER = ROOT / "scripts" / "obs" / "discover_armed_automerge_prs.sh"

_DEFAULT_BASE = "d" * 40
_RELEASE_BASE = "r" * 40
_MERGE_READY = "oblt-aw/ai/merge-ready"
_CUSTOM = "nightshift:risk-low"
_BOT = "github-actions[bot]"


def _sha_for_pr(pr: int) -> str:
    return f"{pr:040x}"


def _apm_b64(
    *,
    custom: bool = False,
    weekdays: bool = False,
    forks_association: bool = False,
) -> str:
    if custom:
        body = (
            "workflows:\n"
            "  automerge:\n"
            "    policy:\n"
            f"      trigger-labels: [{_CUSTOM!r}]\n"
        )
    elif weekdays:
        body = (
            "workflows:\n"
            "  automerge:\n"
            "    policy:\n"
            "      allowed-days-of-week: [monday, tuesday, wednesday, thursday]\n"
        )
    elif forks_association:
        body = (
            "workflows:\n"
            "  automerge:\n"
            "    policy:\n"
            "      forks:\n"
            "        mode: author-association\n"
            "        author-associations: [MEMBER, OWNER]\n"
        )
    else:
        body = "workflows: {}\n"
    return base64.b64encode(body.encode()).decode()


_FORKS_BASE = "f" * 40


def _install_fake_oblt_root(tmp_path: pathlib.Path) -> pathlib.Path:
    """Stub resolver that reads trigger/day markers from REPO_ROOT/apm.yml."""
    root = tmp_path / "oblt-aw"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "resolve_automerge_policy_cli.py").write_text(
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import json, os, pathlib
            repo = pathlib.Path(os.environ.get("REPO_ROOT", ".")).resolve()
            apm = repo / "apm.yml"
            text = apm.read_text(encoding="utf-8") if apm.is_file() else ""
            if {_CUSTOM!r} in text:
                triggers = [{_CUSTOM!r}, {_MERGE_READY!r}]
            else:
                triggers = [{_MERGE_READY!r}]
            days = []
            if "allowed-days-of-week" in text:
                days = ["monday", "tuesday", "wednesday", "thursday"]
            forks_mode = "disabled"
            forks_assoc = []
            if "author-association" in text and "forks:" in text:
                forks_mode = "author-association"
                forks_assoc = ["MEMBER", "OWNER"]
            payload = json.dumps(
                {{
                    "trigger-labels": triggers,
                    "allowed-days-of-week": days,
                    "forks": {{
                        "mode": forks_mode,
                        "author-associations": forks_assoc,
                    }},
                }},
                separators=(",", ":"),
                sort_keys=True,
            )
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a", encoding="utf-8") as fh:
                    fh.write("automerge-policy-json=" + payload + "\\n")
            print(payload)
            """
        ),
        encoding="utf-8",
    )
    return root


_WEEKDAY_BASE = "w" * 40


def _install_fake_gh(
    tmp_path: pathlib.Path,
    *,
    pulls: list[dict[str, object]],
    labels_by_pr: dict[int, list[str]],
    base_by_pr: dict[int, str],
) -> dict[str, str]:
    state = {
        "pulls": pulls,
        "labels": {str(k): v for k, v in labels_by_pr.items()},
        "bases": {str(k): v for k, v in base_by_pr.items()},
        "default_apm": _apm_b64(custom=False),
        "release_apm": _apm_b64(custom=True),
        "weekday_apm": _apm_b64(weekdays=True),
        "forks_apm": _apm_b64(forks_association=True),
        "release_base": _RELEASE_BASE,
        "weekday_base": _WEEKDAY_BASE,
        "forks_base": _FORKS_BASE,
        "bot": _BOT,
        "repo": "owner/repo",
    }
    state_path = tmp_path / "fake_gh_state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    gh_py = tmp_path / "fake_gh.py"
    gh_py.write_text(
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import json, re, sys
            state = json.loads(open({str(state_path)!r}, encoding="utf-8").read())
            args = sys.argv[1:]
            joined = " ".join(args)

            if "pulls?state=open" in joined:
                for p in state["pulls"]:
                    head = p.get("head") or {{}}
                    sha = head.get("sha")
                    if not sha:
                        continue
                    draft = "true" if p.get("draft") else "false"
                    head_full = (head.get("repo") or {{}}).get(
                        "full_name", state["repo"]
                    )
                    base_full = ((p.get("base") or {{}}).get("repo") or {{}}).get(
                        "full_name", state["repo"]
                    )
                    print(
                        f"{{p['number']}}\\t{{sha}}\\t{{draft}}\\t{{head_full}}\\t{{base_full}}"
                    )
                raise SystemExit(0)

            m = re.search(r"issues/(\\d+)/comments", joined)
            if m:
                pr = m.group(1)
                match = next(p for p in state["pulls"] if str(p["number"]) == pr)
                sha = match["head"]["sha"]
                # Forks are never authorized via armed markers in discover.
                head_full = (match.get("head") or {{}}).get("repo", {{}}).get(
                    "full_name", state["repo"]
                )
                if head_full != state["repo"]:
                    print(json.dumps([]))
                    raise SystemExit(0)
                print(json.dumps([{{
                    "id": 1,
                    "user": {{"login": state["bot"]}},
                    "body": (
                        f"armed\\n<!-- obs-aw-automerge:armed sha={{sha}} -->\\n"
                    ),
                }}]))
                raise SystemExit(0)

            m = re.search(r"pulls/(\\d+)", joined)
            if m and "--jq" in args and ".base.sha" in joined:
                print(state["bases"][m.group(1)])
                raise SystemExit(0)

            if m and "--jq" in args and ".labels" in joined:
                print(json.dumps(state["labels"][m.group(1)]))
                raise SystemExit(0)

            if "/contents/apm.yml" in joined or "/contents/apm.yaml" in joined:
                content = state["default_apm"]
                if f"ref={{state['release_base']}}" in joined:
                    content = state["release_apm"]
                elif f"ref={{state['weekday_base']}}" in joined:
                    content = state["weekday_apm"]
                elif f"ref={{state['forks_base']}}" in joined:
                    content = state["forks_apm"]
                print(json.dumps({{"content": content}}))
                raise SystemExit(0)

            # Vault-only label-actors gate always reads the issue timeline.
            m = re.search(r"issues/(\\d+)/timeline", joined)
            if m:
                pr = m.group(1)
                labels = state["labels"].get(pr, [])
                vault = "elastic-vault-github-plugin-prod[bot]"
                events = [
                    {{
                        "event": "labeled",
                        "label": {{"name": name}},
                        "actor": {{"login": vault}},
                    }}
                    for name in labels
                ]
                print(json.dumps(events))
                raise SystemExit(0)

            print(f"unexpected gh args: {{joined}}", file=sys.stderr)
            raise SystemExit(99)
            """
        ),
        encoding="utf-8",
    )
    gh_py.chmod(0o755)

    wrapper = tmp_path / "gh"
    wrapper.write_text(
        textwrap.dedent(
            f"""\
            #!/usr/bin/env bash
            exec python3 {str(gh_py)!r} "$@"
            """
        ),
        encoding="utf-8",
    )
    wrapper.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    env["GH_TOKEN"] = "test-token"
    env["GITHUB_REPOSITORY"] = "owner/repo"
    return env


def _run_discover(
    tmp_path: pathlib.Path,
    env: dict[str, str],
    *,
    run_number: str = "0",
    max_candidates: str = "100",
    oblt_root: pathlib.Path | None = None,
    utc_weekday: str | None = None,
    discover_forks: bool = False,
) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
    out_file = tmp_path / f"github_output_{run_number}"
    out_file.write_text("", encoding="utf-8")
    run_env = env.copy()
    run_env["GITHUB_OUTPUT"] = str(out_file)
    run_env["GITHUB_RUN_NUMBER"] = run_number
    run_env["AUTOMERGE_DISCOVER_MAX_CANDIDATES"] = max_candidates
    run_env["POLICY_CACHE_DIR"] = str(tmp_path / f"policy-cache-{run_number}")
    if utc_weekday is None:
        run_env.pop("AUTOMERGE_DISCOVER_UTC_WEEKDAY", None)
    else:
        run_env["AUTOMERGE_DISCOVER_UTC_WEEKDAY"] = utc_weekday
    if oblt_root is None:
        run_env.pop("OBLT_AW_ROOT", None)
    else:
        run_env["OBLT_AW_ROOT"] = str(oblt_root)
    if discover_forks:
        run_env["AUTOMERGE_DISCOVER_FORKS"] = "1"
    else:
        run_env.pop("AUTOMERGE_DISCOVER_FORKS", None)
    result = subprocess.run(
        ["bash", str(DISCOVER)],
        capture_output=True,
        text=True,
        check=False,
        env=run_env,
    )
    outputs: dict[str, str] = {}
    text = out_file.read_text(encoding="utf-8")
    if "candidates<<EOF" in text:
        body = text.split("candidates<<EOF\n", 1)[1].split("\nEOF\n", 1)[0]
        outputs["candidates"] = body
    for line in text.splitlines():
        if line.startswith("has-candidates="):
            outputs["has-candidates"] = line.split("=", 1)[1]
    return result, outputs


def _fixture_world() -> tuple[
    list[dict[str, object]],
    dict[int, list[str]],
    dict[int, str],
]:
    """110 merge-ready + 6 opted-out + 1 release custom-trigger PR."""
    pulls: list[dict[str, object]] = []
    labels: dict[int, list[str]] = {}
    bases: dict[int, str] = {}

    for n in range(1, 111):
        pulls.append({"number": n, "head": {"sha": _sha_for_pr(n)}})
        labels[n] = [_MERGE_READY]
        bases[n] = _DEFAULT_BASE

    for n in range(200, 206):
        pulls.append({"number": n, "head": {"sha": _sha_for_pr(n)}})
        labels[n] = []
        bases[n] = _DEFAULT_BASE

    pulls.append({"number": 999, "head": {"sha": _sha_for_pr(999)}})
    labels[999] = [_CUSTOM]
    bases[999] = _RELEASE_BASE
    return pulls, labels, bases


def test_discover_legacy_path_without_oblt_root(tmp_path: pathlib.Path) -> None:
    """@v0 sparse fetch: no OBLT_AW_ROOT → merge-ready-only, no hard fail."""
    pulls = [
        {"number": 1, "head": {"sha": _sha_for_pr(1)}},
        {"number": 2, "head": {"sha": _sha_for_pr(2)}},
    ]
    labels = {1: [_MERGE_READY], 2: [_CUSTOM]}
    bases = {1: _DEFAULT_BASE, 2: _RELEASE_BASE}
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    result, outputs = _run_discover(tmp_path, env, oblt_root=None)
    assert result.returncode == 0, result.stderr
    assert "merge-ready-only legacy path" in result.stderr
    candidates = json.loads(outputs["candidates"])
    assert [c["pr_number"] for c in candidates] == ["1"]
    assert candidates[0]["kind"] == "armed"
    assert outputs["has-candidates"] == "true"


def test_discover_cap_rotation_opt_out_and_per_base_policy(
    tmp_path: pathlib.Path,
) -> None:
    """Opted-out PRs skip the cap; release custom trigger stays eligible; run rotates."""
    pulls, labels, bases = _fixture_world()
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    oblt_root = _install_fake_oblt_root(tmp_path)

    first, out0 = _run_discover(
        tmp_path, env, run_number="0", max_candidates="100", oblt_root=oblt_root
    )
    assert first.returncode == 0, first.stderr + first.stdout
    c0 = json.loads(out0["candidates"])
    nums0 = [int(c["pr_number"]) for c in c0]
    assert len(nums0) == 100
    assert nums0 == list(range(1, 101))
    assert 999 not in nums0
    assert all(n < 200 or n > 205 for n in nums0)

    second, out1 = _run_discover(
        tmp_path, env, run_number="1", max_candidates="100", oblt_root=oblt_root
    )
    assert second.returncode == 0, second.stderr + second.stdout
    c1 = json.loads(out1["candidates"])
    nums1 = [int(c["pr_number"]) for c in c1]
    assert len(nums1) == 100
    assert 999 in nums1
    assert set(range(200, 206)).isdisjoint(nums1)
    assert set(nums1) - set(nums0)
    assert re.search(r"\b111 eligible\b", first.stdout + second.stdout)


def test_discover_skips_disallowed_utc_weekday(tmp_path: pathlib.Path) -> None:
    """Policy with weekday allow-list drops candidates on excluded UTC days."""
    pulls = [
        {"number": 1, "head": {"sha": _sha_for_pr(1)}},
        {"number": 2, "head": {"sha": _sha_for_pr(2)}},
    ]
    labels = {1: [_MERGE_READY], 2: [_MERGE_READY]}
    bases = {1: _DEFAULT_BASE, 2: _WEEKDAY_BASE}
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    oblt_root = _install_fake_oblt_root(tmp_path)

    blocked, out_blocked = _run_discover(
        tmp_path,
        env,
        run_number="weekday-blocked",
        oblt_root=oblt_root,
        utc_weekday="friday",
    )
    assert blocked.returncode == 0, blocked.stderr + blocked.stdout
    nums_blocked = [int(c["pr_number"]) for c in json.loads(out_blocked["candidates"])]
    assert nums_blocked == [1]
    assert "UTC weekday 'friday'" in blocked.stdout

    allowed, out_allowed = _run_discover(
        tmp_path,
        env,
        run_number="weekday-allowed",
        oblt_root=oblt_root,
        utc_weekday="monday",
    )
    assert allowed.returncode == 0, allowed.stderr + allowed.stdout
    nums_allowed = [int(c["pr_number"]) for c in json.loads(out_allowed["candidates"])]
    assert nums_allowed == [1, 2]


def test_discover_includes_policy_eligible_fork_prs(tmp_path: pathlib.Path) -> None:
    """Fork PRs with forks.mode author-association and trigger label are eligible."""
    pulls = [
        {
            "number": 10,
            "draft": False,
            "head": {
                "sha": _sha_for_pr(10),
                "repo": {"full_name": "contributor/repo"},
            },
            "base": {"repo": {"full_name": "owner/repo"}},
        },
        {
            "number": 11,
            "draft": True,
            "head": {
                "sha": _sha_for_pr(11),
                "repo": {"full_name": "contributor/repo"},
            },
            "base": {"repo": {"full_name": "owner/repo"}},
        },
        {
            "number": 12,
            "draft": False,
            "head": {
                "sha": _sha_for_pr(12),
                "repo": {"full_name": "contributor/repo"},
            },
            "base": {"repo": {"full_name": "owner/repo"}},
        },
        {"number": 20, "head": {"sha": _sha_for_pr(20)}},
    ]
    labels = {
        10: [_MERGE_READY],
        11: [_MERGE_READY],
        12: [],
        20: [_MERGE_READY],
    }
    bases = {
        10: _FORKS_BASE,
        11: _FORKS_BASE,
        12: _FORKS_BASE,
        20: _DEFAULT_BASE,
    }
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    oblt_root = _install_fake_oblt_root(tmp_path)
    result, outputs = _run_discover(
        tmp_path, env, oblt_root=oblt_root, discover_forks=True
    )
    assert result.returncode == 0, result.stderr + result.stdout
    candidates = json.loads(outputs["candidates"])
    by_num = {int(c["pr_number"]): c for c in candidates}
    assert set(by_num) == {10, 20}
    assert by_num[10]["kind"] == "fork"
    assert by_num[20]["kind"] == "armed"
    assert "fork draft" in result.stdout
    assert "missing trigger label" in result.stdout


def test_discover_skips_forks_when_policy_disabled(tmp_path: pathlib.Path) -> None:
    """Default forks.mode disabled keeps fork PRs out of the schedule matrix."""
    pulls = [
        {
            "number": 30,
            "draft": False,
            "head": {
                "sha": _sha_for_pr(30),
                "repo": {"full_name": "contributor/repo"},
            },
            "base": {"repo": {"full_name": "owner/repo"}},
        },
    ]
    labels = {30: [_MERGE_READY]}
    bases = {30: _DEFAULT_BASE}
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    oblt_root = _install_fake_oblt_root(tmp_path)
    result, outputs = _run_discover(
        tmp_path, env, oblt_root=oblt_root, discover_forks=True
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert json.loads(outputs["candidates"]) == []
    assert outputs["has-candidates"] == "false"
    assert "forks.mode is not author-association" in result.stdout


def test_discover_skips_forks_when_flag_unset_with_resolver(
    tmp_path: pathlib.Path,
) -> None:
    """Resolver-capable callers without AUTOMERGE_DISCOVER_FORKS stay armed-only."""
    pulls = [
        {
            "number": 50,
            "draft": False,
            "head": {
                "sha": _sha_for_pr(50),
                "repo": {"full_name": "contributor/repo"},
            },
            "base": {"repo": {"full_name": "owner/repo"}},
        },
        {"number": 51, "head": {"sha": _sha_for_pr(51)}},
    ]
    labels = {50: [_MERGE_READY], 51: [_MERGE_READY]}
    bases = {50: _FORKS_BASE, 51: _DEFAULT_BASE}
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    oblt_root = _install_fake_oblt_root(tmp_path)
    result, outputs = _run_discover(
        tmp_path, env, oblt_root=oblt_root, discover_forks=False
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "AUTOMERGE_DISCOVER_FORKS unset/false" in result.stderr
    assert "AUTOMERGE_DISCOVER_FORKS not enabled" in result.stdout
    candidates = json.loads(outputs["candidates"])
    assert [c["pr_number"] for c in candidates] == ["51"]
    assert candidates[0]["kind"] == "armed"


def test_discover_legacy_skips_forks(tmp_path: pathlib.Path) -> None:
    """Legacy path without resolver must not discover fork candidates."""
    pulls = [
        {
            "number": 40,
            "draft": False,
            "head": {
                "sha": _sha_for_pr(40),
                "repo": {"full_name": "contributor/repo"},
            },
            "base": {"repo": {"full_name": "owner/repo"}},
        },
        {"number": 41, "head": {"sha": _sha_for_pr(41)}},
    ]
    labels = {40: [_MERGE_READY], 41: [_MERGE_READY]}
    bases = {40: _DEFAULT_BASE, 41: _DEFAULT_BASE}
    env = _install_fake_gh(tmp_path, pulls=pulls, labels_by_pr=labels, base_by_pr=bases)
    result, outputs = _run_discover(tmp_path, env, oblt_root=None)
    assert result.returncode == 0, result.stderr + result.stdout
    candidates = json.loads(outputs["candidates"])
    assert [c["pr_number"] for c in candidates] == ["41"]
    assert candidates[0]["kind"] == "armed"
    assert "fork; legacy discover" in result.stdout
    assert "forks skipped" in result.stderr
