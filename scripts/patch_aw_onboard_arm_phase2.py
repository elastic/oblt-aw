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

"""Inject Phase 2 watcher arming into the compiled onboard lock.

After safe_outputs creates the Phase 1 catalog-info PR, add
``oblt-aw/onboard/awaiting-catalog`` and dispatch
``oblt-aw-onboard-watch-catalog``. Also publish agent ``phase`` and
``repository`` outputs for the arm step ``if:``.

Run from Makefile ``compile-aw`` after ``patch_aw_onboard_allowed_repos``.
Idempotent.
"""

from __future__ import annotations

import sys
from pathlib import Path

LOCK_GLOB = "gh-aw-onboard-repository*.lock.yml"

AGENT_OUTPUT_ANCHOR = (
    "      allowed_repos: ${{ steps.onboard-phase.outputs.allowed_repos }}\n"
)
PHASE_OUTPUT = "      phase: ${{ steps.onboard-phase.outputs.phase }}\n"
REPO_OUTPUT = "      repository: ${{ steps.onboard-phase.outputs.repository }}\n"

ARM_STEP_MARKER = "Arm Phase 2 catalog watcher"
ARM_STEP = """      - name: Arm Phase 2 catalog watcher
        if: needs.agent.outputs.phase == '1' && needs.agent.outputs.repository != ''
        env:
          GH_TOKEN: ${{ steps.create-token.outputs.token || secrets.GH_AW_GITHUB_TOKEN || secrets.GITHUB_TOKEN }}
          OBLT_AW_REPO: ${{ github.repository }}
          ISSUE_NUMBER: ${{ github.event.issue.number || github.event.client_payload.issue_number }}
          CONSUMER_REPO: ${{ needs.agent.outputs.repository }}
          WATCH_EVENT_TYPE: oblt-aw-onboard-watch-catalog
          PYTHONPATH: scripts
        run: |
          set -euo pipefail
          if [[ ! -f scripts/onboard_phase2_arm.py ]]; then
            echo "::notice::scripts/onboard_phase2_arm.py missing; checkout may have been skipped"
            exit 0
          fi
          python3 scripts/onboard_phase2_arm.py
"""

PROCESS_SAFE_OUTPUTS_END = (
    "            const { main } = require(path.join(actionsDir, "
    "'process_safe_outputs.cjs'));\n"
    "            await main();\n"
)


def patch_lock(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    updated = text
    changes = 0

    if PHASE_OUTPUT not in updated:
        if AGENT_OUTPUT_ANCHOR not in updated:
            raise SystemExit(
                f"{path.name}: allowed_repos agent output not found; "
                "run patch_aw_onboard_allowed_repos first or update "
                "scripts/patch_aw_onboard_arm_phase2.py"
            )
        updated = updated.replace(
            AGENT_OUTPUT_ANCHOR,
            AGENT_OUTPUT_ANCHOR + PHASE_OUTPUT + REPO_OUTPUT,
            1,
        )
        changes += 1

    if ARM_STEP_MARKER not in updated:
        if PROCESS_SAFE_OUTPUTS_END not in updated:
            raise SystemExit(
                f"{path.name}: process_safe_outputs script end not found; "
                "gh-aw compiler output may have changed — update "
                "scripts/patch_aw_onboard_arm_phase2.py"
            )
        # Ensure checkout runs for Phase 1 arm even when no new PR was created
        # (gap-fill / existing open catalog PR). Broaden the default checkout if.
        checkout_old = (
            "      - name: Checkout repository (gh-aw default)\n"
            "        if: (!cancelled()) && needs.agent.result != 'skipped' && "
            "contains(needs.agent.outputs.output_types, 'create_pull_request')\n"
        )
        checkout_new = (
            "      - name: Checkout repository (gh-aw default)\n"
            "        if: (!cancelled()) && needs.agent.result != 'skipped' && "
            "(contains(needs.agent.outputs.output_types, 'create_pull_request') "
            "|| needs.agent.outputs.phase == '1')\n"
        )
        if checkout_old in updated:
            updated = updated.replace(checkout_old, checkout_new, 1)
            changes += 1
        elif "needs.agent.outputs.phase == '1'" not in updated:
            raise SystemExit(
                f"{path.name}: Checkout repository (gh-aw default) if: not found; "
                "update scripts/patch_aw_onboard_arm_phase2.py"
            )

        updated = updated.replace(
            PROCESS_SAFE_OUTPUTS_END,
            PROCESS_SAFE_OUTPUTS_END + ARM_STEP,
            1,
        )
        changes += 1

    if changes == 0:
        return False
    path.write_text(updated, encoding="utf-8")
    print(f"  patched {path.name} ({changes} change(s))")
    return True


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    locks = sorted((root / ".github" / "workflows").glob(LOCK_GLOB))
    if not locks:
        print(f"skip: no {LOCK_GLOB}", file=sys.stderr)
        return 0
    for lock in locks:
        changed = patch_lock(lock)
        if changed:
            print(f"Patched Phase 2 arm wiring in {lock.name}")
        else:
            print(f"Already patched or unchanged: {lock.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
