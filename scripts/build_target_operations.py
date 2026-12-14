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

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
from typing import Any

from client_workflow_pin import (
    load_release_pointers,
    production_tag_matches_pointer,
    resolve_control_plane_pin,
)
from common import (
    CONTROL_PLANE_ORG_KEY_ALIASES,
    PIN_CLASS_DEVELOPMENT,
    PIN_CLASS_PRODUCTION,
    PR_ACTIONS_DETECTIVE_TRIGGER_DST,
    discover_repo_org_assignments,
    merge_repository_pin_classes_from_org_trees,
    merge_repository_pr_actions_detective_workflows_from_org_trees,
    merge_repository_workflow_token_policies_from_org_trees,
    parse_historical_repository_names,
    parse_historical_repository_pin_classes,
    write_outputs,
)
from release_pointers import DEFAULT_POINTERS_PATH, pointer_sha

REMOTE_TEMPLATE_DIR = pathlib.Path(".github/remote-workflow-template")
ZERO_SHA = "0000000000000000000000000000000000000000"
# Keep in lockstep with distribute-client-workflow-*.yml on.push.paths (except the
# workflow file itself) and the changed-files filter.
RELEVANT_DIFF_PATHS = (
    "config",
    REMOTE_TEMPLATE_DIR.as_posix(),
    "scripts/build_target_operations.py",
    "scripts/client_workflow_pin.py",
    "scripts/common.py",
)

TIP_TEMPLATE_REF = ""
SKIP_PRODUCTION_REASON = (
    "tip template/script change gated until promote updates pointers.current.sha"
)


def apply_pr_actions_detective_trigger_gate(
    files: list[dict[str, str]],
    remove_files: list[str],
    workflows: list[str] | tuple[str, ...],
) -> tuple[list[dict[str, str]], list[str]]:
    """
    Install ``trigger-obs-aw-workflow-run.yml`` only when the allowlist is non-empty.

    When empty, omit the file from ``files`` and ensure it is listed in
    ``remove_files`` so redistribute deletes a previously installed copy.
    """
    if workflows:
        return files, remove_files
    filtered = [
        entry for entry in files if entry["dst"] != PR_ACTIONS_DETECTIVE_TRIGGER_DST
    ]
    removes = sorted(set(remove_files) | {PR_ACTIONS_DETECTIVE_TRIGGER_DST})
    return filtered, removes


def list_org_template_files(org_key: str) -> list[dict[str, str]]:
    """
    Return ``[{src, dst}]`` entries for files under
    ``.github/remote-workflow-template/<org_key>/``.

    ``src`` is the path from the source repo root (POSIX separators).
    ``dst`` is the path inside the target repo (relative to repo root).
    """
    org_root = REMOTE_TEMPLATE_DIR / org_key
    if not org_root.is_dir():
        return []
    files: list[dict[str, str]] = []
    for path in sorted(org_root.rglob("*")):
        if not path.is_file():
            continue
        rel_src = path.as_posix()
        files.append(
            {
                "src": rel_src,
                "dst": path.relative_to(org_root).as_posix(),
            }
        )
    return files


def list_org_template_files_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
    """Return ``[{src, dst}]`` from the template tree at ``ref`` via git."""
    if not ref or ref == ZERO_SHA:
        return []
    org_prefix = f"{REMOTE_TEMPLATE_DIR.as_posix()}/{org_key}/"
    try:
        result = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", ref, str(REMOTE_TEMPLATE_DIR)],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError:
        return []
    files: list[dict[str, str]] = []
    for line in result.stdout.splitlines():
        if not line.startswith(org_prefix):
            continue
        rel = line[len(org_prefix) :]
        if not rel:
            continue
        files.append({"src": line, "dst": rel})
    return sorted(files, key=lambda f: f["src"])


def require_resolvable_git_ref(ref: str, *, label: str) -> None:
    """Fail closed when ``ref`` does not resolve to a commit in this clone."""
    try:
        subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            f"{label} {ref!r} is not resolvable in this clone; refuse tip fallback"
        ) from exc


