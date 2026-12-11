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

"""Tests for scripts/patch_aw_onboard_arm_phase2.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

MODULE_PATH = SCRIPTS / "patch_aw_onboard_arm_phase2.py"
SPEC = importlib.util.spec_from_file_location(
    "patch_aw_onboard_arm_phase2", MODULE_PATH
)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

_MINIMAL_LOCK = """\
  agent:
    outputs:
      allowed_repos: ${{ steps.onboard-phase.outputs.allowed_repos }}
      agentic_engine_timeout: ${{ steps.detect-agent-errors.outputs.agentic_engine_timeout || 'false' }}
  safe_outputs:
    steps:
      - name: Checkout repository (gh-aw default)
        if: (!cancelled()) && needs.agent.result != 'skipped' && contains(needs.agent.outputs.output_types, 'create_pull_request')
        uses: actions/checkout@v7
      - name: Process Safe Outputs
        id: process_safe_outputs
        uses: actions/github-script@v9
        with:
          script: |
            const { main } = require(path.join(actionsDir, 'process_safe_outputs.cjs'));
            await main();
      - name: Upload Safe Outputs Items
        if: always()
        uses: actions/upload-artifact@v7
"""


def test_patch_lock_injects_outputs_and_arm_step(tmp_path: Path) -> None:
    lock = tmp_path / "gh-aw-onboard-repository.lock.yml"
    lock.write_text(_MINIMAL_LOCK, encoding="utf-8")
    assert mod.patch_lock(lock) is True
    text = lock.read_text(encoding="utf-8")
    assert "phase: ${{ steps.onboard-phase.outputs.phase }}" in text
    assert "repository: ${{ steps.onboard-phase.outputs.repository }}" in text
    assert "Arm Phase 2 catalog watcher" in text
    assert "onboard_phase2_arm.py" in text
    assert "needs.agent.outputs.phase == '1'" in text
    # Idempotent
    assert mod.patch_lock(lock) is False
