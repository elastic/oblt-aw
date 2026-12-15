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

"""Wire sticky phase comment allowlists into the compiled onboard lock.

``add-comment.allows-comment-ids`` is set from
``steps.phase-comment.outputs.allows_comment_ids``. That expression is valid
in the agent job but resolves empty in ``safe_outputs``. This post-compile
step:

1. Publishes ``allows_comment_ids`` as an agent job output.
2. Rewrites ``GH_AW_SAFE_OUTPUTS_HANDLER_CONFIG`` to use
   ``needs.agent.outputs.allows_comment_ids``.

Run from Makefile ``compile-aw`` after ``patch_aw_onboard_arm_phase2``.
Idempotent.
"""

from __future__ import annotations

import sys
from pathlib import Path

LOCK_GLOB = "gh-aw-onboard-repository*.lock.yml"

AGENT_OUTPUT_ANCHOR = (
    "      allowed_repos: ${{ steps.onboard-phase.outputs.allowed_repos }}\n"
)
COMMENT_OUTPUT = (
    "      allows_comment_ids: ${{ steps.phase-comment.outputs.allows_comment_ids }}\n"
)

STEP_EXPR = "${{ steps.phase-comment.outputs.allows_comment_ids }}"
NEEDS_EXPR = "${{ needs.agent.outputs.allows_comment_ids }}"
HANDLER_KEY = "GH_AW_SAFE_OUTPUTS_HANDLER_CONFIG:"


def patch_lock(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    updated = text
    changes = 0

    if COMMENT_OUTPUT not in updated:
        if AGENT_OUTPUT_ANCHOR not in updated:
            raise SystemExit(
                f"{path.name}: allowed_repos agent output not found; "
                "run patch_aw_onboard_allowed_repos first or update "
                "scripts/patch_aw_onboard_phase_comment.py"
            )
        updated = updated.replace(
            AGENT_OUTPUT_ANCHOR,
            AGENT_OUTPUT_ANCHOR + COMMENT_OUTPUT,
            1,
        )
        changes += 1

    # Only rewrite the safe_outputs handler config (not the agent job config).
    handler_idx = updated.find(HANDLER_KEY)
    if handler_idx < 0:
        raise SystemExit(
            f"{path.name}: {HANDLER_KEY} not found; "
            "gh-aw compiler output may have changed — update "
            "scripts/patch_aw_onboard_phase_comment.py"
        )
    # Handler config is a single long line after the key.
    line_end = updated.find("\n", handler_idx)
    if line_end < 0:
        line_end = len(updated)
    handler_line = updated[handler_idx:line_end]
    if STEP_EXPR in handler_line:
        new_handler = handler_line.replace(STEP_EXPR, NEEDS_EXPR)
        updated = updated[:handler_idx] + new_handler + updated[line_end:]
        changes += 1
    elif NEEDS_EXPR not in handler_line:
        raise SystemExit(
            f"{path.name}: allows_comment_ids expression not found in "
            "GH_AW_SAFE_OUTPUTS_HANDLER_CONFIG; update "
            "scripts/patch_aw_onboard_phase_comment.py"
        )

    if changes == 0:
        return False
    path.write_text(updated, encoding="utf-8")
    print(f"  patched {path.name} ({changes} change(s))")
    return True


def main() -> int:
    workflows = Path(".github/workflows")
    if not workflows.is_dir():
        print("No .github/workflows directory", file=sys.stderr)
        return 1
    patched = 0
    for path in sorted(workflows.glob(LOCK_GLOB)):
        if patch_lock(path):
            patched += 1
            print(f"Patched sticky phase-comment wiring in {path.name}")
    if patched == 0:
        print("No onboard lock changes for sticky phase-comment (already wired)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
