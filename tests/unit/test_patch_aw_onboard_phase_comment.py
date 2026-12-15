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

"""Unit tests for sticky phase-comment lock patching."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from patch_aw_onboard_phase_comment import patch_lock


def test_patch_lock_wires_needs_agent_allows_comment_ids(tmp_path: Path) -> None:
    lock = tmp_path / "gh-aw-onboard-repository-obs.lock.yml"
    lock.write_text(
        (
            "  agent:\n"
            "    outputs:\n"
            "      allowed_repos: ${{ steps.onboard-phase.outputs.allowed_repos }}\n"
            "      agentic_engine_timeout: false\n"
            "  safe_outputs:\n"
            "    steps:\n"
            "      - name: Process Safe Outputs\n"
            "        env:\n"
            '          GH_AW_SAFE_OUTPUTS_HANDLER_CONFIG: {"add_comment":{"allows_comment_ids":"${{ steps.phase-comment.outputs.allows_comment_ids }}","target":"*"}}\n'
        ),
        encoding="utf-8",
    )
    assert patch_lock(lock) is True
    text = lock.read_text(encoding="utf-8")
    assert (
        "allows_comment_ids: ${{ steps.phase-comment.outputs.allows_comment_ids }}"
        in text
    )
    assert (
        '"allows_comment_ids":"${{ needs.agent.outputs.allows_comment_ids }}"' in text
    )
    assert patch_lock(lock) is False