def _iter_active_repositories_at_ref(base_ref: str) -> list[tuple[str, str]]:
    """Yield ``(org_key, file_content)`` for each ``active-repositories.json`` at ref."""
    if not base_ref or base_ref == ZERO_SHA:
        return []
    try:
        lst = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", base_ref, "config"],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError:
        return []
    results: list[tuple[str, str]] = []
    for line in lst.stdout.splitlines():
        parts = line.split("/")
        if (
            len(parts) < 3
            or parts[0] != "config"
            or parts[-1] != "active-repositories.json"
        ):
            continue
        org_key = parts[1]
        try:
            content = subprocess.run(
                ["git", "show", f"{base_ref}:{line}"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        except subprocess.CalledProcessError:
            continue
        results.append((org_key, content))
    return results


def read_previous_repo_org_assignments(base_ref: str) -> dict[str, list[str]]:
    """Repo→sorted-org-keys mapping at ``base_ref``, recovered from git history.

    Historical files may lack ``pin-class``; names are extracted without
    current-config validation.
    """
    assignments: dict[str, set[str]] = {}
    for org_key, content in _iter_active_repositories_at_ref(base_ref):
        for repo in parse_historical_repository_names(content):
            assignments.setdefault(repo, set()).add(org_key)
    return {repo: sorted(orgs) for repo, orgs in assignments.items()}


def read_previous_repo_pin_classes(base_ref: str) -> dict[str, str]:
    """Repo→pin-class mapping at ``base_ref`` for cleanup inventory selection."""
    classes: dict[str, str] = {}
    for org_key, content in _iter_active_repositories_at_ref(base_ref):
        for repo, pin_class in parse_historical_repository_pin_classes(content).items():
            previous = classes.get(repo)
            if previous is not None and previous != pin_class:
                raise SystemExit(
                    f"Conflicting historical pin-class for {repo!r} across org "
                    f"config at {base_ref}: {previous!r} vs {pin_class!r} "
                    f"(org {org_key!r})"
                )
            classes[repo] = pin_class
    return classes


def cleanup_template_ref(
    previous_pin_class: str,
    *,
    previous_production_template_ref: str,
    base_ref: str,
) -> tuple[str, bool]:
    """
    Template ref and ``require_ref`` for previously installed trigger inventory.

    Uses the **historical** pin class so pin-class transitions and deregistration
    still delete files installed under the prior class (including tip filenames
    after an unpromoted rename).
    """
    if previous_pin_class == PIN_CLASS_PRODUCTION and previous_production_template_ref:
        return previous_production_template_ref, True
    return (base_ref or TIP_TEMPLATE_REF), False


def read_pointer_sha_at_ref(base_ref: str, name: str = "current") -> str:
    """Return ``pointers.<name>.sha`` from release-pointers.json at ``base_ref``."""
    if not base_ref or base_ref == ZERO_SHA:
        return ""
    path = DEFAULT_POINTERS_PATH.as_posix()
    try:
        content = subprocess.run(
            ["git", "show", f"{base_ref}:{path}"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        data = json.loads(content)
        if not isinstance(data, dict):
            return ""
        return pointer_sha(data, name)
    except (
        OSError,
        subprocess.CalledProcessError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
    ):
        return ""


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def has_relevant_git_changes(base_ref: str) -> bool:
    """
    True when relevant distribute inputs differ between ``base_ref`` and HEAD.

    Used as a fallback when the changed-files action reports count 0 (for example git
    renames under ``.github/remote-workflow-template/`` are not counted as added,
    modified, or deleted). Includes pin-rewrite scripts so source-only updates
    still produce installation PRs.
    """
    return bool(list_changed_distribute_paths(base_ref))


def list_changed_distribute_paths(base_ref: str) -> list[str]:
    """Paths under distribute inputs that differ between ``base_ref`` and HEAD."""
    if not base_ref or base_ref == ZERO_SHA:
        return []
    try:
        result = subprocess.run(
            [
                "git",
                "diff",
                "--name-only",
                base_ref,
                "HEAD",
                "--",
                *RELEVANT_DIFF_PATHS,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def classify_distribute_change_kinds(changed_paths: list[str]) -> frozenset[str]:
    """Classify changed paths for the production template gate."""
    kinds: set[str] = set()
    for path in changed_paths:
        normalized = path.strip()
        if not normalized:
            continue
        if normalized == DEFAULT_POINTERS_PATH.as_posix():
            kinds.add("pointers")
        elif normalized.endswith("/active-repositories.json"):
            kinds.add("active_repositories")
        elif normalized.startswith(f"{REMOTE_TEMPLATE_DIR.as_posix()}/"):
            kinds.add("templates")
        elif normalized.startswith("scripts/"):
            kinds.add("scripts")
        elif normalized.startswith("config/"):
            kinds.add("other_config")
        else:
            kinds.add("other")
    return frozenset(kinds)


def production_install_allowed(
    *,
    force: bool,
    changed_paths: list[str],
    pin_sha: str,
    moving_tag_matches_pointer: bool = True,
    moving_tag_mismatch_detail: str = "",
) -> tuple[bool, str]:
    """
    Decide whether a production install/update may run.

    When ``pointers.current.sha`` is set, tip-only template/script redistributes
    are skipped until promote (or an active-repositories / force path).

    When the remote moving tag does not match ``pointers.current.sha`` (promote
    tags-before-pointers window or failed pointers merge), skip even under
    ``force`` so consumers never get templates from SHA A under ``@vN`` at B.
    """
    if not pin_sha:
        return True, "production pin uninitialized; use tip templates"
    if not moving_tag_matches_pointer:
        return False, (
            moving_tag_mismatch_detail
            or (
                "tags.current commit differs from pointers.current.sha; "
                "skip production installs until they match"
            )
        )
    if force:
        return True, "force distribution"
    kinds = classify_distribute_change_kinds(changed_paths)
    if not kinds:
        # Missing BASE_REF or empty diff classification: still allow pin-SHA content.
        return True, f"production templates from pointers.current.sha={pin_sha}"
    if "pointers" in kinds or "active_repositories" in kinds:
        return True, "release pointers or active-repositories changed"
    return False, (
        f"{SKIP_PRODUCTION_REASON} (currently {pin_sha}; change kinds={sorted(kinds)})"
    )


def resolve_template_ref(pin_class: str, pointers: dict[str, Any]) -> str:
    """Git ref for template file content; empty means working-tree tip."""
    if pin_class != PIN_CLASS_PRODUCTION:
        return TIP_TEMPLATE_REF
    try:
        return pointer_sha(pointers, "current")
    except (TypeError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc


def should_run_distribution(
    changed_files_count: int, force_distribution: bool, base_ref: str
) -> bool:
    if force_distribution:
        return True
    if changed_files_count > 0:
        return True
    return has_relevant_git_changes(base_ref)


def resolve_entrypoint_org_keys(org_key: str, available: set[str]) -> list[str]:
    """Config org-keys handled by one distribute/sync control-plane entrypoint."""
    if org_key not in available and org_key not in CONTROL_PLANE_ORG_KEY_ALIASES:
        raise SystemExit(
            f"Unknown org-key {org_key!r}; known: {sorted(available) or '(none)'}"
        )
    keys = {org_key}
    keys.update(
        alias
        for alias in CONTROL_PLANE_ORG_KEY_ALIASES.get(org_key, ())
        if alias in available
    )
    return sorted(keys)


def filter_assignments_to_org_keys(
    assignments: dict[str, list[str]], org_keys: list[str]
) -> dict[str, list[str]]:
    """Keep only repos that belong to at least one of ``org_keys``; drop other orgs."""
    key_set = set(org_keys)
    filtered: dict[str, list[str]] = {}
    for repo, orgs in assignments.items():
        kept = [org for org in orgs if org in key_set]
        if kept:
            filtered[repo] = kept
    return filtered


def main() -> int:
    changed_files_count = int(os.getenv("CHANGED_FILES_COUNT", "0"))
    force_distribution = parse_bool(os.getenv("FORCE_DISTRIBUTION", "false"))
    base_ref = os.getenv("BASE_REF", "").strip()
    org_key = os.getenv("ORG_KEY", "").strip()
    changed_paths = list_changed_distribute_paths(base_ref)
    git_relevant = bool(changed_paths)

    if not should_run_distribution(changed_files_count, force_distribution, base_ref):
        write_outputs(
            {
                "targets": "[]",
                "has_targets": "false",
                "install_count": "0",
                "remove_count": "0",
                "total_count": "0",
                "relevant_git_changes": "false",
                "skipped_production_count": "0",
                "skipped_production": "[]",
                "production_template_ref": "",
            }
        )
        return 0

    config_dir = pathlib.Path("config")
    # Include the control-plane repo when listed in active-repositories.json
    # (pilot / early-detection consumer of the same client templates).
    current_assignments = discover_repo_org_assignments(config_dir)
    token_policies = merge_repository_workflow_token_policies_from_org_trees(config_dir)
    detective_workflows = (
        merge_repository_pr_actions_detective_workflows_from_org_trees(config_dir)
    )
    pin_classes = merge_repository_pin_classes_from_org_trees(config_dir)
    pointers = load_release_pointers()
    production_template_ref = resolve_template_ref(PIN_CLASS_PRODUCTION, pointers)
    previous_production_template_ref = read_pointer_sha_at_ref(base_ref, "current")

    previous_assignments = read_previous_repo_org_assignments(base_ref)
    previous_pin_classes = read_previous_repo_pin_classes(base_ref)

    # Cache key: (org, ref) where ref TIP_TEMPLATE_REF means working tree.
    files_cache: dict[tuple[str, str], list[dict[str, str]]] = {}

    def files_for_orgs(
        orgs: list[str],
        *,
        template_ref: str,
        require_ref: bool = False,
    ) -> list[dict[str, str]]:
        seen_dst: set[str] = set()
        out: list[dict[str, str]] = []
        for org in orgs:
            cache_key = (org, template_ref)
            if cache_key not in files_cache:
                if template_ref:
                    if require_ref:
                        require_resolvable_git_ref(
                            template_ref, label="production template ref"
                        )
                    files_cache[cache_key] = list_org_template_files_at_ref(
                        org, template_ref
                    )
                else:
                    files_cache[cache_key] = list_org_template_files(org)
            for entry in files_cache[cache_key]:
                dst = entry["dst"]
                if dst in seen_dst:
                    prior = next(item for item in out if item["dst"] == dst)
                    if prior.get("src") != entry.get("src"):
                        raise SystemExit(
                            f"Conflicting distribute destination {dst!r}: "
                            f"{prior.get('src')!r} vs {entry.get('src')!r} "
                            f"(orgs for this repo: {orgs}). Declare a single "
                            "source or align template contents."
                        )
                    continue
                seen_dst.add(dst)
                out.append(entry)
        return out

    def dst_paths(files: list[dict[str, str]]) -> set[str]:
        return {entry["dst"] for entry in files}

    # Validate destination conflicts against each repo's complete org membership
    # before narrowing to this entrypoint. Filtering first would skip the check.
    for repo in sorted(current_assignments):
        pin_class = pin_classes[repo]
        template_ref = resolve_template_ref(pin_class, pointers)
        files_for_orgs(
            current_assignments[repo],
            template_ref=template_ref,
            require_ref=bool(template_ref),
        )
    for repo in sorted(previous_assignments):
        # Historical conflict check uses BASE_REF tip inventory (membership only).
        files_for_orgs(
            previous_assignments[repo],
            template_ref=base_ref or TIP_TEMPLATE_REF,
            require_ref=False,
        )

    if org_key:
        available = {org for orgs in current_assignments.values() for org in orgs} | {
            org for orgs in previous_assignments.values() for org in orgs
        }
        for child in config_dir.iterdir() if config_dir.is_dir() else []:
            if child.is_dir() and (child / "active-repositories.json").is_file():
                available.add(child.name)
        entrypoint_keys = resolve_entrypoint_org_keys(org_key, available)
        current_assignments = filter_assignments_to_org_keys(
            current_assignments, entrypoint_keys
        )
        previous_assignments = filter_assignments_to_org_keys(
            previous_assignments, entrypoint_keys
        )

    tag_matches, tag_match_detail = production_tag_matches_pointer(pointers)
    allow_production, production_gate_reason = production_install_allowed(
        force=force_distribution,
        changed_paths=changed_paths,
        pin_sha=production_template_ref,
        moving_tag_matches_pointer=tag_matches,
        moving_tag_mismatch_detail=tag_match_detail,
    )

    operations: list[dict[str, object]] = []
    skipped_production: list[dict[str, str]] = []

    for repo in sorted(current_assignments):
        pin_class = pin_classes[repo]
        template_ref = resolve_template_ref(pin_class, pointers)
        if (
            pin_class == PIN_CLASS_PRODUCTION
            and production_template_ref
            and not allow_production
        ):
            skipped_production.append(
                {"repository": repo, "reason": production_gate_reason}
            )
            continue

        files = files_for_orgs(
            current_assignments[repo],
            template_ref=template_ref,
            require_ref=bool(template_ref),
        )
        previous_orgs = previous_assignments.get(repo, [])
        previous_pin = previous_pin_classes.get(repo, PIN_CLASS_DEVELOPMENT)
        previous_ref, previous_require_ref = cleanup_template_ref(
            previous_pin,
            previous_production_template_ref=previous_production_template_ref,
            base_ref=base_ref,
        )
        previous_files = (
            files_for_orgs(
                previous_orgs,
                template_ref=previous_ref,
                require_ref=previous_require_ref,
            )
            if previous_orgs
            else []
        )
        current_dsts = dst_paths(files)
        remove_files = sorted(dst_paths(previous_files) - current_dsts)
        allowlist = list(detective_workflows.get(repo, ()))
        files, remove_files = apply_pr_actions_detective_trigger_gate(
            files, remove_files, allowlist
        )
        # Security (and other non-obs) entrypoints may see a cross-org allowlist
        # without owning the obs detective trigger. Clear it so the workflow does
        # not fail a missing-trigger check or rewrite an obs-owned file.
        # When this scoped assignment includes obs and monitoring is configured,
        # a missing trigger is a planner error — clearing would skip validation
        # and can delete or omit detective coverage silently.
        if not any(entry["dst"] == PR_ACTIONS_DETECTIVE_TRIGGER_DST for entry in files):
            if allowlist and "obs" in current_assignments[repo]:
                raise SystemExit(
                    f"{repo}: pr-actions-detective-workflows is non-empty but "
                    f"{PR_ACTIONS_DETECTIVE_TRIGGER_DST} is missing from the "
                    f"entrypoint file set (orgs: {current_assignments[repo]}). "
                    "Restore the obs detective trigger template or clear the "
                    "allowlist."
                )
            allowlist = []
        operations.append(
            {
                "repository": repo,
                "operation": "install",
                "files": files,
                "remove_files": remove_files,
                "workflow-token-policy": token_policies.get(repo, ""),
                "pin-class": pin_class,
                "control-plane-pin": resolve_control_plane_pin(pin_class, pointers),
                "template-ref": template_ref,
                "pr-actions-detective-workflows": allowlist,
            }
        )

    removed_repositories = sorted(set(previous_assignments) - set(current_assignments))
    for repo in removed_repositories:
        previous_pin = previous_pin_classes.get(repo, PIN_CLASS_DEVELOPMENT)
        previous_ref, previous_require_ref = cleanup_template_ref(
            previous_pin,
            previous_production_template_ref=previous_production_template_ref,
            base_ref=base_ref,
        )
        files = files_for_orgs(
            previous_assignments[repo],
            template_ref=previous_ref,
            require_ref=previous_require_ref,
        )
        # Removals only delete files; they never rewrite uses:. Skip resolving a
        # production pin so a tags-before-pointers mismatch cannot SystemExit
        # the whole prepare step (blocking unrelated development installs).
        remove_pin = (
            resolve_control_plane_pin(previous_pin, pointers)
            if previous_pin != PIN_CLASS_PRODUCTION
            else ""
        )
        operations.append(
            {
                "repository": repo,
                "operation": "remove",
                "files": files,
                "workflow-token-policy": token_policies.get(repo, ""),
                "pin-class": previous_pin,
                "control-plane-pin": remove_pin,
                "template-ref": previous_ref,
                "pr-actions-detective-workflows": [],
            }
        )

    install_count = sum(1 for op in operations if op["operation"] == "install")
    remove_count = len(removed_repositories)
    total_count = len(operations)

    write_outputs(
        {
            "targets": json.dumps(operations),
            "has_targets": "true" if total_count > 0 else "false",
            "install_count": str(install_count),
            "remove_count": str(remove_count),
            "total_count": str(total_count),
            "relevant_git_changes": "true" if git_relevant else "false",
            "skipped_production_count": str(len(skipped_production)),
            "skipped_production": json.dumps(skipped_production),
            "production_template_ref": production_template_ref,
        }
    )

    if skipped_production:
        print(
            f"Skipped {len(skipped_production)} production install(s): "
            f"{production_gate_reason}",
            file=sys.stderr,
        )
        for item in skipped_production:
            print(f"  - {item['repository']}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
